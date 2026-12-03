# -*- coding: utf-8 -*-
"""把 docs/*.md 合成一份 Word，给作者通读用。
用法：python md_to_docx.py
输出：北语生存指南.docx
"""
import os
import re
import datetime

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "北语生存指南.docx")

FILES = [
    ("README.md", None),
    ("docs/01-初来乍到.md", "一、初来乍到"),
    ("docs/02-日常生活.md", "二、日常生活"),
    ("docs/03-学习生活.md", "三、学习生活"),
    ("docs/04-其他技巧.md", "四、其他技巧"),
    ("docs/05-资源与入口.md", "五、资源与入口"),
]

IMG_RE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
INLINE_CODE_RE = re.compile(r"`([^`]+)`")

BODY_FONT = "宋体"
HEAD_FONT = "微软雅黑"


def set_run_font(run, name=BODY_FONT, size=None, bold=None, color=None, italic=None):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def link_sub(m):
    label, url = m.group(1), m.group(2)
    if url.endswith(".md") or url.startswith("#"):
        return label
    return "%s（%s）" % (label, url)


def add_rich_text(par, text, size=10.5, base_bold=False, color=None):
    """处理 **加粗**、`代码`、[文字](链接)。"""
    text = re.sub(r"<(https?://[^>]+)>", r"\1", text)
    text = LINK_RE.sub(link_sub, text)
    # 按加粗切分
    pos = 0
    for m in BOLD_RE.finditer(text):
        if m.start() > pos:
            _add_plain(par, text[pos:m.start()], size, base_bold, color)
        _add_plain(par, m.group(1), size, True, color)
        pos = m.end()
    if pos < len(text):
        _add_plain(par, text[pos:], size, base_bold, color)


def _add_plain(par, text, size, bold, color):
    if not text:
        return
    # 代码片段用等宽字体
    parts = INLINE_CODE_RE.split(text)
    for i, part in enumerate(parts):
        if not part:
            continue
        run = par.add_run(part)
        if i % 2 == 1:
            set_run_font(run, "Consolas", size - 0.5, bold=False, color=(0x8B, 0x2E, 0x2E))
        else:
            set_run_font(run, BODY_FONT, size, bold=bold, color=color)


def add_heading(doc, text, level):
    p = doc.add_heading("", level=level)
    p.paragraph_format.space_before = Pt(14 if level <= 2 else 10)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    size = {1: 20, 2: 15, 3: 12.5, 4: 11}[level]
    run = p.add_run(text)
    set_run_font(run, HEAD_FONT, size, bold=True, color=(0x1A, 0x1A, 0x1A))
    if level == 1:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def add_para(doc, text, indent=True, size=10.5):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.35
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    add_rich_text(p, text, size=size)
    return p


def add_bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.3
    add_rich_text(p, text, size=10.5)
    return p


def add_quote(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.8)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.3
    add_rich_text(p, text, size=10, color=(0x55, 0x55, 0x55))
    return p


def add_table(doc, rows):
    if not rows:
        return
    cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for i, row in enumerate(rows):
        for j in range(cols):
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.2
            txt = row[j] if j < len(row) else ""
            add_rich_text(p, txt, size=9.5, base_bold=(i == 0))
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def is_sep_row(cells):
    return all(re.fullmatch(r":?-{2,}:?", c or "") for c in cells) and cells


def add_image(doc, alt, path, base_dir=None):
    abspath = path
    if not os.path.isabs(abspath):
        abspath = os.path.normpath(os.path.join(base_dir or ROOT, path))
    if not os.path.exists(abspath):
        add_para(doc, "［缺图：%s］" % path)
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run()
    run.add_picture(abspath, width=Cm(14))
    if alt:
        cap = doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.space_after = Pt(8)
        r = cap.add_run(alt)
        set_run_font(r, BODY_FONT, 9, color=(0x66, 0x66, 0x66), italic=True)


