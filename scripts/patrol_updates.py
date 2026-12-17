# -*- coding: utf-8 -*-
"""
每周巡检北语考试与后勤官网的公开列表，只生成待人工确认的清单。

用法:
    python scripts/patrol_updates.py
    python scripts/patrol_updates.py --report patrol-report.md

依赖: requests

脚本不会修改 feed/notices.json 或 feed/exams.json，只维护
feed/patrol-state.json 并输出新增/标题变化；来源页面异常会写入报告。
首次运行（或找不到状态文件时）只建立基线，不报告历史条目。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urlsplit, urljoin

import requests


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE = ROOT / "feed" / "patrol-state.json"
TIMEOUT = 30
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
BEIJING = timezone(timedelta(hours=8))

# 页面清单。只读这些公开列表页；遇到非白名单条目不会进入报告。
PAGES = [
    {
        "group": "北语考试中心",
        "source": "北语考试中心",
        "label": "北语考试中心 · 首页",
        "url": "https://exam.blcu.edu.cn/index.htm",
        "kind": "examcenter",
    },
    {
        "group": "北语考试中心",
        "source": "北语考试中心",
        "label": "北语考试中心 · 工作动态",
        "url": "https://exam.blcu.edu.cn/gzdt.htm",
        "kind": "examcenter",
    },
    {
        "group": "北语考试中心",
        "source": "北语考试中心",
        "label": "北语考试中心 · 考试日程",
        "url": "https://exam.blcu.edu.cn/ksrc.htm",
        "kind": "examcenter",
    },
    {
        "group": "北语考试中心",
        "source": "北语考试中心",
        "label": "北语考试中心 · 成绩领取",
        "url": "https://exam.blcu.edu.cn/cjlq.htm",
        "kind": "examcenter",
    },
    {
        "group": "中国教育考试网 · CET",
        "source": "中国教育考试网 · CET",
        "label": "中国教育考试网 · CET 考试动态",
        "url": "https://cet.neea.edu.cn/html1/category/16093/1124-1.htm",
        "kind": "cet",
    },
    {
        "group": "J.TEST",
        "source": "J.TEST 中国事务局",
        "label": "J.TEST · 考试日程",
        "url": "https://www.j-test.com/htm/8552/index.html",
        "kind": "jtest",
    },
    {
        "group": "J.TEST",
        "source": "J.TEST 中国事务局",
        "label": "J.TEST · 业务公告",
        "url": "https://www.j-test.com/htm/6504/index.html",
        "kind": "jtest",
    },
    {
        "group": "OK-TEST",
        "source": "OK-TEST 官网",
        "label": "OK-TEST · 考试公告",
        "url": "http://www.oktest.org.cn/htm/7018/index.html",
        "kind": "oktest",
    },
    {
        "group": "OK-TEST",
        "source": "OK-TEST 官网",
        "label": "OK-TEST · 报名与考试",
        "url": "http://www.oktest.org.cn/htm/12134/index.html",
        "kind": "oktest",
    },
    {
        "group": "后勤服务集团",
        "source": "后勤服务集团",
        "label": "后勤服务集团 · 通知公告（宿舍/生活相关）",
        "url": (
            "http://hqfw.blcu.edu.cn/dsh/Pchome/GetNewsListbySub"
            "?RowCount=0&PageIndex=1&PageSize=30&LgType=1&PID=0102"
        ),
        "kind": "hqfw",
    },
]

GROUP_ORDER = ["北语考试中心", "中国教育考试网 · CET", "J.TEST", "OK-TEST", "后勤服务集团"]

# 后勤只保留与宿舍、浴室、水电暖、维修等相关的通知。
# 用白名单匹配标题，不采集、不判断其他议题，碰到不相关的内容直接跳过。
LIFE_KEYWORDS = (
    "宿舍", "住宿", "公寓", "浴室", "浴池", "澡堂", "淋浴", "洗澡",
    "洗衣", "晾衣", "开水", "热水", "饮水", "断电", "熄灯", "供电", "停电",
    "供水", "停水", "暖气", "供暖", "锅炉", "门禁", "报修", "维修", "修缮",
)
LIFE_BUILDING = re.compile(r"学\s*\d+\s*楼")

# 北语考试中心“工作动态”里也会夹杂非考试内容；先按考试关键词筛选，
# 再跳过明显属于党务/行政活动的条目。这里只做关键词白名单与跳过。
EXAM_KEYWORDS = (
    "考试", "测试", "报考", "报名", "准考证", "成绩", "证书", "领取", "考场", "考点",
    "考务", "考生", "考位", "口试", "笔试", "入校须知", "托福", "雅思", "日语", "英语",
    "韩语", "法语", "CET", "JLPT", "J-TEST", "J.TEST", "OK-TEST", "TOEFL", "IELTS",
    "GRE", "PETS", "WSK", "PSC", "HSK", "NAT", "DELF", "DALF", "BEC", "CATTI",
)
EXAM_SKIP_WORDS = (
    "党支部", "党委", "党建", "党课", "政治", "意识形态", "廉政", "巡察", "巡视",
    "主题教育", "工会", "妇联", "疫情防控",
)


def _is_exam_relevant(title):
    if any(word in title for word in EXAM_SKIP_WORDS):
        return False
    return any(word.lower() in title.lower() for word in EXAM_KEYWORDS)


class _AnchorParser(HTMLParser):
    """收集 <a> 的 href、文本与 title，不依赖第三方 HTML 解析器。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self._current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            attrs = dict(attrs)
            self._current = {
                "href": (attrs.get("href") or "").strip(),
                "title": attrs.get("title") or "",
                "text": [],
            }

    def handle_data(self, data):
        if self._current is not None:
            self._current["text"].append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._current is not None:
            current = self._current
            self._current = None
            href = current["href"].strip()
            if not href or href.lower().startswith(("javascript:", "mailto:", "#")):
                return
            text = _clean_text("".join(current["text"]))
            title = _clean_text(re.sub(r"<[^>]+>", " ", unescape(current["title"])))
            # 列表页可见文字可能被截断（如“关于领取…通知”），
            # title 属性通常保留完整标题；取信息量更大的那个。
            label = title if len(title) > len(text) else text
            if label:
                self.items.append({"href": href, "title": label})

    def close(self):
        super().close()
        # 容错：页面末尾未闭合的 <a> 也收进来。
        if self._current is not None:
            current = self._current
            self._current = None
            href = current["href"].strip()
            text = _clean_text("".join(current["text"]))
            title = _clean_text(re.sub(r"<[^>]+>", " ", unescape(current["title"])))
            label = title if len(title) > len(text) else text
            if href and label and not href.lower().startswith(("javascript:", "mailto:", "#")):
                self.items.append({"href": href, "title": label})


