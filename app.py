from filenames import numbered
from pathlib import Path
import sys,os,json,re,subprocess as sp,secrets,shutil,threading,signal,queue,time
from platforms import platform, media_key, browser_work
import hashlib
from flask import Flask,request,abort,send_from_directory,send_file
import requests
from results import KINDS, results_in, source_for
import fcntl
from contextlib import contextmanager
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
STORE=ROOT/'outputs'/'听笺文库'
STORE.mkdir(parents=True,exist_ok=True)
app=Flask(__name__,static_folder=None)
foreground=__name__=='__main__' and sys.argv[1:]==['--foreground']
port=18765 if foreground else 8765
host=f'127.0.0.1:{port}'
CHROME_ORIGIN='chrome-extension://dhfoalbaaloibdaldhekjihdlflahaao'
# Keep unfinished jobs separate so restarting either service cannot erase the other's work.
pending=STORE.parent/'.foreground' if foreground else STORE
pending.mkdir(mode=0o700,exist_ok=True)
def discard_replaced(d):
 if not (d/'archived').exists():return False
 if d.is_symlink() or not re.fullmatch('[0-9a-f]{24}',d.name):return False
 try:shutil.rmtree(d)
 except OSError:app.logger.exception('旧任务清理失败，下次启动重试')
 return True

def publish(d):
 if discard_replaced(d):return
 if foreground:d=d.rename(STORE/d.name)
 marker=d/'replace'
 if not marker.is_file():return
 plan=read(marker)
 old=folder(plan['id'])
 if old.is_symlink() or (old/'out').is_symlink() or not (old/'state').is_file():return
 state=read(d/'state')
 found=results_in(d/'out')
 success=state.get('done') and not state.get('error') and not (d/'stop').exists() and set(plan['outputs'])<=found.keys()
 if success:
  # Keep the old directory and filenames. Replaying after interruption is safe.
  (old/'out').mkdir(exist_ok=True)
  prior=results_in(old/'out')
  for src in (d/'out').iterdir():
   if src.is_symlink() or not src.is_file():continue
   if src.name.startswith('.') and not re.fullmatch(r'\.zh-[a-f0-9]{64}',src.name):continue
   target=old/'out'/src.name
   for kind,name in found.items():
    if name==src.name and kind in prior and Path(prior[kind]).suffix==src.suffix:
     target=old/'out'/prior[kind]
   stage=d/'incoming'
   stage.unlink(missing_ok=True)
   os.link(src,stage)
   stage.replace(target)
  for name in ('retry','local'):
   if (d/name).is_file():save(old/name,read(d/name))
  (old/'supplement').unlink(missing_ok=True)
  (old/'merged').touch()
  save(old/'state',state)
 else:
  prior=read(old/'state')
  prior['notice']='重新处理未完成，已保留原任务 · '+(state.get('msg','') if state.get('error') else '成果不完整')
  save(old/'state',prior)
 (d/'archived').touch()
 discard_replaced(d)
tasks=queue.Queue()
lock=threading.Lock()
active={}

@contextmanager
def library_lock():
 # Foreground and background processes share the same history.
 with lock, (STORE.parent/'.library.lock').open('a') as guard:
  fcntl.flock(guard,fcntl.LOCK_EX)
  yield

def read(p):
 return json.loads(p.read_text())
def save(p,data):
 t=p.with_suffix('.tmp')
 t.write_text(json.dumps(data,ensure_ascii=False))
 t.replace(p)
def enqueue(d,auth):
 # Called under library_lock after validating the browser and YouTube origin.
 if auth and not foreground:
  with (STORE.parent/'.front-lock').open('a') as probe:
   try:fcntl.flock(probe,fcntl.LOCK_EX|fcntl.LOCK_NB)
   except BlockingIOError:
    dest=STORE.parent/'.foreground'/d.name
    try:
     (d/'temp'/'handoff').touch()
     d.rename(dest)
    except OSError:
     app.logger.warning('无法转交前台，继续由后台处理')
    else:return
 tasks.put(d)

