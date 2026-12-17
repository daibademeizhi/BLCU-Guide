# -*- coding: utf-8 -*-
"""
抓取北京语言大学官网「北语校历」栏目里的校历 PDF，解析成 data/calendar.json。
用法:  python scripts/update_calendar.py
依赖:  pymupdf (import fitz / pymupdf)
"""
import io
import json
import os
import re
import sys
import urllib.request
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "calendar.json")
INDEX = "https://www.blcu.edu.cn/byxl.htm"
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
}

CN_MONTH = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
            "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12}
CN_WEEK = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
           "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "十二": 12,
           "十三": 13, "十四": 14, "十五": 15, "十六": 16, "十七": 17, "十八": 18}


def fetch(url, timeout=60):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read()


def find_pdfs(html):
    """从校历栏目页里挑出校历 PDF 链接。"""
    links = re.findall(r'href="([^"]+?\.pdf)"', html, flags=re.I)
    out = []
    for href in links:
        name = href.rsplit("/", 1)[-1]
        m = re.search(r"(\d{4})[_\-](\d{4})", name)
        if not m or "xiaoli" not in href and "校历" not in name:
            continue
        if href.startswith("http"):
            url = href
        elif href.startswith("/"):
            url = "https://www.blcu.edu.cn" + href
        elif href.startswith("../"):
            url = "https://www.blcu.edu.cn/" + href[3:]
        elif href.startswith("./"):
            url = "https://www.blcu.edu.cn/" + href[2:]
        else:
            url = "https://www.blcu.edu.cn/" + href
        out.append({"url": url, "name": name, "y1": int(m.group(1)), "y2": int(m.group(2))})
    # 去重、按学年新→旧
    seen, uniq = set(), []
    for it in sorted(out, key=lambda x: (-x["y1"], x["name"])):
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        uniq.append(it)
    return uniq[:4]


def clean(s):
    if not s:
        return ""
    s = re.sub(r"\s+", "", s)
    for a, b in (("、。", "。"), ("，。", "。"), ("报到中国本科生领取，教材。", "报到，中国本科生领取教材。")):
        s = s.replace(a, b)
    s = re.sub(r"领[，、]?教?[，、]?[取]?[，、]?材", "领取教材", s)
    s = re.sub(r"领[，、]?取教材", "领取教材", s)
    s = re.sub(r"报到中国本科生", "报到，中国本科生", s)
    return s.strip("。 ")


def month_of(text, cur_year):
    """解析 '2026年 九 月' / '十 月' 这样的月份栏。"""
    t = re.sub(r"\s+", "", text or "")
    if not t:
        return None
    ym = re.search(r"(\d{4})年", t)
    year = int(ym.group(1)) if ym else cur_year
    mm = re.search(r"([一二三四五六七八九十]{1,2})月", t)
    if not mm or mm.group(1) not in CN_MONTH:
        return None
    return year, CN_MONTH[mm.group(1)]


def resolve_day(year, month, day, weekday):
    """给年月日和星期几，返回落在该星期几上的日期（处理跨月/跨年）。"""
    for dm in (0, -1, 1, -2, 2):
        m = month + dm
        y = year
        if m < 1:
            m += 12
            y -= 1
        elif m > 12:
            m -= 12
            y += 1
        try:
            d = date(y, m, day)
        except ValueError:
            continue
        if d.weekday() == weekday:
            return d
    return None


