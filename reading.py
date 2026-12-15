"""Typography for locally generated transcripts and summaries."""
import re
from docx import Document
from docx.shared import Pt, Mm, RGBColor
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

TAG = re.compile(r'^【\d+:\d\d:\d\d】\s*(?:发言人\s*(?:\d+|待确认))?\s*')
LABEL = re.compile(r'^(?:[^。！？；：:\n]{1,24}：|\d+[.、]\s*)')
GREEN = '086A58'


def paragraphs(text):
    for line in text.splitlines():
        if not line.strip():
            continue
        while len(line) > 160:
            stop = re.search(r'[。！？][”’」』]*', line[85:])
            if not stop or len(line) - 85 - stop.end() < 30:
                break
            end = 85 + stop.end()
            yield line[:end]
            line = line[end:]
        yield line


def run(p, text, size, color, bold=False):
    r = p.add_run(text)
    r.font.name = 'Arial'
    r._element.rPr.rFonts.set(qn('w:eastAsia'), 'Heiti SC' if bold else 'Songti SC')
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = RGBColor.from_string(color)
    return r


def document(title, kind, text):
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.left_margin = section.right_margin = Mm(23)
    section.top_margin = section.bottom_margin = Mm(22)
    run(section.header.paragraphs[0], '听笺   /   ' + kind, 9, GREEN, True)
    footer = section.footer.paragraphs[0]
    footer.alignment = 2
    page = OxmlElement('w:fldSimple')
    page.set(qn('w:instr'), 'PAGE')
    footer._p.append(page)
    fmt = doc.styles['Normal'].paragraph_format
    fmt.line_spacing = 1.45
    fmt.space_after = Pt(8)
    fmt.widow_control = True
    style = doc.styles['Title']
    for border in style.element.xpath('./w:pPr/w:pBdr'):
        border.getparent().remove(border)
    heading = doc.add_paragraph(style='Title')
    heading.paragraph_format.keep_with_next = True
    heading.paragraph_format.line_spacing = 1.2
    run(heading, title, 19, '101918', True)
    for line in paragraphs(text):
        if line.strip() in ('AI 总结', '核心观点'):
            p = doc.add_paragraph(style='Heading 1')
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(5)
            p.paragraph_format.keep_with_next = True
            run(p, line, 15, GREEN, True)
            continue
        p = doc.add_paragraph()
        tag = TAG.match(line)
        label = LABEL.match(line) if kind != '完整文字稿' else None
        if tag:
            run(p, tag.group(), 10, GREEN, True).add_break()
            p.paragraph_format.space_before = Pt(4)
            line = line[tag.end():]
        elif label:
            run(p, label.group(), 12, GREEN, True)
            line = line[label.end():]
        if line:
            run(p, line, 12, '202E2C')
    return doc
