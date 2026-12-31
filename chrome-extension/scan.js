// Runs only in the isolated world of the tab the user clicked.
function scanPage() {
  const items = new Map()
  const clean = s => (s || '').replace(/\s+/g,' ').trim().slice(0,220)
  const pageTitle = clean(document.querySelector('h1')?.innerText || document.querySelector('meta[property="og:title"]')?.content || document.title)
  function candidate(raw, direct=false) {
    if (!raw || raw.length>8192) return
    let u
    try { u = new URL(raw,location.href) } catch { return }
    if (!/^https?:$/.test(u.protocol) || u.username || u.password || u.port) return
    const host=u.hostname, path=u.pathname.replace(/\/$/,'')
    const domain=d=>host===d || host.endsWith('.'+d)
    const q=k=>u.searchParams.get(k)
    const match=re=>path.match(re)?.[1]
    if (direct && /\.(mp4|webm|mov|m4v)$/i.test(path)) return {url:u.href,direct:true}
    if (domain('youtube.com')||domain('youtube-nocookie.com')||domain('youtu.be')) {
      const id=domain('youtu.be')?path.slice(1):path==='/watch'?q('v'):match(/^\/(?:live|shorts|embed|v)\/([\w-]+)$/)
      if (id && /^[\w-]+$/.test(id)) return {url:'https://www.youtube.com/watch?v='+id}
    }
    if (domain('bilibili.com')) {
      const player=host==='player.bilibili.com'
      const id=player?(q('bvid') || (q('aid')?'av'+q('aid'):'')):match(/^\/video\/(BV\w+|av\d+)$/)
      if (id && /^(BV\w+|av\d+)$/.test(id)) {
        const p=/^[1-9]\d*$/.test(q('p'))?Number(q('p')):1
        return {url:'https://www.bilibili.com/video/'+id+'/'+(p>1?'?p='+p:''),part:p}
      }
      if (/^\/bangumi\/play\/(ep|ss)\d+$/.test(path)) return {url:u.origin+path}
    }
    if ((domain('x.com')||domain('twitter.com'))&&/^\/[^/]+\/status\/\d+/.test(path))
      return {url:'https://x.com'+path.match(/^\/[^/]+\/status\/\d+/)[0]}
    if (domain('douyin.com') && /^\/(share\/)?video\/\d+$/.test(path) ||
        domain('tiktok.com') && /^\/@[^/]+\/video\/\d+$/.test(path) ||
        domain('xiaohongshu.com') && /^\/(explore|discovery\/item)\/[\w-]+$/.test(path) ||
        domain('channels.weixin.qq.com') && /^\/(web\/)?(feed|video|play|sharefeed)\//.test(path) ||
        ['b23.tv','v.douyin.com','xhslink.com','vm.tiktok.com','vt.tiktok.com'].includes(host)&&path)
      return {url:u.href}
  }
  function add(item,title,source) {
    if (!item) return
    const name=clean(title)
    const old=items.get(item.url)
    if (old) {
      if (!old.title && name) old.title=name
      return
    }
    items.set(item.url,{...item,title:name,source})
  }
  const current=candidate(location.href,true)
  const videos=document.querySelectorAll('video')
  const social=/^(?:www\.)?(?:x|twitter|xiaohongshu)\.com$/.test(location.hostname)
  if (current && (!social||videos.length)) add(current,pageTitle,'当前视频')
  for (const node of document.querySelectorAll('iframe[src], video, a[href]')) {
    const box=node.closest('article,figure,li,ytd-rich-item-renderer,ytd-video-renderer,.bili-video-card,.video-card')
    const label=clean(node.title || node.getAttribute('aria-label') || box?.querySelector('figcaption,h2,h3,[data-testid="tweetText"]')?.innerText)
    if (node.tagName==='IFRAME') {
      add(candidate(node.src),label || pageTitle,'嵌入视频')
    } else if (node.tagName==='VIDEO') {
      const work=candidate(node.closest('a[href]')?.href || box?.querySelector('a[href*="/status/"],a[href*="/video/"],a[href*="/watch?"]')?.href)
      if (work) add(work,label || pageTitle,'页面视频')
      else if (!current) {
        const src=[node.currentSrc,node.src,...Array.from(node.querySelectorAll('source'),s=>s.src)].map(s=>candidate(s,true)).find(x=>x?.direct)
        add(src,label || (videos.length===1?pageTitle:''),'视频文件')
      }
    } else {
      const item=candidate(node.href,true)
      if (!item) continue
      if (/^https:\/\/x\.com\//.test(item.url)&&!box?.querySelector('video')) continue
      if (social && !box?.querySelector('video') && !item.direct) continue
      const title=node.title||node.innerText||label||node.querySelector('img')?.alt
      add(item,title,item.direct?'视频文件':'视频链接')
    }
  }
  return Array.from(items.values(),(item,i)=>{
    if (!item.title) {
      const u=new URL(item.url)
      item.title=u.searchParams.get('v')||u.pathname.split('/').filter(Boolean).pop()||'视频 '+(i+1)
      try {item.title=decodeURIComponent(item.title)} catch {}
    }
    return item
  })
}
