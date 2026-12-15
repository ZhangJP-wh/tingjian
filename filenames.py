import re
from pathlib import Path

PREFIXES = {
    '完整视频': '视频', '音频': '音频', '文字稿': '文字稿', '完整文字稿': '文字稿',
    'AI 总结': '总结', 'AI 总结+核心观点': '总结', '分段时间码': '字幕',
    '核心观点': '核心观点', '读书笔记': '读书笔记', '教学素材': '教学素材',
}
REPLACEMENTS = str.maketrans('/\\:*?"<>|', '／＼：＊？＂＜＞｜')

def output_name(title, name):
    file = Path(name)
    prefix = PREFIXES.get(file.stem, file.stem) + '·'
    text = re.sub(r'[\x00-\x1f\x7f]+', ' ', title.translate(REPLACEMENTS)).strip() or '未命名'
    budget = 255 - len((prefix + file.suffix).encode())
    return prefix + text.encode()[:budget].decode(errors='ignore').rstrip() + file.suffix

def numbered(name, serial):
    file = Path(name)
    prefix = f'{serial}·'
    limit = 255 - len((prefix + file.suffix).encode())
    stem = file.stem.encode()[:limit].decode(errors='ignore').rstrip()
    return prefix + stem + file.suffix
