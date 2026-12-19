# -*- coding: utf-8 -*-
"""把 docs/*.md 编译成单文件预览页 preview/index.html（零依赖，可直接双击打开）。"""
import io, os, re, html, base64, json
from datetime import datetime
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
DOCS = [
    ("01", "初来乍到", "从收到录取通知书，到能在学校里不迷路地吃上第一顿饭。"),
    ("02", "日常生活", "吃、住、洗、买、行、医，以及校园网。"),
    ("03", "学习生活", "教务、选课、课程评价、成绩、综测、奖学金、图书馆。"),
    ("04", "其他技巧", "那些「早知道就好了」的事。"),
    ("05", "资源与入口", "只列总入口，不堆一长串子页面。"),
]

HOME = """<section class="home">
<div class="home-kicker">非官方 · 过来人的笔记</div>
<h1>北语生存指南<span>BLCU SURVIVAL GUIDE</span></h1>
<p class="home-lead">写给刚拿到录取通知书的你，也写给已经在这里、但有些事还没搞明白的你。</p>
<p class="home-game"><a href="#game">🎮 小游戏：国旗猜猜看 →</a></p>
<div class="home-cols">
<div>
<h2>一起把它写下去</h2>
<p>这本指南不是我一个人写完的，也不该由一个人写完。</p>
<p>它现在能看，是因为有同学愿意把自己踩过的坑写下来：学 2 的限电、澡堂的时间、医保怎么报、选课表怎么填。这些事对他们来说只是顺手，对刚来的人却是实打实的麻烦。我刚入学的时候，也是在一个个群聊里问出来的——问完就沉底，下一届再问一遍。</p>
<p>如果你也在这里生活过，哪怕只有一句话——哪个窗口好吃、哪条路近、哪个老师值得选、哪个坑别再踩——都欢迎写进来。不用写得漂亮，写清楚就行；说错了也没关系，指出来我们一起改。一个人的经验总归有限，但很多人的经验凑在一起，后来的人就能少走一点弯路。</p>
</div>
<div>
<h2>谢谢</h2>
<p>谢谢 <strong>24 日一的荆同学、裘同学</strong>。学 2 宿舍、澡堂、医保、学院路共同体的很多细节，都是他们补充和核对的。</p>
<p>也谢谢那位把《北语选课互助文档》填得那么细的陌生人——虽然不知道你是谁，但这份表帮了很多后来的人。</p>
<p class="home-contact">想补充或纠错：<a href="mailto:2071928732@qq.com">2071928732@qq.com</a> ｜ QQ 207198732<br>或者直接在 <a href="https://github.com/daibademeizhi/BLCU-Guide">GitHub</a> 提 Issue / PR。</p>
</div>
</div>
__FEED__
__EXAMS__
</section>"""

# 意见箱后端：Web3Forms（https://web3forms.com）。把邮箱拿到的 Access Key 填进 WEB3FORMS_KEY 即可；
# 留空则退化为「打开邮件客户端」。
WEB3FORMS_KEY = "f6cca816-9bb3-4902-81aa-a3fe6ef13676"
SUGGEST_ENDPOINT = "https://api.web3forms.com/submit"

def _logo():
    p = os.path.join(ROOT, "assets", "logo.png")
    if not os.path.isfile(p):
        return ""
    return base64.b64encode(io.open(p, "rb").read()).decode("ascii")

# 小游戏素材：game/ 下的页面片段、样式、脚本，以及 assets/flags/ 里的国旗 SVG。
GAME_DIR = os.path.join(ROOT, "game")
FLAG_DIR = os.path.join(ROOT, "assets", "flags")
GAME_COLOR_RE = re.compile(
    r"(?:fill|stop-color)\s*[:=]\s*[\"']?\s*(#[0-9a-fA-F]{3,8}|rgb\([^)]*\))",
    re.IGNORECASE)


def _read_game(name):
    p = os.path.join(GAME_DIR, name)
    return io.open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


def _flag_palette(raw):
    """粗略提取旗帜用色，供出题时挑选颜色相近的干扰项。"""
    counts = {}
    for m in GAME_COLOR_RE.finditer(raw.decode("utf-8", "ignore")):
        c = m.group(1).strip().lower()
        if c.startswith("#"):
            h = c[1:]
            if len(h) == 3:
                h = "".join(ch * 2 for ch in h)
            c = "#" + h[:6]
        counts[c] = counts.get(c, 0) + 1
    return [k for k, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:8]]


FLAG_SVG_TAG_RE = re.compile(rb"<svg\b[^>]*>")


def _ensure_flag_viewbox(raw):
    """某些 flagcdn SVG 没有 viewBox，<img> 缩放时会被裁切；按 width/height 补上，保证内嵌后能正常缩放。"""
    m = FLAG_SVG_TAG_RE.search(raw)
    if not m:
        return raw
    tag = m.group(0)
    if re.search(rb"\bviewBox\s*=", tag):
        return raw
    w = re.search(rb'\bwidth\s*=\s*"([0-9.]+)(?:px)?"', tag)
    h = re.search(rb'\bheight\s*=\s*"([0-9.]+)(?:px)?"', tag)
    if not w or not h:
        return raw
    fixed = tag[:-1] + b' viewBox="0 0 ' + w.group(1) + b' ' + h.group(1) + b'">'
    return raw[:m.start()] + fixed + raw[m.end():]


def _game_data():
    cpath = os.path.join(GAME_DIR, "countries.json")
    if not os.path.isfile(cpath):
        return {"countries": [], "flags": {}}
    countries = json.load(io.open(cpath, encoding="utf-8"))
    flags = {}
    for c in countries:
        fp = os.path.join(FLAG_DIR, c["code"] + ".svg")
        if not os.path.isfile(fp):
            raise SystemExit("缺少国旗素材 %s，请先运行 python game/fetch_flags.py" % fp)
        raw = _ensure_flag_viewbox(io.open(fp, "rb").read())
        flags[c["code"]] = "data:image/svg+xml;base64," + base64.b64encode(raw).decode("ascii")
        c["p"] = _flag_palette(raw)
    return {"countries": countries, "flags": flags}


GAME_HTML = _read_game("game.html")
GAME_CSS = _read_game("game.css")
GAME_JS = _read_game("game.js")

def _read_cal(name):
    p = os.path.join(ROOT, name)
    return io.open(p, encoding="utf-8").read() if os.path.isfile(p) else ""

CAL_HTML = _read_cal("calendar.html")
CAL_CSS = _read_cal("calendar.css")
CAL_JS = _read_cal("calendar.js")
_calpath = os.path.join(ROOT, "data", "calendar.json")
CAL_DATA = io.open(_calpath, encoding="utf-8").read() if os.path.isfile(_calpath) else '{"semesters":[]}'