def _clean_text(value):
    value = (value or "").replace("\u00a0", " ").replace("\u3000", " ")
    value = re.sub(r"\s+", " ", value).strip()
    return value.lstrip("•·> ").strip()


def _strip_tags(value):
    return _clean_text(unescape(re.sub(r"<[^>]+>", " ", value or "")))


def _same_host(url, expected):
    actual = urlsplit(url).netloc.lower().removeprefix("www.")
    return actual == expected.removeprefix("www.")


def _match(kind, url, title):
    path = urlsplit(url).path
    if kind == "examcenter":
        return bool(
            _same_host(url, "exam.blcu.edu.cn")
            and re.search(r"/info/(?:1007|1010|1011)/\d+\.htm", path)
            and _is_exam_relevant(title)
        )
    if kind == "cet":
        return bool(_same_host(url, "cet.neea.edu.cn") and re.search(r"/html1/report/\d+/\d+-\d+\.htm", path))
    if kind == "jtest":
        return bool(_same_host(url, "www.j-test.com") and re.search(r"/htm/(?:8552|6504)/\d+\.html", path))
    if kind == "oktest":
        return bool(_same_host(url, "www.oktest.org.cn") and re.search(r"/htm/(?:7018|12134)/\d+\.html", path))
    return False


def _parse_links(html, page_url, kind):
    parser = _AnchorParser()
    parser.feed(html or "")
    parser.close()
    found, seen = [], set()
    for anchor in parser.items:
        url = urldefrag(urljoin(page_url, anchor["href"]))[0]
        if url in seen or not _match(kind, url, anchor["title"]):
            continue
        seen.add(url)
        found.append({"url": url, "title": anchor["title"]})
    return found


def _parse_hqfw(html):
    """解析后勤通知列表的 <ul class="datalist datarow"> 片段。"""
    blocks = re.findall(r"<ul[^>]*datalist[^>]*>([\s\S]*?)</ul>", html or "", flags=re.I)
    found, seen = [], set()
    for block in blocks:
        link = re.search(
            r'<li[^>]*class="[^"]*\bTitle\b[^"]*"[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>([\s\S]*?)</a>',
            block,
            flags=re.I,
        )
        if not link:
            continue
        href, title = link.group(1), _strip_tags(link.group(2))
        date_match = re.search(r"<nobr[^>]*>([\s\S]*?)</nobr>", block, flags=re.I)
        date = _strip_tags(date_match.group(1)) if date_match else ""
        url = urldefrag(urljoin("http://hqfw.blcu.edu.cn/", href))[0]
        if not title or not _same_host(url, "hqfw.blcu.edu.cn") or url in seen:
            continue
        seen.add(url)
        found.append({"url": url, "title": title, "date": date})
    return found


