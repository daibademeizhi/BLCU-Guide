# -*- coding: utf-8 -*-
"""下载 flagcdn 的国旗 SVG 到 assets/flags/。

用法：
    python game/fetch_flags.py          # 只补缺失的
    python game/fetch_flags.py --force  # 全部重新下载

国旗 SVG 来自 https://flagcdn.com/ （免费、可商用，旗帜图案多为公有领域）。
下载后由 build_preview.py 以 base64 内嵌进单文件网页。
"""
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "game", "countries.json")
OUT = os.path.join(ROOT, "assets", "flags")
URL = "https://flagcdn.com/%s.svg"
UA = "Mozilla/5.0 (BLCU-Guide flag quiz asset fetcher)"


SVG_TAG_RE = re.compile(rb"<svg\b[^>]*>")


def ensure_viewbox(data):
    """flagcdn 有相当一部分 SVG 只写了 width/height 没有 viewBox，
    作为 <img> 被 CSS 缩小时内容会被裁切；这里按原始宽高补上 viewBox。"""
    m = SVG_TAG_RE.search(data)
    if not m:
        return data
    tag = m.group(0)
    if re.search(rb"\bviewBox\s*=", tag):
        return data
    w = re.search(rb'\bwidth\s*=\s*"([0-9.]+)(?:px)?"', tag)
    h = re.search(rb'\bheight\s*=\s*"([0-9.]+)(?:px)?"', tag)
    if not w or not h:
        return data
    new_tag = tag[:-1] + b' viewBox="0 0 ' + w.group(1) + b' ' + h.group(1) + b'">'
    return data[:m.start()] + new_tag + data[m.end():]


def normalize_file(dest):
    with open(dest, "rb") as f:
        data = f.read()
    fixed = ensure_viewbox(data)
    if fixed != data:
        with open(dest, "wb") as f:
            f.write(fixed)
    return fixed != data


def fetch(code, dest, force=False):
    if os.path.isfile(dest) and os.path.getsize(dest) > 100 and not force:
        return "skip"
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(URL % code, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            if not data.lstrip().startswith(b"<svg") and b"<svg" not in data[:2000]:
                raise ValueError("not an svg: %r" % data[:80])
            with open(dest, "wb") as f:
                f.write(data)
            return "ok"
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.8 * (attempt + 1))
    raise RuntimeError("failed to fetch %s: %s" % (code, last))


def main():
    force = "--force" in sys.argv
    with open(DATA, encoding="utf-8") as f:
        countries = json.load(f)
    os.makedirs(OUT, exist_ok=True)
    codes = [c["code"] for c in countries]
    counts = {"ok": 0, "skip": 0, "fail": 0}
    fails = []
    for i, code in enumerate(codes, 1):
        dest = os.path.join(OUT, code + ".svg")
        try:
            r = fetch(code, dest, force)
            normalize_file(dest)
            counts[r] += 1
        except Exception as e:  # noqa: BLE001
            counts["fail"] += 1
            fails.append((code, str(e)))
            print("[%d/%d] %s FAILED: %s" % (i, len(codes), code, e))
    total = sum(os.path.getsize(os.path.join(OUT, c + ".svg")) for c in codes
                if os.path.isfile(os.path.join(OUT, c + ".svg")))
    print("flags=%d ok=%d skip=%d fail=%d total=%.1fKB" % (
        len(codes), counts["ok"], counts["skip"], counts["fail"], total / 1024))
    if fails:
        sys.exit(1)


if __name__ == "__main__":
    main()
