import subprocess as sp,json,sys,pathlib,hashlib,concurrent.futures
def get(url,*args):
 return sp.check_output(['curl','-fsSL','--retry','4','--connect-timeout','15','--speed-time','45','--speed-limit','1024',url,*args])
for name,key in [('Qwen3-ASR-1.7B-bf16','asr'),('Qwen3-1.7B-4bit','lm')]:
 base='https://huggingface.co/'
 repo='mlx-community/'+name
 meta=json.loads(get(base+'api/models/'+repo+'?blobs=true'))
 root=pathlib.Path('models',key);root.mkdir(parents=True,exist_ok=True)
 def fetch(f):
  n=f['rfilename']
  if '/' in n or not n.endswith(('.json','.txt','.safetensors','.jinja')):return
  p=root/n
  if p.exists() and p.stat().st_size==f['size']:return
  print(n,f['size'],flush=True)
  tmp=str(p)+'.part'
  get(base+repo+'/resolve/'+meta['sha']+'/'+n+'?download=true','-C','-','-o',tmp)
  assert pathlib.Path(tmp).stat().st_size==f['size']
  if 'lfs' in f:
   with open(tmp,'rb') as file:assert hashlib.file_digest(file,'sha256').hexdigest()==f['lfs']['sha256']
  pathlib.Path(tmp).replace(p)
 with concurrent.futures.ThreadPoolExecutor(5) as ex:list(ex.map(fetch,meta['siblings']))
