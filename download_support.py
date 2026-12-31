from urllib.parse import urlparse
from pathlib import Path
import sys
from functools import cached_property
from yt_dlp import YoutubeDL

BROWSERS=('safari','chrome','firefox','edge')
def youtube(url):
 h=urlparse(url).hostname or ''
 return h in ('youtube.com','youtu.be') or h.endswith(('.youtube.com','.youtu.be'))

def browser_source(browser):
 if browser=='chrome' and sys.platform=='darwin':
  network=Path.home()/'Library/Application Support/Google/Chrome/Default/Network'
  try:
   (network/'Cookies').stat()
   # yt-dlp uses os.walk, which silently skips inaccessible directories.
   if not any(entry.name=='Cookies' for entry in network.iterdir()):
    raise ValueError('Chrome 会话文件存在，但音视频下载无法在目录中列出它。请检查后台服务的访问权限。')
  except FileNotFoundError:
   pass  # Older Chrome layouts use the downloader's standard discovery.
  except PermissionError:
   raise ValueError('macOS 拒绝音视频下载后台服务访问 Chrome 会话目录。重新登录 YouTube 无法解决此权限问题。') from None
  else:
   return (browser,str(network))
 return (browser,)

def session_error(error):
 while error:
  msg=str(error).lower()
  if isinstance(error,PermissionError) or 'permission denied' in msg or 'operation not permitted' in msg:
   return '浏览器会话访问被拒绝，请检查音视频下载运行进程的系统权限。'
  if 'keychain' in msg or 'decrypt' in msg:return '浏览器会话解密失败，请检查钥匙串授权。'
  if 'cookies database' in msg or isinstance(error,FileNotFoundError):return '找不到浏览器会话数据库，请检查浏览器配置目录和访问权限。'
  if msg=='empty':return '未读到 YouTube 会话，请确认所选浏览器的配置中已登录 YouTube。'
  error=error.__cause__ or error.__context__
 return '读取浏览器会话失败，请检查浏览器登录状态和系统权限。'

class ScopedDL(YoutubeDL):
 @cached_property
 def cookiejar(self):
  try:
   jar=super().cookiejar
   if self.params.get('cookiesfrombrowser'):
    for c in list(jar):
     domain=c.domain.lstrip('.').lower()
     if domain!='youtube.com' and not domain.endswith('.youtube.com'):
      jar.clear(c.domain,c.path,c.name)
    if not len(jar):raise ValueError('empty')
   return jar
  except Exception as e:
   if self.params.get('cookiesfrombrowser'):
    raise ValueError(session_error(e)) from None
   raise

def explain(e,url,auth=False):
 s=str(e).lower()
 from platforms import platform
 site=platform(url) or '视频平台'
 if site=='视频号':return '视频号网页未提供可读取的视频，请确认链接可公开播放，或导入有权保存的本地文件。'
 if site!='YouTube' and ('login' in s or 'sign in' in s or 'cookie' in s):return site+' 要求登录验证，请使用可公开访问的链接或导入本地文件。'
 if 'not a bot' in s or 'sign in to confirm' in s:
  return site+' 要求登录验证。'+('当前登录状态未通过验证，请在所选浏览器打开原视频检查。' if auth else '请在浏览器打开原视频完成验证，再选择授权重试。')
 if 'private video' in s:return '私密视频，需要有观看权限的账号。'
 if 'sign in' in s or 'login required' in s:return site+' 要求登录，请先确认账号有观看权限。'
 if 'requested format' in s:return '没有符合要求的格式，请尝试最佳画质。'
 if '429' in s:return site+' 暂时限制请求频率，请稍后重试。'
 if '403' in s:return site+' 拒绝访问媒体资源（403），请检查观看权限。'
 if 'unavailable' in s:return '视频当前不可用，请检查原链接及所在地区的观看权限。'
 if 'timed out' in s or 'connection' in s or 'resolve' in s:return '连接'+site+' 失败，请检查网络后重试。'
 if 'cookie' in s or 'keychain' in s:return '浏览器登录状态读取失败，请检查系统权限或更换浏览器。'
 if 'no space left' in s:return '磁盘空间不足，请释放空间后重试。'
 return site+' 解析或下载失败，请检查原视频是否可播放，稍后重试。'