# 首页校园信息板与语言考试速查：数据在 feed/ 下，构建时静态渲染。
FEED_DIR = os.path.join(ROOT, "feed")
FEED_CATEGORIES = [
    ("考试", "exam"), ("住宿", "dorm"), ("教学", "academic"),
    ("场馆", "venue"), ("餐饮", "food"), ("服务", "service"),
]
FEED_FIELDS = ("id", "published", "category", "tag", "scope", "title", "summary", "source", "url")
EXAM_LANGS = [("en", "英语"), ("ja", "日语"), ("ko", "韩语"), ("fr", "法语")]
EXAM_TONES = ("done", "open", "wait")
EXAM_FIELDS = (
    "id", "language", "langCode", "abbr", "name", "status", "tone",
    "headline", "next", "schedule", "registration", "location", "source",
)
# 个别官方旧站或考试官网不支持 HTTPS，只对这些确切域名放行 HTTP。
HTTP_ALLOWED_HOSTS = {"hqfw.blcu.edu.cn", "www.oktest.org.cn"}


def _read_feed(name):
    p = os.path.join(FEED_DIR, name)
    return io.open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


def _load_json_feed(name):
    path = os.path.join(FEED_DIR, name)
    if not os.path.isfile(path):
        raise SystemExit("缺少信息板数据 feed/%s" % name)
    return json.load(io.open(path, encoding="utf-8"))


def _check_checked_at(value, label):
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except (KeyError, TypeError, ValueError):
        raise SystemExit("%s checkedAt 需为 YYYY-MM-DD" % label)


def _check_feed_url(url, label):
    parsed = urlparse(url)
    if parsed.scheme == "https":
        return
    if parsed.scheme == "http" and parsed.netloc.lower() in HTTP_ALLOWED_HOSTS:
        return
    raise SystemExit("%s官方链接必须为 https://（仅后勤旧站与 OK-TEST 官网允许 http://）" % label)


def _load_feed():
    """读取并校验信息板数据，避免把日期错误、无来源或重复的条目发出去。"""
    data = _load_json_feed("notices.json")
    _check_checked_at(data.get("checkedAt"), "信息板")
    items = data.get("items") or []
    if not items:
        raise SystemExit("信息板至少需要一条通知")
    known_cats = [label for label, _ in FEED_CATEGORIES]
    seen = set()
    for n, item in enumerate(items, 1):
        missing = [k for k in FEED_FIELDS if not str(item.get(k, "")).strip()]
        if missing:
            raise SystemExit("信息板第 %d 条缺少字段：%s" % (n, ", ".join(missing)))
        if item["id"] in seen:
            raise SystemExit("信息板 id 重复：%s" % item["id"])
        seen.add(item["id"])
        if not re.match(r"^[A-Za-z0-9_-]+$", item["id"]):
            raise SystemExit("信息板 id 只能使用字母、数字、- 和 _：%s" % item["id"])
        if item["category"] not in known_cats:
            raise SystemExit("信息板第 %d 条类别不支持：%s" % (n, item["category"]))
        try:
            datetime.fromisoformat(item["published"])
        except (TypeError, ValueError):
            raise SystemExit("信息板第 %d 条 published 需为 ISO 8601 时间" % n)
        _check_feed_url(item["url"], "信息板第 %d 条" % n)
    return data


def _load_exams():
    """校验语言考试速查的数据；只允许官方链接、支持的语言代码与状态。"""
    data = _load_json_feed("exams.json")
    _check_checked_at(data.get("checkedAt"), "语言考试")
    notes = data.get("notes") or []
    if not notes or any(not str(note).strip() for note in notes):
        raise SystemExit("语言考试至少需要一条非空说明")
    exams = data.get("exams") or []
    if not exams:
        raise SystemExit("语言考试至少需要一条考试")
    known_langs = {code: label for code, label in EXAM_LANGS}
    seen = set()
    for n, exam in enumerate(exams, 1):
        missing = [k for k in EXAM_FIELDS if not str(exam.get(k, "")).strip()]
        if missing:
            raise SystemExit("语言考试第 %d 条缺少字段：%s" % (n, ", ".join(missing)))
        if exam["id"] in seen:
            raise SystemExit("语言考试 id 重复：%s" % exam["id"])
        seen.add(exam["id"])
        if not re.match(r"^[A-Za-z0-9_-]+$", exam["id"]):
            raise SystemExit("语言考试 id 只能使用字母、数字、- 和 _：%s" % exam["id"])
        if exam["langCode"] not in known_langs:
            raise SystemExit("语言考试第 %d 条 langCode 不支持：%s" % (n, exam["langCode"]))
        if exam["language"] != known_langs[exam["langCode"]]:
            raise SystemExit("语言考试第 %d 条 language 与 langCode 不一致" % n)
        if exam["tone"] not in EXAM_TONES:
            raise SystemExit("语言考试第 %d 条 tone 不支持：%s" % (n, exam["tone"]))
        links = exam.get("links") or []
        if not links:
            raise SystemExit("语言考试第 %d 条至少需要一个官方入口" % n)
        for link in links:
            if not str(link.get("label", "")).strip() or not str(link.get("url", "")).strip():
                raise SystemExit("语言考试第 %d 条的入口缺少 label 或 url" % n)
            _check_feed_url(link["url"], "语言考试第 %d 条" % n)
    return data


CAL_FEED_KINDS = ("exam", "notice")


def _parse_ymd(value, label):
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise SystemExit("%s 需为 YYYY-MM-DD" % label)