def convert_file(doc, path, title):
    full = os.path.join(ROOT, path)
    with open(full, encoding="utf-8") as f:
        lines = f.read().splitlines()

    doc.add_page_break()
    if title:
        add_heading(doc, title, 1)

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 图片
        m = IMG_RE.match(stripped)
        if m:
            add_image(doc, m.group(1), m.group(2), os.path.dirname(full))
            i += 1
            continue

        # 标题
        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m:
            level = len(m.group(1))
            text = LINK_RE.sub(link_sub, m.group(2).strip())
            if level == 1 and title:
                # 文件内 H1 一般就是章名，已用 title 代替
                i += 1
                continue
            add_heading(doc, text, min(level, 4))
            i += 1
            continue

        # 分隔线
        if re.fullmatch(r"-{3,}|\*{3,}", stripped):
            i += 1
            continue

        # 表格
        if stripped.startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                cells = split_row(lines[i])
                if not is_sep_row(cells):
                    rows.append(cells)
                i += 1
            add_table(doc, rows)
            continue

        # 引用
        if stripped.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            add_quote(doc, " ".join(buf))
            continue

        # 待办
        m = re.match(r"^[-*]\s+\[[ xX]\]\s+(.*)$", stripped)
        if m:
            add_bullet(doc, "☐ " + m.group(1))
            i += 1
            continue

        # 无序列表
        if re.match(r"^[-*]\s+", stripped):
            add_bullet(doc, re.sub(r"^[-*]\s+", "", stripped))
            i += 1
            continue

        # 有序列表
        m = re.match(r"^(\d+)[.、]\s+(.*)$", stripped)
        if m:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.74)
            p.paragraph_format.first_line_indent = Cm(-0.4)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.3
            add_rich_text(p, "%s. %s" % (m.group(1), m.group(2)))
            i += 1
            continue

        # 普通段落（合并连续行）
        buf = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (not nxt or nxt.startswith(("#", "|", ">", "- ", "* ", "!["))
                    or re.fullmatch(r"-{3,}", nxt) or re.match(r"^\d+[.、]\s", nxt)):
                break
            buf.append(nxt)
            i += 1
        add_para(doc, " ".join(buf))


def main():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.4)
    sec.bottom_margin = Cm(2.4)
    sec.left_margin = Cm(2.6)
    sec.right_margin = Cm(2.6)

    style = doc.styles["Normal"]
    style.font.name = BODY_FONT
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)

    # 封面
    t = doc.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.paragraph_format.space_before = Pt(120)
    r = t.add_run("北语生存指南")
    set_run_font(r, HEAD_FONT, 32, bold=True)

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = sub.add_run("BLCU Survival Guide")
    set_run_font(r, "Arial", 14, color=(0x66, 0x66, 0x66))

    meta = doc.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta.paragraph_format.space_before = Pt(40)
    r = meta.add_run("初来乍到 · 日常生活 · 学习生活 · 其他技巧 · 资源与入口")
    set_run_font(r, BODY_FONT, 11, color=(0x44, 0x44, 0x44))

    d = doc.add_paragraph()
    d.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = d.add_run("生成于 %s　｜　内容以 GitHub 仓库 docs/*.md 为准" % datetime.date.today().isoformat())
    set_run_font(r, BODY_FONT, 9, color=(0x88, 0x88, 0x88))

    tip = doc.add_paragraph()
    tip.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tip.paragraph_format.space_before = Pt(16)
    r = tip.add_run("黄色【待填】表示还没写；⚠️ 表示可能变化，以学校通知为准。")
    set_run_font(r, BODY_FONT, 9, color=(0x88, 0x88, 0x88))

    for path, title in FILES:
        convert_file(doc, path, title)

    doc.core_properties.title = "北语生存指南"
    doc.core_properties.author = "Bluce"
    doc.save(OUT)
    size = os.path.getsize(OUT)
    print("saved:", OUT, "%.1f MB" % (size / 1024 / 1024))


if __name__ == "__main__":
    main()
