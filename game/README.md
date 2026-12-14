# 国旗猜猜看（页面小游戏）

嵌在「北语生存指南」首页里的一个小游戏：看国旗选国家，四个选项都是真实国家，
干扰项优先取**同难度档、同地区、颜色相近**的国家。

## 文件

| 文件 | 作用 |
| --- | --- |
| `game.html` | 页面片段（开始 / 答题 / 结算三屏），构建时插在首页之后 |
| `game.css` | 样式（与站点同一套黑白黄手账风，移动端自适应） |
| `game.js` | 全部逻辑：出题、难度、计时、选项、最佳纪录 |
| `countries.json` | 题库：193 个联合国会员国，字段 `code` / `name` / `region` / `tier` |
| `fetch_flags.py` | 从 flagcdn.com 下载 193 面 SVG 到 `assets/flags/`，并给缺 `viewBox` 的旗补上 |

`build_preview.py` 会把上面三个前端文件和所有国旗以 base64 内嵌进 `preview/index.html`、
`index.html`（所以单文件预览版离线也能玩）。

## 规则

- **八题挑战**：难度档 `[1,1,1,2,2,3,3,4]`，即第 1–3 题简单、4–5 中等、6–7 困难、第 8 题最难。
- **限时模式**：60 秒，由易到难：前 20s 简单、20–40s 中等、40–50s 困难、最后 10s 最难。
  分档逻辑在 `game.js` 的 `timedTier()`（按已用时间 `60 - rem` 判断）。
- 答对 900ms、答错 1500ms 后切下一题；答错会显示正确答案并高亮。
- 最佳纪录存 `localStorage`：`blcu-flag-quiz-best-timed-v1` / `blcu-flag-quiz-best-quiz-v1`，
  只有完整打完一局（时间到 / 8 题答完）才计入。

## 重新生成

```bash
python game/fetch_flags.py   # 可选：仅当 assets/flags/ 缺失或想重新拉取素材时
python build_preview.py
cp preview/index.html 北语生存指南-预览.html
```

调整难度：改 `countries.json` 里的 `tier`（1 最简单，4 最难），或改 `game.js` 顶部的
`QUIZ_TIERS` 与 `timedTier()`。

国旗素材来源：<https://flagcdn.com/>（`assets/flags/<code>.svg`）。
