import os, shutil, subprocess as sp, time
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def acquire(key,status):
 # Each inference stage owns a separate process. Hold the lock until it exits
 # so foreground and background jobs cannot load two models at once.
 import fcntl
 global model_lock
 os.nice(10)
 model_lock=(ROOT/'outputs'/'.inference.lock').open('a')
 try:
  fcntl.flock(model_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:
  status('等待其他本机模型任务完成')
  fcntl.flock(model_lock,fcntl.LOCK_EX)

 if not (ROOT/'models'/key/'model.safetensors').exists():raise ValueError('本地模型尚未准备好，请完成模型安装')
 if shutil.disk_usage(ROOT).free<2**30:raise ValueError('磁盘空间不足 1 GB')
 level=sp.getoutput('/usr/sbin/sysctl -n kern.memorystatus_vm_pressure_level')
 while level in ('2','4'):
  status('内存压力较高，等待系统恢复后继续')
  time.sleep(5)
  level=sp.getoutput('/usr/sbin/sysctl -n kern.memorystatus_vm_pressure_level')
 if key=='lm':
  import mlx.core as mx
  mx.set_cache_limit(128*1024**2)
