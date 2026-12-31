from filenames import output_name, numbered
from app import ROOT,save,read,Path,sp,sys,re,shutil,os,time
import traceback
d=Path(sys.argv[1]); tmp=d/'temp'; out=d/'out'
a=read(tmp/'args'); url=a.get('url',''); title=(d/'title').read_text()
ff=str(ROOT/'.venv/bin/ffmpeg')
os.environ.update(PATH=str(ROOT/'.venv/bin')+':/opt/homebrew/bin:'+os.environ['PATH'])
from results import progress
def status(msg,**kw):
 prior=read(d/'state').get('progress',{})
 save(d/'state',dict(msg=msg,progress={} if kw.get('done') else progress(msg,outputs,prior),**kw))
def emit(path,name):
 path.replace(out/numbered(output_name(title,name),read(d/'serial')))
def convert(src,*args):
 cmd=[ff,'-v','error','-nostdin','-protocol_whitelist','file,pipe','-format_whitelist','mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,mp3,wav,aiff,flac,ogg,aac,avi,mpeg,mpegts,asf,flv','-i',src,*args]
 phase={tmp/'final.mp4':'正在生成 MP4',tmp/'audio.mp3':'提取 MP3'}.get(args[-1])
 if not phase:return sp.run(cmd,check=True)
 meta=sp.run([ff,'-nostdin','-protocol_whitelist','file,pipe','-i',src],stderr=sp.PIPE,text=True,errors='replace').stderr
 duration=re.search(r'Duration: (\d+):(\d+):([\d.]+)',meta)
 seconds=sum(float(x)*m for x,m in zip(duration.groups(),(3600,60,1))) if duration else 0
 with sp.Popen(cmd[:1]+['-progress','pipe:1','-nostats']+cmd[1:],stdout=sp.PIPE,text=True) as proc:
  for line in proc.stdout:
   if seconds and line.startswith('out_time_us=') and line[12:].strip().isdigit():
    status(phase+' · %d%%'%min(99,int(line[12:])/10000/seconds))
  if proc.wait():raise ValueError(phase+'失败，请检查源文件的音视频轨道')

def clean(s):return re.sub(r'[\x00-\x08\x0b-\x1f]','',s)
def online():
 global title
 from download_support import ScopedDL as YoutubeDL, browser_source
 from platforms import resolve
 target,episode_title=resolve(url)
 base=dict(noplaylist=True,quiet=True,no_warnings=True,socket_timeout=20,retries=2,js_runtimes={'node':{}},ffmpeg_location=ff,outtmpl=str(tmp/'media.%(ext)s'),enable_file_urls=False)
 if a.get('browser'):
  base.update(cookiesfrombrowser=browser_source(a['browser']),cachedir=False)
  status('正在读取所选浏览器的 YouTube 会话')
 else:status('正在识别平台并解析视频')
 with YoutubeDL(base) as y:
  if a.get("browser"):_=y.cookiejar
  info=y.extract_info(target,download=False)
  if info.get('_type') in ('playlist','multi_video'):raise ValueError('请粘贴单条视频链接')
  if title==url:title=clean(episode_title or info.get('title') or '视频')
  (d/'title').write_text(title)
 status('下载视频' if 'mp4' in outputs else '获取音轨')
 cap={'720':'[height<=720]','1080':'[height<=1080]'}.get(a.get('quality'),'')
 fmt=f'bv{cap}+ba/b{cap}/bv{cap}' if 'mp4' in outputs else 'ba/b'
 def hook(x):
  if x['status']=='downloading':
   n=x.get('total_bytes') or x.get('total_bytes_estimate')
   if n:status('正在下载 · %d%%'%(100*x.get('downloaded_bytes',0)/n))
 with YoutubeDL(dict(base,format=fmt,progress_hooks=[hook])) as downloader:
  if a.get('browser'):downloader.cookiejar=y.cookiejar
  downloader.extract_info(target,download=True)
 return max(tmp.glob('media.*'),key=lambda p:p.stat().st_size)

outputs=set(a.get('ai','mp4').split(','))
def main():
 if not outputs<={'mp4','mp3'}:raise ValueError('仅支持 MP4 和 MP3')
 src=online() if url else tmp/'source'
 if 'mp4' in outputs:
  status('正在生成 MP4')
  meta=sp.run([ff,'-nostdin','-protocol_whitelist','file,pipe','-i',src],capture_output=True).stderr.decode(errors='replace')
  video=['-c:v','copy'] if 'Video: h264' in meta and 'yuv420p,' in meta else ['-c:v','libx264','-preset','veryfast','-crf','18','-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-pix_fmt','yuv420p']
  audio=['-c:a','copy'] if 'Audio: aac' in meta else ['-c:a','aac','-b:a','192k']
  convert(src,'-map','0:V:0','-map','0:a:0?',*video,*audio,'-movflags','+faststart',tmp/'final.mp4')
  emit(tmp/'final.mp4','完整视频.mp4')
 if 'mp3' in outputs:
  status('提取 MP3');convert(src,'-vn','-q:a','2',tmp/'audio.mp3');emit(tmp/'audio.mp3','音频.mp3')
 return '、'.join(sorted(outputs)).upper()+' 已保存'
try:
 status(main(),done=True)
except Exception as e:
 if not a.get('browser'):traceback.print_exc()
 if url and type(e).__name__ in ('DownloadError','CookieLoadError','ExtractorError'):
  from download_support import explain
  status(explain(e,url,bool(a.get('browser'))),done=True,error=True)
 else:status(str(e)[:200] if isinstance(e,ValueError) else '处理失败 · '+type(e).__name__+'，请检查音视频轨道或平台访问权限',done=True,error=True)
