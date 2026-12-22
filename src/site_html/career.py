"""生涯统计 page (atp_show / wta_show / combined_show.html): one row per user.

Columns are grouped by the period they cover: 周期 (last 52 weeks), 赛季 (this
season) and 历史 (all records). Rows ship as JSON and are drawn in the browser;
a row opens a drawer with the user's titles, runner-ups and streaks.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from site_html.assets import write_page
from site_html.common import _inner_page_shell
from site_html.header import _SECTIONS
from site_html.rank_ui import (
    _HELP,
    _LINK,
    _SEARCH,
    _STAR,
    CSS_RANK,
    JS_HIST,
    ask_modal_html,
    help_button_html,
    help_modal_html,
)

_GROUPS = {"cycle": "周期", "season": "赛季", "all": "历史"}
# DataFrame column → (key, short label, full label, group, unit). 周期冠军数 counts
# this season's titles (see build_player_stats), so the page files it under 赛季.
_COLS = {
    "周期参赛数": ("ev", "参赛", "周期参赛数", "cycle", "站"),
    "周期冠军数": ("st", "冠军", "赛季冠军数", "season", ""),
    "赛季存活率": ("sr", "存活率", "赛季存活率", "season", "%"),
    "历史冠军数": ("t", "冠军", "历史冠军数", "all", ""),
    "历史亚军数": ("ru", "亚军", "历史亚军数", "all", ""),
    "历史最佳排名": ("best", "最佳排名", "历史最佳排名", "all", "#"),
    "历史最长连胜天数": ("win", "最长连胜", "历史最长连胜天数", "all", "天"),
    "历史最长连败天数": ("lose", "最长连败", "历史最长连败天数", "all", "天"),
    "世界第一周数": ("no1", "世界第一", "世界第一周数", "all", "周"),
    "历史最高得分": ("pts", "最高得分", "历史最高得分", "all", ""),
    "历史存活率": ("rate", "存活率", "历史存活率", "all", "%"),
}
_CHEV = ('<svg class="cr-chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
         'stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>')


def _payload(df: pd.DataFrame) -> dict[str, Any]:
    """Rows as [name, [values], titles, runners, win, lose]; events are referenced by index."""
    names = [c for c in _COLS if c in df.columns]
    events: dict[tuple, int] = {}

    def ref(event: tuple) -> int:
        return events.setdefault(tuple(event), len(events))

    def number(value: Any) -> float | int:
        n = float(str(value).rstrip("%") or 0)
        return int(n) if n.is_integer() else n

    rows = []
    for record in df.to_dict("records"):
        detail = record.get("_生涯明细") or {}
        rows.append([
            str(record["用户名"]),
            [number(record[c]) for c in names],
            [ref(e) for e in detail.get("titles", [])],
            [ref(e) for e in detail.get("runners", [])],
            [[ref(e), int(days)] for e, days in detail.get("win_streak", [])],
            [ref(e) for e in detail.get("lose_streak", [])],
        ])
    cols = [dict(zip(("k", "l", "f", "g", "u"), _COLS[c])) for c in names]
    return {"cols": cols, "events": list(events), "rows": rows}


def _help_steps(tour: str, season: int) -> list[tuple[str, str, str]]:
    both = tour == "ALL"
    ev = "<span><i>{}</i><b>{}</b><em class=\"cr-lv\" data-lv=\"{}\"></em></span>".format
    last = "历史最高得分" if both else "历史最佳排名"
    groups = (
        '<div class="hp-cr-t"><span class="g"><i></i><i data-g="cycle">周期</i>'
        f'<i data-g="season">赛季 {season}</i><i data-g="all">历史</i></span>'
        "<span class=\"h\"><b>用户名</b><b>参赛</b><b>冠军</b><b>存活率</b><b>冠军</b><b>亚军</b></span>"
        "<span><b>用户A</b><i>18</i><i>2</i><i>74.1%</i><i>7</i><i>3</i></span></div>"
        '<div class="hp-cr-g"><span><b data-g="cycle">周期</b>最近 52 周</span>'
        f'<span><b data-g="season">赛季</b>{season} 赛季</span><span><b data-g="all">历史</b>全部记录</span></div>'
    )
    sort = (
        '<div class="hp-grid"><b>排名</b><b>用户名</b><b>冠军 ↓</b><b>亚军 ↕</b></div>'
        '<div class="hp-list"><span><b>1 · 用户A</b><em>7 冠 · 3 亚</em></span>'
        '<span class="hp-bump"><b>2 · 用户C</b><em>4 冠 · 2 亚</em></span><span><b>3 · 用户D</b><em>4 冠 · 1 亚</em></span></div>'
        f'<div class="hp-row hp-cr-rule"><span>历史冠军数</span>›<span>历史亚军数</span>›<span>{last}</span></div>'
    )
    find = (
        '<div class="hp-row"><span class="hp-dd">用户a, 用户d</span><span>显示 <b>2</b> / 812</span></div>'
        '<div class="hp-grid"><b>用户名</b><b>冠军</b><b>亚军</b><b>存活率</b>'
        '<span>包含…</span><span class="on">≥ 1</span><span>全部</span><span>全部</span></div>'
        '<div class="hp-menu hp-cr-menu"><b>历史冠军数</b><span>1 ~ 最大</span></div>'
    )
    links = "点“ATP 生涯 / WTA 生涯”看单个巡回赛的排名和连胜。" if both else "左侧是各项生涯数据，以及最长连胜、连败经过的赛事。"
    profile = (
        '<div class="hp-list"><span class="me"><b>用户C<em class="hp-me">我</em></b><em>4 冠 · 2 亚</em></span></div>'
        '<div class="hp-cr-p"><div><b>TITLES · 冠军</b>' + ev(season, "上海" if not both else "武汉", "1000") + ev(season - 1, "美网", "大满贯")
        + "</div><div><b>RUNNER-UP · 亚军</b>" + ev(season, "迈阿密", "1000") + "</div></div>"
    )
    follow = (
        '<div class="hp-list"><span class="me"><b>MY CAREER · 用户C</b><em>#3</em></span></div>'
        '<div class="hp-row"><span class="hp-chip gold">★ 只看关注<i class="hp-ping"></i></span><span class="hp-chip">好友 2</span></div>'
        '<div class="hp-menu hp-menu-l"><span class="hp-ck on">好友</span><span class="hp-ck">对手</span><span class="hp-blue">设为“我”</span></div>'
    )
    merged = ("联合页把两个巡回赛合在一起：次数相加，存活率 = 两边总存活天数 ÷ 两边总比赛天数，世界第一和最高得分按两边积分相加后的周榜计算。"
              if both else "")
    return [
        ("周期、赛季、历史",
         f"表头上方的分组说明每一列统计的时间范围：周期 = 最近 52 周，赛季 = {season} 赛季，历史 = 全部记录。数字为 0 时显示“—”。" + merged, groups),
        ("排名规则与排序",
         f"生涯榜先比历史冠军数，再比历史亚军数，再比{last}。点任意表头按这一列排序，再点一次反向。"
         + ("" if both else "“最佳排名”越小越靠前。"), sort),
        ("搜索与列筛选",
         "搜索框可以一次找多个人，用逗号分开。表头下方的数字列按范围筛选，例如冠军数 ≥ 1。条件叠加生效，右上角显示筛到的人数。", find),
        ("生涯明细",
         "点用户名在这一行下方展开生涯明细：冠军和亚军逐站列出，点赛事名打开那一站的战报。" + links + "手机上点卡片展开。", profile),
        ("关注与“我”",
         "点 ☆ 把用户加入关注列表或设为“我”，与排名页、冠军榜共用，只保存在本机。设了“我”之后页面顶部显示你的生涯数据；“只看关注”只留下关注的人和“我”。", follow),
    ]


def _table_head(cols: list[dict[str, str]], season: int) -> str:
    spans: list[list] = []
    for c in cols:
        if spans and spans[-1][0] == c["g"]:
            spans[-1][1] += 1
        else:
            spans.append([c["g"], 1])
    note = {"cycle": "", "season": f" {season}", "all": " · 全部记录"}
    groups = "".join(
        f'<th scope="colgroup" colspan="{n}"><span class="cr-g" data-g="{g}">{_GROUPS[g]}{note[g]}</span></th>' for g, n in spans
    )
    lead = [{"k": "rank", "l": "排名", "f": "生涯排名"}, {"k": "name", "l": "用户名", "f": "用户名"}]
    heads = "".join(
        f'<th scope="col" data-c="{c["k"]}" aria-sort="none"><button type="button" data-act="sort" data-v="{c["k"]}" '
        f'aria-label="按{c["f"]}排序">{c["l"]}<span aria-hidden="true">↕</span></button></th>'
        for c in lead + cols
    )

    def flt(c: dict[str, str]) -> str:
        return (f'<button type="button" class="cr-fbtn" data-act="flt" data-v="{c["k"]}" aria-haspopup="dialog" '
                f'aria-expanded="false" aria-label="筛选{c["f"]}"><span>全部</span>{_CHEV}</button>')

    filters = (f"<th>{flt(lead[0])}</th>"
               '<th><input type="search" class="cr-fq" data-q autocomplete="off" aria-label="筛选用户名，多个用逗号分隔" placeholder="包含…"></th>'
               + "".join(f"<th>{flt(c)}</th>" for c in cols))
    return (f'<tr class="cr-gr"><td colspan="2"></td>{groups}</tr><tr class="cr-th">{heads}</tr>'
            f'<tr class="cr-fr">{filters}</tr>')


def render_career_page(
    df: pd.DataFrame,
    tour: str,
    *,
    season: int,
    updated: str,
    output_path: str | Path,
) -> str:
    """Write one 生涯统计 page.

    ``df`` comes from ``build_player_stats`` / ``build_combined_player_stats``
    (already in rank order); ``tour`` is "ATP", "WTA" or "ALL" (联合).
    """
    tour = tour.upper()
    both = tour == "ALL"
    label = "ATP + WTA" if both else tour
    title = "联合生涯统计" if both else f"{tour} 生涯统计"
    data = _payload(df)
    data |= {
        "tour": tour,
        "season": season,
        "h2h": _SECTIONS["h2h"][1][tour],
        "pages": {t: _SECTIONS["career"][1][t] for t in ("ATP", "WTA")},
    }
    # "</" must not end the <script> block early
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    cols = data["cols"]
    sorts = "".join(
        f'<option value="{c["k"]}">{c["f"]}</option>' for c in [{"k": "rank", "f": "生涯排名"}, *cols]
    )
    rule = "再比历史最高得分" if both else "再比历史最佳排名"
    merged = ('<span>次数 = ATP + WTA，存活率按两边总天数计算；最佳排名、最长连胜 / 连败只在 ATP、WTA 页显示</span>'
              if both else "")
    colgroup = '<col class="c-rank"><col class="c-name">' + "<col>" * len(cols)

    main = f"""\
  <section class="rk-card cr-me" id="crMe" aria-label="我的生涯"></section>
  <section class="rk-card cr-list" id="watch" aria-label="生涯榜">
    <div class="rk-share" id="crShareIn" hidden></div>
    <div class="cr-bar">
      <div class="cr-ttl"><span class="rk-eye">Leaderboard</span><h2>{"联合生涯榜" if both else "生涯榜"}</h2></div>
      <label class="cr-q">{_SEARCH}<input type="search" id="crQ" data-q autocomplete="off" aria-label="搜索用户名，多个用逗号分隔" placeholder="搜索用户名，可多个"></label>
      <button type="button" class="cr-fol" id="crFol" data-act="fol" aria-pressed="false">{_STAR}只看关注</button>
      <label class="cr-sort"><span>排序</span><select id="crSort" aria-label="排序方式">{sorts}</select>{_CHEV}</label>
      <span class="cr-acts"><button type="button" class="rk-btn-text cr-reset" data-act="reset" hidden>清除筛选</button>
        <button type="button" class="rk-btn-text cr-share" data-act="share">{_LINK}<span id="crShareLbl" aria-live="polite">复制分享链接</span></button>
        <span class="cr-count" aria-live="polite">显示 <b id="crShown">0</b> / {len(df)}</span></span>
    </div>
    <div class="cr-lists" id="crLists" hidden></div>
    <p class="cr-rule"><span>排名：先比历史冠军数，再比历史亚军数，{rule}</span><span><b>周期</b> 最近 52 周 · <b>赛季</b> {season} 赛季 · <b>历史</b> 全部记录</span>{merged}</p>
    <div class="cr-wrap"><table class="cr-table" data-n="{len(cols)}"><colgroup>{colgroup}</colgroup>
      <thead>{_table_head(cols, season)}</thead><tbody id="crRows"></tbody></table></div>
    <div class="cr-cards" id="crCards"></div>
    <div class="cr-none" id="crNone" role="status" hidden></div>
    <div class="cr-foot"><span class="cr-tip">点表头排序 · 表头下方按列筛选 · 点用户名展开生涯明细</span><button type="button" class="rk-btn rk-btn-sm" data-act="more" id="crMore" hidden></button></div>
  </section>"""
    if df.empty:
        main = '  <div class="cr-hint"><b>生涯榜</b>还没有完赛的赛事，第一站结束后这里显示排名</div>'
    body = f"""\
