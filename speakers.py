from pathlib import Path

SEGMENTATION='models/speaker/sherpa-onnx-pyannote-segmentation-3-0/model.onnx'
EMBEDDING='models/speaker/speaker.onnx'

def speaker_available():
 return Path(SEGMENTATION).is_file() and Path(EMBEDDING).is_file()

def identify(x):
 import sherpa_onnx as so
 cfg=so.OfflineSpeakerDiarizationConfig(
  segmentation=so.OfflineSpeakerSegmentationModelConfig(pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=SEGMENTATION),num_threads=3),
  embedding=so.SpeakerEmbeddingExtractorConfig(model=EMBEDDING,num_threads=3),
  clustering=so.FastClusteringConfig(num_clusters=-1,threshold=0.5),
  min_duration_on=0.2,min_duration_off=0.4)
 if not cfg.validate():raise ValueError('发言人模型配置无效')
 result=so.OfflineSpeakerDiarization(cfg).process(x.astype('float32')/32768)
 ids={};turns=[]
 for t in result.sort_by_start_time():
  who=ids.setdefault(t.speaker,len(ids)+1)
  if turns and turns[-1][2]==who and t.start-turns[-1][1]<1.8 and t.end-turns[-1][0]<35:
   turns[-1][1]=t.end
  else:turns.append([t.start,t.end,who])
 return turns

def intervals(turns,x):
 import numpy as np
 rate=16000
 cuts=[0]+[round((a[1]+b[0])*rate/2) for a,b in zip(turns,turns[1:])]+[len(x)]
 for i,(start,end,who) in enumerate(turns):
  pos=cuts[i];limit=min(len(x),cuts[i+1])
  while pos<limit:
   stop=limit
   if limit-pos>rate*40:
    z=x[pos+rate*32:pos+rate*39].astype('f').reshape(-1,800)
    stop=pos+rate*32+int(np.argmin((z*z).mean(1)))*800+400
   yield pos,stop,who,max(pos/rate,start) if start<stop/rate else pos/rate
   pos=stop

def stamp(seconds,who):
 t=int(seconds)
 return f'【{t//3600:02d}:{t//60%60:02d}:{t%60:02d}】  '+(f'发言人 {who}' if who else '发言人待确认')+'　'

def align(cues,turns):
 groups=[];i=0
 for start,end,text in cues:
  while i<len(turns) and turns[i][1]<start:i+=1
  best=0;who=None
  for j in range(i,len(turns)):
   a,b,k=turns[j]
   if a>=end:break
   overlap=min(b,end)-max(a,start)
   if overlap>best:best=overlap;who=k
  if groups and groups[-1][1]==who and start-groups[-1][0]<30:
   groups[-1][2]+=' '+text
  else:groups.append([start,who,text])
 return '\n'.join(stamp(t,k)+s for t,k,s in groups)
