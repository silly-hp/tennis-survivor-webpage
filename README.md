# 签表幸存者

ATP / WTA 签表幸存者游戏的数据处理与静态网页生成工具。参与者每天选一场比赛的胜者——选对存活得分，选错淘汰。系统从 [live-tennis.cn](https://www.live-tennis.cn) 抓取数据，按官方规则计算积分，生成页面发布至 GitHub Pages。

---

## 功能一览

| 页面 / 能力 | 说明 |
|-------------|------|
| 首页 | 导航、赛况日历（上/本周）、赛地天气、暗色 / 场地主题 |
| 即时 / 冠军积分排名 | ATP、WTA 单巡；含选人明细、今日状态、排名升降 |
| 联合排名 | ATP+WTA 即时 / 冠军积分合计；支持积分构成图 |
| 幸存者赛历 | 分 ATP / WTA；按年份、级别筛选；点进各站得分页 |
| 各站得分页 | 冠军、单日/累计克星、最大爆冷；本站得分与选人明细 |
| 生涯统计 | 周期参赛、夺冠夺亚、连胜连败、存活率等 |
| 杀手榜 | 赛季 / 历年；点击球员看带走人数最多的三次惨案；不含年终总决赛 |
| 克星榜 | 赢球并送走选了对手的人最多的球员；点击看明细；不含年终总决赛 |
| H2H | 用户对战与汇总 |
| 实时结算 | 签表比分提前判定胜负；**第一盘内退赛 / W/O 可启用备选** |

> 冠军殿堂页（`atp_champion.html` / `wta_champion.html`）仍可生成，首页已不再入口；本站冠军见赛历得分页，生涯夺冠见生涯统计。

---

## 项目结构

```
frog_chen_web/
├── index.html
├── atp_ranking.html / wta_ranking.html
├── atp_race_ranking.html / wta_race_ranking.html
├── combined_instant_ranking.html / combined_ranking.html
├── survivor_calendar.html              # 赛历入口（选巡）
├── survivor_calendar_atp.html / _wta.html
├── events/{year}/{MS|WS}_{event_id}.html   # 各站得分
├── atp_show.html / wta_show.html       # 生涯统计
├── atpkiller.html / wtakiller.html / 2026*killer.html
├── atpnemesis.html / wtanemesis.html / 2026*nemesis.html   # 克星榜
├── combined_killer.html / combined_nemesis.html / 2026combined_*.html   # 联合榜
├── h2h_atp.html / h2h_wta.html / combined_h2h.html
│
├── data/                               # 运行时缓存（通常不提交）
│   ├── champions.csv
│   ├── h2h_records.csv
│   ├── calendar_*.json
│   ├── event_scores/                   # 各站得分缓存
│   ├── event_draws/                    # 签表对阵缓存（克星/爆冷）
│   ├── event_day_rounds/               # 选人日→轮次标签
│   ├── year_end/                       # 联合年终定稿（需提交，供即时榜保留 52 周）
│   ├── tournament_dates.json           # 各站起止日期（需提交，每日运行自动补全）
│   ├── breakdown_*.js                      # 积分构成
│   └── player_events.json              # 生涯统计缓存
│
├── src/
│   ├── main.py                         # 入口
│   ├── parser.py                       # 抓取
│   ├── build_table.py / live_ranking.py
│   ├── points_calculation.py           # 最佳 18 站
│   ├── live_settlement.py / draw_status.py   # 签表实时结算
│   ├── event_calendar.py               # 赛历 + 各站得分 + 统计条
│   ├── user_breakdown.py               # 积分构成数据
│   ├── combined_ranking.py
│   ├── home_weeks.py                   # 首页周赛况
│   ├── season.py                       # 赛季切换
│   ├── court_theme.py                  # 场地主题自动切换
│   ├── finals_settlement.py            # 年终总决赛识别与结算
│   ├── year_end.py                     # 联合年终积分：计入哪一季、保留多久
│   ├── player_stats.py / champion_stats.py / h2h.py
│   ├── site_html/                      # HTML 渲染
│   └── …
│
├── config.yaml
├── docs/feature-merge-plan.md          # 与 chen_web 功能并集说明
├── requirements.txt
└── README.md
```

---

## 快速开始

```bash
pip install -r requirements.txt
cd src
python main.py
```

默认流程：更新赛事配置 → 抓取排名/提交/得分 → **签表实时结算** → 生成首页与排名页等。

### 常用子命令

```bash
# 幸存者赛历 + 各站得分（增量抓缓存）
python main.py --calendar
python main.py --calendar-cache-only          # 只用本地缓存重生
python main.py --calendar --calendar-year 2025

# 球员生涯统计
python main.py --stats
python main.py --stats-cache-only
```

---

## 配置（`config.yaml`）

```yaml
year: 2026           # 自动切换：新赛季首站开放选人或开赛当周
theme: auto          # auto = 跟随当前赛事场地；也可固定为 hard / clay / grass
theme_now: hard      # auto 当前采用的主题，自动写入
output_dir: ".."

atp:
  event: "25014"     # null = 本周无赛事
  name: "上海"
  bye_rate: 0.25
  week_start_date: "2026-10-05"

wta:
  event: "31075"
  name: "武汉"
  bye_rate: 0.125
  week_start_date: "2026-10-12"

settlement:
  enabled: true      # 签表实时结算开关

h2h:
  csv_path: "../data/h2h_records.csv"
  update_hour: 23
```

赛季与场地主题的切换规则见下文[赛季更替](#赛季更替)。赛事 ID / 名称等可由 `write_config.py` 按日历自动发现更新。

---

## 核心逻辑摘要

### 积分（`points_calculation.py`）

WTA / ATP 均为**最佳 18 站**（大满贯与强制 1000 等槽位规则见源码）。年终总决赛为额外奖励，不占 18 站。

### 实时排名（`live_ranking.py`）

去掉去年同站积分 → 加上本站当前得分 → 重算总分排名。本站得分可经实时结算提前更新。

### 实时结算（`live_settlement.py` + `draw_status.py`）

对照签表判定当日选人：胜 / 负 / 待定 / 自杀 / 首日轮空。

**退赛与备选：**

- 从签表比分识别 `Ret.` / `W/O` 及盘分（如 `52`、`64 Ret.`）
- **第一盘未结束**即退赛（或 W/O）→ 可启用备选，按备选继续结算
- 第一盘已结束再退 → 主选算输，不启用备选

### 赛历统计条（`event_calendar.py`）

各站得分页上方：

| 指标 | 含义 |
|------|------|
| 冠军 | 得分 = 本站理论满分（大满贯 2000 等）；可无人夺冠 |
| 单日克星 | 单场「赢球并送走选了对手的人」最多 |
| 累计克星 | 各轮送走人数合计最多 |
| 最大爆冷 | 同场两边都有人选，且选得少的一方赢了；主文展示选爆冷的用户，小字为比赛与选人比 |

克星 / 爆冷依赖 `data/event_draws/` 签表对阵缓存（`--calendar` 时同步）。

### 赛季更替

换季不需要手动改配置或代码，以下内容自动更新：

| 内容 | 规则 | 代码 |
|------|------|------|
| 赛季（`year`） | 新赛季首站开放选人或开赛当周切换，以先到者为准，不按 1 月 1 日 | `season.py` |
| 场地主题（`theme: auto`） | 跟随当前级别最高的赛事；休赛周看下一站；同级别不同场地时保持不变。首页的 “2026 Hard-Court Swing” 由赛季 + 主题组成 | `court_theme.py` |
| 年终总决赛 | 按赛历类型「年终总决赛」识别，不看城市。都灵、利雅得以外的举办城市，积分记为「城市 + 年终」，与同城的常规赛事分开 | `finals_settlement.py` |
| 联合年终积分 | 结算后存入 `data/year_end/{赛季}.json`。冠军榜只计本赛季；即时榜最多保留 52 周，下一届开赛即替换 | `year_end.py` |
| 赛事起止日期 | 每日运行为已开赛但缺日期的赛事补上，不改已有记录 | `player_stats.py` |

**仍需手动处理：**

- 策略模拟页、年度报告、联合杯内容
- 新的举办城市要加入 `tournament_meta.py` 的场地名单，否则按硬地显示（日志会有提醒）

---

## 修复记录

### 2026-12：赛季更替自动化

**赛季切换**（[#1](https://github.com/silly-hp/tennis-survivor-webpage/pull/1)，12-22）

- 没有进行中的赛事时，更新配置会报错（`KeyError: 'city'`），已结束的赛事一直留在配置里
- 赛季原先在 1 月 1 日切换，会用新年份请求上一季的赛事
- 杀手榜、冠军积分标签、H2H 赛季列表写死为 2026
- 联合即时榜会提前约 10 个月丢掉 2026 年终积分
- 赛历开头的 12 月底赛事算错年份；`h2h_records.csv` 中 780 行（2025 香港、布里斯班）由 `2025-12-30` 更正为 `2024-12-30`

**场地主题**（[#2](https://github.com/silly-hp/tennis-survivor-webpage/pull/2)，12-22）

- 主题原先要手动修改，现随赛事自动切换，也可固定为 `hard` / `clay` / `grass`
- 休斯顿、布加勒斯特、帕勒莫和 2024 奥运会更正为红土

**年终总决赛**（[#3](https://github.com/silly-hp/tennis-survivor-webpage/pull/3)，12-25）

- 年终总决赛原先写死为 2026 的城市和得分文件；2027 WTA 年终改在夏洛特，积分会记错赛事
- 积分构成的年终城市、赛季和失效时间改为自动计算，不再固定为 `2027.11`；赛历不再止于 2027
- 年终周扣除的是去年的年终积分，不会误扣同城的常规赛事
- 仍有用户显示「未完赛」时不定稿，避免把不完整的结果永久保存
- 年终刚结束时，若举办城市没有同巡回赛的常规赛事，年终积分不会重复计算

---

## 数据来源

[live-tennis.cn](https://www.live-tennis.cn)：

- 排名 / 冠军积分 / 提交明细 / 本站得分
- 赛历、签表（含比分与退赛标记）

---

## 相关文档

- [`docs/feature-merge-plan.md`](docs/feature-merge-plan.md) — 与 chen_web 功能对照与实现落点