def parse_semester(page, fname):
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf  # noqa

    text = page.get_text()
    flat = re.sub(r"\s+", "", text)
    m = re.search(r"(\d{4})[－\-—–](\d{4})学年第(一|二)学期", flat)
    if not m:
        return None
    y1, y2 = int(m.group(1)), int(m.group(2))
    term = 1 if m.group(3) == "一" else 2

    tabs = page.find_tables().tables
    if not tabs:
        return None
    rows = tabs[0].extract()

    weeks = []
    cur_year, cur_month = y1, None
    last_date = None
    for row in rows:
        if not row:
            continue
        c0 = clean(row[0]) if len(row) > 0 else ""
        c1 = clean(row[1]) if len(row) > 1 else ""
        if "月份" in c0 or "周次" in c1 or "星期" in c1:
            continue
        mm = month_of(row[0] if row else "", cur_year)
        if mm:
            cur_year, cur_month = mm
        cells = []
        for i in range(2, min(9, len(row))):
            raw = (row[i] or "").strip()
            if not raw:
                continue
            mm2 = re.match(r"(\d{1,2})\s*(.*)", raw, flags=re.S)
            if not mm2:
                continue
            day = int(mm2.group(1))
            note = clean(mm2.group(2))
            cells.append({"w": i - 2, "day": day, "note": note,
                          "ry": cur_year, "rm": cur_month})
        notes = clean(row[9]) if len(row) > 9 else ""

        is_week_row = bool(c1) and not re.search(r"^\d+$", c1)
        if is_week_row:
            weeks.append({"label": c1, "cells": cells, "notes": [notes] if notes else [],
                          "row_month": cur_month, "row_year": cur_year})
        elif weeks:
            weeks[-1]["cells"].extend(cells)
            if notes:
                weeks[-1]["notes"].append(notes)
        else:
            continue

    if not weeks:
        return None

    # 找到「一」周作为锚点
    anchor = None
    for i, w in enumerate(weeks):
        if w["label"] == "一":
            anchor = (i, w)
            break
    if not anchor:
        return None
    ai, aw = anchor
    first_cell = None
    for c in aw["cells"]:
        first_cell = c
        break
    if not first_cell or aw["row_month"] is None:
        return None
    monday = resolve_day(aw["row_year"], aw["row_month"], first_cell["day"], first_cell["w"])
    if not monday:
        return None
    anchor_monday = monday

    events = []
    out_weeks = []
    grid_last = None
    for i, w in enumerate(weeks):
        mon = anchor_monday + timedelta(days=7 * (i - ai))
        sun = mon + timedelta(days=6)
        # 周内日期事件（节日标注等）
        for c in w["cells"]:
            d = None
            if c.get("rm"):
                d = resolve_day(c["ry"], c["rm"], c["day"], c["w"])
            if d is None:
                d = mon + timedelta(days=c["w"])
            if grid_last is None or d > grid_last:
                grid_last = d
            if c["note"]:
                events.append({"date": d.isoformat(), "end": d.isoformat(),
                               "title": c["note"], "kind": kind_of(c["note"])})
        # 备注里带日期的事
        for note in w["notes"]:
            for sent in [x for x in re.split(r"。", note) if x.strip()]:
                ev = parse_note_event(sent, mon)
                if ev:
                    ev["week"] = w["label"]
                    events.append(ev)
                elif any(k in sent for k in ("运动会", "毕业典礼", "开学典礼")):
                    events.append({"date": mon.isoformat(), "end": mon.isoformat(),
                                   "title": sent, "kind": "activity", "week": w["label"]})
        label = w["label"]
        num = CN_WEEK.get(label)
        out_weeks.append({
            "label": label,
            "num": num,
            "start": mon.isoformat(),
            "end": sun.isoformat(),
            "notes": [n for n in w["notes"] if n],
        })

    # 去重
    seen, uniq = set(), []
    for e in sorted(events, key=lambda x: (x["date"], x["title"])):
        k = (e["date"], e["end"], e["title"])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(e)

    # 节日标注如果已经被「放假」区间覆盖，就不重复列出
    holidays = [e for e in uniq if e["kind"] == "holiday" and e["date"] != e["end"]]
    filtered = []
    for e in uniq:
        if e["kind"] == "other":
            covered = any(h["date"] <= e["date"] <= h["end"] and
                          (e["title"] in h["title"] or h["title"] in e["title"])
                          for h in holidays)
            if covered:
                continue
        filtered.append(e)
    uniq = filtered

    sem = {
        "id": f"{y1}-{y2}-{term}",
        "name": f"{y1}—{y2} 学年{'第一' if term == 1 else '第二'}学期",
        "year1": y1, "year2": y2, "term": term,
        "file": fname,
        "start": out_weeks[0]["start"],
        "end": grid_last.isoformat() if grid_last else out_weeks[-1]["end"],
        "weeks": out_weeks,
        "events": uniq,
    }
    return sem