def _is_dorm_life(title):
    if any(word in title for word in LIFE_KEYWORDS) or LIFE_BUILDING.search(title):
        return True
    # “施工”只在标题本身涉及宿舍楼/住宿区域时保留，不把教学区、田径场等工程算进来。
    return "施工" in title and any(word in title for word in ("宿舍", "公寓", "住宿"))


def _fetch(session, url):
    response = session.get(url, timeout=TIMEOUT, headers={"User-Agent": UA})
    response.raise_for_status()
    # J.TEST 的响应头没有正确声明编码，交给 apparent_encoding 判断。
    if not response.encoding or response.encoding.lower() in ("iso-8859-1", "latin-1", "ascii"):
        response.encoding = response.apparent_encoding or "utf-8"
    return response.text


def collect(session):
    """返回 (按来源分组的当前条目, 页面错误列表, 成功页面数, 扫描到的新增/变化)。"""
    found_by_group = {group: [] for group in GROUP_ORDER}
    seen_keys = set()
    errors = []
    successful_pages = 0
    raw_entries = 0

    for page in PAGES:
        try:
            html = _fetch(session, page["url"])
        except Exception as exc:  # noqa: BLE001 - 单个来源失败不能拖垮其他来源
            errors.append(f"{page['label']}：{type(exc).__name__}: {exc}")
            continue

        if page["kind"] == "hqfw":
            raw = _parse_hqfw(html)
            if not raw:
                errors.append(f"{page['label']}：页面可访问，但没有解析到通知条目（可能改版）")
                continue
            raw_entries += len(raw)
            entries = [item for item in raw if _is_dorm_life(item["title"])]
        else:
            entries = _parse_links(html, page["url"], page["kind"])
            if not entries:
                errors.append(f"{page['label']}：页面可访问，但没有解析到相关条目（可能改版）")
                continue
            raw_entries += len(entries)

        successful_pages += 1
        for entry in entries:
            key = entry["url"]
            if key in seen_keys:
                continue
            seen_keys.add(key)
            item = {
                "url": key,
                "title": entry["title"],
                "source": page["source"],
                "group": page["group"],
            }
            if entry.get("date"):
                item["date"] = entry["date"]
            found_by_group[page["group"]].append(item)

    return found_by_group, errors, successful_pages, raw_entries


def _load_state(path):
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        state = json.load(handle)
    seen = state.get("seen")
    if not isinstance(seen, dict):
        raise ValueError(f"状态文件格式不对：{path}")
    return state


