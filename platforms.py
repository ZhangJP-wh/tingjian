import re
from html.parser import HTMLParser
from urllib.parse import parse_qsl, parse_qs, urlsplit, urljoin
import requests

DOMAINS = {
    'YouTube': 'youtube.com youtu.be',
    '哔哩哔哩': 'bilibili.com b23.tv bilibili.tv bilibili.cn',
    '小宇宙': 'xiaoyuzhoufm.com',
    'X': 'twitter.com x.com t.co',
    '抖音': 'douyin.com iesdouyin.com',
    '小红书': 'xiaohongshu.com xhslink.com',
    '视频号': 'channels.weixin.qq.com finder.video.qq.com weixin.qq.com',
    'TikTok': 'tiktok.com',
}

def platform(url):
    try:
        u=urlsplit(url)
        if u.scheme not in ('http','https') or u.username is not None or u.port not in (None,80,443):
            return None
        host=u.hostname or ''
        for name,domains in DOMAINS.items():
            if any(host==d or (d!='weixin.qq.com' and host.endswith('.'+d)) for d in domains.split()):
                return name
    except ValueError:
        pass

class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields={}
    def handle_starttag(self,tag,attrs):
        attr=dict(attrs)
        if tag=='meta' and attr.get('content'):
            self.fields[attr.get('property') or attr.get('name')]=attr['content']
        if tag=='audio' and attr.get('src'):
            self.fields.setdefault('og:audio',attr['src'])

def resolve(url):
    name=platform(url)
    if not name:raise ValueError('暂不支持此链接')
    for _ in range(6):
        u=urlsplit(url)
        if platform(url)!=name:raise ValueError('分享链接跳转到其他平台，请粘贴作品原链接')
        if name=='抖音':
            match=re.search(r'/(?:share/)?video/(\d+)',u.path)
            if match:return 'https://www.douyin.com/video/'+match[1],None
        if name=='小红书' and re.match(r'^/(explore|discovery/item)/[a-f0-9]+',u.path):
            return u._replace(netloc='www.xiaohongshu.com').geturl(),None
        if name!='小宇宙' and u.hostname not in ('v.douyin.com','xhslink.com','www.xhslink.com','t.co','b23.tv','www.b23.tv'):
            return url,None
        with requests.get(url,timeout=15,allow_redirects=False,stream=True,headers={'User-Agent':'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'}) as response:
            if response.is_redirect:
                url=urljoin(url,response.headers['Location'])
                continue
            if name!='小宇宙':return url,None
            if not response.ok:raise ValueError('小宇宙单集无法访问，请检查公开分享链接。')
            parser=Metadata()
            for index,chunk in enumerate(response.iter_content(65536)):
                if index>=32:break
                parser.feed(chunk.decode('utf-8','replace'))
                if 'og:audio' in parser.fields and 'og:title' in parser.fields:break
            audio=parser.fields.get('og:audio','')
            media=urlsplit(audio)
            if media.scheme=='https' and (media.hostname or '').endswith(('.xyzcdn.net','.xiaoyuzhoufm.com')):
                return audio,parser.fields.get('og:title') or '小宇宙单集'
            raise ValueError('未找到公开音频，请粘贴小宇宙的单集链接，或导入本地音频。')
    raise ValueError('短链接跳转次数过多，请粘贴作品原链接')

def media_key(url):
    """Compare work IDs locally, retaining the episode of multi-part videos."""
    u=urlsplit(url.strip())
    site=platform(url.strip())
    pairs=parse_qsl(u.query,keep_blank_values=True)
    q=dict(pairs)
    path=u.path.rstrip('/')
    if site=='YouTube':
        if u.hostname in ('youtu.be','www.youtu.be'):video=path.lstrip('/')
        elif path=='/watch':video=q.get('v')
        else:
            match=re.fullmatch(r'/(?:shorts|live|embed)/([\w-]+)',path)
            video=match and match[1]
        if video:return site,video
    if site=='哔哩哔哩':
        match=re.fullmatch(r'/video/(BV\w+|av\d+)',path)
        if match:return site,match[1],q.get('p') or '1'
    patterns={'X':r'/(?:i/web/|[^/]+/)status/(\d+)',
              '抖音':r'/(?:share/)?video/(\d+)',
              '小红书':r'/(?:explore|discovery/item)/([\w-]+)',
              '小宇宙':r'/episode/([\w-]+)',
              'TikTok':r'/@[^/]+/video/(\d+)'}
    if site in patterns:
        match=re.fullmatch(patterns[site],path)
        if match:return site,match[1]
    return ('url',u.hostname,path,tuple(sorted((k,v) for k,v in pairs
            if not k.startswith('utm_') and k not in ('spm_id_from','share_source','share_medium'))),u.fragment)

# Mobile share paths and platform short links that lack a work ID in the URL.
SHARE_PATHS = {
    'YouTube': r'/(?:v|clip)/[\w-]+',
    '哔哩哔哩': r'/(?:bangumi/play/(?:ep|ss)\d+|(?:[a-z]{2}/)?play/\d+(?:/\w+)?)',
    '抖音': r'/share/(?:note|slides)/\d+|/(?:note|slides)/\d+',
    '视频号': r'/(?:web/)?(?:pages/)?(?:sharefeed|feed|play|video|s)/[^/]+',
    'TikTok': r'/t/[\w-]+',
}
SHORT_HOSTS = {'b23.tv','www.b23.tv','v.douyin.com','v.iesdouyin.com',
               'xhslink.com','www.xhslink.com','t.co','vm.tiktok.com','vt.tiktok.com'}

def browser_work(raw):
    """Recognize work URLs without navigating to the source page."""
    if not isinstance(raw,str) or len(raw)>8192:return None
    raw=raw.strip()
    try:
        u=urlsplit(raw)
        host=u.hostname or ''
        if u.scheme not in ('http','https') or u.username is not None or u.port not in (None,80,443):
            return None
    except ValueError:
        return None
    path=u.path.rstrip('/')
    if host in ('youtube.com','www.youtube.com','youtube-nocookie.com','www.youtube-nocookie.com'):
        if match:=re.fullmatch(r'/embed/([\w-]+)',path):
            return 'https://www.youtube.com/watch?v='+match[1]
    if host=='player.bilibili.com' and path=='/player.html':
        query=parse_qs(u.query)
        bvid=query.get('bvid',[''])[0]
        aid=query.get('aid',[''])[0]
        page=query.get('p',['1'])[0]
        video=bvid if re.fullmatch(r'BV[0-9a-zA-Z]+',bvid) else 'av'+aid if re.fullmatch(r'\d+',aid) else ''
        if video:
            suffix='?p='+page if re.fullmatch(r'[1-9]\d*',page) else ''
            return 'https://www.bilibili.com/video/'+video+suffix
        return None
    site=platform(raw)
    if not site:return None
    if media_key(raw)[0]!='url':return raw
    if path and host in SHORT_HOSTS:return raw
    if re.fullmatch(SHARE_PATHS.get(site,r'(?!)'),path):return raw
    return None