def kind_of(title):
    if "假" in title:
        return "holiday"
    if any(k in title for k in ("报到", "上课", "开学", "教材")):
        return "school"
    if any(k in title for k in ("运动会", "毕业", "典礼")):
        return "activity"
    if "实践" in title:
        return "practice"
    return "other"


DATE_RANGE = re.compile(r"(\d{1,2})月(\d{1,2})日(?:至(?:(\d{1,2})月)?(\d{1,2})日)")
DATE_ONE = re.compile(r"(\d{1,2})月(\d{1,2})日")


def nearest_year(month, day, around):
    best = None
    for y in (around.year - 1, around.year, around.year + 1):
        try:
            d = date(y, month, day)
        except ValueError:
            continue
        if best is None or abs((d - around).days) < abs((best - around).days):
            best = d
    return best


def parse_note_event(sent, around):
    m = DATE_RANGE.search(sent)
    if m:
        m1, d1, m2, d2 = int(m.group(1)), int(m.group(2)), m.group(3), int(m.group(4))
        d1d = nearest_year(m1, d1, around)
        if d1d is None:
            return None
        end_year = d1d.year
        m2i = int(m2) if m2 else m1
        if m2 and m2i < m1:
            end_year += 1
        try:
            d2d = date(end_year, m2i, d2)
        except ValueError:
            return None
        title = sent[m.end():].strip("，、；; ")
        title = re.sub(r"^(全校学生|全校|在校生|中国本科生)", lambda x: x.group(1), title)
        if not title:
            title = sent[:m.start()].strip("，、；; ")
        return {"date": d1d.isoformat(), "end": d2d.isoformat(),
                "title": title or sent.strip("，、；; "), "kind": kind_of(title)}
    m = DATE_ONE.search(sent)
    if m:
        d = nearest_year(int(m.group(1)), int(m.group(2)), around)
        if d is None:
            return None
        title = sent[m.end():].strip("，、；; ")
        if not title:
            title = sent[:m.start()].strip("，、；; ")
        return {"date": d.isoformat(), "end": d.isoformat(),
                "title": title, "kind": kind_of(title)}
    return None


def main():
    html = fetch(INDEX).decode("utf-8", "replace")
    pdfs = find_pdfs(html)
    if not pdfs:
        print("no pdf links found", file=sys.stderr)
        sys.exit(1)
    semesters = []
    for p in pdfs:
        try:
            raw = fetch(p["url"])
            import pymupdf
            doc = pymupdf.open(stream=raw, filetype="pdf")
            for page in doc:
                sem = parse_semester(page, p["name"])
                if sem:
                    semesters.append(sem)
        except Exception as e:  # noqa
            print(f"warn: {p['url']} -> {e}", file=sys.stderr)

    if not semesters:
        print("failed to parse any semester", file=sys.stderr)
        sys.exit(1)

    # 旧数据合并（补回官网上已经撤下的历史学期）
    old = {}
    if os.path.exists(DATA):
        try:
            for s in json.load(io.open(DATA, encoding="utf-8")).get("semesters", []):
                old[s["id"]] = s
        except Exception:
            pass
    for s in semesters:
        old[s["id"]] = s
    allsem = sorted(old.values(), key=lambda s: (s["year1"], s["term"]), reverse=True)
    allsem = allsem[:8]
    allsem.sort(key=lambda s: (s["year1"], s["term"]))
    # 学期结束 = 下一学期开始前一天；最后一个用校历网格最后一天
    for i, s in enumerate(allsem):
        if i + 1 < len(allsem):
            nxt = date.fromisoformat(allsem[i + 1]["start"])
            s["end"] = (nxt - timedelta(days=1)).isoformat()

    # 如果内容没变，不重写文件（也不更新 updated 日期），避免定时任务产生无意义的提交
    if os.path.exists(DATA):
        try:
            prev = json.load(io.open(DATA, encoding="utf-8"))
            if prev.get("source") == INDEX and prev.get("semesters") == allsem:
                print("no changes")
                return
        except Exception:
            pass
    out = {"source": INDEX, "updated": date.today().isoformat(), "semesters": allsem}
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    with io.open(DATA, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    for s in allsem:
        print(s["id"], s["start"], "->", s["end"], len(s["weeks"]), "weeks",
              len(s["events"]), "events")


if __name__ == "__main__":
    main()
