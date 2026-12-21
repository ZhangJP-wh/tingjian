import re

KINDS = ('full', 'brief', 'mp4', 'mp3')

def results_in(directory):
    found = {}
    for file in directory.glob('*'):
        if file.name.startswith('.') or file.is_symlink() or not file.is_file() or not file.stat().st_size:
            continue
        ext = file.suffix.lower()
        if ext in ('.mp4', '.mp3'):
            found[ext[1:]] = file.name
        elif ext in ('.docx', '.txt'):
            prefix = re.sub(r'^\d+·', '', file.stem).split('·')[0]
            kind = {'完整文字稿':'full','文字稿':'full','AI 总结':'brief','AI 总结+核心观点':'brief','总结':'brief'}.get(prefix)
            if kind and (kind not in found or ext == '.docx'):
                found[kind] = file.name
    return found

def source_for(kind, found):
    if kind == 'brief' and 'full' in found:
        return found['full']
    if kind != 'mp4' and 'mp4' in found:
        return found['mp4']
    if kind in ('full','brief'):
        return found.get('mp3')

def progress(msg, requested, prior):
    # Phase estimates. Only an atomically published file earns 100%.
    match = re.search(r'(\d+)%', msg)
    percent = min(100,int(match[1])) if match else 0
    scores = dict.fromkeys(requested, 3)
    if '下载' in msg or '获取音轨' in msg:
        scores.update(dict.fromkeys(requested, 6 + percent//5))
    if '生成 MP4' in msg:
        scores['mp4'] = 30 + percent*69//100
    if '提取 MP3' in msg:
        scores['mp3'] = 30 + percent*69//100
    for phase,value in [('16 kHz',30),('区分发言人',36),('加载千问',43),('语音识别',45+percent*(30 if 'full' in requested else 50)//100),('忠实校对',75+percent*22//100),('写入文字稿',98)]:
        if phase in msg:
            scores.update(full=value,brief=value//2)
    for phase,value in [('文字模型',52),('分段提炼',55+percent//4),('生成 AI 总结',82),('提炼核心观点',92)]:
        if phase in msg:
            scores['brief']=value
    return {key:max(prior.get(key,0),scores[key]) for key in requested if key in KINDS}
