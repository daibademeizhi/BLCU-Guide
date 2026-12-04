# -*- coding: utf-8 -*-
"""把 .pages 包里的页面截图按原顺序放进 Word，方便在 Windows 上看。
用法：python pages_to_docx.py "xxx.pages"
输出：同目录同名 .docx
"""
import os
import sys
import zipfile

from docx import Document
from docx.shared import Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def extract_pages(pages_path, workdir):
    z = zipfile.ZipFile(pages_path)
    items = []
    for n in z.namelist():
        if not n.startswith("Data/"):
            continue
        try:
            real = n.encode("cp437").decode("utf-8")
        except Exception:
            real = n
        if "small" in real:
            continue
        ext = os.path.splitext(real)[1].lower()
        if ext not in (".png", ".jpg", ".jpeg", ".webp"):
            continue
        dst = os.path.join(workdir, "p%03d%s" % (len(items), ext))
        with open(dst, "wb") as f:
            f.write(z.read(n))
        items.append(dst)
    # 按原始文件名里的页序排（Apple 用 -数字 表示顺序），否则保持 zip 顺序
    return items


def main():
    if len(sys.argv) < 2:
        print("用法: python pages_to_docx.py 文件.pages")
        return
    src = os.path.abspath(sys.argv[1])
    out = os.path.splitext(src)[0] + ".docx"

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    sec.left_margin = Cm(2.0)
    sec.right_margin = Cm(2.0)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)

    workdir = os.path.join(os.path.dirname(src), "_pages_tmp")
    os.makedirs(workdir, exist_ok=True)
    for f in os.listdir(workdir):
        try:
            os.remove(os.path.join(workdir, f))
        except OSError:
            pass
    if True:
        files = extract_pages(src, workdir)
        used = 0
        for p in files:
            with Image.open(p) as im:
                w, h = im.size
            if w < 300 or h < 300:   # 缩略图跳过
                continue
            par = doc.add_paragraph()
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            par.paragraph_format.space_after = Cm(0)
            run = par.add_run()
            # 等比缩放到 A4 可用区域（宽 17cm、高 25cm）
            max_w, max_h = 17.0, 25.0
            ratio = min(max_w / w, max_h / h)
            run.add_picture(p, width=Cm(w * ratio), height=Cm(h * ratio))
            used += 1
            if p != files[-1]:
                doc.add_page_break()
    try:
        for f in os.listdir(workdir):
            os.remove(os.path.join(workdir, f))
        os.rmdir(workdir)
    except OSError:
        pass

    doc.core_properties.title = os.path.splitext(os.path.basename(src))[0]
    doc.save(out)
    print("pages:", used, "->", out, "%.1f MB" % (os.path.getsize(out) / 1024 / 1024))


if __name__ == "__main__":
    main()