def receive_tasks():
 while True:
  time.sleep(.5)
  with library_lock():
   for marker in sorted(pending.glob('*/temp/handoff')):
    d=marker.parent.parent
    if d.is_symlink() or not re.fullmatch('[0-9a-f]{24}',d.name):continue
    marker.unlink(missing_ok=True)
    tasks.put(d)

def dispatch():
 while True:
  d=tasks.get()
  with library_lock():
   if discard_replaced(d):continue
   if not (d/'temp'/'args').is_file() or (d/'stop').exists():continue
   with (d/'log').open('w') as f:
    proc=sp.Popen([sys.executable,'worker.py',str(d)],stdout=f,stderr=f,start_new_session=True)
   active[d.name]=proc
  proc.wait()
  with library_lock():
   active.pop(d.name,None)
   if (d/'stop').exists() or proc.returncode:
    save(d/'state',dict(done=True,error=True,msg='已停止' if (d/'stop').exists() else '处理异常，请检查可用内存与磁盘'))
   shutil.rmtree(d/'temp',ignore_errors=True)
   publish(d)
@app.before_request
def guard():
 if request.host!=host:abort(403)
 if request.endpoint=='chrome_submit' and request.method=='POST':
  if request.headers.get('Origin')!=CHROME_ORIGIN or request.headers.get('X-Tingjian-Chrome')!='1':abort(403)
  return
 if request.headers.get('Sec-Fetch-Site')=='cross-site':abort(403)
 if request.method=='POST' and (request.headers.get('X-Local')!='1' or request.headers.get('Origin','http://'+host)!='http://'+host):abort(403)
