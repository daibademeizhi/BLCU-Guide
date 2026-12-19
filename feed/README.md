# 首页校园信息板

信息板的数据在 `feed/notices.json`，语言考试速查的数据在 `feed/exams.json`，样式在 `feed/feed.css`，箭头与分类/语言筛选在 `feed/feed.js`。`build_preview.py` 会把数据静态渲染进首页，再重新生成 `preview/index.html` 与根目录 `index.html`：

```powershell
python build_preview.py
```

## 收录口径

- 只收学校官网、院系或职能部门公开发布的信息；卡片上写清来源，并直链原文。
- 每条写清**发布日期、信息类别、适用对象、能做什么**，不替学校下结论。具体办理以原文为准。
- 时效性优先：事件结束后或内容被新通知取代后，及时从 `items` 删除；需要留档的长文写进 `docs/`。
- 首页显示顺序由 `build_preview.py` 按 `published` 自动从新到旧排列，不用手动挪位置。

## 字段

| 字段 | 说明 |
| --- | --- |
| `checkedAt` | 最近一次人工核对官网的日期，`YYYY-MM-DD` |
| `id` | 稳定且唯一的英文短标识 |
| `published` | 官网发布时间，带时区的 ISO 8601（如 `2026-12-15T17:04:10+08:00`） |
| `category` | `考试` / `住宿` / `教学` / `场馆` / `餐饮` / `服务` |
| `tag` | 卡片上的短状态或关键时间 |
| `scope` | 这条信息适用于谁 |
| `title` | 标题；点「看原文」可核对完整通知 |
| `summary` | 两三句可执行摘要，不要把整篇通知抄进来 |
| `source` | 发布部门简称 |
| `url` | 官方原文链接，优先 `https://`。仅后勤旧站 `hqfw.blcu.edu.cn` 与 OK-TEST 官网 `www.oktest.org.cn` 允许 `http://`（这两个站点的 HTTPS 不可用） |

## 每周巡检（只提醒，不改内容）

页面展示的始终是**已人工核对的公开信息**。`.github/workflows/patrol-updates.yml` 每周一北京时间 10:43 运行 `scripts/patrol_updates.py`，只检查下面这些公开列表有没有新条目：

- 北语考试中心：首页、工作动态、考试日程、成绩领取；
- 中国教育考试网：CET 考试动态；
- J.TEST：考试日程、业务公告；
- OK-TEST：考试公告、报名与考试；
- 后勤服务集团：通知公告（只保留与宿舍、浴室、水暖电、洗衣、维修等生活相关的标题，其他内容直接跳过）。

巡检发现新增或标题变化时，会更新 `feed/patrol-state.json` 基线并开一个 GitHub Issue 作为**待人工确认清单**；它不会修改 `feed/notices.json` 或 `feed/exams.json`，也不会把未经核对的标题发到页面。来源页面抓取失败会写进 Issue 的来源异常部分；全部来源失败时工作流直接失败提醒。

手动运行与检查：

```powershell
pip install requests
python scripts/patrol_updates.py --report patrol-report.md
```

首次运行（或删掉 `feed/patrol-state.json` 后）只建立基线、不报告历史条目。收到 Issue 后，仍需打开官方原文核对，再人工更新 `notices.json` / `exams.json` 并运行 `python build_preview.py`。

研究生院、教务处等其他静态网页尚不在巡检范围内，继续人工核对；体育馆、食堂与商铺的实时开关/开放信息多在公众号、企业微信或需登录的服务页里，没有公开稳定数据源时仍用官方原文人工补录，不要凭群聊转述写入。

## 语言考试速查

`feed/exams.json` 按“北语考试中心设考点”收录语言类标准化考试，已对照北语本科外语专业设置，不为凑语言数量加入没有本校考点的考试。每张卡片写清语言、当前状态、下一次或已考安排、报名、考点、官方入口和核对日期。

- `checkedAt`：最近一次人工核对各考试官网的日期。
- `notes`：显示在卡片上方的收录说明（字符串数组）。
- `exams[]`：`id`、`language`、`langCode`（`en` / `ja` / `ko` / `fr`）、`abbr`、`name`、`status`、`tone`（`done` 已考/截止、`open` 可查场次、`wait` 待官宣）、`headline`、`next`、`schedule`、`registration`、`location`、`source`，以及 `links[]`（`label`、`url`）。
- 官网没有公布的日期不要“预计”；只写已官宣的日期，并明确标注“待官宣”。考试结束或新通知发布后，及时更新 `status` / `headline` / `next`。
- 不使用第三方日期估算代替官网；北语考点的项目介绍页可能较旧，只用来证明“设点”，具体安排仍以当年官方公告为准。

## 日历同步

首页校历会把信息板与考试速查里能落到某一天（或某几天）的安排，一起标到对应日期上。

- 事件写在 `data/feed_events.json`，每条用 `feed`（`notice` 或 `exam`）+ `id` 指向 `feed/notices.json` 或 `feed/exams.json` 里的原条目，再写 `date`、`end`（同一天可省略）、`title`、`kind`（`exam` 考试 / `notice` 学校通知），需要时加 `url` 指向更具体的原文。
- `build_preview.py` 构建时把 `data/calendar.json` 和 `data/feed_events.json` 合并，去重后塞进日历数据里。原条目删除或 id 改名后，对应日历事件在下次构建时自动消失；日期不在已发布校历学期范围内的，先跳过并打印提示，等新学期校历出来后自动补上。
- 改了 `notices.json` / `exams.json` 里的日期后，记得同步检查 `data/feed_events.json` 里对应事件有没有过时。
- 没有具体日期、只有“全年多场”“待官宣”“工作日领取”的考试和通知，不进日历，只留在信息板。