def _write_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(state, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _find_changes(found_by_group, previous_seen):
    total = new_count = changed_count = 0
    findings = []
    for group in GROUP_ORDER:
        for item in found_by_group.get(group, []):
            total += 1
            old = previous_seen.get(item["url"])
            if old is None:
                new_count += 1
                findings.append({**item, "change": "new"})
            elif old.get("title") != item["title"]:
                changed_count += 1
                findings.append({**item, "change": "changed", "oldTitle": old.get("title", "")})
    return findings, total, new_count, changed_count


def _next_state(previous_seen, found_by_group, today, now):
    seen = dict(previous_seen)
    changed = False
    for group in GROUP_ORDER:
        for item in found_by_group.get(group, []):
            key = item["url"]
            old = seen.get(key)
            if old is None:
                seen[key] = {
                    "title": item["title"],
                    "source": item["source"],
                    "firstSeen": today,
                }
                changed = True
            elif old.get("title") != item["title"]:
                seen[key] = {**old, "title": item["title"], "updatedAt": today}
                changed = True
    if not changed:
        return None
    ordered = {key: seen[key] for key in sorted(seen)}
    return {
        "version": 1,
        "updatedAt": now.isoformat(timespec="seconds"),
        "note": "每周巡检只记录已见过的官网条目；不包含未确认的新条目摘要。",
        "seen": ordered,
    }


def _build_report(findings, errors, successful_pages, total_pages, total_items, raw_entries, now):
    date_text = now.strftime("%Y-%m-%d %H:%M")
    lines = [
        f"# 官网巡检报告 · {now.strftime('%Y-%m-%d')}",
        "",
        f"- 扫描时间：{date_text}（北京时间）",
        f"- 页面：{successful_pages}/{total_pages} 个成功；本次清单含 {raw_entries} 条原始条目，筛出 {total_items} 条相关条目。",
        "- 说明：这只是待人工确认的线索，**网页内容没有自动修改**。请打开原文核对后再更新 `feed/` 数据。",
        "",
    ]
    new_items = [item for item in findings if item["change"] == "new"]
    changed_items = [item for item in findings if item["change"] == "changed"]

    if not findings:
        lines += ["本次没有发现新增或标题变化。", ""]
    else:
        lines += [f"共发现 **{len(new_items)} 条新增**、**{len(changed_items)} 条标题变化**。", ""]
        for group in GROUP_ORDER:
            group_findings = [item for item in findings if item["group"] == group]
            if not group_findings:
                continue
            lines += [f"## {group}", ""]
            for item in group_findings:
                if item["change"] == "changed":
                    lines += [f"- [标题变化] **{item['title']}**（原：{item['oldTitle']}） — [原文]({item['url']})"]
                else:
                    prefix = f"{item['date']} · " if item.get("date") else ""
                    lines += [f"- {prefix}**{item['title']}** — [原文]({item['url']})"]
            lines.append("")

    if errors:
        lines += ["## 来源异常（需要检查）", ""]
        lines += [f"- {error}" for error in errors]
        lines += [
            "",
            "来源异常的页面本次没有参与比对，旧条目仍保留在基线中；恢复后若出现旧通知不会被当成新增。",
            "",
        ]

    lines += [
        "## 下一步",
        "",
        "1. 打开上面的官方原文，核对日期、适用对象与要求。",
        "2. 只在确认为考试或宿舍/生活相关信息后，再人工修改 `feed/notices.json` 或 `feed/exams.json`。",
        "3. 运行 `python build_preview.py` 重新生成页面，检查后提交。",
        "",
        "> 巡检由 `.github/workflows/patrol-updates.yml` 每周运行一次；不读取公众号、登录页或非白名单来源。",
    ]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="巡检北语考试与后勤官网的公开列表（只提醒，不改页面内容）")
    parser.add_argument("--state", default=str(DEFAULT_STATE), help="巡检状态文件路径")
    parser.add_argument("--report", default=None, help="有新变化或来源异常时写入的 Markdown 报告路径")
    parser.add_argument("--dry-run", action="store_true", help="只输出结果，不写状态或报告")
    args = parser.parse_args(argv)

    state_path = Path(args.state)
    report_path = Path(args.report) if args.report else None
    now = datetime.now(BEIJING)
    today = now.date().isoformat()

    try:
        old_state = _load_state(state_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"读取状态文件失败：{exc}", file=sys.stderr)
        return 1

    baseline = old_state is None
    with requests.Session() as session:
        found_by_group, errors, successful_pages, raw_entries = collect(session)

    total_pages = len(PAGES)
    if baseline and errors:
        print("建立基线失败：有来源异常，未写入状态文件。", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    if successful_pages == 0:
        print("巡检失败：所有来源都没有成功。", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    if baseline:
        state = _next_state({}, found_by_group, today, now)
        total = sum(len(items) for items in found_by_group.values())
        if not args.dry_run:
            _write_state(state_path, state)
            if report_path and report_path.exists():
                report_path.unlink()
        print(f"已建立巡检基线：{total} 条，写入 {state_path}（首次运行不报告历史条目）。")
        return 0

    previous_seen = old_state.get("seen", {})
    findings, total_items, new_count, changed_count = _find_changes(found_by_group, previous_seen)
    new_state = _next_state(previous_seen, found_by_group, today, now)

    if not args.dry_run and new_state is not None:
        _write_state(state_path, new_state)

    print(
        f"巡检完成：{successful_pages}/{total_pages} 页面成功，清单 {total_items} 条；"
        f"新增 {new_count}，标题变化 {changed_count}，来源异常 {len(errors)}。"
    )
    for error in errors:
        print(f"来源异常：{error}", file=sys.stderr)

    if report_path:
        if args.dry_run:
            print("dry-run：不写报告文件。")
        elif findings or errors:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(
                _build_report(findings, errors, successful_pages, total_pages, total_items, raw_entries, now),
                encoding="utf-8",
                newline="\n",
            )
            print(f"报告已写入：{report_path}")
        elif report_path.exists():
            report_path.unlink()

    if findings and report_path is None:
        for item in findings:
            marker = "标题变化" if item["change"] == "changed" else "新增"
            print(f"[{marker}] {item['source']} | {item['title']} | {item['url']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