<div class="rk cr" id="cr" data-tour="{tour}">
  <script type="application/json" id="crData">{blob}</script>
{main}
  <div class="rk-pop rk-picker" id="rkPicker" role="dialog" aria-label="加入哪个列表" hidden></div>
  {ask_modal_html()}
  {help_modal_html(title, steps=_help_steps(tour, season))}
</div>"""
    tip = f'<span class="cr-hd-tip">点击【<span role="img" aria-label="使用说明图标">{_HELP}</span>】查看页面介绍</span>'
    html_str = _inner_page_shell(
        page_title=title,
        title=title,
        tour="",
        eyebrow=f"Career Stats · {label}",
        updated=updated,
        extra_tags=None,
        body_content=body,
        css_assets=[("rank.css", CSS_RANK), ("career.css", CSS_CAREER)],
        defer_js=[("hist.js", JS_HIST)],
        late_js=JS_CAREER.replace("__STAR__", _STAR).replace("__CHEV__", _CHEV),
        late_asset="career.js",
        title_extra=help_button_html() + tip,
        page=str(output_path),
    )
    write_page(output_path, html_str)
    return html_str


CSS_CAREER = """\
body:has(.cr) .page-header{--tour:var(--secondary);}
body:has(.cr[data-tour="WTA"]) .page-header{--tour:var(--primary);}
body:has(.cr[data-tour="ALL"]) .page-header{--tour:#1c3f94;}
body.dark:has(.cr[data-tour="ALL"]) .page-header{--tour:#8fb0ff;}
.page-eye{font-size:11px;font-weight:700;letter-spacing:.24em;margin-bottom:6px;color:color-mix(in srgb,var(--tour) 68%,var(--ink));}
.page-title .ttag:empty{display:none;}
.page-title .rk-help-btn{width:44px;height:44px;}
.cr-hd-tip{flex-basis:100%;margin-top:-6px;font-family:"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;font-size:13px;
    font-weight:400;color:var(--muted);display:inline-flex;align-items:center;}
.cr-hd-tip span{display:inline-flex;color:#1c3f94;}
.cr-hd-tip svg{width:14px;height:14px;}
body.dark .cr-hd-tip span{color:#8fb0ff;}

.cr,.rk-modal,.rk-picker{--mono:'Space Mono',monospace;--serif:"Songti SC","STSong",serif;--on-me:#fff;}
.cr{gap:20px;color:var(--ink);}
body.dark .cr,body.dark .rk-modal,body.dark .rk-picker{--on-me:#06142a;}
.cr[data-tour="ALL"]{--tour:var(--me);}
.cr [hidden]{display:none !important;}
.cr .rk-eye{letter-spacing:.14em;}
.cr .rk-btn-pri,.rk-picker .rk-btn-pri{color:var(--on-me);}
.rk-picker .rk-pop-eye{text-transform:none;}
.cr-chev{flex-shrink:0;transition:transform .2s ease-out;}
[aria-expanded="true"]>.cr-chev{transform:rotate(180deg);}
.cr .cr-link{display:inline-flex;align-items:center;gap:4px;min-height:44px;padding:0 6px;border:0;background:transparent;color:var(--me);
    font-size:13px;font-weight:700;white-space:nowrap;text-decoration:none;}
.cr .cr-link:hover{text-decoration:underline;text-underline-offset:3px;}
.cr .cr-link.q{color:var(--muted);font-weight:400;}
.cr .cr-link.q svg{transform:rotate(180deg);}
.cr-u{font-family:"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;font-size:11px;font-weight:400;color:var(--muted);}
.cr-0{color:var(--muted);}

/* 我 */
.cr-me{border-top:3px solid var(--me);padding:16px 20px;transition:transform .2s ease-out,box-shadow .2s ease-out;}
.cr-me .rk-eye{color:var(--me);}
.cr-me-on{display:grid;grid-template-columns:minmax(140px,220px) repeat(var(--n),minmax(0,1fr)) auto;gap:16px;align-items:center;}
.cr-me-who{display:flex;flex-direction:column;gap:4px;min-width:0;}
.cr-me-who>span:last-child{display:flex;align-items:center;gap:8px;min-width:0;}
.cr-me-who b{font-family:var(--serif);font-size:17px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.cr-me .rk-mebadge{flex-shrink:0;}
.cr-stat{display:flex;flex-direction:column;gap:2px;min-width:0;font-size:12px;color:var(--muted);}
.cr-stat b{font-family:var(--mono);font-size:24px;line-height:1.15;color:var(--ink);white-space:nowrap;}
.cr-stat .cr-u{font-size:13px;}
.cr-stat b.cr-0{color:var(--muted);}
.cr-me-act{display:flex;flex-direction:column;align-items:flex-end;}
.cr-me-act button{gap:0;}
.cr-me-act .rk-btn-text{min-height:32px;font-size:12px;}
.cr-me.set{border-top-width:1px;padding:8px 16px;}
.cr-me-set{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px;font-size:13px;color:var(--muted);}
.cr-me-set .rk-me-row{flex:1 1 260px;max-width:460px;margin-left:auto;}
.cr-me-set .rk-input{border-radius:999px;min-height:44px;}
@media(hover:hover){.cr-me:hover{transform:translateY(-2px);box-shadow:0 6px 18px rgba(5,20,32,.08);}}

/* toolbar */
.cr-list{min-width:0;}
.cr-bar{display:flex;flex-wrap:wrap;align-items:center;gap:10px 12px;padding:12px 20px 10px;}
.cr-ttl{display:flex;flex-direction:column;margin-right:8px;}
.cr-ttl h2{margin:0;font-family:var(--serif);font-size:15px;line-height:1.4;}
.cr-q{display:flex;align-items:center;gap:8px;width:260px;min-height:44px;padding:0 14px;border:1px solid var(--border);border-radius:999px;color:var(--muted);}
.cr-q:focus-within{border-color:var(--me);}
.cr-q svg{flex-shrink:0;}
.cr-q input{flex:1;min-width:0;border:0;outline:0;background:transparent;color:var(--ink);font:inherit;font-size:13px;-webkit-appearance:none;appearance:none;}
.cr .cr-q input:focus-visible{outline:0;}
.cr :is(.cr-q input,.cr-fq)::placeholder{color:var(--muted);}
.cr-fol{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:44px;padding:0 14px;border-radius:999px;border:1px solid var(--border);
    background:var(--surface);color:var(--muted);font-size:13px;font-weight:700;white-space:nowrap;}
.cr-fol svg{fill:none;stroke:var(--star);}
.cr-fol[aria-pressed="true"]{border-color:var(--star);background:var(--star-dim);color:var(--ink);}
.cr-fol[aria-pressed="true"] svg{fill:var(--star);}
.cr-sort{display:none;}
.cr-acts{margin-left:auto;display:flex;align-items:center;gap:12px;}
.cr-acts .rk-btn-text{display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:0 6px;font-size:13px;color:var(--me);}
.cr-count{font-size:13px;color:var(--muted);white-space:nowrap;}
.cr-count b{font-family:var(--mono);color:var(--ink);}
.cr-lists{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:0 20px 10px;}
.cr-lists .rk-tab{min-height:36px;font-size:13px;}
.cr-lists .rk-btn-text{min-height:36px;font-size:13px;}
.cr-lists .rk-input{min-height:36px;width:150px;}
.cr-lists form{display:inline-flex;align-items:center;gap:6px;}
.cr-lists .bad{color:var(--bad);}
.cr-rule{display:flex;flex-wrap:wrap;gap:2px 16px;margin:0;padding:0 20px 10px;font-size:12px;line-height:1.6;color:var(--muted);}
.cr-rule b{color:var(--ink2);}

/* table */
.cr-table{width:100%;table-layout:fixed;border-collapse:separate;border-spacing:0;font-size:14px;}
.cr-table .c-rank{width:76px;}
.cr-table .c-name{width:auto;}
.cr-table col:not([class]){width:80px;}
.cr-table[data-n="8"] col:not([class]){width:100px;}
.cr-table th,.cr-table td{padding:0 3px;border:0;font-weight:400;text-align:right;vertical-align:middle;white-space:nowrap;}
.cr-table tr>:first-child{padding-left:20px;text-align:left;}
.cr-table tr>:nth-child(2):not(th[colspan]){text-align:left;}
.cr-table tr>:last-child{padding-right:20px;}
.cr-table thead :is(th,td){position:sticky;z-index:5;}
:is(.cr-gr,.cr-th){background:var(--th-bg);}
.cr-fr{background:var(--filter-bg);}
:is(.cr-gr,.cr-th)>:is(th,td){box-shadow:0 0 0 .5px var(--th-bg);}   /* covers hairline gaps between sticky cells */
.cr-gr :is(th,td){top:0;height:32px;background:var(--th-bg);vertical-align:bottom !important;}
.cr-g{display:block;padding-top:4px;border-top:2px solid var(--g);color:var(--g);font-family:var(--mono);font-size:11px;font-weight:700;letter-spacing:.12em;text-align:left;overflow:hidden;}
[data-g="cycle"]{--g:color-mix(in srgb,var(--primary) 62%,#fff);}
[data-g="season"]{--g:color-mix(in srgb,var(--primary) 28%,#fff);}
[data-g="all"]{--g:color-mix(in srgb,var(--secondary) 55%,#fff);}
.cr-th th{top:32px;height:44px;background:var(--th-bg);}
.cr-th button{display:inline-flex;align-items:center;gap:3px;min-height:44px;padding:0;border:0;background:transparent;color:rgba(255,255,255,.74);font-size:12px;font-weight:700;white-space:nowrap;}
.cr-th button:hover,.cr-th th:is([aria-sort="ascending"],[aria-sort="descending"]) button{color:#fff;}
.cr-fr th{top:76px;height:46px;background:var(--filter-bg);border-bottom:1px solid var(--border2);}
.cr-fbtn,.cr-fq{width:100%;min-height:34px;padding:0 6px;border:1px solid var(--border);border-radius:8px;background:var(--surface);color:var(--muted);font:inherit;font-size:12px;}
.cr-fbtn{display:flex;align-items:center;justify-content:space-between;gap:2px;}
.cr-fbtn span{min-width:0;overflow:hidden;text-overflow:ellipsis;}
.cr-fbtn svg{width:12px;height:12px;}
.cr-fbtn:hover,.cr-fbtn[aria-expanded="true"],.cr-fq:focus{border-color:var(--me);}
.cr-fbtn.on,.cr-fq.on{border-color:var(--me);background:linear-gradient(var(--me-dim),var(--me-dim)) var(--surface);color:var(--me);font-weight:700;}
.cr-fq{padding:0 10px;color:var(--ink);-webkit-appearance:none;appearance:none;}
.cr-row{cursor:pointer;}
.cr-row td{height:52px;border-top:1px solid var(--border2);font-family:var(--mono);background:var(--surface);}
.cr-table tbody tr:first-child td{border-top:0;}
.cr-row:hover td{background:linear-gradient(var(--row-hover),var(--row-hover)) var(--surface);}
.cr-row:is(.mine,.open) td{background:linear-gradient(var(--me-dim),var(--me-dim)) var(--surface);}
.cr-row:is(.mine,.open) td:first-child{box-shadow:inset 3px 0 0 var(--me);}
.cr-row td.b{font-weight:700;}
.cr-rk{font-family:var(--mono);font-weight:700;color:var(--muted);}
.cr-rk[data-r="1"]{color:var(--rank1);}.cr-rk[data-r="2"]{color:var(--rank2);}.cr-rk[data-r="3"]{color:var(--rank3);}
.cr-who{display:flex;align-items:center;gap:4px;min-width:0;font-family:"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;}
.cr-who :is(.rk-mebadge,.rk-star){flex-shrink:0;}
.cr .rk-star{width:44px;height:44px;margin:0 0 0 -12px;}
.cr-nm{display:inline-flex;align-items:center;gap:6px;min-width:0;min-height:44px;padding:0 4px;border:0;background:transparent;color:var(--ink);font-size:14px;font-weight:700;}
.cr-nm span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.cr-nm svg{color:var(--muted);}
.cr-who .rk-tags{min-width:0;overflow:hidden;text-overflow:ellipsis;}

/* drawer */
.cr-table .cr-drw-r>td{padding:0 20px 14px;text-align:left;white-space:normal;background:var(--surface);}
.cr-drw{border:1px solid var(--me-rim);border-top:0;border-radius:0 0 12px 12px;background:var(--surface);box-shadow:inset 3px 0 0 var(--me),0 10px 24px rgba(5,20,32,.10);}
body.dark .cr-drw{box-shadow:inset 3px 0 0 var(--me),0 10px 24px rgba(0,0,0,.4);}
.cr-in{animation:crDrw .24s cubic-bezier(.22,.68,0,1) both;}
@keyframes crDrw{from{opacity:0;transform:translateY(-8px)}to{opacity:1;transform:none}}
.cr-drw-h{display:flex;align-items:center;gap:12px;padding:12px 16px 8px 20px;}
.cr-drw-h>div{display:flex;flex-direction:column;gap:4px;min-width:0;}
.cr-drw-h .rk-eye{color:var(--me);}
.cr-drw-h>div>span:last-child{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;font-size:13px;color:var(--muted);}
.cr-drw-h b{font-family:var(--serif);font-size:17px;color:var(--ink);}
.cr-drw-h b.n{font-family:var(--mono);font-size:13px;}
.cr-drw-h>span{margin-left:auto;display:flex;flex-shrink:0;}
.cr-tot{padding:2px 9px;border-radius:999px;font-size:12px;font-weight:700;background:var(--surface2);color:var(--ink2);}
.cr-tot.t{background:var(--star-dim);color:color-mix(in srgb,var(--star) 55%,var(--ink));}
.cr-3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;padding:0 16px 16px 20px;}
.cr-3.none{grid-template-columns:repeat(2,minmax(0,1fr));}
.cr-3>div{display:flex;flex-direction:column;gap:8px;min-width:0;}
.cr-tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;}
.cr-tiles span:not(.cr-u){display:flex;flex-direction:column;gap:2px;min-width:0;padding:8px 12px;border-radius:10px;background:var(--surface2);font-size:12px;color:var(--muted);}
.cr-tiles b{font-family:var(--mono);font-size:17px;color:var(--ink);white-space:nowrap;}
.cr-tiles b.cr-0{color:var(--muted);}
.cr-tiles .cr-u{font-size:12px;}
.cr-stk{display:flex;flex-direction:column;gap:8px;font-size:13px;line-height:1.6;color:var(--ink2);}
.cr-stk span{display:flex;flex-direction:column;}
.cr-stk b.w{color:var(--ok);}.cr-stk b.l{color:var(--bad);}
.cr-evs{list-style:none;margin:0;padding:0;}
.cr-evs li{display:flex;align-items:center;gap:8px;min-height:44px;border-bottom:1px solid var(--border2);font-size:14px;}
.cr-evs li:last-child{border-bottom:0;}
.cr-evs i{flex-shrink:0;width:36px;font-family:var(--mono);font-size:12px;font-style:normal;color:var(--muted);}
.cr-evs a{display:inline-flex;align-items:center;gap:4px;min-width:0;min-height:44px;font-weight:700;color:var(--me);text-decoration:none;}
.cr-evs a:hover{text-decoration:underline;text-underline-offset:3px;}
.cr-lv{flex-shrink:0;margin-left:auto;padding:2px 9px;border-radius:999px;font-size:12px;font-style:normal;font-weight:700;white-space:nowrap;
    border:1px solid var(--border);background:var(--surface2);color:var(--ink2);}
.cr-lv::after{content:attr(data-lv);}
.cr-lv[data-lv="大满贯"]{background:var(--th-bg);border-color:var(--th-bg);color:#fff;}
body.dark .cr-lv[data-lv="大满贯"]{border-color:var(--border);}
.cr-lv[data-lv="年终总决赛"]{background:var(--star-dim);border-color:var(--star-rim);color:var(--ink);}
.cr-lv[data-lv="1000"]{background:var(--primary-dim);border-color:var(--primary-rim);color:var(--primary-dark);}
.cr-lv[data-lv="奥运会"]{background:var(--surface);border-color:var(--me-rim);color:var(--me);}
.cr-lv[data-lv="250"]{background:var(--surface);color:var(--muted);font-weight:500;}
.cr-tt{flex-shrink:0;width:36px;padding:1px 0;border-radius:4px;font-family:var(--mono);font-size:11px;font-weight:700;text-align:center;background:var(--primary-dim);color:var(--primary-dark);}
.cr-tt::after{content:attr(data-t);}
.cr-tt[data-t="ATP"]{background:var(--secondary-dim);color:color-mix(in srgb,var(--secondary) 62%,var(--ink));}
.cr-nil{display:flex;align-items:center;min-height:40px;font-size:13px;color:var(--muted);}

.cr-note{margin:0;font-size:12px;line-height:1.6;color:var(--muted);}
.cr-drw .cr-note{padding:8px 20px;border-top:1px solid var(--border2);}

/* hints and footer */
.cr-none{display:flex;flex-wrap:wrap;align-items:center;gap:0 6px;padding:4px 20px;border-top:1px solid var(--border2);font-size:13px;color:var(--muted);}
.cr-none svg{fill:none;stroke:var(--star);}
.cr-hint{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;min-height:52px;padding:8px 16px;border:1px dashed color-mix(in srgb,var(--ink) 22%,transparent);border-radius:12px;font-size:13px;color:var(--muted);}
.cr-hint b{color:var(--ink2);}
.cr-foot{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:48px;padding:4px 20px;border-top:1px solid var(--border2);border-radius:0 0 12px 12px;background:var(--surface2);font-size:12px;color:var(--muted);}
.cr-foot .rk-btn{min-height:40px;}
.cr-cards{display:none;}

/* column range popover */
.rk-picker.cr-fpop{position:fixed;width:236px;gap:8px;z-index:70;}
.cr-fpop .cr-rg{display:flex;align-items:center;gap:8px;padding:0 4px;color:var(--muted);}
.cr-fpop .cr-rg input{flex:1;width:0;padding:0 8px;font-family:var(--mono);}
.cr-fpop .rk-btn{min-height:40px;}

/* 使用说明 previews */
.hp-cr-t{border-radius:10px;overflow:hidden;background:var(--surface);}
.hp-cr-t>span{display:grid;grid-template-columns:1.3fr repeat(5,minmax(0,1fr));gap:6px;align-items:center;min-height:34px;padding:0 12px;font-size:12px;}
.hp-cr-t :is(.g,.h){background:var(--th-bg);color:#fff;}
.hp-cr-t .g{min-height:28px;align-items:end;}
.hp-cr-t i{font-style:normal;font-family:'Space Mono',monospace;}
.hp-cr-t i[data-g]{padding-top:3px;border-top:2px solid var(--g);color:var(--g);font-size:11px;font-weight:700;white-space:nowrap;}
.hp-cr-t i[data-g="season"],.hp-cr-t i[data-g="all"]{grid-column:span 2;}
.hp-cr-g{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;animation:rkRise .4s ease-out both;}
.hp-cr-g span{display:flex;flex-direction:column;padding:8px 10px;border-radius:8px;background:var(--surface);font-size:12px;color:var(--muted);}
.hp-cr-g b{font-size:13px;color:var(--ink);}
.hp-cr-rule{color:var(--muted);font-size:12px;}
.hp-cr-rule span{padding:2px 9px;border-radius:999px;border:1px solid var(--border);background:var(--surface);}
.hp-cr-menu{left:26%;top:138px;}
.hp-cr-p{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;padding:10px 12px;border-radius:0 0 10px 10px;background:var(--surface);box-shadow:inset 3px 0 0 var(--me);animation:hpMenu 2.4s ease-in-out infinite alternate;}
.hp-cr-p>div{display:flex;flex-direction:column;gap:4px;min-width:0;}
.hp-cr-p>div>b{font-family:'Space Mono',monospace;font-size:11px;color:var(--muted);}
.hp-cr-p span{display:flex;align-items:center;gap:8px;min-height:30px;}
.hp-cr-p i{font-style:normal;font-family:'Space Mono',monospace;font-size:12px;color:var(--muted);}
.hp-cr-p span b{color:var(--me);}
.hp-list .hp-me{margin-left:6px;}

/* 721–1199px: the table scrolls inside the card with 排名 + 用户名 frozen */
@media(min-width:721px) and (max-width:1199px){
    .cr-wrap{overflow:auto;max-height:calc(100vh - 96px);overscroll-behavior:contain;container-type:inline-size;}
    .cr-table{width:max-content;min-width:100%;}
    .cr-table .c-name{width:220px;}
    .cr-table :is(.cr-gr,.cr-th,.cr-fr,.cr-row)>:first-child{position:sticky;left:0;z-index:2;}
    .cr-table :is(.cr-th,.cr-fr,.cr-row)>:nth-child(2){position:sticky;left:76px;z-index:2;box-shadow:6px 0 8px -6px rgba(5,20,32,.22);}
    .cr-table thead :is(.cr-gr,.cr-th,.cr-fr)>:first-child,.cr-table thead :is(.cr-th,.cr-fr)>:nth-child(2){z-index:7;}
    .cr-drw{position:sticky;left:20px;width:calc(100cqw - 40px);}
    .cr-me-on{gap:12px;}
    .cr-stat b{font-size:20px;}
}
@media(max-width:720px){
    .page-eye{font-size:13px;letter-spacing:.14em;margin-bottom:4px;}
    .page-title{font-size:26px;gap:8px;}
    .page-header{padding-left:14px;margin-bottom:16px;}
    .cr{gap:14px;}
    .cr-me{padding:10px 14px 12px;}
    .cr-me-on{grid-template-columns:repeat(4,minmax(0,1fr));gap:6px 8px;}
    .cr-me-who{grid-column:1/-1;grid-row:1;flex-direction:row;align-items:center;gap:8px;min-height:44px;padding-right:118px;}
    .cr-me-who b{font-family:inherit;font-size:15px;}
    .cr-stat b{font-size:20px;}
    .cr-stat.wide{display:none;}
    .cr-me-act{grid-column:1/-1;grid-row:1;justify-self:end;flex-direction:row-reverse;align-items:center;}
    .cr-me-act .rk-btn,.cr-me-act .rk-btn-text{min-height:44px;padding:0 6px;font-size:13px;}
    .cr-me-act .rk-btn{border:0;background:transparent;color:var(--me);}
    .cr-w{display:none;}
    .cr-me.set{padding:10px 14px;}
    .cr-me-set .rk-me-row{flex-basis:100%;max-width:none;margin:0;}
    .cr-me-set .rk-input{font-size:16px;}
    .cr-list{border:0;background:transparent;display:flex;flex-direction:column;gap:10px;}
    .cr-bar{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;padding:10px 12px;border:1px solid var(--border);border-radius:12px;background:var(--surface);}
    .cr-ttl{display:none;}
    .cr-q{grid-column:1/-1;width:auto;}
    .cr-q input{font-size:16px;}
    .cr-fol,.cr-sort{font-size:14px;}
    .cr-sort{position:relative;display:flex;align-items:center;gap:6px;min-width:0;min-height:44px;padding:0 14px;border:1px solid var(--border);border-radius:999px;color:var(--muted);}
    .cr-sort span{flex-shrink:0;}
    .cr-sort select{flex:1;min-width:0;min-height:42px;border:0;outline:0;background:transparent;color:var(--ink);font:inherit;font-size:14px;font-weight:700;-webkit-appearance:none;appearance:none;text-overflow:ellipsis;}
    .cr-sort select option{color:#051420;background:#fff;}
    .cr-sort:focus-within{border-color:var(--me);}
    .cr-acts{grid-column:1/-1;margin:0;justify-content:space-between;gap:8px;}
    .cr-acts .rk-btn-text{padding:0;}
    .cr-count{order:-1;font-size:12px;}
    .cr-lists{flex-wrap:nowrap;overflow-x:auto;margin:0 -12px;padding:0 12px;scrollbar-width:none;}
    .cr-lists>*{flex-shrink:0;}
    .cr-lists :is(.rk-tab,.rk-btn,.rk-btn-text,.rk-input){min-height:44px;}
    .cr-lists .rk-input{font-size:16px;}
    .cr .rk-share{border:1px solid var(--me-rim);border-radius:12px;}
    .cr-rule{padding:0 2px;}
    .cr-wrap,.cr-tip{display:none;}
    .cr-cards{display:flex;flex-direction:column;gap:8px;}
    .cr-card{overflow:hidden;}
    .cr-card.mine{border-color:var(--me-rim);background:linear-gradient(var(--me-dim),var(--me-dim)) var(--surface);box-shadow:inset 3px 0 0 var(--me);}
    .cr-card.open{border-color:var(--me-rim);}
    .cr-card-m{display:flex;align-items:center;gap:4px;padding:4px 0 4px 12px;}
    .cr-card-m .cr-rk{min-width:26px;font-size:14px;}
    .cr .cr-card-m .rk-star{margin:0;}
    .cr-card-b{flex:1;min-width:0;display:flex;align-items:center;gap:8px;min-height:56px;padding:0;border:0;background:transparent;color:var(--ink);text-align:left;}
    .cr-card-b>.n{flex:1;min-width:0;display:flex;flex-direction:column;gap:3px;font-size:13px;color:var(--muted);}
    .cr-card-b .cr-who b{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:16px;color:var(--ink);}
    .cr-card-b .cr-who .rk-tags{flex-shrink:1;}
    .cr-card-b>.v{display:flex;flex-direction:column;align-items:flex-end;font-size:11px;color:var(--muted);}
    .cr-card-b>.v b{font-family:var(--mono);font-size:17px;color:var(--ink);}
    .cr-card-b>svg{color:var(--muted);}
    .cr-more{display:flex;flex-direction:column;gap:12px;padding:12px 14px 6px;border-top:1px solid var(--border2);background:var(--surface2);}
    .cr-more>div{display:flex;flex-direction:column;gap:6px;}
    .cr-more .cr-tiles{grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;}
    .cr-more .cr-tiles span:not(.cr-u){padding:6px 8px;border-radius:8px;background:var(--surface);font-size:11px;}
    .cr-more .cr-tiles b{font-size:15px;}
    .cr-more .cr-tiles .cr-u{font-size:11px;}
    .cr .cr-more .rk-eye{font-size:12px;letter-spacing:.12em;}
    .cr-more .cr-lks{flex-direction:row;gap:12px;}
    .cr-more .cr-link{padding:0;}
    .cr-none{border:1px solid var(--border);border-radius:12px;background:var(--surface);padding:4px 14px;}
    .cr-foot{padding:0;border:0;background:transparent;}
    .cr-foot:not(:has(#crMore:not([hidden]))){display:none;}
    .cr-foot .rk-btn{flex:1;min-height:44px;font-size:14px;}
    .rk-picker.cr-low{position:fixed;inset:auto 0 0 0;z-index:9000;width:auto;max-height:80dvh;overflow-y:auto;padding:12px 12px calc(12px + env(safe-area-inset-bottom));border-radius:16px 16px 0 0;
        box-shadow:0 0 0 100vmax rgba(5,20,32,.45);animation:crSheet .24s cubic-bezier(.22,.68,0,1) both;}
    .rk-picker.cr-low :is(.rk-opt,.rk-pick-act){min-height:48px;}
    .rk-picker.cr-low .rk-input{font-size:16px;min-height:44px;}
    .rk-picker.cr-low .rk-btn{min-height:44px;}
    .hp-cr-t>span{padding:0 8px;gap:4px;font-size:11px;}
    .hp-cr-p{gap:8px;padding:8px 10px;}
    .hp-cr-p span{gap:5px;}
}
@keyframes crSheet{from{transform:translateY(40px);opacity:0}to{transform:none;opacity:1}}
@media(prefers-reduced-motion:reduce){.rk-picker{animation:none !important;}.cr-me:hover{transform:none;}}
"""

JS_CAREER = r"""
(function(){
function ready(fn){ if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',fn); else fn(); }
ready(function(){
  const root=document.getElementById('cr'); if(!root) return;
  const $=id=>document.getElementById(id);
  const KEY='ts.watch.v1', HELP_KEY='ts.help.career.v1', STEP=50;
  const phone=window.matchMedia('(max-width:720px)');
  const still=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const STAR='__STAR__', CHEV='__CHEV__';
  const GO='<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M7 17L17 7M9 7h8v8"/></svg>';
  const NEXT='<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';

  // ── dialogs: focus trap, Esc, backdrop (使用说明 and the delete confirm) ──
  const onClose={}; let from=null;
  function openModal(m){ from=document.activeElement; m.hidden=false; document.body.style.overflow='hidden'; m.querySelector('.rk-dlg').focus(); }
  function closeModal(m){ if(m.hidden) return; m.hidden=true; document.body.style.overflow=''; if(onClose[m.id]) onClose[m.id]();
    if(from&&from.isConnected&&from!==document.body) from.focus({preventScroll:true}); }
  root.querySelectorAll('.rk-modal').forEach(m=>{
    m.dataset.tour=root.dataset.tour; document.body.appendChild(m);
    m.addEventListener('click',e=>{ if(e.target===m||e.target.closest('[data-close]')) closeModal(m); });
    m.addEventListener('keydown',e=>{
      if(e.key==='Escape'){ e.stopPropagation(); closeModal(m); return; }
      if(e.key!=='Tab') return;
      const f=[...m.querySelectorAll('button:not([disabled])')].filter(x=>x.offsetParent!==null), a=f[0], z=f[f.length-1], d=document.activeElement;
      if(e.shiftKey&&(d===a||!f.includes(d))){ e.preventDefault(); z.focus(); }
      else if(!e.shiftKey&&d===z){ e.preventDefault(); a.focus(); }
    });
  });

  // ── 使用说明 (auto-advancing steps, opens once on the first visit) ──
  const help=$('rkHelp');
  (function(){
    const btn=$('rkHelpBtn'), dlg=help.querySelector('.rk-dlg'), steps=[...help.querySelectorAll('.hp-step')], bars=[...help.querySelectorAll('.hp-bar')];
    const seenIt=()=>{ try{ localStorage.setItem(HELP_KEY,'1'); }catch(e){} };
    let step=0, timer=0, left=5000, since=0;
    const hold=()=>{ clearTimeout(timer); left=Math.max(300,left-(Date.now()-since)); bars[step].classList.add('paused'); };
    const run=ms=>{ clearTimeout(timer); left=ms; since=Date.now(); bars[step].classList.remove('paused'); if(!still()) timer=setTimeout(()=>show(step===steps.length-1?0:step+1),ms); };
    const show=i=>{
      step=Math.max(0,Math.min(steps.length-1,i));
      steps.forEach((s,k)=>{ s.hidden=k!==step; });
      bars.forEach((b,k)=>{ b.classList.toggle('done',k<step); b.classList.remove('now','paused'); });
      void help.offsetWidth; bars[step].classList.add('now');
      $('rkHelpNo').textContent=step+1; $('rkHelpPrev').disabled=step===0; $('rkHelpNext').textContent=step===steps.length-1?'开始使用':'下一步';
      run(5000); if(dlg.matches(':hover')&&window.matchMedia('(hover:hover)').matches) hold();
    };
    const open=()=>{ openModal(help); show(0); };
    onClose.rkHelp=()=>clearTimeout(timer);
    btn.addEventListener('click',open);
    $('rkHelpPrev').addEventListener('click',()=>show(step-1));
    $('rkHelpNext').addEventListener('click',()=>{ if(step===steps.length-1) closeModal(help); else show(step+1); });
    $('rkHelpMute').addEventListener('click',()=>{ seenIt(); closeModal(help); });
    dlg.addEventListener('pointerenter',e=>{ if(e.pointerType==='mouse'&&!bars[step].classList.contains('paused')) hold(); });
    dlg.addEventListener('pointerleave',e=>{ if(e.pointerType==='mouse'&&!help.hidden) run(left); });
    let seen=true; try{ seen=localStorage.getItem(HELP_KEY)==='1'; }catch(e){}
    // a link to a user or a shared list shows its target first
    if(!seen&&location.hash.length<2) setTimeout(()=>{ if(help.hidden){ seenIt(); open(); } },600);
  })();

  // ── data ──
  let D; try{ D=JSON.parse($('crData').textContent); }catch(e){ return; }
  if(!D.rows.length) return;
  const ALL=D.tour==='ALL', COLS=D.cols, AT={}; COLS.forEach((c,i)=>{ AT[c.k]=i; });
  const newest=ids=>ids.slice().reverse();   // the builder lists events oldest first
  const R=D.rows.map((r,i)=>({i,rank:i+1,n:r[0],low:r[0].toLowerCase(),v:r[1],T:newest(r[2]),U:newest(r[3]),W:r[4],L:r[5]}));
  const BY=new Map(R.slice().reverse().map(r=>[r.n,r]));   // a name used twice means the higher-ranked user
  const val=(r,k)=>k==='rank'?r.rank:r.v[AT[k]];
  // [text, unit]; 0 = nothing to show
  function fmt(k,v){ if(!v) return ['—','']; if(k==='rank') return ['#'+v,'']; const u=COLS[AT[k]].u;
    return u==='#'?['#'+v,'']:u==='%'?[v.toFixed(1),'%']:[String(v),u?' '+u:'']; }
  const num=(k,v,unit)=>{ const [t,u]=fmt(k,v); return esc(t)+(u&&unit!==false?'<span class="cr-u">'+u+'</span>':''); };

  // ── "我" and watch lists, shared with the ranking pages (storage throws on data: URLs) ──
  function loadS(){ try{ const v=JSON.parse(localStorage.getItem(KEY)||'null'); if(v&&Array.isArray(v.lists)) return v; }catch(e){} return {me:'',lists:[]}; }
  let S=loadS();
  const saveS=()=>{ try{ localStorage.setItem(KEY,JSON.stringify(S)); }catch(e){} };
  const inList=n=>S.lists.some(l=>l.users.includes(n));
  const tagsOf=n=>S.lists.filter(l=>l.users.includes(n)).map(l=>'★'+l.name).join(' ');
  const newId=()=>'l'+Date.now().toString(36);

  // ── state ──
  const st={q:'',f:{},sort:'rank',dir:1,fol:false,list:'*',lim:STEP,open:-1,drop:-1,edit:false,make:false};
  let shown=[];
  // re-render without losing keyboard focus: [data-fk] names the same control before and after
  function put(el,markup){
    if(el._m===markup) return; el._m=markup;
    const a=document.activeElement, k=a&&el.contains(a)?a.dataset.fk:'';
    el.innerHTML=markup;
    if(k){ const n=el.querySelector('[data-fk="'+CSS.escape(k)+'"]'); if(n) n.focus({preventScroll:true}); }
  }

  // ── search, filters, sorting ──
  const terms=q=>q.toLowerCase().split(/[,，、;；]/).map(s=>s.trim()).filter(Boolean);
  const followed=()=>{ const s=new Set(); S.lists.forEach(l=>{ if(st.list==='*'||l.id===st.list) l.users.forEach(u=>s.add(u)); }); return s; };
  const zh=new Intl.Collator('zh');
  const firstDir=k=>k==='rank'||k==='name'||k==='best'?1:-1;
  function compute(){
    // a whole name (spaces included), or any of several names
    const ts=terms(st.q), words=st.q.toLowerCase().split(/[,，、;；\s]+/).filter(Boolean);
    const hit=r=>ts.some(t=>r.low.includes(t))||words.length>1&&words.some(t=>r.low.includes(t));
    const fs=Object.keys(st.f), fol=st.fol?followed():null;
    shown=R.filter(r=>(!ts.length||hit(r))&&(!fol||fol.has(r.n)||r.n===S.me)
      &&fs.every(k=>{ const v=val(r,k), [lo,hi]=st.f[k]; return !(k==='best'&&!v)&&(lo===null||v>=lo)&&(hi===null||v<=hi); }));
    const k=st.sort, d=st.dir;
    if(k==='name') shown.sort((a,b)=>d*zh.compare(a.n,b.n)||a.i-b.i);
    else if(k==='best') shown.sort((a,b)=>{ const x=val(a,k), y=val(b,k); return x&&y?d*(x-y)||a.i-b.i:(y?1:0)-(x?1:0)||a.i-b.i; });  // never ranked: last
    else shown.sort((a,b)=>d*(val(a,k)-val(b,k))||a.i-b.i);
  }
  const dirty=()=>st.q.trim()!==''||st.fol||Object.keys(st.f).length>0;

  // ── row pieces ──
  const star=r=>'<button type="button" class="rk-star'+(inList(r.n)?' on':'')+'" data-act="star" data-i="'+r.i+'" data-fk="s'+r.i+'" aria-label="关注 '+esc(r.n)+'" aria-haspopup="dialog" aria-expanded="false">'+STAR+'</button>';
  const ME='<span class="rk-mebadge">我</span>';
  const tags=r=>{ const t=tagsOf(r.n); return t?'<span class="rk-tags" data-t="'+esc(t)+'"></span>':''; };
  const evName=e=>D.events[e][2]+' '+D.events[e][3];
  function evList(ids,none){
    return ids.length?'<ol class="cr-evs">'+ids.map(e=>{ const [t,id,y,n,lv]=D.events[e];
      return '<li>'+(ALL?'<span class="cr-tt" data-t="'+t+'" role="img" aria-label="'+t+'"></span>':'')+'<i>'+esc(y)+'</i>'
        +(id?'<a href="events/'+esc(y)+'/'+(t==='WTA'?'WS':'MS')+'_'+esc(id)+'.html" title="查看赛事战报">'+esc(n)+GO+'</a>':'<b>'+esc(n)+'</b>')
        +'<span class="cr-lv" data-lv="'+esc(lv)+'"></span></li>'; }).join('')+'</ol>':'<span class="cr-nil">'+none+'</span>';
  }
  const NOTE='<p class="cr-note">亚军 = 决赛日得分与第二名相同、但没有夺冠的用户 · 点赛事名打开该站战报</p>';
  const eye=t=>'<span class="rk-eye">'+t+'</span>';
  const titles=r=>'<div>'+eye('Titles · 冠军')+evList(r.T,'暂无冠军')+'</div>';
  const runners=r=>'<div>'+eye('Runner-up · 亚军')+evList(r.U,'暂无亚军')+'</div>';
  const tile=(k,r,label)=>'<span>'+(label||COLS[AT[k]].l)+'<b'+(val(r,k)?'':' class="cr-0"')+'>'+num(k,val(r,k))+'</b></span>';
  const tiles=(ks,r,full)=>'<div class="cr-tiles">'+ks.filter(k=>k in AT).map(k=>tile(k,r,full&&full[k])).join('')+'</div>';
  function streaks(r){
    if(ALL) return '';
    const row=(cls,label,k,txt)=>val(r,k)?'<span><b class="'+cls+'">'+label+' · '+val(r,k)+' 天</b>'+txt+'</span>':'';
    // one label per lost day: a repeated event becomes "× n"
    const lost=[]; r.L.forEach(e=>{ const z=lost[lost.length-1]; if(z&&z[0]===e) z[1]++; else lost.push([e,1]); });
    return '<div class="cr-stk">'+row('w','最长连胜','win',r.W.map(([e,d])=>esc(evName(e))+' '+d+' 天').join(' → '))
      +row('l','最长连败','lose',lost.map(([e,n])=>esc(evName(e))+(n>1?' × '+n:'')).join(' → '))+'</div>';
  }
  function links(r){
    const h='#u='+encodeURIComponent(r.n), a=(href,t)=>'<a class="cr-link" href="'+href+h+'">'+t+NEXT+'</a>';
    return ALL?['ATP','WTA'].filter(t=>r.T.concat(r.U).some(e=>D.events[e][0]===t)).map(t=>a(D.pages[t],t+' 生涯')).join(''):a(D.h2h,'H2H 对战记录');
  }
  function split(r){ const c=(ids,t)=>ids.filter(e=>D.events[e][0]===t).length;
    return ['ATP','WTA'].map(t=>t+' '+c(r.T,t)+' 冠 '+c(r.U,t)+' 亚').join(' · '); }
  function drawer(r){
    const none=!r.T.length&&!r.U.length;
    return '<div class="cr-drw'+(st.drop===r.i?' cr-in':'')+'" role="region" aria-label="'+esc(r.n)+' 的生涯明细"><div class="cr-drw-h"><div>'+eye('Career profile · '+(ALL?'ATP + WTA':D.tour))
      +'<span><b>'+esc(r.n)+'</b>'+(r.n===S.me?ME:'')+(r.T.length?'<span class="cr-tot t">'+r.T.length+' 冠</span>':'')+(r.U.length?'<span class="cr-tot">'+r.U.length+' 亚</span>':'')
      +'<span>生涯榜第 <b class="n">'+r.rank+'</b> 名'+(ALL&&!none?' · '+split(r):'')+'</span></span></div>'
      +'<span>'+links(r)+'<button type="button" class="cr-link q" data-act="open" data-i="'+r.i+'" aria-label="收起 '+esc(r.n)+' 的生涯明细">收起'+CHEV+'</button></span></div>'
      +'<div class="cr-3'+(none?' none':'')+'"><div>'+eye('Career · 生涯数据')+tiles(ALL?['no1','pts','sr','rate']:['best','no1','pts','rate','ev','sr'],r,{sr:'赛季存活率',rate:'历史存活率',ev:'周期参赛'})+streaks(r)+'</div>'
      +(none?'<div>'+titles(r)+runners(r)+'</div>':titles(r)+runners(r))+'</div>'+(none?'':NOTE)+'</div>';
  }
  function tableRow(r){
    const open=st.open===r.i;
    return '<tr class="cr-row'+(r.n===S.me?' mine':'')+(open?' open':'')+'" data-i="'+r.i+'"><td><span class="cr-rk" data-r="'+r.rank+'">'+r.rank+'</span></td>'
      +'<td><span class="cr-who">'+star(r)+'<button type="button" class="cr-nm" data-act="open" data-i="'+r.i+'" data-fk="o'+r.i+'" aria-expanded="'+open+'" title="'+esc(r.n)+'"><span>'+esc(r.n)+'</span>'+CHEV+'</button>'+(r.n===S.me?ME:'')+tags(r)+'</span></td>'
      +COLS.map((c,j)=>'<td class="'+(c.k==='t'?'b':'')+(r.v[j]?'':' cr-0')+'">'+num(c.k,r.v[j],c.u!=='站')+'</td>').join('')+'</tr>'
      +(open?'<tr class="cr-drw-r"><td colspan="'+(COLS.length+2)+'">'+drawer(r)+'</td></tr>':'');
  }
  function card(r){
    const open=st.open===r.i, k=['rank','name'].includes(st.sort)?'t':st.sort, g=(t,ks)=>'<div>'+eye(t)+tiles(ks,r)+'</div>';
    return '<article class="rk-card-row cr-card'+(r.n===S.me?' mine':'')+(open?' open':'')+'" data-i="'+r.i+'"><div class="cr-card-m"><span class="cr-rk" data-r="'+r.rank+'">'+r.rank+'</span>'
      +'<button type="button" class="cr-card-b" data-act="open" data-i="'+r.i+'" data-fk="o'+r.i+'" aria-expanded="'+open+'"><span class="n"><span class="cr-who"><b>'+esc(r.n)+'</b>'+(r.n===S.me?ME:'')+tags(r)+'</span>'
      +'<span>'+(r.T.length+' 冠 · '+r.U.length+' 亚')+('best' in AT?(val(r,'best')?' · 最佳 #'+val(r,'best'):''):' · 存活率 '+val(r,'rate').toFixed(1)+'%')+'</span></span>'
      +'<span class="v"><b>'+num(k,val(r,k))+'</b>'+COLS[AT[k]].f.replace(/数$|天数$/,'')+'</span>'+CHEV+'</button>'+star(r)+'</div>'
      +(open?'<div class="cr-more'+(st.drop===r.i?' cr-in':'')+'">'+g('周期 · 近 52 周',['ev'])+g('赛季 · '+D.season,['st','sr'])+g('历史 · 全部记录',['best','win','lose','no1','pts','rate'])
        +streaks(r)+titles(r)+runners(r)+(r.T.length||r.U.length?NOTE:'')+(links(r)?'<div class="cr-lks">'+links(r)+'</div>':'')+'</div>':'')+'</article>';
  }

  // ── painting ──
  function paintRows(){
    const list=shown.slice(0,st.lim), ph=phone.matches;
    put($('crRows'),ph?'':list.map(tableRow).join(''));
    put($('crCards'),ph?list.map(card).join(''):'');
    st.drop=-1;
    $('crShown').textContent=shown.length;
    const rest=shown.length-list.length; $('crMore').hidden=!rest; $('crMore').textContent='再显示 '+Math.min(STEP,rest)+(ph?' 人':' 行');
    paintNone();
  }
  function paintNone(){
    const q=st.q.trim(), nf=Object.keys(st.f).length, b=(a,t)=>'<button type="button" class="cr-link" data-act="'+a+'">'+t+'</button>';
    let h='';
    if(st.fol&&!q&&!nf&&!shown.some(r=>r.n!==S.me)) h=(followed().size?'列表里的人还没有'+(ALL?'':' '+D.tour+' ')+'生涯记录':(S.lists.length&&st.list!=='*'?'这个列表还是空的':'还没有关注任何人')+' · 点用户名旁的 '+STAR+' 加入关注列表')+b('fol','显示全部');
    else if(!shown.length) h=q&&!nf&&!st.fol?'没有找到包含「'+esc(q)+'」的用户'+b('reset','清除搜索'):'没有符合筛选条件的用户'+b('reset','清除筛选');
    $('crNone').hidden=!h; put($('crNone'),h);
  }
  function paintHead(){
    root.querySelectorAll('.cr-th th').forEach(th=>{ const on=th.dataset.c===st.sort;
      th.setAttribute('aria-sort',on?(st.dir>0?'ascending':'descending'):'none'); th.querySelector('span').textContent=on?(st.dir>0?'↑':'↓'):'↕'; });
    root.querySelectorAll('.cr-fbtn').forEach(b=>{ const f=st.f[b.dataset.v]; b.classList.toggle('on',!!f); b.firstElementChild.textContent=!f?'全部':f[0]===null?'≤ '+f[1]:f[1]===null?'≥ '+f[0]:f[0]+'~'+f[1]; });
    root.querySelectorAll('[data-q]').forEach(i=>{ if(i!==document.activeElement) i.value=st.q; });
    root.querySelector('.cr-fq').classList.toggle('on',!!st.q.trim());
    root.querySelector('.cr-reset').hidden=!dirty();
    $('crFol').setAttribute('aria-pressed',String(st.fol)); $('crSort').value=st.sort==='name'?'rank':st.sort;
  }
  function paintLists(){
    const cur=S.lists.find(l=>l.id===st.list); if(!cur) st.list='*';
    $('crLists').hidden=!st.fol; if(!st.fol) return;
    const all=new Set(S.lists.flatMap(l=>l.users));
    put($('crLists'),[['*','全部关注',all.size]].concat(S.lists.map(l=>[l.id,l.name,l.users.length])).map(([id,n,c])=>
        '<button type="button" class="rk-tab" data-act="list" data-v="'+esc(id)+'" data-fk="l'+esc(id)+'" aria-pressed="'+(st.list===id)+'">'+esc(n)+'<span class="n">'+c+'</span></button>').join('')
      +(st.make?'<form data-form="make"><input class="rk-input" name="n" aria-label="新列表名" placeholder="列表名"><button type="submit" class="rk-btn rk-btn-sm rk-btn-pri">创建</button><button type="button" class="rk-btn-text" data-act="make">取消</button></form>'
        :'<button type="button" class="rk-tab rk-tab-new" data-act="make" data-fk="make">+ 新建列表</button>')
      +(cur?'<form data-form="name"><input class="rk-input" name="n" aria-label="列表名称" value="'+esc(cur.name)+'"><button type="submit" class="rk-btn rk-btn-sm">改名</button><button type="button" class="rk-btn-text bad" data-act="del">删除列表</button></form>':''));
  }
  let sug=null;
  function paintMe(){
    const box=$('crMe'), r=BY.get(S.me), set=!r||st.edit;
    box.classList.toggle('set',set);
    const m=set?eye('My career')+'|'+(S.me||'')+'|'+st.edit:'';
    if(!set){
      const s=(k,l,wide)=>'<span class="cr-stat'+(wide?' wide':'')+'">'+l+'<b'+(val(r,k)?'':' class="cr-0"')+'>'+num(k,val(r,k))+'</b></span>';
      const cells=s('rank','生涯排名')+s('t','历史冠军')+s('ru','历史亚军')+(ALL?s('pts','最高得分'):s('best','最佳排名'))+s('sr','赛季存活率',1);
      put(box,'<div class="cr-me-on" style="--n:5"><span class="cr-me-who">'+eye('My career')+'<span><b title="'+esc(r.n)+'">'+esc(r.n)+'</b>'+ME+'</span></span>'+cells
        +'<span class="cr-me-act"><button type="button" class="rk-btn rk-btn-pri" data-act="mine"><span class="cr-w">查看</span>我的生涯</button><button type="button" class="rk-btn-text" data-act="edit" data-fk="edit">更换<span class="cr-w">用户名</span></button></span></div>');
      sug=null; return;
    }
    if(box._set===m&&sug) return;
    box._set=m; box._m=null;
    box.innerHTML='<div class="cr-me-set">'+eye('My career')+'<label for="crMeIn">'+(S.me&&!r?esc(S.me)+' 还没有'+(ALL?'':' '+D.tour+' ')+'生涯记录，可换一个用户名':'设置“我”，置顶显示你的生涯数据')+'</label>'
      +'<div class="rk-me-row"><input id="crMeIn" class="rk-input" autocomplete="off" placeholder="你的用户名"><button type="button" class="rk-btn rk-btn-pri" data-act="setme">设为我</button>'
      +(st.edit?'<button type="button" class="rk-btn-text" data-act="edit">取消</button>':'')+'<div class="rk-pop rk-sug" id="crMeSug" role="listbox" aria-label="用户名建议" hidden></div></div></div>';
    const inp=$('crMeIn'), names=R.map(x=>x.n);
    sug=tsSuggest(inp,$('crMeSug'),{match:q=>({opts:tsMatch(names,q).opts,note:'找不到包含「'+inp.value.trim()+'」的用户'}),
      meta:n=>'#'+BY.get(n).rank, pick:setMe, host:box});
  }
  function setMe(n){
    const inp=$('crMeIn');
    if(!BY.has(n)){ inp.setCustomValidity(n?'找不到这个用户名':'请输入用户名'); inp.reportValidity(); return; }
    S.me=n; st.edit=false; changed(); const b=root.querySelector('[data-act="mine"]'); if(b) b.focus({preventScroll:true});
  }
  function update(){ closeFlt(); compute(); paintHead(); paintLists(); paintRows(); }
  function refine(){ st.lim=STEP; compute(); paintHead(); paintRows(); }
  function changed(){ saveS(); paintMe(); compute(); paintLists(); paintHead(); paintRows(); }

  // open a user's profile and bring it into view; filters that hide the row are cleared
  function goTo(r){
    if(!shown.includes(r)) Object.assign(st,{q:'',f:{},fol:false});
    st.open=r.i; st.drop=r.i; compute(); st.lim=Math.max(st.lim,Math.ceil((shown.indexOf(r)+1)/STEP)*STEP);
    paintHead(); paintLists(); paintRows();
    const el=root.querySelector(':is(.cr-row,.cr-card)[data-i="'+r.i+'"]'); if(!el) return;
    const wrap=root.querySelector('.cr-wrap'), head=phone.matches?0:root.querySelector('thead').offsetHeight, how=still()||Math.abs(el.getBoundingClientRect().top)>2*window.innerHeight?'auto':'smooth';
    if(wrap.scrollHeight>wrap.clientHeight+1&&!phone.matches){ wrap.scrollTop=el.offsetTop-head-8; wrap.scrollIntoView({block:'start',behavior:how}); }
    else window.scrollTo({top:window.scrollY+el.getBoundingClientRect().top-head-12,behavior:how});
  }

  // ── column range popover (fixed: follows its button while the page scrolls) ──
  let flt=null;
  function placeFlt(){ if(!flt) return; const r=flt.btn.getBoundingClientRect(); flt.el.style.top=r.bottom+6+'px';
    flt.el.style.left=Math.max(12,Math.min(r.left,document.documentElement.clientWidth-248))+'px'; }
  function closeFlt(focus){ if(!flt) return; const b=flt.btn; flt.el.remove(); flt=null; b.setAttribute('aria-expanded','false'); if(focus) b.focus({preventScroll:true}); }
  function openFlt(btn){
    const k=btn.dataset.v, c=COLS[AT[k]]||{f:'生涯排名',u:''}, vs=R.map(r=>val(r,k)).filter(v=>k!=='best'||v), el=document.createElement('div');
    const lo=vs.reduce((a,b)=>Math.min(a,b),Infinity), hi=vs.reduce((a,b)=>Math.max(a,b),0), cur=st.f[k]||[null,null];
    el.className='rk-pop rk-picker cr-fpop'; el.setAttribute('role','dialog'); el.setAttribute('aria-label','筛选'+c.f);
    el.innerHTML='<span class="rk-eye rk-pop-eye">'+c.f+(c.u==='%'?'（%）':'')+' · Range</span><div class="cr-rg">'+[lo===Infinity?0:lo,hi].map((v,i)=>
      '<input class="rk-input" type="number" step="any" inputmode="decimal" placeholder="'+v+'" value="'+(cur[i]===null?'':cur[i])+'" aria-label="'+(i?'最大值':'最小值')+'">').join('<span>~</span>')
      +'</div><div class="rk-pop-ft"><button type="button" class="rk-btn-text" data-clear>清除</button><button type="button" class="rk-btn rk-btn-pri" data-done>完成</button></div>';
    el.addEventListener('input',()=>{ const v=[...el.querySelectorAll('input')].map(x=>x.value===''||isNaN(x.valueAsNumber)?null:x.valueAsNumber);
      if(v[0]===null&&v[1]===null) delete st.f[k]; else st.f[k]=v; refine(); });
    el.addEventListener('click',e=>{ if(e.target.closest('[data-clear]')){ delete st.f[k]; refine(); closeFlt(true); } else if(e.target.closest('[data-done]')) closeFlt(true); });
    el.addEventListener('keydown',e=>{ if(e.key==='Escape'||e.key==='Enter'&&e.target.tagName==='INPUT'){ e.preventDefault(); e.stopPropagation(); closeFlt(true); } });
    document.body.appendChild(el); btn.setAttribute('aria-expanded','true'); flt={el,btn}; placeFlt(); el.querySelector('input').focus({preventScroll:true});
  }
  window.addEventListener('scroll',placeFlt,{capture:true,passive:true});

  // ── ☆ menu (same lists and markup as the ranking pages) ──
  const picker=$('rkPicker'); let starI=-1;
  document.body.appendChild(picker);
  function openStar(btn){
    const i=Number(btn.dataset.i); if(starI===i&&!picker.hidden){ closeStar(true); return; }
    closeStar(); closeFlt(); starI=i; drawStar(); picker.hidden=false; btn.setAttribute('aria-expanded','true');
    const r=btn.getBoundingClientRect(), ph=phone.matches; picker.classList.toggle('cr-low',ph);
    picker.style.left=ph?'':Math.max(12,Math.min(window.scrollX+r.left,window.scrollX+document.documentElement.clientWidth-244))+'px';
    picker.style.top=ph?'':window.scrollY+r.bottom+6+'px';
    picker.querySelector('button').focus({preventScroll:true});
  }
  function closeStar(focus){ if(picker.hidden) return; picker.hidden=true; root.querySelectorAll('.rk-star[aria-expanded="true"]').forEach(b=>b.setAttribute('aria-expanded','false'));
    const b=focus&&root.querySelector('.rk-star[data-i="'+starI+'"]'); if(b) b.focus({preventScroll:true}); starI=-1; }
  function drawStar(){
    const n=R[starI].n;
    picker.innerHTML='<span class="rk-eye rk-pop-eye">Add to list · '+esc(n)+'</span>'
      +S.lists.map(l=>'<button type="button" class="rk-opt" data-l="'+esc(l.id)+'" aria-pressed="'+l.users.includes(n)+'"><span class="rk-box" aria-hidden="true"></span><span class="rk-opt-l">'+esc(l.name)+'</span></button>').join('')
      +'<form class="rk-pick-new"><input class="rk-input" name="n" placeholder="新建列表名" aria-label="新建列表名"><button type="submit" class="rk-btn rk-btn-sm">新建</button></form>'
      +'<button type="button" class="rk-pick-act rk-pick-me" data-me="1">'+(S.me===n?'取消设为“我”':'设为“我”')+'</button>';
  }
  picker.addEventListener('click',e=>{ const b=e.target.closest('button'); if(!b) return; const n=R[starI].n;
    if(b.dataset.l){ const l=S.lists.find(x=>x.id===b.dataset.l), i=l.users.indexOf(n); i<0?l.users.push(n):l.users.splice(i,1); changed(); drawStar(); picker.querySelector('[data-l="'+CSS.escape(l.id)+'"]').focus(); }
    else if(b.dataset.me){ S.me=S.me===n?'':n; st.edit=false; changed(); closeStar(true); } });
  picker.addEventListener('submit',e=>{ e.preventDefault(); const v=e.target.n.value.trim(); if(!v) return;
    S.lists.push({id:newId(),name:v,users:[R[starI].n]}); changed(); drawStar(); picker.querySelector('button').focus(); });
  picker.addEventListener('keydown',e=>{ if(e.key==='Escape'){ e.stopPropagation(); closeStar(true); } });
  window.addEventListener('resize',()=>{ placeFlt(); if(!phone.matches) closeStar(); });

  // ── delete confirm (window.confirm is blocked in embedded browsers) ──
  const ask=$('rkAsk'); let askFn=null;
  ask.addEventListener('click',e=>{ if(!e.target.closest('[data-v="1"]')) return; closeModal(ask); if(askFn) askFn(); askFn=null; });

  // ── share link (#w=, readable by every page with watch lists) ──
  const b64e=s=>btoa(unescape(encodeURIComponent(s))), b64d=s=>decodeURIComponent(escape(atob(s)));
  function share(){
    const out=$('crShareLbl'), say=t=>{ out.textContent=t; clearTimeout(out._t); out._t=setTimeout(()=>{ out.textContent='复制分享链接'; },1600); };
    if(!S.lists.length){ say('先新建一个列表'); return; }
    const url=location.href.split('#')[0]+'#w='+encodeURIComponent(b64e(JSON.stringify(S.lists.map(l=>({n:l.name,u:l.users})))));
    const old=()=>{ const t=document.createElement('textarea'); t.value=url; t.style.cssText='position:fixed;opacity:0'; document.body.appendChild(t); t.select(); let ok=false; try{ ok=document.execCommand('copy'); }catch(e){} t.remove(); say(ok?'已复制链接':'复制失败'); };
    try{ navigator.clipboard.writeText(url).then(()=>say('已复制链接'),old); }catch(e){ old(); }
  }
  function readShare(code){
    let data; try{ data=JSON.parse(b64d(decodeURIComponent(code))); }catch(e){ return; }
    if(!Array.isArray(data)||!data.length) return;
    const box=$('crShareIn'); box.hidden=false;
    box.innerHTML='<span>收到分享的关注列表 · <b>'+data.length+'</b> 个（'+esc(data.map(d=>d.n).join('、'))+'）</span><button type="button" class="rk-btn rk-btn-sm rk-btn-pri" data-a="merge">合并到我的列表</button><button type="button" class="rk-btn rk-btn-sm" data-a="replace">替换</button><button type="button" class="rk-btn-text" data-a="no">忽略</button>';
    box.addEventListener('click',e=>{ const a=e.target.dataset.a; if(!a) return;
      const inc=data.map((d,i)=>({id:newId()+i,name:String(d.n||'分享列表'),users:(d.u||[]).map(String)}));
      if(a==='replace') S.lists=inc;
      if(a==='merge') inc.forEach(x=>{ const same=S.lists.find(l=>l.name===x.name); if(same) x.users.forEach(u=>{ if(!same.users.includes(u)) same.users.push(u); }); else S.lists.push(x); });
      box.hidden=true; try{ history.replaceState(null,'',location.pathname+location.search); }catch(err){}
      if(a!=='no'){ st.fol=true; changed(); } });
  }

  // ── actions ──
  const ACT={
    sort:b=>{ const k=b.dataset.v; st.dir=st.sort===k?-st.dir:firstDir(k); st.sort=k; st.lim=STEP; update(); },
    flt:b=>{ if(flt&&flt.btn===b) closeFlt(true); else { closeFlt(); openFlt(b); } },
    fol:()=>{ st.fol=!st.fol; st.make=false; st.lim=STEP; update(); $('crFol').focus({preventScroll:true}); },
    list:b=>{ st.list=b.dataset.v; st.lim=STEP; update(); },
    make:()=>{ st.make=!st.make; paintLists(); const i=$('crLists').querySelector(st.make?'[data-form="make"] input':'[data-fk="make"]'); if(i) i.focus(); },
    del:()=>{ const cur=S.lists.find(l=>l.id===st.list); if(!cur) return;
      $('rkAskT').textContent='删除列表「'+cur.name+'」？'; $('rkAskD').textContent='列表里的 '+cur.users.length+' 人只会从这个列表移出，其他列表不受影响。'; $('rkAskOk').textContent='删除列表';
      askFn=()=>{ S.lists=S.lists.filter(l=>l!==cur); st.list='*'; changed(); $('crFol').focus({preventScroll:true}); };
      openModal(ask); ask.querySelector('[data-v="0"]').focus(); },
    star:openStar, share,
    open:b=>{ const i=Number(b.dataset.i), on=st.open!==i; st.open=on?i:-1; st.drop=on?i:-1; paintRows(); if(!on){ const n=root.querySelector('[data-fk="o'+i+'"]'); if(n) n.focus({preventScroll:true}); } },
    more:()=>{ st.lim+=STEP; paintRows(); },
    reset:()=>{ Object.assign(st,{q:'',f:{},fol:false,lim:STEP}); root.querySelectorAll('[data-q]').forEach(i=>{ i.value=''; }); update(); },
    mine:()=>goTo(BY.get(S.me)),
    edit:()=>{ st.edit=!st.edit; paintMe(); if(st.edit) $('crMeIn').focus(); },
    setme:()=>setMe(sug.current()||$('crMeIn').value.trim())
  };
  root.addEventListener('click',e=>{
    const b=e.target.closest('[data-act]');
    if(b){ ACT[b.dataset.act](b); return; }
    const row=e.target.closest('.cr-row'); if(row&&!String(window.getSelection())) ACT.open(row);
  });
  root.addEventListener('input',e=>{ if(e.target.dataset.q===undefined) return; st.q=e.target.value; refine(); });
  $('crSort').addEventListener('change',e=>{ st.sort=e.target.value; st.dir=firstDir(st.sort); st.lim=STEP; update(); });
  root.addEventListener('submit',e=>{ e.preventDefault(); const f=e.target.dataset.form, v=e.target.n.value.trim(); if(!f||!v) return;
    if(f==='make'){ const id=newId(); S.lists.push({id,name:v,users:[]}); st.list=id; st.make=false; } else S.lists.find(l=>l.id===st.list).name=v;
    changed(); });
  // pressing outside closes whatever is open
  document.addEventListener('pointerdown',e=>{
    if(flt&&!flt.el.contains(e.target)&&!flt.btn.contains(e.target)) closeFlt();
    if(!picker.hidden&&!picker.contains(e.target)&&!e.target.closest('.rk-star')) closeStar();
  });
  document.addEventListener('keydown',e=>{ if(e.key!=='Escape'||!help.hidden||!ask.hidden) return;
    if(flt) closeFlt(true); else if(st.open>=0&&!e.target.closest('input')){ const b=root.querySelector('[data-fk="o'+st.open+'"]'); if(b) ACT.open(b); } });
  phone.addEventListener('change',()=>{ closeFlt(); closeStar(); paintRows(); });
  window.addEventListener('storage',e=>{ if(e.key===KEY){ S=loadS(); paintMe(); update(); } });

  // ── start: #watch, #u=<name>, #w=<shared lists> ──
  paintMe();
  function readHash(){
    const h=location.hash;
    if(h==='#watch'&&S.lists.some(l=>l.users.length)) st.fol=true;
    update();
    const u=/^#u=(.+)$/.exec(h), w=/^#w=(.+)$/.exec(h);
    if(w) readShare(w[1]);
    if(u){ let n=''; try{ n=decodeURIComponent(u[1]); }catch(e){} if(BY.has(n)) goTo(BY.get(n)); }
  }
  readHash();
  window.addEventListener('hashchange',readHash);
});
})();
"""