@app.after_request
def secure(r):
 r.headers.update({'X-Frame-Options':'DENY','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
 return r
@app.get('/download.svg')
def download_icon():return send_file('download.svg',mimetype='image/svg+xml')
@app.get('/')
def home():return send_file('index.html')
@app.get('/list')
def listing():
 with library_lock():return library()
def task_spec(args):
 outputs=set(filter(None,args.get('ai','').split(',')))
 mode=args.get('mode','auto')
 if mode in ('video','audio') and not outputs:
  mode,outputs='outputs',{'mp4' if mode=='video' else 'mp3'}
 quality=args.get('quality','') if 'mp4' in outputs else ''
 words=args.get('words','').strip() if outputs & {'full','brief'} or mode!='outputs' else ''
 labels={'full':'完整文字稿','brief':'AI 总结+核心观点','mp4':'MP4 · '+(quality+'p' if quality else '最佳画质'),'mp3':'MP3'}
 label='、'.join(labels[k] for k in labels if k in outputs)
 return (args['url'].strip(),mode,tuple(sorted(outputs)),quality,words),label

def current_states():
 states=list(STORE.glob('*/state'))
 states.extend((STORE.parent/'.foreground').glob('*/state'))
 return sorted((p for p in states if not p.parent.is_symlink() and not (p.parent/'archived').exists()),key=lambda p:p.parent.name,reverse=True)

# Only allocate under library_lock. The counter survives deletion of every job.
def allocate_serial(d):
 counter=STORE.parent/'.last-serial'
 serial=(read(counter) if counter.exists() else 0)+1
 save(counter,serial)
 save(d/'serial',serial)
 return serial

def migrate_serials():
 states=list(reversed(current_states()))
 counter=STORE.parent/'.last-serial'
 last=read(counter) if counter.exists() else 0
 for state in states:
  path=state.parent/'serial'
  if path.exists():last=max(last,read(path))
 save(counter,last)
 for state in states:
  d=state.parent
  serial=read(d/'serial') if (d/'serial').exists() else allocate_serial(d)
  out=d/'out'
  if out.is_symlink():continue
  for f in out.glob('*'):
   if f.is_symlink() or not f.is_file() or f.name.startswith(('.',f'{serial}·')):continue
   if f.suffix.lower() not in ('.mp4','.mp3','.docx','.txt','.srt'):continue
   target=out/numbered(f.name,serial)
   if not target.exists() and not target.is_symlink():f.rename(target)

def identity(d):
 if (d/'retry').is_file():return media_key(read(d/'retry')['url'])
 if (d/'local').is_file():return read(d/'local').get('sha256')

def busy(d):
 return (d/'temp').exists() or (d/'replace').exists() or not read(d/'state').get('done')

def duplicates(d):
 key=identity(d)
 if not key:return []
 return [p.parent for p in current_states() if p.parent!=d and identity(p.parent)==key]

def replacing():
 return {read(p.parent/'replace')['id'] for p in current_states() if (p.parent/'replace').exists()}

def library():
 rows=[]
 hidden=replacing()
 for d in current_states():
  if d.parent.name in hidden:continue
  a=read(d)
  spec=d.parent/'retry'
  if (d.parent/'replace').exists():a['msg']='重新处理 · '+a['msg']
  if spec.is_file():
   args=read(spec)
   _,a['requirements']=task_spec(args)
  files=sorted(p.name for p in (d.parent/'out').glob('*') if not p.name.startswith('.') and p.is_file() and not p.is_symlink())
  if not files and a.get('done') and not a.get('error'):a.update(msg='文库中未找到文件，可能已移动或删除',error=True)
  a['results']=results_in(d.parent/'out')
  if (d.parent/'supplement').is_file() or (d.parent/'merged').exists():
   extra=(d.parent/'supplement').read_text() if (d.parent/'supplement').is_file() else ''
   labels={'full':'完整文字稿','brief':'AI 总结+核心观点','mp4':'MP4 视频','mp3':'MP3 音频'}
   a['requirements']='补做'+labels.get(extra,'') if not a.get('done') or a.get('error') else '、'.join(labels[k] for k in KINDS if k in a['results'])
   if 'mp4' in a['results'] and spec.is_file():
    quality=args.get('quality','')
    a['requirements']+=' · '+(quality+'p' if quality else '最佳画质')
  a['sourceUrl']=args['url'] if spec.is_file() else ''
  a['needFile']=[k for k in KINDS if not a['sourceUrl'] and not source_for(k,a['results'])]
  if a.get('error') and spec.is_file():a['retry']=args
  rows.append(dict(serial=read(d.parent/'serial'),canStop=d.parent.parent==pending,id=d.parent.name,title=(d.parent/'title').read_text(),files=files,**a))
 return dict(rows=sorted(rows,key=lambda r:r["serial"],reverse=True),models=[(ROOT/'models'/k/'model.safetensors').exists() for k in ['asr','lm']])
@app.post('/chrome-submit')
def chrome_submit():
 if not request.is_json:return dict(message='无效的 Chrome 提交'),415
 request.max_content_length=1024*1024
 data=request.get_json(silent=True)
 if not isinstance(data,dict):return dict(message='无效的 Chrome 提交'),400
 candidates=data.get('urls',[])
 embedded=data.get('embedded',[])
 if not isinstance(candidates,list) or not isinstance(embedded,list):
  return dict(message='无效的 Chrome 提交'),400
 url=next((work for raw in candidates[:5] if (work:=browser_work(raw))),None)
 if not url:
  works={media_key(work):work for raw in embedded[:100] if (work:=browser_work(raw))}
  if len(works)>1:
   return dict(message='页面上有多个可处理的视频，请在要处理的视频上右键，或打开它的原页面后再提交。'),422
  url=next(iter(works.values()),None)
 if not url:return dict(code='no_work',message='没有找到听笺支持的作品链接。请打开视频的原页面再试。'),422
 result=submit_task(dict(url=url,mode='outputs',ai='full'))
 if isinstance(result,tuple) and isinstance(result[0],str):
  return dict(message=result[0]),result[1]
 return result

@app.post('/start')
@app.post('/submit')
def start():
 from download_support import youtube,BROWSERS
 args=dict(request.args)
 auth=request.headers.get('X-Browser','')
 url=args.get('url','').strip()
 if auth and (auth not in BROWSERS or not youtube(url) or request.headers.get('Origin')!='http://'+host):return '仅限本机页面的 YouTube 单次授权',403
 return submit_task(args,auth,request.headers.get('X-Replace'))

def submit_task(args,auth='',confirmed=None):
 url=args.get('url','').strip()
 name=Path(args.get('name','')).name
 if url:
  if not platform(url):return '请粘贴受支持平台的公开作品链接',400
  if platform(url)=='小宇宙' and 'mp4' in args.get('ai','').split(','):return '小宇宙音频单集不含 MP4 视频，请选择音频或文字成果。',400
 elif not name or not request.content_length:return '请选择非空文件',400
 if (request.content_length or 0)+2**30>shutil.disk_usage(ROOT).free:return '磁盘空间不足',400
 d=pending/(time.strftime('%Y%m%d%H%M%S')+secrets.token_hex(5))
 d.mkdir(mode=0o700)
 (d/'temp').mkdir()
 (d/'out').mkdir()
 (d/'title').write_text(url or Path(name).stem)
 try:
  if not url:
   digest=hashlib.sha256()
   with (d/'temp'/'source').open('wb') as f:
    while chunk:=request.stream.read(1024*1024):
     digest.update(chunk)
     f.write(chunk)
  if url:save(d/'retry',{k:args.get(k,'') for k in ('url','mode','quality','ai','words','fast_subtitles')})
  if not url:save(d/'local',dict(name=name,words=args.get('words',''),sha256=digest.hexdigest()))
  save(d/'temp'/'args',dict(args,browser=auth))
 except Exception:
  shutil.rmtree(d);raise
 with library_lock():
  wanted=set(filter(None,args.get('ai','').split(',')))
  matches=duplicates(d)
  if matches:
   previous=max(matches,key=lambda x:(busy(x),len(wanted & results_in(x/'out').keys()),'full' in results_in(x/'out')))
   running=busy(previous)
   prior=read(previous/'state')
   found=results_in(previous/'out')
   if running or confirmed!=previous.name:
    shutil.rmtree(d)
    return dict(duplicate=True,id=previous.name,serial=read(previous/'serial'),
     title=(previous/'title').read_text(),busy=running,failed=bool(prior.get('error')),
     results=list(found),canBrief=not running and 'full' in found and wanted-found.keys()=={'brief'}),409
   if not wanted or not wanted<=set(KINDS):
    shutil.rmtree(d)
    return '请选择要重新生成的成果',400
   save(d/'replace',dict(id=previous.name,outputs=sorted(wanted)))
   save(d/'serial',read(previous/'serial'))
   (d/'title').write_text((previous/'title').read_text() or url)
  elif confirmed:
   shutil.rmtree(d)
   return '原任务已变化，请重新提交',409
  else:allocate_serial(d)
  save(d/'state',dict(msg='等待处理'))
  enqueue(d,auth)
 return dict(id=d.name)
def folder(i):
 if not re.fullmatch('[0-9a-f]{24}',i):abort(404)
 return pending/i if foreground and (pending/i).exists() else STORE/i
def checked_task(i):
 d=folder(i)
 if d.is_symlink() or not (d/'state').is_file() or (d/'out').is_symlink():abort(404)
 if (d/'archived').exists():abort(409)
 if i in replacing() or (d/'replace').exists() or i in active or (d/'temp').exists() or not read(d/'state').get('done'):abort(409)
 return d
@app.post('/retry/<i>')
@app.post('/add/<i>/<kind>')
def retry(i,kind=None):
 from download_support import youtube,BROWSERS
 with library_lock():
  d=checked_task(i)
  if any(busy(x) for x in duplicates(d)):return '相同任务正在处理',409
  spec=d/'retry'
  if d.parent!=STORE or spec.is_symlink():abort(409)
  state=read(d/'state')
  if not kind and not state.get('error') and results_in(d/'out'):abort(409)
  if not kind and (d/'supplement').exists():kind=(d/'supplement').read_text()
  args=read(spec) if spec.is_file() else dict(url='',name='')
  found=results_in(d/'out')
  auth=request.headers.get('X-Browser','')
  if auth and (auth not in BROWSERS or not youtube(args['url']) or request.headers.get('Origin')!='http://'+host):abort(403)
  upload=False
  if kind:
   if kind not in KINDS:abort(400)
   if kind=='mp4' and platform(args['url'])=='小宇宙':return '该单集只有音频',400
   if kind in found:return '该成果已经生成',409
   args.update(mode='outputs',ai=kind)
   source=source_for(kind,found)
   if not spec.is_file() and (d/'local').is_file():args.update(read(d/'local'))
   if source:
    args.update(url='',name=source)
    auth=''
   elif not args['url']:
    upload=True
    name=Path(request.args.get('name','')).name
    if not name or not request.content_length:return '请选择原文件',400
    if args['name'] and args['name']!=name:return '请选择与原任务同名的文件',400
    args['name']=name
  elif not spec.is_file():abort(409)
  if shutil.disk_usage(ROOT).free<2**30+(request.content_length or 0):return '磁盘空间不足',400
  (d/'out').mkdir(exist_ok=True)
  (d/'temp').mkdir()
  try:
   if kind:
    if source:os.link(d/'out'/source,d/'temp'/'source')
    if upload:
     with (d/'temp'/'source').open('wb') as f:shutil.copyfileobj(request.stream,f)
    (d/'supplement').write_text(kind)
   save(d/'temp'/'args',dict(args,browser=auth))
   (d/'stop').unlink(missing_ok=True)
   save(d/'state',dict(msg='等待处理',progress={kind:1} if kind else {}))
   if foreground:d=d.rename(pending/i)
  except Exception:
   shutil.rmtree(d/'temp',ignore_errors=True)
   save(d/'state',state)
   raise
  enqueue(d,auth)
  return dict(id=i)

@app.post('/delete/<i>')
def delete_task(i):
 with library_lock():
  d=checked_task(i)
  try:shutil.rmtree(d)
  except OSError:return '删除失败',500
 return 'ok'
@app.post('/open-source/<i>')
def open_source(i):
 with library_lock():
  d=folder(i)
  spec=d/'retry'
  if d.is_symlink() or spec.is_symlink() or not spec.is_file() or not (d/'state').is_file() or (d/'archived').exists():abort(410)
  url=read(spec).get('url')
  if not isinstance(url,str) or not url.lower().startswith(('https://','http://')) or not platform(url):abort(400)
 try:
  if sp.call(['/usr/bin/open',url]):abort(500)
 except OSError:abort(500)
 return '',204
@app.post('/open-word/<i>/<kind>')
def open_word(i,kind):
 if kind not in ('full','brief'):abort(404)
 with library_lock():
  d=folder(i)
  out=d/'out'
  if d.is_symlink() or out.is_symlink() or not (d/'state').is_file() or (d/'archived').exists():abort(404)
  name=results_in(out).get(kind,'')
  if not name.endswith('.docx'):abort(404)
  try:
   if sp.call(['/usr/bin/open',str(out/name)]):abort(500)
  except OSError:abort(500)
 return 'ok'
@app.post('/reveal/<i>')
def reveal(i):
 with library_lock():
  path=checked_task(i)/'out'
  if not path.is_dir():abort(404)
  video=next(path.glob('*.mp4'),None)
  cmd=['/usr/bin/open','-R',video] if video and not video.is_symlink() else ['/usr/bin/open',path]
  if sp.call(cmd):abort(500)
 return 'ok'
@app.post('/stop/<i>')
def stop(i):
 with library_lock():
  d=folder(i)
  if d.parent!=pending or not (d/'state').is_file():abort(409)
  if not read(d/'state').get('done'):
   (d/'stop').touch()
   if i in active:os.killpg(active[i].pid,signal.SIGTERM)
   else:
    shutil.rmtree(d/'temp',ignore_errors=True)
    save(d/'state',dict(done=True,error=True,msg='已停止'))
    publish(d)
 return 'ok'
@app.get('/preview/<i>/<name>')
def preview(i,name):
 from docx import Document
 path=folder(i)/'out'/name
 if name.startswith('.') or path.is_symlink() or not path.is_file() or path.suffix!='.docx':abort(404)
 return dict(text=chr(10).join(p.text for p in Document(path).paragraphs[1:]))
@app.get('/file/<i>/<name>')
def download(i,name):
 if name.startswith('.') or (folder(i)/'out'/name).is_symlink():abort(404)
 return send_from_directory(folder(i)/'out',name,as_attachment=True)
# Translation never occupies the media dispatcher or the library lock.
from concurrent.futures import ThreadPoolExecutor
translator=ThreadPoolExecutor(max_workers=1,thread_name_prefix='translation')
translation_lock=threading.Lock()
translations={}

from translation import generate_translation, persist, saved_path

def translation_dir(task):
 d=folder(task)
 if d.is_symlink() or (d/'out').is_symlink() or not (d/'state').is_file():abort(404)
 return d/'out'

def translate_job(key,text,task):
 def update(**data):
  with translation_lock:translations[key]=data
 try:
  result=generate_translation(text,lambda msg:update(msg=msg))
  if task:
   with library_lock():persist(translation_dir(task),text,result)
  update(done=True,text=result)
 except ValueError as exc:
  update(done=True,error=str(exc)[:80])
 except Exception:
  update(done=True,error='本地翻译或保存失败，请检查任务和模型后重试')

@app.post('/translate')
def translation():
 if not request.content_length or request.content_length>8*1024*1024:return '请提供 8 MB 以内的文稿',400
 text=request.get_data(as_text=True)
 if not text.strip():return '文稿为空',400
 task=request.args.get('task','')
 key=hashlib.sha256((task+':'+text).encode()).hexdigest()
 if task:
  with library_lock():
   path=saved_path(translation_dir(task),text)
   if path.is_file() and not path.is_symlink():
    return dict(id=key,found=True,text=path.read_text())
 with translation_lock:
  job=translations.get(key)
  if request.args.get('lookup'):return dict(id=key,found=bool(job and not job.get('error')))
  if not job or job.get('error'):
   if len(translations)>=16:
    victim=next((k for k,v in translations.items() if v.get('done')),None)
    if not victim:return '翻译队列已满，请稍后再试',429
    del translations[victim]
   translations[key]=dict(msg='等待翻译')
   translator.submit(translate_job,key,text,task)
  return dict(id=key)

@app.get('/translate/<key>')
def translation_status(key):
 with translation_lock:
  if key not in translations:abort(404)
  return translations[key]

@app.post('/note')
def note():
 data=request.get_json()
 lines=[dict(type='paragraph',content=[dict(type='text',text=s)]) for s in data['text'].splitlines() if s.strip()]
 try:
  r=requests.post('https://open.mowen.cn/api/open/api/v1/note/create',headers={'Authorization':'Bearer '+data['key'].strip()},json={'body':dict(type='doc',content=lines),'settings':dict(autoPublish=False)},timeout=25,allow_redirects=False)
  if r.ok and r.json().get('noteId'):return '已保存到墨问，未自动发布'
 except Exception:pass
 return '未确认成功，请先检查墨问笔记、密钥和额度，再决定是否重试。',400
def recover_pending():
 for p in sorted(pending.glob('*/state')):
  d=p.parent
  if not p.exists() or d.is_symlink():continue
  if foreground and (d/'temp'/'handoff').is_file():continue
  state=read(p)
  if not state.get('done'):
   # Dispatch creates the log before launching a worker. Never replay a started job.
   if (state.get('msg')=='等待处理' and (d/'temp'/'args').is_file()
       and not any((d/k).exists() for k in ('log','archived','stop'))
       and (not read(d/'temp'/'args').get('browser') or (d/'temp'/'resume-once').exists())):
    (d/'temp'/'resume-once').unlink(missing_ok=True)
    tasks.put(d)
    continue
   save(p,dict(done=True,error=True,msg='上次运行中断'))
  shutil.rmtree(d/'temp',ignore_errors=True)
  publish(d)

if __name__=='__main__':
 import logging
 logging.getLogger('werkzeug').setLevel(logging.WARNING)
 from werkzeug.serving import make_server
 server=make_server('127.0.0.1',port,app,threaded=True)
 with library_lock():
  if foreground:
   front_lock=(STORE.parent/'.front-lock').open('a')
   fcntl.flock(front_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  recover_pending()
  migrate_serials()
 threading.Thread(target=dispatch,daemon=True).start()
 if foreground:
  threading.Thread(target=receive_tasks,daemon=True).start()
  print('听笺前台模式 · 请在任务完成后再关闭此窗口。')
  sp.Popen(['/usr/bin/open','http://'+host])
 server.serve_forever()