def _calendar_json():
    """校历数据 + feed 中带日期的信息（data/feed_events.json），合并后输出给日历页。"""
    cal = _load_json_file(os.path.join(ROOT, "data", "calendar.json"), {"semesters": []})
    ev_path = os.path.join(ROOT, "data", "feed_events.json")
    if not os.path.isfile(ev_path):
        return json.dumps(cal, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    mapping = _load_json_file(ev_path, {"events": []})
    feeds = {"notice": _load_feed(), "exam": _load_exams()}
    notices = {it["id"]: it for it in feeds["notice"]["items"]}
    exams = {ex["id"]: ex for ex in feeds["exam"]["exams"]}
    placed = set()
    outside = []
    for n, ev in enumerate(mapping.get("events") or [], 1):
        label = "data/feed_events.json 第 %d 条" % n
        feed = ev.get("feed")
        if feed not in ("notice", "exam"):
            raise SystemExit(label + " feed 只能是 notice 或 exam")
        ref_id = ev.get("id")
        source = notices.get(ref_id) if feed == "notice" else exams.get(ref_id)
        if source is None:
            # 原信息条目已经撤下（过期/改名），日历事件也跟着撤下
            continue
        d = _parse_ymd(ev.get("date"), label + " date")
        e = _parse_ymd(ev.get("end", ev.get("date")), label + " end")
        if e < d:
            raise SystemExit(label + " end 不能早于 date")
        title = str(ev.get("title", "")).strip()
        if not title:
            raise SystemExit(label + " 缺少 title")
        kind = ev.get("kind")
        if kind not in CAL_FEED_KINDS:
            raise SystemExit(label + " kind 只能是 exam 或 notice")
        url = ev.get("url")
        if url:
            _check_feed_url(url, label)
        elif feed == "notice":
            url = source.get("url")
        else:
            links = source.get("links") or []
            url = links[0]["url"] if links else ""
        date_s, end_s = d.isoformat(), e.isoformat()
        key = (date_s, end_s, title)
        if key in placed:
            continue
        target = None
        for sem in cal.get("semesters", []):
            if str(sem.get("start", "")) <= date_s <= str(sem.get("end", "")):
                target = sem
                break
        if target is None:
            outside.append(date_s + " " + title)
            continue
        existing = target.setdefault("events", [])
        if any(x.get("date") == date_s and x.get("end") == end_s and x.get("title") == title for x in existing):
            placed.add(key)
            continue
        item = {"date": date_s, "end": end_s, "title": title, "kind": kind}
        if url:
            item["url"] = url
        if ev.get("week"):
            item["week"] = ev["week"]
        existing.append(item)
        existing.sort(key=lambda x: (x.get("date", ""), x.get("end", "")))
        placed.add(key)
    if outside:
        print("calendar: %d 个 feed 日期不在已发布校历的学期范围内，暂不显示（新校历出来后自动补上）：%s"
              % (len(outside), "；".join(outside)))
    return json.dumps(cal, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def _load_json_file(path, default):
    if not os.path.isfile(path):
        return default
    return json.load(io.open(path, encoding="utf-8"))


def render_feed():
    data = _load_feed()
    items = sorted(data["items"], key=lambda it: datetime.fromisoformat(it["published"]), reverse=True)
    esc = lambda s: html.escape(str(s), quote=True)
    present = [label for label, _ in FEED_CATEGORIES if any(it["category"] == label for it in items)]
    tabs = ['<button class="feed-tab on" type="button" data-feed-filter="全部" aria-pressed="true">全部</button>']
    for label in present:
        tabs.append('<button class="feed-tab" type="button" data-feed-filter="%s" aria-pressed="false">%s</button>'
                    % (esc(label), esc(label)))
    cards = []
    for it in items:
        when = datetime.fromisoformat(it["published"])
        item_id = esc(it["id"])
        cards.append(
            '<article class="feed-card" data-category="%s" data-id="%s">'
            '<div class="feed-meta"><span class="feed-cat">%s</span><span class="feed-tag">%s</span>'
            '<time class="feed-date" datetime="%s">%s</time></div>'
            '<h3 id="feed-title-%s">%s</h3>'
            '<p class="feed-scope">%s</p>'
            '<p class="feed-summary">%s</p>'
            '<div class="feed-foot"><span class="feed-source" title="官方来源"><span class="feed-origin">%s</span></span>'
            '<a class="feed-link" href="%s" target="_blank" rel="noopener noreferrer" '
            'aria-label="查看官方原文：%s（新窗口打开）">看原文 ↗</a></div>'
            '</article>'
            % (esc(it["category"]), item_id, esc(it["category"]), esc(it["tag"]),
               esc(it["published"]), when.strftime("%Y.%m.%d"), item_id, esc(it["title"]),
               esc(it["scope"]), esc(it["summary"]), esc(it["source"]), esc(it["url"]), esc(it["title"])))
    checked = datetime.strptime(data["checkedAt"], "%Y-%m-%d").strftime("%Y.%m.%d")
    return (
        '<section class="feed" id="official-feed" aria-labelledby="feed-title">'
        '<div class="feed-head"><div class="feed-heading">'
        '<div class="feed-kicker">CAMPUS BOARD / 官方公开信息</div>'
        '<h2 id="feed-title">校园信息板<span><b id="feed-count">%d</b> 条 · 新 → 旧</span></h2></div>'
        '<div class="feed-tools"><div class="feed-tabs" role="group" aria-label="按信息类别筛选">%s</div>'
        '<div class="feed-nav"><button class="feed-arrow feed-arrow-prev" type="button" aria-label="向左查看较新的信息" aria-controls="feed-track">←</button>'
        '<button class="feed-arrow feed-arrow-next" type="button" aria-label="向右查看较早的信息" aria-controls="feed-track">→</button></div></div></div>'
        '<div class="feed-viewport" tabindex="0" role="group" aria-label="校园信息卡片，可横向滚动；最左侧为最新">'
        '<div class="feed-track" id="feed-track">%s</div></div>'
        '<div class="feed-footline"><span>非官方整理 · 只链接官方原文 · 最近人工核对 %s，办理前以原文为准</span>'
        '<span>发现过期或想补充？<a href="#suggest">去意见箱</a></span></div>'
        '</section>'
        % (len(items), "".join(tabs), "".join(cards), checked)
    )


def render_exams():
    data = _load_exams()
    exams = data["exams"]
    esc = lambda s: html.escape(str(s), quote=True)
    counts = {code: sum(1 for exam in exams if exam["langCode"] == code) for code, _ in EXAM_LANGS}
    tabs = ['<button class="feed-tab exam-tab on" type="button" data-exam-filter="all" aria-pressed="true" aria-controls="exam-grid">全部 %d</button>' % len(exams)]
    for code, label in EXAM_LANGS:
        if counts[code]:
            tabs.append('<button class="feed-tab exam-tab" type="button" data-exam-filter="%s" aria-pressed="false" aria-controls="exam-grid">%s %d</button>'
                        % (esc(code), esc(label), counts[code]))
    cards = []
    for exam in exams:
        exam_id = esc(exam["id"])
        facts = "".join(
            '<div><dt>%s</dt><dd>%s</dd></div>' % (label, esc(value))
            for label, value in (
                ("考试安排", exam["schedule"]),
                ("报名", exam["registration"]),
                ("考点", exam["location"]),
            )
        )
        links = "".join(
            '<a class="exam-link" href="%s" target="_blank" rel="noopener noreferrer" '
            'aria-label="%s：%s（新窗口打开）">%s ↗</a>'
            % (esc(link["url"]), esc(exam["name"]), esc(link["label"]), esc(link["label"]))
            for link in exam["links"]
        )
        cards.append(
            '<article class="exam-card" data-exam-lang="%s" data-exam-id="%s" aria-labelledby="exam-title-%s">'
            '<div class="exam-top"><span class="exam-lang">%s</span>'
            '<span class="exam-state exam-state-%s">%s</span></div>'
            '<div class="exam-name"><h3 id="exam-title-%s">%s</h3><span class="exam-abbr">%s</span></div>'
            '<p class="exam-headline">%s</p><p class="exam-next">%s</p>'
            '<dl class="exam-facts">%s</dl>'
            '<div class="exam-foot"><div class="exam-links">%s</div><span class="exam-source">%s</span></div>'
            '</article>'
            % (esc(exam["langCode"]), exam_id, exam_id, esc(exam["language"]), esc(exam["tone"]),
               esc(exam["status"]), exam_id, esc(exam["name"]), esc(exam["abbr"]),
               esc(exam["headline"]), esc(exam["next"]), facts, links, esc(exam["source"]))
        )
    notes = "".join("<p>%s</p>" % esc(note) for note in data["notes"])
    checked = datetime.strptime(data["checkedAt"], "%Y-%m-%d").strftime("%Y.%m.%d")
    return (
        '<section class="exams" id="language-exams" aria-labelledby="exams-title">'
        '<div class="exams-head"><div class="exams-heading">'
        '<div class="feed-kicker">LANGUAGE EXAMS / 北语设考点</div>'
        '<h2 id="exams-title">语言考试速查<span><b id="exam-count" aria-live="polite">%d</b> 类 · 北语设考点</span></h2></div>'
        '<div class="exam-tabs" role="group" aria-label="按考试语言筛选">%s</div></div>'
        '<div class="exams-notes">%s</div>'
        '<div class="exam-grid" id="exam-grid">%s</div>'
        '<div class="feed-footline exam-footline"><span>只列官方已核实信息 · 最近人工核对 %s，未官宣的日期不预估 · 报名与入校要求以官网为准</span>'
        '<span><a href="https://exam.blcu.edu.cn/ksrc.htm" target="_blank" rel="noopener noreferrer">北语考试中心日程 ↗</a></span></div>'
        '</section>'
        % (len(exams), "".join(tabs), notes, "".join(cards), checked)
    )


FEED_HTML = render_feed()
EXAM_HTML = render_exams()
FEED_CSS = _read_feed("feed.css")
FEED_JS = _read_feed("feed.js")

TODO_RE = re.compile(r"【待填[：:][^】]*】|【待填】")


def _img(m):
    alt, src = m.group(1), m.group(2)
    if re.match(r"^https?://", src):
        return '<img src="%s" alt="%s" loading="lazy">' % (src, alt)
    cands = [os.path.normpath(os.path.join(ROOT, "docs", src)), os.path.normpath(os.path.join(ROOT, src))]
    path = next((c for c in cands if os.path.isfile(c)), cands[-1])
    try:
        data = io.open(path, "rb").read()
    except OSError:
        return '<span class="todo">[图片缺失：%s]</span>' % src
    ext = os.path.splitext(path)[1].lower()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".webp": "image/webp", ".gif": "image/gif", ".svg": "image/svg+xml"}.get(ext, "application/octet-stream")
    return '<img src="data:%s;base64,%s" alt="%s" loading="lazy">' % (mime, base64.b64encode(data).decode("ascii"), alt)


def inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", _img, s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"<(https?://[^>\s]+)>", r'<a href="\1">\1</a>', s)
    s = TODO_RE.sub(lambda m: '<span class="todo">%s</span>' % m.group(0), s)
    return s


def parse(path):
    lines = io.open(path, encoding="utf-8").read().split("\n")
    blocks, i, n = [], 0, len(lines)
    while i < n:
        ln = lines[i]
        st = ln.strip()
        if not st:
            i += 1
            continue
        if st.startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            blocks.append(("code", "\n".join(buf)))
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", st)
        if m:
            blocks.append(("h%d" % len(m.group(1)), m.group(2).strip()))
            i += 1
            continue
        if re.match(r"^-{3,}$", st) or re.match(r"^\*{3,}$", st):
            blocks.append(("hr", ""))
            i += 1
            continue
        if st.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            paras, cur = [], []
            for x in buf:
                if x:
                    cur.append(x)
                elif cur:
                    paras.append(" ".join(cur)); cur = []
            if cur: paras.append(" ".join(cur))
            blocks.append(("quote", paras))
            continue
        if st.startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            blocks.append(("table", rows))
            continue
        m = re.match(r"^[-*+]\s+(.*)$", st)
        if m:
            items = []
            while i < n:
                s2 = lines[i].strip()
                m2 = re.match(r"^[-*+]\s+(.*)$", s2)
                if not m2:
                    break
                items.append(m2.group(1))
                i += 1
            blocks.append(("ul", items))
            continue
        m = re.match(r"^\d+[.)]\s+(.*)$", st)
        if m:
            items = []
            while i < n:
                s2 = lines[i].strip()
                m2 = re.match(r"^\d+[.)]\s+(.*)$", s2)
                if not m2:
                    break
                items.append(m2.group(1))
                i += 1
            blocks.append(("ol", items))
            continue
        buf = [st]
        i += 1
        while i < n:
            s2 = lines[i].strip()
            if (not s2 or s2.startswith(("#", ">", "|", "- ", "* ", "+ ", "```"))
                    or re.match(r"^\d+[.)]\s", s2) or re.match(r"^-{3,}$", s2)):
                break
            buf.append(s2)
            i += 1
        blocks.append(("p", " ".join(buf)))
    return blocks


def render_list(items):
    out = ['<ul class="list">']
    for it in items:
        chk = re.match(r"^\[([ xX])\]\s*(.*)$", it)
        if chk:
            box = "☑" if chk.group(1).lower() == "x" else "☐"
            out.append('<li class="task"><span class="box">%s</span>%s</li>' % (box, inline(chk.group(2))))
        else:
            out.append("<li>%s</li>" % inline(it))
    out.append("</ul>")
    return "".join(out)


def render_table(rows):
    cells = []
    for r in rows:
        r = r.strip().strip("|")
        cells.append([c.strip() for c in r.split("|")])
    if len(cells) >= 2 and all(re.match(r"^:?-{2,}:?$", c) for c in cells[1] if c):
        head, body = cells[0], cells[2:]
    else:
        head, body = None, cells
    out = ['<div class="table-wrap"><table>']
    if head:
        out.append("<thead><tr>" + "".join("<th>%s</th>" % inline(c) for c in head) + "</tr></thead>")
    out.append("<tbody>")
    for row in body:
        out.append("<tr>" + "".join("<td>%s</td>" % inline(c) for c in row) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def render_blocks(blocks):
    out = []
    for kind, val in blocks:
        if kind == "p":
            out.append("<p>%s</p>" % inline(val))
        elif kind == "ul":
            out.append(render_list(val))
        elif kind == "ol":
            out.append('<ol class="list">' + "".join("<li>%s</li>" % inline(x) for x in val) + "</ol>")
        elif kind == "quote":
            out.append('<blockquote>' + "".join("<p>%s</p>" % inline(p) for p in val) + "</blockquote>")
        elif kind == "table":
            out.append(render_table(val))
        elif kind == "code":
            out.append("<pre><code>%s</code></pre>" % html.escape(val))
        elif kind == "hr":
            out.append("<hr>")
        elif kind == "h4":
            out.append("<h4>%s</h4>" % inline(val))
    return "".join(out)


def build_doc(code, cn, lead):
    path = os.path.join(ROOT, "docs", "%s-%s.md" % (code, cn))
    blocks = parse(path)
    doc = {"code": code, "cn": cn, "lead": lead, "chapters": []}
    pre = []
    ch = None
    item = None
    for kind, val in blocks:
        if kind == "h1":
            continue
        if kind == "h2":
            ch = {"title": val, "blocks": [], "items": []}
            doc["chapters"].append(ch)
            item = None
            continue
        if kind == "h3":
            if ch is None:
                ch = {"title": cn, "blocks": [], "items": []}
                doc["chapters"].append(ch)
            item = {"title": val, "blocks": [], "explicit": None}
            m = re.match(r"^(\d+(?:\.\d+)+)\s+(.*)$", val)
            if m:
                item["explicit"] = m.group(1)
                item["title"] = m.group(2).strip()
            ch["items"].append(item)
            continue
        if ch is None:
            pre.append((kind, val))
        elif item is not None:
            item["blocks"].append((kind, val))
        else:
            ch["blocks"].append((kind, val))
    doc["pre_html"] = render_blocks(pre)
    for ch in doc["chapters"]:
        while ch["blocks"] and ch["blocks"][0][0] == "hr":
            ch["blocks"].pop(0)
        while ch["blocks"] and ch["blocks"][-1][0] == "hr":
            ch["blocks"].pop()
        ch["intro_html"] = render_blocks(ch["blocks"])
        for it in ch["items"]:
            while it["blocks"] and it["blocks"][0][0] == "hr":
                it["blocks"].pop(0)
            while it["blocks"] and it["blocks"][-1][0] == "hr":
                it["blocks"].pop()
            it["html"] = render_blocks(it["blocks"])
    return doc


# 每次生成时，把 README、05 时效提醒里的日期自动改成今天
TODAY = datetime.now().strftime("%Y-%m-%d")


def _stamp(path, pat, fmt):
    if not os.path.exists(path):
        return
    s = io.open(path, encoding="utf-8").read()
    s2, n = re.subn(pat, fmt, s)
    if n and s2 != s:
        io.open(path, "w", encoding="utf-8", newline="\n").write(s2)


_stamp(os.path.join(ROOT, "README.md"), r"(\*\*最后更新\*\*：)\d{4}-\d{2}(?:-\d{2})?",
       lambda m: m.group(1) + TODAY)
_stamp(os.path.join(ROOT, "docs", "05-资源与入口.md"),
       r"(这份列表最后核对时间：\*\*)\d{4}-\d{2}(?:-\d{2})?(\*\*)",
       lambda m: m.group(1) + TODAY + m.group(2))

docs = [build_doc(c, n, l) for c, n, l in DOCS]

total = sum(len(ch["items"]) for d in docs for ch in d["chapters"])
todo_items = sum(1 for d in docs for ch in d["chapters"] for it in ch["items"] if TODO_RE.search(it["html"]))
pct = round((total - todo_items) / total * 100) if total else 0

toc, main = [], [HOME.replace("__FEED__", FEED_HTML).replace("__EXAMS__", EXAM_HTML), CAL_HTML, GAME_HTML]
for d in docs:
    dnum = {"01": "一", "02": "二", "03": "三", "04": "四", "05": "五"}[d["code"]]
    toc.append('<div class="toc-part"><a class="toc-part-link" href="#p%s"><span>%s</span>%s</a>' % (d["code"], dnum, d["cn"]))
    toc.append('<div class="toc-items">')
    for ci, ch in enumerate(d["chapters"]):
        cid = "p%s-c%d" % (d["code"], ci)
        toc.append('<a class="toc-ch" href="#%s">%s</a>' % (cid, inline(ch["title"])))
        if ch["items"]:
            toc.append('<div class="toc-sub">')
            for ii, it in enumerate(ch["items"]):
                iid = "%s-i%d" % (cid, ii)
                num = it["explicit"] or ""
                toc.append('<a class="toc-item" href="#%s"><i>%s</i>%s</a>' % (iid, num, inline(it["title"])))
            toc.append("</div>")
    toc.append("</div></div>")

    main.append('<section class="part" id="p%s">' % d["code"])
    main.append('<header class="part-head"><div class="part-kicker">PART %s / 05</div><h1>%s<span>%s</span></h1><p>%s</p></header>'
                % (d["code"], dnum, d["cn"], inline(d["lead"])))
    if d["pre_html"]:
        main.append('<div class="part-pre">%s</div>' % d["pre_html"])
    for ci, ch in enumerate(d["chapters"]):
        cid = "p%s-c%d" % (d["code"], ci)
        folded = any(k in ch["title"] for k in ("待核实", "待补充", "待调查"))
        main.append('<section class="chapter%s" id="%s">' % (" folded" if folded else "", cid))
        main.append('<h2 class="chapter-title">%s%s</h2>'
                    % (inline(ch["title"]), '<span class="fold">+</span>' if folded else ""))
        if ch["intro_html"]:
            main.append('<div class="chapter-intro">%s</div>' % ch["intro_html"])
        for ii, it in enumerate(ch["items"]):
            iid = "%s-i%d" % (cid, ii)
            todo_n = len(TODO_RE.findall(it["html"]))
            badge = it["explicit"] or "—"
            ghost = "" if it["explicit"] else " ghost"
            main.append('<article class="card open" id="%s" data-todo="%d">' % (iid, todo_n))
            main.append('<div class="card-head"><span class="num%s">%s</span><h3>%s</h3><span class="fold">−</span></div>'
                        % (ghost, badge, inline(it["title"])))
            main.append('<div class="card-body"><div class="card-inner">%s</div></div>' % it["html"])
            main.append("</article>")
        main.append("</section>")
    main.append("</section>")

CSS = """
:root{--paper:#f2efe8;--ink:#141414;--muted:#6f6a5f;--line:#141414;--card:#fbf9f4;--accent:#f04b1c;--yellow:#f2c94c;--green:#2f6f4e;}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"HarmonyOS Sans SC","MiSans","PingFang SC","Microsoft YaHei",system-ui,sans-serif;font-size:15px;line-height:1.75;-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}
code{font-family:ui-monospace,"SFMono-Regular",Consolas,monospace;font-size:.86em;background:#e9e4d8;padding:.1em .35em;border:1px solid #d8d1c0}
.wrap{display:grid;grid-template-columns:288px minmax(0,1fr);max-width:1440px;margin:0 auto}
/* home */
.home{border:1px solid var(--ink);background:var(--card);padding:34px 34px 30px;margin:0 0 34px}
.home-kicker{font-family:ui-monospace,monospace;font-size:10px;letter-spacing:.22em;color:var(--accent);margin:0 0 10px}
.home h1{font-size:34px;line-height:1.15;margin:0 0 10px;letter-spacing:-.02em}
.home h1 span{display:block;font-family:ui-monospace,monospace;font-size:10px;letter-spacing:.3em;color:var(--muted);font-weight:400;margin-top:8px}
.home-lead{margin:0 0 26px;color:#3f3a31;font-size:15px}
.home-cols{display:grid;grid-template-columns:1.35fr 1fr;gap:34px;border-top:1px solid #d8d1c0;padding-top:22px}
.home h2{font-size:15px;margin:0 0 10px;padding-left:10px;border-left:3px solid var(--accent)}
.home p{margin:0 0 10px;font-size:13.5px;color:#3f3a31}
.home-contact{font-size:12.5px;color:var(--muted)}
.home a{text-decoration:underline;text-underline-offset:2px}
@media (max-width:820px){.home{padding:22px}.home-cols{grid-template-columns:1fr;gap:20px}.home h1{font-size:26px}}
.brand .logo{display:block;width:150px;height:auto;margin:0 0 10px}
.brand-name{display:block;font-weight:900;font-size:19px;letter-spacing:-.02em;line-height:1.25}
/* suggest */
.suggest{margin:46px 0 0;border:1px solid var(--ink);background:var(--card);padding:26px 26px 22px}
.suggest h2{font-size:18px;margin:0 0 6px}
.suggest .sub{font-size:12.5px;color:var(--muted);margin:0 0 16px}
.sug-row{display:flex;gap:10px;margin-bottom:10px;flex-wrap:wrap}
.sug-row select,.sug-row input{border:1px solid var(--ink);background:#fff;font:inherit;font-size:13px;padding:7px 9px;outline:none}
.sug-row select{width:150px}.sug-row input{flex:1;min-width:180px}
.suggest textarea{width:100%;min-height:110px;border:1px solid var(--ink);background:#fff;font:inherit;font-size:13.5px;padding:10px 12px;resize:vertical;outline:none}
.sug-row select:focus,.sug-row input:focus,.suggest textarea:focus{box-shadow:3px 3px 0 var(--ink)}
.sug-foot{display:flex;align-items:center;gap:12px;margin-top:10px;flex-wrap:wrap}
.sug-foot button{border:1px solid var(--ink);background:var(--ink);color:var(--paper);font:inherit;font-size:13px;padding:8px 20px;cursor:pointer}
.sug-foot button:disabled{opacity:.55;cursor:default}
.sug-foot button:hover:not(:disabled){background:var(--accent);border-color:var(--accent)}
#sug-msg{font-size:12.5px;color:var(--muted)}
.sug-note{font-size:12px;color:var(--muted);margin:12px 0 0;line-height:1.6}
/* sidebar */
aside{position:sticky;top:0;height:100vh;overflow:auto;border-right:1px solid var(--ink);padding:26px 22px 60px;background:var(--paper)}
.brand{font-weight:900;font-size:19px;letter-spacing:-.02em;line-height:1.25}
.brand small{display:block;font-family:ui-monospace,monospace;font-size:9px;letter-spacing:.22em;color:var(--muted);font-weight:400;margin-top:6px}
.stat{margin:18px 0 10px;font-family:ui-monospace,monospace;font-size:10px;letter-spacing:.06em;color:var(--muted)}
.search{width:100%;border:1px solid var(--ink);background:#fff;padding:8px 10px;font:inherit;font-size:13px;margin-bottom:8px;outline:none}
.search:focus{box-shadow:3px 3px 0 var(--ink)}
.filters{display:flex;gap:6px;margin-bottom:18px}
.filters button{flex:1;border:1px solid var(--ink);background:transparent;font:inherit;font-size:11px;padding:5px 4px;cursor:pointer}
.filters button.on{background:var(--ink);color:var(--paper)}
.toc-part{margin-bottom:4px}
.toc-part-link{display:flex;gap:8px;align-items:baseline;font-weight:800;font-size:13px;padding:7px 0;border-top:1px solid #cfc8b8;margin-top:8px}
.toc-part-link span{font-family:ui-monospace,monospace;font-size:10px;color:var(--accent)}
.toc-ch{display:block;font-size:12px;color:var(--muted);padding:2px 0 2px 16px}
.toc-ch:hover,.toc-item:hover{color:var(--accent)}
.toc-sub{padding:2px 0 4px 16px;border-left:1px solid #d8d1c0;margin-left:6px}
.toc-item{display:block;font-size:11px;color:#8a8477;padding:1px 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.toc-item i{font-family:ui-monospace,monospace;font-style:normal;font-size:9px;color:#b0a999;margin-right:5px}
.toc-item.active,.toc-ch.active{color:var(--accent);font-weight:700}
/* main */
main{padding:0 54px 120px;min-width:0}
.part-head{padding:74px 0 30px;border-bottom:3px solid var(--ink);margin-bottom:34px}
.part-kicker{font-family:ui-monospace,monospace;font-size:10px;letter-spacing:.24em;color:var(--accent);margin-bottom:10px}
.part-head h1{font-size:44px;line-height:1.05;margin:0 0 14px;letter-spacing:-.045em;font-weight:900}
.part-head h1 span{margin-left:14px;font-size:30px;color:var(--muted);font-weight:700}
.part-head p{margin:0;color:var(--muted);max-width:640px;font-size:14px}
.part-pre{margin:0 0 26px;color:var(--muted);font-size:13px}
.chapter{margin:0 0 46px;scroll-margin-top:20px}
.chapter-title{font-size:24px;letter-spacing:-.02em;margin:0 0 12px;font-weight:900;display:flex;align-items:center;gap:12px}
.chapter-title:after{content:"";flex:1;height:1px;background:var(--ink);opacity:.25}
.chapter-intro{color:#4a463d;font-size:14px;margin:0 0 16px}
.card{border:1px solid var(--ink);background:var(--card);margin:0 0 10px;transition:box-shadow .15s}
.card:hover{box-shadow:4px 4px 0 rgba(20,20,20,.9)}
.card-head{display:flex;align-items:center;gap:10px;padding:11px 14px;cursor:pointer;user-select:none}
.num{font-family:ui-monospace,monospace;font-size:10px;background:var(--ink);color:var(--paper);padding:3px 6px;min-width:42px;text-align:center;letter-spacing:.04em}
.num.ghost{background:transparent;color:#a8a193;border:1px solid #d8d1c0}
.card{scroll-margin-top:16px}
.card-head h3{font-size:15px;margin:0;font-weight:700;flex:1;letter-spacing:-.01em}
.fold{font-family:ui-monospace,monospace;color:var(--muted);width:14px;text-align:center}
.card-body{display:grid;grid-template-rows:1fr;transition:grid-template-rows .2s ease}
.card:not(.open) .card-body{grid-template-rows:0fr}
.card-inner{overflow:hidden;padding:0 16px}
.card.open .card-inner{padding:0 16px 14px}
.card-inner>*:first-child{margin-top:0}
.card-inner>*:last-child{margin-bottom:0}
.card-inner p{margin:.55em 0;font-size:14px}
strong{font-weight:800}
.list{margin:.5em 0;padding-left:1.25em}
.list li{margin:.22em 0;font-size:14px}
.list li.task{list-style:none;margin-left:-1.1em}
.box{font-family:ui-monospace,monospace;margin-right:.45em;color:var(--accent)}
blockquote{margin:.7em 0;padding:9px 13px;border-left:3px solid var(--accent);background:#f6efe2;font-size:13px}
blockquote p{margin:.2em 0}
.table-wrap{overflow-x:auto;margin:.8em 0}
table{border-collapse:collapse;width:100%;font-size:13px;background:#fff}
th,td{border:1px solid #cfc8b8;padding:6px 9px;text-align:left;vertical-align:top}
th{background:var(--ink);color:var(--paper);font-weight:700;font-size:12px;white-space:nowrap}
hr{border:0;border-top:1px dashed #c9c2b2;margin:1.1em 0}
.todo{background:#fdf3cf;border-bottom:1px solid var(--yellow);color:#6e5800;padding:0 .15em}
pre{background:#1c1b18;color:#f2efe8;padding:12px;overflow:auto;font-size:12px}
img{max-width:100%;height:auto;display:block;border:1px solid var(--ink);background:#fff;margin:.9em 0}
.card-inner img{margin:.7em 0}
.part{scroll-margin-top:0}
/* filter state */
.card.hide{display:none}
.chapter.folded .chapter-intro,.chapter.folded .card{display:none}
.chapter.folded.openfold .chapter-intro{display:block}
.chapter.folded.openfold .card{display:block}
.chapter.folded>.chapter-title{cursor:pointer;display:flex;align-items:center;gap:10px}
.chapter.folded>.chapter-title::after{content:"（点击展开）";font-size:12px;font-weight:400;color:var(--muted)}
.chapter.folded.openfold>.chapter-title::after{content:"（点击收起）"}
.chapter.folded.openfold>.chapter-title .fold{transform:rotate(45deg)}
.star-banner{display:flex;flex-wrap:wrap;align-items:center;gap:10px;border:1px solid var(--ink);background:var(--yellow);padding:10px 14px;margin:0 0 22px;font-size:13px;font-weight:700}
.star-banner a{color:var(--ink);text-decoration:underline;text-underline-offset:3px}
.star-banner span{font-weight:400}
.chapter.hide,.part.hide{display:none}
.empty{display:none;padding:60px 0;text-align:center;color:var(--muted);font-size:14px}
body.searching .empty.show{display:block}
/* mobile */
.menu-btn{display:none;position:fixed;left:12px;bottom:12px;z-index:30;border:1px solid var(--ink);background:var(--accent);color:#fff;font:inherit;font-weight:700;padding:9px 14px;cursor:pointer}
@media(max-width:900px){
 .wrap{grid-template-columns:1fr}
 aside{position:fixed;z-index:20;left:0;top:0;width:288px;transform:translateX(-100%);transition:transform .2s;box-shadow:6px 0 0 rgba(0,0,0,.08)}
 body.nav-open aside{transform:none}
 main{padding:0 20px 100px}
 .part-head h1{font-size:32px}
 .part-head h1 span{display:block;margin:6px 0 0;font-size:20px}
 .menu-btn{display:block}
 .card-head h3{font-size:14px}
}
/* 图片放大 */
.doc img{cursor:zoom-in}
#lb{position:fixed;inset:0;z-index:100;background:rgba(8,8,8,.94);display:none;align-items:center;justify-content:center;padding:2vh 2vw;cursor:zoom-out}
#lb.on{display:flex}
#lb img{max-width:100%;max-height:96vh;width:auto;height:auto;image-rendering:auto;box-shadow:0 0 60px rgba(0,0,0,.8)}
"""

JS = """
const q=s=>document.querySelector(s), qa=s=>[...document.querySelectorAll(s)];
qa('.card-head').forEach(h=>h.addEventListener('click',()=>{
  const c=h.parentElement; c.classList.toggle('open');
  h.querySelector('.fold').textContent=c.classList.contains('open')?'−':'+';
}));
q('#allOpen').onclick=()=>{qa('.card').forEach(c=>{c.classList.add('open');c.querySelector('.fold').textContent='−'});
  qa('.chapter.folded').forEach(c=>{c.classList.add('openfold');const f=c.querySelector('.fold');if(f)f.textContent='−'})};
q('#allClose').onclick=()=>{qa('.card').forEach(c=>{c.classList.remove('open');c.querySelector('.fold').textContent='+'})};
const search=q('#search');
search.addEventListener('input',()=>{
  const v=search.value.trim().toLowerCase();
  document.body.classList.toggle('searching',!!v);
  let hits=0;
  qa('.card').forEach(c=>{
    const ok=!v||c.textContent.toLowerCase().includes(v);
    c.classList.toggle('hide',!ok); if(ok)hits++;
  });
  qa('.chapter').forEach(ch=>{
    ch.classList.toggle('hide',!ch.querySelector('.card:not(.hide)'));
  });
  qa('.part').forEach(p=>{
    p.classList.toggle('hide',!p.querySelector('.card:not(.hide)'));
  });
  q('#hit').textContent=v?hits+' 条匹配':'';
  q('.empty').classList.toggle('show',v&&hits===0);
});
document.addEventListener('keydown',e=>{if(e.key==='/'&&document.activeElement!==search){e.preventDefault();search.focus()}});
q('.menu-btn').onclick=()=>document.body.classList.toggle('nav-open');
qa('aside a').forEach(a=>a.addEventListener('click',()=>document.body.classList.remove('nav-open')));
const obs=new IntersectionObserver(es=>{
  es.forEach(e=>{ if(e.isIntersecting){
    qa('.toc-item.active,.toc-ch.active').forEach(x=>x.classList.remove('active'));
    const link=qa('aside a').find(a=>a.getAttribute('href')==='#'+e.target.id);
    if(link)link.classList.add('active');
  }});
},{rootMargin:'-15% 0px -75% 0px'});
qa('.card,.chapter').forEach(el=>obs.observe(el));
/* 待核实章节默认收起 */
qa('.chapter.folded .chapter-title').forEach(h=>h.addEventListener('click',()=>{
  h.parentElement.classList.toggle('openfold');
  const f=h.querySelector('.fold'); if(f) f.textContent=h.parentElement.classList.contains('openfold')?'−':'+';
}));
/* 点图放大 */
const lb=q('#lb'), lbImg=lb.querySelector('img');
document.addEventListener('click',e=>{
  const img=e.target.closest('.doc img');
  if(!img) return;
  lbImg.src=img.src; lb.classList.add('on'); document.body.style.overflow='hidden';
});
const closeLb=()=>{lb.classList.remove('on'); lbImg.src=''; document.body.style.overflow=''};
lb.addEventListener('click',closeLb);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&lb.classList.contains('on'))closeLb()});
/* 意见箱 */
const sf=q('#sf');
if(sf){
  sf.addEventListener('submit',async e=>{
    e.preventDefault();
    const text=q('#sug-text').value.trim();
    const type=q('#sug-type').value;
    const contact=q('#sug-contact').value.trim();
    const msg=q('#sug-msg'); const btn=sf.querySelector('button');
    if(!text){msg.textContent='先写点什么吧。';return;}
    const endpoint="__SUGGEST_ENDPOINT__";
    const key="__WEB3FORMS_KEY__";
    if(!key){
      const body=encodeURIComponent('类型：'+type+'\\n联系方式：'+(contact||'（未填）')+'\\n页面：'+location.href+'\\n\\n'+text);
      location.href='mailto:2071928732@qq.com?subject='+encodeURIComponent('北语生存指南·意见箱')+'&body='+body;
      msg.textContent='已打开邮件客户端，点发送即可。';
      return;
    }
    btn.disabled=true;msg.textContent='发送中…';
    try{
      const r=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json','Accept':'application/json'},
        body:JSON.stringify({access_key:key,subject:"北语生存指南·意见箱",from_name:"BLCU Guide 意见箱",
          type,contact:contact||"（未填）",message:text,page:location.href,time:new Date().toISOString(),botcheck:false})});
      if(!r.ok) throw new Error('HTTP '+r.status);
      sf.reset();msg.textContent='收到了，谢谢。';
    }catch(err){msg.textContent='没发出去，可以发邮件到 2071928732@qq.com。';}
    btn.disabled=false;
  });
}
"""

SUGGEST_HTML = """<section class="suggest" id="suggest">
<h2>意见箱</h2>
<p class="sub">匿名的，不用登录。哪里写错了、过时了，或者你想加什么，都可以直接写在这里。</p>
<form id="sf">
<div class="sug-row">
<select id="sug-type"><option>我想补充内容</option><option>这里写错了</option><option>信息过时了</option><option>其他建议</option></select>
<input id="sug-contact" placeholder="联系方式（可不填，方便我回你）">
</div>
<textarea id="sug-text" placeholder="想说的话…"></textarea>
<div class="sug-foot"><button type="submit">匿名发送</button><span id="sug-msg"></span></div>
</form>
<p class="sug-note">会直接进后台，也会同步一份到作者邮箱；不会公开你的任何信息。</p>
</section>"""

HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>北语生存指南 · BLCU Survival Guide</title>
<style>__CSS__</style>
</head>
<body>
<div class="wrap">
<aside>
  <div class="brand"><img class="logo" src="__LOGO__" alt="BLCU Guide"><span class="brand-name">北语生存指南</span><small>BLCU SURVIVAL GUIDE</small></div>
  <a class="game-entry" href="#cal"><span>📅</span>校历<em>按日期自动定位</em></a>
  <a class="game-entry" href="#game"><span>🎮</span>国旗猜猜看<em>小游戏</em></a>
  <input class="search" id="search" placeholder="搜索（按 / 聚焦）">
  <div class="stat" id="hit"></div>
  <div class="filters">
    <button id="allOpen">全部展开</button>
    <button id="allClose">全部收起</button>
  </div>
  __TOC__
</aside>
<main>
  <div class="star-banner">如果这份指南对你有用，欢迎去 GitHub 点个 <a href="https://github.com/daibademeizhi/BLCU-Guide" target="_blank" rel="noopener">Star ★</a><span>顺手一个 star，是继续更新的动力。</span></div>
  <div class="empty">没有匹配的条目，换个关键词试试。</div>
  __MAIN__
  __SUGGEST__
  <footer style="margin-top:70px;border-top:1px solid var(--ink);padding-top:18px;color:var(--muted);font-size:12px">
    这是从仓库 Markdown 自动生成的预览页，内容以 <code>docs/*.md</code> 为准 · 非官方，政策以学校通知为准 · 最后更新 <span id="last-updated">__UPDATED__</span>
  </footer>
</main>
</div>
<button class="menu-btn">目录</button>
<div id="lb"><img alt="点击任意处关闭"></div>
<script>window.FG_DATA=__GAME_DATA__;</script>
<script>__GAME_JS__</script>
<script>window.CAL_DATA=__CAL_DATA__;</script>
<script>__CAL_JS__</script>
<script>__JS__</script>
</body>
</html>"""

GAME_DATA = json.dumps(_game_data(), ensure_ascii=False, separators=(",", ":"))
CAL_DATA = _calendar_json()
out = HTML.replace("__CSS__", CSS + "\n" + FEED_CSS + "\n" + GAME_CSS + "\n" + CAL_CSS).replace("__JS__", FEED_JS + "\n" + JS).replace("__TOC__", "".join(toc)) \
          .replace("__MAIN__", "".join(main)).replace("__SUGGEST__", SUGGEST_HTML).replace("__LOGO__", "data:image/png;base64,"+_logo()).replace("__SUGGEST_ENDPOINT__", SUGGEST_ENDPOINT).replace("__WEB3FORMS_KEY__", WEB3FORMS_KEY).replace("__TOTAL__", str(total)) \
          .replace("__PCT__", str(pct)).replace("__GAME_JS__", GAME_JS).replace("__GAME_DATA__", GAME_DATA) \
          .replace("__CAL_JS__", CAL_JS).replace("__CAL_DATA__", CAL_DATA).replace("__UPDATED__", TODAY)

os.makedirs(os.path.join(ROOT, "preview"), exist_ok=True)
dest = os.path.join(ROOT, "preview", "index.html")
io.open(dest, "w", encoding="utf-8", newline="\n").write(out)
# 同步一份到仓库根目录，GitHub Pages 从根路径打开就是阅读版
io.open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8", newline="\n").write(out)
print("items=%d todo_items=%d pct=%d%% bytes=%d" % (total, todo_items, pct, len(out)))
