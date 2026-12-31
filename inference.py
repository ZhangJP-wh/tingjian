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
 if level in ('2','4'):
  status('内存压力较高，等待系统恢复后继续')
 while level in ('2','4'):
  time.sleep(5)
  level=sp.getoutput('/usr/sbin/sysctl -n kern.memorystatus_vm_pressure_level')
 if key=='lm':
  import mlx.core as mx
  mx.set_cache_limit(128*1024**2)


def cached_generator(model, tokenizer):
    """Reuse only the identical prompt prefix within one document."""
    from mlx_lm import generate
    from mlx_lm.models.cache import make_prompt_cache, can_trim_prompt_cache, trim_prompt_cache
    from mlx_lm.sample_utils import make_sampler
    sampler = make_sampler(temp=0)
    cache = make_prompt_cache(model)
    previous = []

    def run(prompt, max_tokens):
        nonlocal previous, cache
        options = dict(max_tokens=max_tokens, sampler=sampler, prefill_step_size=512)
        if not cache or not can_trim_prompt_cache(cache):
            return generate(model, tokenizer, prompt=prompt, **options)
        bos = tokenizer.bos_token
        tokens = tokenizer.encode(prompt, add_special_tokens=bos is None or not prompt.startswith(bos))
        shared = 0
        for old, new in zip(previous, tokens[:-1]):
            if old != new:
                break
            shared += 1
        # Discard generated tokens and the old paragraph before the next request.
        if previous:
            remove = cache[0].offset - shared
            if remove < 0 or trim_prompt_cache(cache, remove) != remove:
                cache = make_prompt_cache(model)
                shared = 0
        previous = tokens
        return generate(model, tokenizer, prompt=tokens[shared:], prompt_cache=cache, **options)
    return run
