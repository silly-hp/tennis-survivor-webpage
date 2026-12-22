"""杀手榜 / 克星榜 pages: one per board, tour (ATP / WTA / 联合) and range (season / all time).

Ranking happens in the browser because the level filter re-ranks players: every page
loads the shared ``data/gen/killer_{atp,wta}.js`` (both on the 联合 page).
"""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from site_html.assets import _REPO_ROOT, write_data_js, write_page
from site_html.calendar_list import CSS_SURFACE, surface_code
from site_html.common import _inner_page_shell
from site_html.header import killer_page_name
from site_html.rank_ui import _HELP, CSS_RANK, help_button_html, help_modal_html

_TOURS = ("ATP", "WTA", "ALL")
_TOUR_CODE = {"ATP": "MS", "WTA": "WS"}
_LEVELS = ("大满贯", "奥运会", "1000", "500", "250", "其他")  # chip order

_CHEV = ('<svg class="kb-chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
         'stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>')
_SEARCH = ('<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
           'aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>')

# wording per board; the page script reads the same dict
_BOARDS: dict[str, dict[str, str]] = {
    "killer": {
        "tab": "杀手榜",
        "title": "幸存者杀手榜",
        "eye": "Killer Board",
        "sub": "杀手 = 输掉比赛，带走当天选了自己的人 · 不含年终总决赛（循环赛制、仅 8 人参赛）",
        "kills": "带走人数",
        "rate": "杀人率",
        "max": "最高单次带走人数",
        "n": "选择人数",
        "log": "惨案记录",
        "logEye": "Casualty Log",
        "verb": "负",
        "total": "合计带走",
        "unit": "人被带走",
        "many": "次惨案",
        "none": "无惨案",
        "formula": "杀人率 = 带走人数 ÷ 选择人数",
        "soon": "新赛季还没有惨案",
    },
    "nemesis": {
        "tab": "克星榜",
        "title": "幸存者克星榜",
        "eye": "Nemesis Board",
        "sub": "克星 = 赢下比赛，送走选了对手的人 · 不含年终总决赛（循环赛制、仅 8 人参赛）",
        "kills": "送走人数",
        "rate": "场均送走",
        "max": "最高单次送走人数",
        "n": "害人场次",
        "log": "克星记录",
        "logEye": "Spoiler Log",
        "verb": "胜",
        "total": "合计送走",
        "unit": "人被送走",
        "many": "场",
        "none": "暂无记录",
        "formula": "场均送走 = 送走人数 ÷ 获胜场次",
        "soon": "新赛季还没有克星记录",
    },
}


def _data_js(board: dict[str, Any], tour: str) -> str:
    """``window.__KB.ATP = {…}``: records with levels, surfaces and recap links resolved."""
    code = _TOUR_CODE[tour]

    def level(label: str) -> int:
        return _LEVELS.index(label if label in _LEVELS else "其他")

    events = []
    for season, city, label, event_id in board["events"]:
        page = f"events/{season}/{code}_{event_id}.html"
        has_page = bool(event_id) and (_REPO_ROOT / page).exists()
        events.append([season, city, level(label), surface_code(city, code, season),
                       event_id if has_page else ""])
    data = {
        "code": code,
        "events": events,
        "players": board["players"],
        "records": board["records"],
        "picks": [[p, season, level(label), n] for p, season, label, n in board["picks"]],
        "wins": [[p, season, level(label), n] for p, season, label, n in board["wins"]],
    }
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"(window.__KB=window.__KB||{{}}).{tour}={blob};\n"


def _segments(items: list[tuple[str, str, bool]], label: str) -> str:
    links = "".join(
        '<a href="{}"{}>{}</a>'.format(
            html.escape(href), ' aria-current="page"' if cur else "", html.escape(text)
        )
        for text, href, cur in items
    )
    return f'<div class="kb-seg" role="group" aria-label="{label}">{links}</div>'


def _help_steps(board: str, tour: str) -> list[tuple[str, str, str]]:
    text = _BOARDS[board]
    levels = "".join(
        f'<span class="hp-chip{" on" if i == 1 else ""}">{text}{"<i class=hp-ping></i>" if i == 1 else ""}</span>'
        for i, text in enumerate(
            ("全部", "大满贯", *(("" if tour == "ALL" else tour) + n for n in ("1000", "500")))
        )
    )
    return [
        ("杀手和克星是谁",
         "同一场比赛，两个榜单。输球的一方是“杀手”，带走当天选了自己的人；赢球的一方是“克星”，送走选了对手的人。年终总决赛是循环赛制，不计入。",
         '<div class="hp-kb-duo">'
         '<span class="hp-kb-side"><em>KILLER · 杀手</em><b>球员甲 <i class="lose">负</i></b><span>选了甲的人，因甲输球出局</span>'
         '<span class="hp-kb-out"><i>用户A</i><i>用户B</i><i>用户C</i></span></span>'
         '<span class="hp-kb-side win"><em>NEMESIS · 克星</em><b>球员乙 <i>胜</i></b><span>乙赢球，送走了这 3 个人</span>'
         '<strong>+3</strong></span></div>'),
        ("切换榜单与范围",
         "上方可在杀手榜和克星榜之间切换，也可看本赛季或历年总榜。右上角切换 ATP、WTA，或把两个巡回赛放在一起的联合榜。",
         '<div class="hp-row"><span class="hp-seg"><i class="on">杀手榜</i><i>克星榜</i></span>'
         '<span class="hp-seg"><i>本赛季</i><i class="on">历年总榜</i></span></div>'
         '<div class="hp-row"><span class="hp-seg"><i>ATP</i><i>WTA</i><i class="on">联合</i></span></div>'
         '<div class="hp-list hp-kb-rows"><span><b>1 球员甲 <i class="kb-tour" data-t="WTA"></i></b><em>646</em></span>'
         '<span><b>2 球员乙 <i class="kb-tour" data-t="ATP"></i></b><em>472</em></span></div>'),
        ("看懂前三名和数字",
         "领奖台是当前范围的前三名。杀人率 = 带走人数 ÷ 选择人数；克星榜的场均送走 = 送走人数 ÷ 获胜场次。",
         '<div class="hp-kb-pod"><span><b>球员乙</b><i>261</i></span><span><b>球员甲</b><i>285</i></span><span><b>球员丙</b><i>255</i></span></div>'
         '<div class="hp-kb-sum"><span>带走 <b>285</b></span><span>÷</span><span>选择 <b>890</b></span><span>=</span><span class="hp-sel">32.02%</span></div>'),
        ("筛选、搜索与排序",
         "按级别只看大满贯、1000、500 或 250，排名会重新计算。搜索框可以一次输入多个名字，用逗号或空格隔开。电脑上点表头排序，表头下方可按数值范围筛选。",
         f'<div class="hp-row">{levels}</div>'
         '<div class="hp-grid"><b>球员 ↕</b><b>带走人数 ↓</b><b>杀人率 ↕</b><b>选择人数 ↕</b>'
         '<span class="on">甲, 乙</span><span>全部</span><span class="on">30 ~ 100</span><span>全部</span></div>'
         '<div class="hp-lines"><i></i><i></i></div>'),
        (f"展开{text['log']}",
         f"点“N {text['many']}”在该行下方展开记录：每行一站，写明轮次、对手和人数，点赛事名可看那一站的战报。手机上点整张卡片即可展开。",
         f'<div class="hp-kb-row"><b>1</b><b>球员甲</b><b>139</b><span class="hp-blue">2 {text["many"]}{_CHEV}<i class="hp-ping"></i></span></div>'
         f'<div class="hp-kb-log"><span><b>2026 罗马</b><i>R2 · {text["verb"]} 球员乙</i><em>84 人</em></span>'
         f'<span><b>2026 多哈</b><i>半决赛 · {text["verb"]} 球员丙</i><em>55 人</em></span></div>'),
    ]


def _table_head(text: dict[str, str]) -> str:
    cols = [("rank", "排名"), ("name", "球员"), *((k, text[k]) for k in ("kills", "rate", "max", "n"))]
    heads = "".join(
        f'<th scope="col" data-k="{k}" aria-sort="none"><button type="button" data-sort="{k}">{label}<span aria-hidden="true">↕</span></button></th>'
        for k, label in cols
    )
    cells = []
    for k, label in cols:
        if k == "name":
            cells.append(
                f'<th><label class="kb-q">{_SEARCH}<input type="search" data-q autocomplete="off" '
                'aria-label="搜索球员，可输入多个名字" placeholder="搜索球员，可多个"></label></th>'
            )
        else:
            cells.append(
                f'<th class="kb-f"><button type="button" class="kb-fbtn" data-f="{k}" aria-expanded="false" '
                f'aria-haspopup="dialog" aria-label="按{label}筛选范围"><span>全部</span>{_CHEV}</button></th>'
            )
    return f"""<thead>
      <tr class="kb-th">{heads}<th scope="col" class="kb-logh">{text["log"]}</th></tr>
      <tr class="kb-filters">{"".join(cells)}<th><button type="button" class="kb-link" data-reset hidden>清除筛选</button></th></tr>
    </thead>"""


def _render_page(
    board: str,
    tour: str,
    *,
    season: int | None,
    seasons: list[int],
    updated: str,
    data_hrefs: list[str],
    output_path: Path,
) -> str:
    text = _BOARDS[board]
    year = str(season or "")
    boards = _segments(
        [(t["tab"], killer_page_name(year, tour, key), key == board) for key, t in _BOARDS.items()],
        "榜单",
    )
    ranges = _segments(
        [
            *((f"{y} 赛季", killer_page_name(str(y), tour, board), y == season) for y in seasons),
            ("历年总榜", killer_page_name("", tour, board), season is None),
        ],
        "范围",
    )
    preload = "\n  ".join(
        f'<link rel="preload" as="script" href="{html.escape(h)}">\n  <script defer src="{html.escape(h)}"></script>'
        for h in data_hrefs
    )
    cfg = {
        "board": board,
        "tours": ["ATP", "WTA"] if tour == "ALL" else [tour],
        "season": season or 0,
        "levels": _LEVELS,
        "allTime": killer_page_name("", tour, board),
        "text": text,
    }
    cfg_json = json.dumps(cfg, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    body = f"""\
<div class="rk kb" id="kb" data-tour="{tour}">
  {preload}
  <script type="application/json" id="kbCfg">{cfg_json}</script>
  <section class="rk-card kb-bar" aria-label="榜单选择">
    <div class="kb-bar-top">{boards}{ranges}<span class="kb-count" id="kbCount" aria-live="polite"></span></div>
    <div class="kb-bar-lv"><span class="kb-lbl" id="kbLvL">级别</span><div class="kb-chips" id="kbLevels" role="group" aria-labelledby="kbLvL"></div></div>
    <label class="kb-q kb-q-m">{_SEARCH}<input type="search" data-q autocomplete="off" aria-label="搜索球员，可输入多个名字" placeholder="搜索球员，可输入多个名字"></label>
  </section>
  <section class="kb-pod" id="kbPod" aria-label="前三名"></section>
  <div class="kb-chips kb-sorts" id="kbSorts" role="group" aria-label="排序"></div>
  <section class="kb-list" id="kbList" aria-label="{text["tab"]}">
    <table class="kb-table">
      <colgroup><col class="c-rank"><col class="c-name"><col class="c-kills"><col class="c-rate"><col class="c-max"><col class="c-n"><col class="c-log"></colgroup>
      {_table_head(text)}
      <tbody id="kbRows"></tbody>
    </table>
    <div class="kb-cards" id="kbCards"></div>
    <div class="kb-hint" id="kbNone" hidden><b>没有符合条件的球员</b><span id="kbNoneT"></span><button type="button" class="kb-link" data-reset>清除筛选</button></div>
    <div class="kb-foot"><span id="kbFoot"></span><button type="button" class="kb-link" id="kbMore" hidden>再显示 50 名{_CHEV}</button></div>
  </section>
  <div class="kb-hint" id="kbSoon" hidden></div>
  {help_modal_html(text["title"], steps=_help_steps(board, tour))}
</div>"""
    hint = (f'<span class="kb-tip">点击【<span class="kb-tip-ic" role="img" aria-label="使用说明图标">{_HELP}</span>】查看页面介绍</span>')
    html_str = _inner_page_shell(
        page_title=text["title"],
        title=text["title"],
        tour="",
        eyebrow=" · ".join(
            (text["eye"], "ATP + WTA" if tour == "ALL" else tour,
             f"{season} Season" if season else "All Time")
        ),
        updated=updated,
        extra_tags=None,
        body_content=body,
        extra_css="",
        css_assets=[("rank.css", CSS_RANK), ("killer.css", CSS_SURFACE + CSS_KILLER)],
        late_js=JS_KILLER,
        late_asset="killer.js",
        title_extra=help_button_html() + hint,
        subtitle=text["sub"],
        page=str(output_path),
    )
    write_page(output_path, html_str)
    return html_str


def render_killer_pages(
    boards: dict[str, dict], *, season: int, updated: str, out_dir: str | Path = ".."
) -> list[Path]:
    """Write all 杀手榜 / 克星榜 pages from ``h2h.prepare_killer_boards``.

    One page per 2 boards × ATP / WTA / 联合 × range. The ranges are ``season``,
    each earlier season that already has boards, and all time; every page is
    rewritten because they share one data file.
    """
    out = Path(out_dir)
    earlier = {
        int(p.name[:4]) for p in out.glob("[0-9][0-9][0-9][0-9]atpkiller.html")
    }
    seasons = [season, *sorted((y for y in earlier if y < season), reverse=True)]
    hrefs = {
        tour: write_data_js(f"killer_{tour.lower()}.js", _data_js(data, tour), hashed=False)[0]
        for tour, data in boards.items()
    }
    paths = []
    for board in _BOARDS:
        for tour in _TOURS:
            for shown in (*seasons, None):
                path = out / killer_page_name(str(shown or ""), tour, board)
                _render_page(
                    board,
                    tour,
                    season=shown,
                    seasons=seasons,
                    updated=updated,
                    data_hrefs=list(hrefs.values()) if tour == "ALL" else [hrefs[tour]],
                    output_path=path,
                )
                paths.append(path)
    return paths


CSS_KILLER = """\
body:has(.kb) .page-header{--tour:var(--secondary);}
body:has(.kb[data-tour="WTA"]) .page-header{--tour:var(--primary);}
body:has(.kb[data-tour="ALL"]) .page-header{--tour:#1c3f94;}
body.dark:has(.kb[data-tour="ALL"]) .page-header{--tour:#8fb0ff;}
.page-eye{font-size:11px;font-weight:700;letter-spacing:.24em;margin-bottom:6px;color:color-mix(in srgb,var(--tour) 68%,var(--ink));}
.page-title .ttag:empty{display:none;}
.page-title .rk-help-btn{width:44px;height:44px;}
.page-sub{font-size:13px;font-weight:400;line-height:1.6;color:var(--ink2);}
.kb-tip{flex-basis:100%;margin-top:-6px;font-family:"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;font-size:13px;
    font-weight:400;color:var(--muted);display:inline-flex;align-items:center;}
.kb-tip-ic{display:inline-flex;color:#1c3f94;}
.kb-tip-ic svg{width:14px;height:14px;}
body.dark .kb-tip-ic{color:#8fb0ff;}

.kb{--mono:'Space Mono',monospace;--serif:"Songti SC","STSong",serif;--on-me:#fff;gap:20px;}
body.dark .kb,body.dark .rk-modal{--on-me:#06142a;}
.kb[data-tour="ALL"],.rk-modal[data-tour="ALL"]{--tour:var(--me);}
/* podium fills: medal colours, darkened until white text passes 4.5:1 in every theme */
.kb,.rk-modal{--pod1:var(--rank1);--pod2:color-mix(in srgb,var(--rank2) 84%,#051420);--pod3:color-mix(in srgb,var(--rank3) 78%,#051420);}
body.dark .kb,body.dark .rk-modal{--pod1:color-mix(in srgb,var(--rank1) 48%,#051420);--pod2:color-mix(in srgb,var(--rank2) 60%,#051420);
    --pod3:color-mix(in srgb,var(--rank3) 48%,#051420);}
.kb [hidden]{display:none !important;}
.kb-chev{flex-shrink:0;transition:transform .2s ease-out;}
[aria-expanded="true"]>.kb-chev{transform:rotate(180deg);}
.kb .kb-link{display:inline-flex;align-items:center;gap:4px;min-height:44px;padding:0;border:0;background:transparent;color:var(--me);
    font-size:13px;font-weight:700;white-space:nowrap;}
.kb .kb-link:hover{text-decoration:underline;text-underline-offset:3px;}
.kb-tour{flex-shrink:0;font-size:11px;font-style:normal;font-weight:700;line-height:1.6;padding:0 7px;border-radius:999px;}
.kb-tour::after{content:attr(data-t);}
.kb-tour[data-t="ATP"]{background:var(--secondary-dim);color:color-mix(in srgb,var(--secondary) 62%,var(--ink));}
.kb-tour[data-t="WTA"]{background:var(--primary-dim);color:var(--primary-dark);}

/* board / range switches, level chips, search */
.kb-bar-top,.kb-bar-lv{display:flex;align-items:center;gap:12px;padding:12px 20px;}
.kb-bar-lv{border-top:1px solid var(--border2);}
.kb-seg{display:flex;gap:3px;padding:3px;background:var(--surface2);border:1px solid var(--border);border-radius:999px;}
.kb-seg a{display:flex;align-items:center;justify-content:center;min-height:36px;padding:0 18px;border-radius:999px;font-size:13px;font-weight:700;
    white-space:nowrap;color:var(--muted);text-decoration:none;transition:background-color .18s,color .18s;}
.kb-seg a:hover{color:var(--me);}
.kb-seg a[aria-current="page"]{background:var(--me);color:var(--on-me);}
.kb-count{margin-left:auto;font-size:13px;color:var(--muted);}
.kb-lbl{flex-shrink:0;font-size:12px;font-weight:700;color:var(--muted);}
.kb-chips{display:flex;gap:8px;min-width:0;}
.kb-chips button{flex-shrink:0;min-height:36px;padding:0 14px;border-radius:999px;border:1px solid var(--border);background:var(--surface);
    color:var(--muted);font-size:13px;white-space:nowrap;transition:background-color .18s,color .18s,border-color .18s;}
.kb-chips button:hover{border-color:var(--me-rim);color:var(--me);}
.kb-chips button[aria-pressed="true"]{background:var(--me);border-color:var(--me);color:var(--on-me);font-weight:700;}
.kb-q{display:flex;align-items:center;gap:6px;min-height:36px;padding:0 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);color:var(--muted);}
.kb-q svg{flex-shrink:0;}
.kb-q input{flex:1;min-width:0;width:100%;border:0;outline:0;background:transparent;color:var(--ink);font:inherit;font-size:13px;font-weight:400;-webkit-appearance:none;appearance:none;}
.kb .kb-q input:focus-visible{outline:0;}
.kb-q:focus-within,.kb-q.on{border-color:var(--me);}
.kb-q-m,.kb-sorts,.kb-cards{display:none;}

/* podium: name on top, total in the step */
.kb-pod{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;align-items:end;min-height:165px;}
.kb-p{order:3;min-width:0;display:flex;flex-direction:column;gap:10px;padding:0;border:0;background:transparent;color:var(--ink);font:inherit;text-align:center;
    border-radius:12px 12px 0 0;transition:transform .2s ease-out;}
.kb-p[data-r="1"]{order:2;}.kb-p[data-r="2"]{order:1;}
.kb-p-name{display:flex;align-items:center;justify-content:center;gap:8px;min-width:0;padding:0 12px;font-family:var(--serif);font-size:20px;font-weight:700;line-height:1.35;}
.kb-p-name b{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.kb-p-name .kb-tour{font-family:"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;}
.kb-step{display:flex;align-items:center;justify-content:center;gap:6px;height:128px;border-radius:12px 12px 0 0;background:var(--pod1);color:#fff;font-size:13px;
    white-space:nowrap;animation:kbStep .3s cubic-bezier(.22,.68,0,1) both;}
.kb-step b{font-family:var(--mono);font-size:28px;line-height:1;}
.kb-p[data-r="2"] .kb-step{height:96px;background:var(--pod2);}
.kb-p[data-r="3"] .kb-step{height:68px;background:var(--pod3);}
.kb-p.wait .kb-step{background:transparent;border:1px dashed color-mix(in srgb,var(--ink) 30%,transparent);border-bottom:0;color:var(--muted);}
@keyframes kbStep{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}

/* table (desktop) */
.kb-list{background:var(--surface);border:1px solid var(--border);border-radius:12px;min-width:0;}
.kb-table{width:100%;table-layout:fixed;border-collapse:separate;border-spacing:0;font-size:14px;color:var(--ink);}
.kb-table .c-rank{width:92px;}.kb-table .c-name{width:20%;}.kb-table .c-kills{width:23%;}.kb-table .c-rate{width:12%;}
.kb-table .c-max{width:16%;}.kb-table .c-n{width:12%;}.kb-table .c-log{width:136px;}
.kb-table th,.kb-table td{padding:0 7px;text-align:left;font-weight:400;vertical-align:middle;}
.kb-table tr>:first-child{padding-left:20px;}.kb-table tr>:last-child{padding-right:20px;}
.kb-th th{position:sticky;top:0;z-index:6;height:44px;background:var(--th-bg);color:#c4dbe8;font-size:12px;font-weight:700;}
.kb-th th:not(:last-child){box-shadow:1px 0 0 var(--th-bg);}
.kb-filters th:not(:last-child){box-shadow:1px 0 0 var(--filter-bg);}
.kb-th th:first-child{border-radius:11px 0 0 0;}.kb-th th:last-child{border-radius:0 11px 0 0;}
.kb-th button{display:inline-flex;align-items:center;gap:4px;min-height:44px;padding:0;border:0;background:transparent;color:inherit;font-size:12px;font-weight:700;white-space:nowrap;}
.kb-th button:hover,.kb-th th:is([aria-sort="ascending"],[aria-sort="descending"]) button{color:#fff;}
.kb-filters th{position:sticky;top:44px;z-index:5;height:48px;background:var(--filter-bg);border-bottom:1px solid var(--border2);}
.kb-filters th:has([aria-expanded="true"]){z-index:7;}
.kb-filters .kb-link{min-height:36px;}
.kb-fbtn{display:flex;align-items:center;justify-content:space-between;gap:4px;width:100%;min-height:36px;padding:0 8px;border:1px solid var(--border);border-radius:8px;
    background:var(--surface);color:var(--muted);font-size:12px;white-space:nowrap;transition:border-color .15s,color .15s;}
.kb-fbtn span{overflow:hidden;text-overflow:ellipsis;}
.kb-fbtn.on,.kb-fbtn[aria-expanded="true"]{border-color:var(--me);}
.kb-fbtn.on{background:linear-gradient(var(--me-dim),var(--me-dim)) var(--surface);color:var(--me);font-weight:700;}
.kb-fpop{top:46px;left:7px;width:240px;padding:12px;gap:10px;font-size:12px;}
.kb-filters th:is(:nth-child(5),:nth-child(6)) .kb-fpop{left:auto;right:7px;}
.kb-fpop .rk-eye{color:var(--me);letter-spacing:.1em;}
.kb-fpop .filter-slider-readout{margin:0;gap:8px;}
.kb-fpop .filter-slider-readout input[type=number]{flex:1;width:auto;min-width:0;min-height:40px;border-radius:8px;font-size:14px;}
.kb-fpop .filter-slider-readout input[type=number]:focus{border-color:var(--me);}
.kb-fpop .filter-slider-range{margin:0 2px;}
.kb-fpop .filter-slider-fill{background:var(--me);}
.kb-fpop .filter-slider-range input[type=range]::-webkit-slider-thumb{width:18px;height:18px;background:var(--me);}
.kb-fpop .filter-slider-range input[type=range]::-moz-range-thumb{width:18px;height:18px;background:var(--me);}
.kb-fpop-ft{display:flex;justify-content:space-between;}
.kb-row td{height:52px;border-top:1px solid var(--border2);transition:background-color .15s;}
.kb-row:first-child td{border-top:0;}
.kb-row{cursor:pointer;}
.kb-row:hover td{background:var(--row-hover);}
.kb-row.open td{background:var(--me-dim);}
.kb-row.open td:first-child{box-shadow:inset 3px 0 0 var(--me);}
.kb-num{font-family:var(--mono);}
.kb-rank{font-family:var(--mono);font-weight:700;color:var(--muted);}
.kb-rank[data-r="1"]{color:color-mix(in srgb,var(--rank1) 88%,var(--ink));}.kb-rank[data-r="2"]{color:color-mix(in srgb,var(--rank2) 84%,var(--ink));}
.kb-rank[data-r="3"]{color:color-mix(in srgb,var(--rank3) 74%,var(--ink));}
.kb-name{display:flex;align-items:center;gap:8px;min-width:0;}
.kb-name b{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.kb-kills{display:grid;grid-template-columns:44px minmax(0,1fr);gap:10px;align-items:center;padding-right:8px;}
.kb-kills b{font-family:var(--mono);font-size:15px;}
.kb-bar-t{display:block;height:6px;border-radius:3px;background:var(--border2);overflow:hidden;}
.kb-bar-t i{display:block;height:100%;border-radius:3px;background:var(--primary);}
.kb-bar-t i[data-t="ATP"]{background:var(--secondary);}
.kb-none{font-size:13px;color:var(--muted);}

/* record drawer */
.kb-drw>td{padding:0 20px 14px;background:var(--surface);}
.kb-log{padding:10px 20px 6px 22px;border:1px solid var(--me-rim);border-top:0;border-radius:0 0 12px 12px;background:var(--surface);
    box-shadow:inset 3px 0 0 var(--me),0 10px 24px rgba(5,20,32,.10);transform-origin:top;animation:kbDrawer .24s cubic-bezier(.22,.68,0,1) both;}
body.dark .kb-log{box-shadow:inset 3px 0 0 var(--me),0 10px 24px rgba(0,0,0,.4);}
.kb-log .rk-eye{display:block;color:var(--me);}
.kb-log-h{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;padding:2px 0 8px;font-size:12px;color:var(--muted);}
.kb-log-h b{font-family:var(--serif);font-size:15px;color:var(--ink);}
.kb-log-h em{font-style:normal;font-weight:700;padding:2px 10px;border-radius:999px;background:var(--me-dim);color:var(--me);white-space:nowrap;}
.kb-log ol{list-style:none;margin:0;padding:0;}
.kb-rec{position:relative;display:grid;grid-template-columns:28px minmax(0,1.25fr) 80px minmax(0,1fr) minmax(60px,.95fr) 72px;gap:14px;align-items:center;min-height:44px;
    border-top:1px solid var(--border2);font-size:14px;}
.kb-rec-i{font-family:var(--mono);font-size:12px;color:var(--muted);}
.kb-ev{display:flex;align-items:center;gap:8px;min-width:0;}
.kb-ev :is(a,b){min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:700;color:var(--primary-dark);text-decoration:none;}
.kb-ev b{color:var(--ink);}
.kb-ev a:hover{text-decoration:underline;text-underline-offset:3px;}
.kb-lv{flex-shrink:0;font-size:11px;font-weight:700;line-height:1.6;padding:0 7px;border-radius:6px;background:color-mix(in srgb,var(--sf) 12%,transparent);
    color:color-mix(in srgb,var(--sf-ink) 80%,var(--ink));}
.kb-rd{font-size:13px;color:var(--muted);}
.kb-vs{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.kb-vs i{font-style:normal;margin-right:8px;color:var(--muted);}
.kb-vs.none{color:var(--muted);}
.kb-rec .kb-bar-t i{background:var(--me);opacity:.4;}
.kb-k{text-align:right;font-size:12px;color:var(--muted);white-space:nowrap;}
.kb-k b{font-family:var(--mono);font-size:15px;color:var(--ink);}
.kb-rec:first-child .kb-bar-t i{opacity:1;}
.kb-rec:first-child .kb-k b{color:var(--me);}
@keyframes kbDrawer{from{opacity:0;transform:translateY(-8px)}to{opacity:1;transform:none}}

/* one-line hints and footer */
.kb-hint{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;min-height:46px;padding:0 16px;border:1px dashed color-mix(in srgb,var(--ink) 22%,transparent);border-radius:12px;
    font-size:13px;color:var(--muted);}
.kb-list .kb-hint{margin:14px 20px;}
.kb-hint b{color:var(--ink2);}
.kb-hint>:is(a,button):last-child{margin-left:auto;}
.kb-hint a{display:inline-flex;align-items:center;min-height:44px;font-weight:700;color:var(--me);text-decoration:none;}
.kb-foot{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:44px;padding:0 20px;border-top:1px solid var(--border2);border-radius:0 0 12px 12px;
    background:var(--surface2);font-size:12px;color:var(--muted);}

/* 使用说明 previews */
.hp-kb-duo{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;}
.hp-kb-side{display:flex;flex-direction:column;gap:8px;padding:12px 14px;border-radius:10px;border:1px solid var(--border);border-top:3px solid var(--secondary);background:var(--surface);font-size:12px;}
.hp-kb-side.win{border-top-color:var(--primary);}
.hp-kb-side em{font-style:normal;font-family:'Space Mono',monospace;font-size:11px;font-weight:700;color:var(--muted);}
.hp-kb-side b{font-family:"Songti SC","STSong",serif;font-size:17px;}
.hp-kb-side b i{font-family:"PingFang SC","Noto Sans SC",sans-serif;font-style:normal;font-size:12px;padding:1px 8px;border-radius:999px;background:var(--ok-bg);color:var(--ok);}
.hp-kb-side b i.lose{background:var(--bad-bg);color:var(--bad);}
.hp-kb-side strong{font-family:'Space Mono',monospace;font-size:24px;line-height:1;color:var(--me);animation:hpMenu 2.4s ease-in-out infinite alternate;}
.hp-kb-out{display:flex;flex-wrap:wrap;gap:4px;animation:kbOut 2.4s ease-out infinite alternate;}
.hp-kb-out i{font-style:normal;font-size:11px;padding:1px 8px;border-radius:999px;background:var(--surface2);border:1px solid var(--border);}
.hp-kb-rows b{display:inline-flex;align-items:center;gap:8px;}
.hp-kb-pod{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;align-items:end;}
.hp-kb-pod span{display:flex;flex-direction:column;gap:4px;text-align:center;}
.hp-kb-pod i{display:flex;align-items:center;justify-content:center;height:48px;border-radius:6px 6px 0 0;background:var(--pod2);color:#fff;font-family:'Space Mono',monospace;
    font-style:normal;font-size:15px;font-weight:700;animation:kbStep .4s ease-out both;}
.hp-kb-pod span:nth-child(2) i{height:68px;background:var(--pod1);}
.hp-kb-pod span:nth-child(3) i{height:36px;background:var(--pod3);}
.hp-kb-sum{display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:8px;}
.hp-kb-sum b{font-family:'Space Mono',monospace;}
.hp-kb-row{display:flex;align-items:center;gap:12px;padding:10px 14px;border-radius:10px;border:1px solid var(--border);background:var(--surface);}
.hp-kb-row .hp-blue{position:relative;margin-left:auto;display:inline-flex;align-items:center;gap:4px;}
.hp-kb-row .hp-ping{inset:-5px -10px;}
.hp-kb-row .kb-chev{transform:rotate(180deg);}
.hp-kb-row b:nth-child(odd){font-family:'Space Mono',monospace;}
.hp-kb-log{margin:-12px 10px 0;padding:6px 12px;border:1px solid var(--me-rim);border-top:0;border-radius:0 0 10px 10px;background:var(--surface);box-shadow:inset 3px 0 0 var(--me);
    animation:hpMenu 2.4s ease-in-out infinite alternate;}
.hp-kb-log span{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr) auto;gap:8px;padding:6px 0;font-size:12px;}
.hp-kb-log i,.hp-kb-log em{font-style:normal;color:var(--muted);}
.hp-kb-log em{color:var(--me);font-weight:700;}
@keyframes kbOut{0%,35%{opacity:1;transform:none}65%,100%{opacity:.3;transform:translateY(6px)}}

@media(hover:hover){.kb-p:not(.wait):hover{transform:translateY(-2px);}}
@media(max-width:1000px){
    .kb-bar-top{flex-wrap:wrap;}
    .kb-table .c-rank{width:90px;}.kb-table .c-log{width:118px;}.kb-table .c-name{width:30%;}.kb-table .c-kills{width:14%;}
    .kb-kills{display:block;}.kb-kills .kb-bar-t{display:none;}
    .kb-th button{white-space:normal;text-align:left;line-height:1.25;}
    .kb-rec{grid-template-columns:20px minmax(0,1.6fr) 64px minmax(0,1fr) 60px;}
    .kb-rec .kb-bar-t{display:none;}
}
@media(max-width:720px){
    .page-eye{font-size:13px;letter-spacing:.06em;margin-bottom:4px;}
    .page-title{font-size:26px;gap:8px;}
    .page-header{padding-left:14px;margin-bottom:16px;}
    .kb{gap:14px;}
    .kb-bar{display:flex;flex-direction:column;gap:8px;padding:12px;}
    .kb-bar-top,.kb-bar-lv{padding:0;border:0;gap:8px;}
    .kb-seg{flex:1 0 100%;}
    .kb-seg a{flex:1;min-height:44px;padding:0 4px;font-size:14px;}
    .kb-count,.kb-bar-lv .kb-lbl{display:none;}
    .kb-chips{gap:6px;overflow-x:auto;scrollbar-width:none;}
    .kb-chips::-webkit-scrollbar{display:none;}
    .kb-chips button{min-height:44px;}
    .kb-bar-lv{margin-right:-12px;}
    .kb-bar-lv .kb-chips{padding-right:12px;}
    .kb-q-m{display:flex;gap:8px;min-height:44px;padding:0 14px;border-radius:999px;}
    .kb-q-m input{font-size:16px;}
    .kb-pod{gap:6px;min-height:126px;}
    .kb-p{gap:6px;}
    .kb-p-name{flex-direction:column-reverse;gap:2px;padding:0;font-size:15px;}
    .kb-p-name b{max-width:100%;white-space:normal;overflow-wrap:anywhere;}
    .kb-step{height:100px;border-radius:10px 10px 0 0;font-size:12px;gap:4px;}
    .kb-step b{font-size:24px;}
    .kb-p[data-r="2"] .kb-step{height:76px;}.kb-p[data-r="3"] .kb-step{height:54px;}
    .kb-sorts{display:flex;align-items:center;margin-right:-12px;padding-right:12px;}
    .kb-list{border:0;background:transparent;}
    .kb-table{display:none;}
    .kb-cards{display:flex;flex-direction:column;gap:10px;}
    .kb-card{background:var(--surface);border:1px solid var(--border);border-radius:12px;}
    .kb-card.open{border-color:var(--me-rim);background:linear-gradient(var(--me-dim),var(--me-dim)) var(--surface);box-shadow:inset 3px 0 0 var(--me);}
    .kb-card-b{display:grid;grid-template-columns:30px minmax(0,1fr) auto 16px;gap:2px 8px;align-items:center;width:100%;min-height:64px;padding:10px 12px;border:0;
        background:transparent;color:var(--ink);font:inherit;text-align:left;}
    .kb-card-b .kb-name{gap:6px;font-size:16px;}
    .kb-card-b .kb-k b{font-size:17px;}
    .kb-card-b .s{grid-column:2/-1;font-size:12px;color:var(--muted);}
    .kb-log{margin:0 12px;padding:10px 0 4px;border:0;border-top:1px solid var(--border2);border-radius:0;background:transparent;box-shadow:none;}
    body.dark .kb-log{box-shadow:none;}
    .kb-rec{grid-template-columns:minmax(0,1fr) auto;gap:2px 12px;min-height:56px;padding:8px 0;}
    .kb-rec-i{display:none;}
    .kb-ev{grid-area:1/1;}
    .kb-sub{grid-area:2/1;font-size:12px;color:var(--muted);}
    .kb-rec .kb-k{grid-area:1/2/3/3;}
    .kb-ev a::after{content:"";position:absolute;inset:0;}
    .kb-hint{padding:0 14px;}
    .kb-list .kb-hint{margin:0;}
    .kb-foot{flex-direction:column;justify-content:center;gap:2px;padding:10px 0 0;border:0;background:transparent;}
    .kb-foot .kb-link{font-size:14px;}
    .hp-kb-duo{gap:8px;}
    .hp-kb-side{padding:10px;}
}
@media(prefers-reduced-motion:reduce){.hp-kb-out{opacity:.5;}}
"""


JS_KILLER = r"""
(function(){
function ready(fn){ if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',fn); else fn(); }
ready(function(){
  const root=document.getElementById('kb'); if(!root) return;
  const $=id=>document.getElementById(id);
  let C; try{ C=JSON.parse($('kbCfg').textContent); }catch(e){ return; }
  const D=window.__KB||{}, W=C.text, LV=C.levels, KILLER=C.board==='killer', ALL=C.tours.length>1;
  const HELP_KEY='ts.help.killer.v1', STEP=50, TOP_RECS=5;
  const phone=window.matchMedia('(max-width:720px)');
  const still=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const CHEV='<svg class="kb-chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
  if(C.tours.some(t=>!D[t])){ $('kbCount').textContent='数据没有加载成功，请刷新页面'; return; }

  // ── ranking ──
  // records: [loser, event, round, winner or -1, kills], costliest first; picks / wins: [player, season, level, n]
  const cache={};
  function ranked(lv){
    const key=String(lv); if(cache[key]) return cache[key];
    const out=[];
    C.tours.forEach(t=>{
      const d=D[t], by=new Map();
      const get=p=>{ if(!by.has(p)) by.set(p,{id:t+p,t,name:d.players[p],kills:0,max:0,n:0,den:0,recs:[]}); return by.get(p); };
      const okLv=l=>lv<0||l===lv;
      if(KILLER) d.picks.forEach(r=>{ if((!C.season||r[1]===C.season)&&okLv(r[2])){ const o=get(r[0]); o.den+=r[3]; o.n=o.den; } });
      d.records.forEach(r=>{
        const e=d.events[r[1]], who=KILLER?r[0]:r[3], vs=KILLER?r[3]:r[0];
        if(who<0||(C.season&&e[0]!==C.season)||!okLv(e[2])) return;
        const o=get(who); o.kills+=r[4]; o.max=Math.max(o.max,r[4]); if(!KILLER) o.n++;
        o.recs.push({e,round:r[2],vs:vs<0?'':d.players[vs],k:r[4]});
      });
      if(!KILLER) d.wins.forEach(r=>{ if((!C.season||r[1]===C.season)&&okLv(r[2])&&by.has(r[0])) by.get(r[0]).den+=r[3]; });
      by.forEach(o=>{ o.rate=o.den?o.kills/o.den*(KILLER?100:1):-1; out.push(o); });
    });
    out.sort((a,b)=>b.kills-a.kills||b.rate-a.rate||b.max-a.max);
    out.forEach((o,i)=>{ o.rank=i+1; });
    return cache[key]=out;
  }
  const rateText=o=>o.den?o.rate.toFixed(2)+(KILLER?'%':''):'-';
  const lvName=(l,t)=>(/^\d/.test(LV[l])&&t?t:'')+LV[l];

  // ── state ──
  const NUM=['rank','kills','rate','max','n'], SORTS=[['kills',W.kills],['rate',W.rate],['max','最高单次'],['n',W.n]];
  const st={lv:-1,q:'',f:{},sort:'',dir:-1,open:'',all:false,lim:STEP};
  const levels=LV.map((_,l)=>l).filter(l=>C.tours.some(t=>D[t].events.some(e=>e[2]===l&&(!C.season||e[0]===C.season))));
  // #lv=1000 carries the level across the board / range links
  const hash=/(?:^#|&)lv=([^&]+)/.exec(location.hash);
  if(hash){ let v=''; try{ v=decodeURIComponent(hash[1]); }catch(e){} const l=LV.indexOf(v); if(levels.includes(l)) st.lv=l; }
  let base=[], list=[];

  function extent(k){
    if(!base.length) return [0,0];
    let a=Infinity,z=-Infinity; base.forEach(o=>{ a=Math.min(a,o[k]); z=Math.max(z,o[k]); });
    return [Math.floor(Math.max(0,a)),Math.ceil(z)];
  }
  const collator=new Intl.Collator('zh');
  function compute(){
    base=ranked(st.lv);
    const terms=st.q.toLowerCase().split(/[,，、;；\s]+/).filter(Boolean);
    list=base.filter(o=>(!terms.length||terms.some(x=>o.name.toLowerCase().includes(x)))
      &&Object.keys(st.f).every(k=>o[k]>=st.f[k][0]&&o[k]<=st.f[k][1]));
    if(st.sort){ const k=st.sort; list.sort((a,b)=>(k==='name'?collator.compare(a.name,b.name):a[k]-b[k])*st.dir||a.rank-b.rank); }
  }

  // ── markup ──
  const tourChip=o=>ALL?'<i class="kb-tour" data-t="'+o.t+'"></i>':'';
  const nameCell=o=>'<span class="kb-name"><b title="'+esc(o.name)+'">'+esc(o.name)+'</b>'+tourChip(o)+'</span>';
  function recHtml(r,o,i){
    const e=r.e, label=e[0]+' '+e[1];
    const ev=e[4]?'<a href="events/'+e[0]+'/'+D[o.t].code+'_'+esc(e[4])+'.html" title="查看赛事战报">'+esc(label)+'</a>':'<b>'+esc(label)+'</b>';
    const where='<span class="kb-ev">'+ev+'<span class="kb-lv" data-sf="'+e[3]+'">'+esc(lvName(e[2],o.t))+'</span></span>';
    const k='<span class="kb-k"><b>'+r.k+'</b> 人</span>';
    const vs=r.vs?'<i>'+W.verb+'</i>'+esc(r.vs):'对手待更新';
    if(phone.matches) return '<li class="kb-rec">'+where+'<span class="kb-sub">'+esc(r.round)+' · '+(r.vs?W.verb+' '+esc(r.vs):vs)+'</span>'+k+'</li>';
    return '<li class="kb-rec"><span class="kb-rec-i">'+(i+1)+'</span>'+where+'<span class="kb-rd">'+esc(r.round)+'</span><span class="kb-vs'+(r.vs?'':' none')+'">'+vs+'</span>'
      +'<span class="kb-bar-t" aria-hidden="true"><i style="width:'+Math.max(1,Math.round(r.k/(o.max||1)*100))+'%"></i></span>'+k+'</li>';
  }
  function logHtml(o){
    const recs=st.all?o.recs:o.recs.slice(0,TOP_RECS);
    return '<div class="kb-log" id="kbLog" role="region" aria-label="'+esc(o.name+' '+W.log)+'"><span class="rk-eye">'+W.logEye+' · '+(C.season||'All time')+'</span>'
      +'<div class="kb-log-h"><b>'+(phone.matches?'':esc(o.name)+' · ')+W.log+'</b><em>'+W.total+' '+o.kills+' 人</em>'
      +'<span>'+o.recs.length+' '+W.many+(st.lv>=0?' · 仅 '+LV[st.lv]:'')+' · 按人数排序</span></div>'
      +'<ol>'+recs.map((r,i)=>recHtml(r,o,i)).join('')+'</ol>'
      +(o.recs.length>TOP_RECS?'<button type="button" class="kb-link" data-all aria-expanded="'+st.all+'">'+(st.all?'收起，只看前 '+TOP_RECS+' 条':'展开全部 '+o.recs.length+' 条')+CHEV+'</button>':'')+'</div>';
  }
  const toggleAttrs=o=>' data-open="'+o.id+'" aria-expanded="'+(st.open===o.id)+'"';
  function rowHtml(o){
    const top=base[0].kills||1;
    return '<tr class="kb-row" data-id="'+o.id+'"><td><span class="kb-rank" data-r="'+o.rank+'">'+o.rank+'</span></td><td>'+nameCell(o)+'</td>'
      +'<td><span class="kb-kills"><b>'+o.kills+'</b><span class="kb-bar-t" aria-hidden="true"><i data-t="'+o.t+'" style="width:'+Math.round(o.kills/top*100)+'%"></i></span></span></td>'
      +'<td class="kb-num">'+rateText(o)+'</td><td class="kb-num">'+o.max+'</td><td class="kb-num">'+o.n+'</td><td>'
      +(o.recs.length?'<button type="button" class="kb-link"'+toggleAttrs(o)+' aria-label="'+esc(o.name+' '+W.log+'，'+o.recs.length+' '+W.many)+'">'+o.recs.length+' '+W.many+CHEV+'</button>':'<span class="kb-none">'+W.none+'</span>')+'</td></tr>';
  }
  function cardHtml(o){
    return '<article class="kb-card" data-id="'+o.id+'"><button type="button" class="kb-card-b"'+(o.recs.length?toggleAttrs(o):' disabled')+'>'
      +'<span class="kb-rank" data-r="'+o.rank+'">'+o.rank+'</span>'+nameCell(o)+'<span class="kb-k"><b>'+o.kills+'</b> 人</span>'+(o.recs.length?CHEV:'<span></span>')
      +'<span class="s">'+W.rate+' '+rateText(o)+' · '+W.n+' '+o.n+(o.recs.length?' · 最高单次 '+o.max:' · '+W.none)+'</span></button></article>';
  }

  // ── painting ──
  const pressed=(on,attrs,label)=>'<button type="button" '+attrs+' aria-pressed="'+on+'">'+esc(label)+'</button>';
  function paintLevels(){
    $('kbLevels').innerHTML=pressed(st.lv<0,'data-lv="-1"','全部')+levels.map(l=>pressed(st.lv===l,'data-lv="'+l+'"',lvName(l,ALL?'':C.tours[0]))).join('');
    const h=st.lv<0?'':'#lv='+encodeURIComponent(LV[st.lv]);
    root.querySelectorAll('.kb-seg a').forEach(a=>{ a.href=a.getAttribute('href').split('#')[0]+h; });
    try{ history.replaceState(null,'',location.pathname+location.search+h); }catch(e){}
  }
  function paintPodium(){
    const pod=base.filter(o=>o.kills>0).slice(0,3), box=$('kbPod');
    box.hidden=!!st.q.trim()||Object.keys(st.f).length>0||!pod.length;
    if(box.hidden) return;
    box.innerHTML=[0,1,2].map(i=>{ const o=pod[i];
      if(!o) return '<div class="kb-p wait" data-r="'+(i+1)+'"><span class="kb-step">虚位以待</span></div>';
      return '<button type="button" class="kb-p" data-r="'+(i+1)+'" data-pod="'+o.id+'" aria-label="第 '+(i+1)+' 名 '+esc(o.name)+'，'+o.kills+' '+W.unit+'，查看'+W.log+'">'
        +'<span class="kb-p-name"><b>'+esc(o.name)+'</b>'+tourChip(o)+'</span><span class="kb-step"><b>'+o.kills+'</b>'+(phone.matches?'人':W.unit)+'</span></button>';
    }).join('');
  }
  function paintHead(){
    const cur=st.sort||'kills', up=!!st.sort&&st.dir>0;
    root.querySelectorAll('.kb-th th[data-k]').forEach(th=>{ const on=th.dataset.k===cur;
      th.setAttribute('aria-sort',on?(up?'ascending':'descending'):'none');
      th.querySelector('button span').textContent=on?(up?'↑':'↓'):'↕'; });
    $('kbSorts').innerHTML='<span class="kb-lbl" aria-hidden="true">排序</span>'+SORTS.map(([k,l])=>pressed(k===cur,'data-sort="'+k+'"',l+(k===cur?(up?' ↑':' ↓'):''))).join('');
    root.querySelectorAll('.kb-fbtn').forEach(b=>{ const r=st.f[b.dataset.f]; b.classList.toggle('on',!!r); b.firstElementChild.textContent=r?r[0]+' ~ '+r[1]:'全部'; });
    const dirty=!!st.q.trim()||Object.keys(st.f).length>0||st.lv>=0;
    root.querySelector('.kb-filters [data-reset]').hidden=!dirty;
    root.querySelectorAll('.kb-q').forEach(q=>q.classList.toggle('on',!!st.q.trim()));
  }
  function paintRows(){
    const shown=list.slice(0,st.lim), ph=phone.matches;
    $('kbRows').innerHTML=ph?'':shown.map(rowHtml).join('');
    $('kbCards').innerHTML=ph?shown.map(cardHtml).join(''):'';
    $('kbNone').hidden=list.length>0;
    $('kbNoneT').textContent=st.q.trim()?'没有找到“'+st.q.trim()+'”，换个名字，或清除筛选':'放宽数值范围，或清除筛选';
    $('kbFoot').textContent='显示 '+shown.length+' / '+base.length+' 名球员 · '+W.formula;
    $('kbMore').hidden=list.length<=st.lim;
    $('kbCount').textContent=(C.season?C.season+' 赛季':'历年总榜')+' · '+list.length+' 名球员';
    paintLog();
  }
  // the open player's records sit right under that row / inside that card
  function paintLog(){
    const old=$('kbLog'); if(old) (old.closest('.kb-drw')||old).remove();
    root.querySelectorAll('[data-id].open').forEach(x=>x.classList.remove('open'));
    root.querySelectorAll('[data-open]').forEach(b=>b.setAttribute('aria-expanded',String(b.dataset.open===st.open)));
    const o=st.open&&list.find(x=>x.id===st.open), host=o&&root.querySelector('[data-id="'+o.id+'"]');
    if(!host) return;
    host.classList.add('open');
    if(phone.matches) host.insertAdjacentHTML('beforeend',logHtml(o));
    else host.insertAdjacentHTML('afterend','<tr class="kb-drw"><td colspan="7">'+logHtml(o)+'</td></tr>');
  }
  function update(){ compute(); paintHead(); paintPodium(); paintRows(); }
  function toggle(id){ st.open=st.open===id?'':id; st.all=false; paintLog(); }
  function setSort(k){
    const first=k==='rank'||k==='name'?1:-1, cur=st.sort||'kills', dir=st.sort?st.dir:-1;
    if(cur!==k){ st.sort=k; st.dir=first; }
    else if(dir===first){ st.sort=k; st.dir=-first; }
    else{ st.sort=''; st.dir=-1; }
    st.lim=STEP; update();
  }
  function reset(){ st.q=''; st.f={}; st.lv=-1; st.lim=STEP; closePop(); root.querySelectorAll('[data-q]').forEach(i=>{ i.value=''; }); paintLevels(); update(); }

  // ── range filter popover ──
  let pop=null;
  function closePop(focus){ if(!pop) return; const b=pop.btn; pop.el.remove(); b.setAttribute('aria-expanded','false'); pop=null; if(focus) b.focus({preventScroll:true}); }
  function openPop(btn){
    const k=btn.dataset.f, [min,max]=extent(k), cur=st.f[k]||[min,max], label=k==='rank'?'排名':W[k];
    const el=document.createElement('div');
    el.className='rk-pop kb-fpop'; el.setAttribute('role','dialog'); el.setAttribute('aria-label',label+'范围');
    const num=(i,t)=>'<input type="number" data-i="'+i+'" step="any" aria-label="'+t+'">', rng=i=>'<input type="range" data-i="'+i+'" min="'+min+'" max="'+max+'" step="1" aria-label="'+label+(i?'最大值':'最小值')+'滑块">';
    el.innerHTML='<span class="rk-eye">'+label+(k==='rate'&&KILLER?'（%）':'')+' · Range</span><div class="filter-slider-readout">'+num(0,'最小值')+'<span class="filter-slider-sep">~</span>'+num(1,'最大值')+'</div>'
      +'<div class="filter-slider-range"><span class="filter-slider-track"></span><span class="filter-slider-fill"></span>'+rng(0)+rng(1)+'</div>'
      +'<div class="kb-fpop-ft"><button type="button" class="kb-link" data-clear>清除</button><button type="button" class="kb-link" data-done>完成</button></div>';
    const nums=[...el.querySelectorAll('[type=number]')], rngs=[...el.querySelectorAll('[type=range]')], fill=el.querySelector('.filter-slider-fill');
    const pct=v=>Math.max(0,Math.min(100,(v-min)/((max-min)||1)*100));
    const draw=(v,skip)=>{ [nums,rngs].forEach(g=>g.forEach((x,i)=>{ if(x!==skip) x.value=v[i]; })); fill.style.left=pct(v[0])+'%'; fill.style.right=(100-pct(v[1]))+'%'; };
    const set=(v,skip)=>{ draw(v,skip); if(v[0]<=min&&v[1]>=max) delete st.f[k]; else st.f[k]=v; st.lim=STEP; update(); };
    el.addEventListener('input',e=>{ const x=e.target, i=Number(x.dataset.i), v=(st.f[k]||[min,max]).slice(), n=parseFloat(x.value);
      v[i]=isNaN(n)?[min,max][i]:n;
      if(x.type==='range'&&v[0]>v[1]) v[i]=v[1-i];
      set(v,x.type==='range'&&v[i]!==n?null:x); });
    el.addEventListener('click',e=>{ if(e.target.closest('[data-clear]')) set([min,max]); else if(e.target.closest('[data-done]')) closePop(true); });
    draw(cur); btn.parentNode.appendChild(el); btn.setAttribute('aria-expanded','true'); pop={el,btn}; nums[0].focus({preventScroll:true});
  }

  // ── events ──
  root.addEventListener('click',e=>{
    const hit=s=>e.target.closest(s); let b;
    if((b=hit('.kb-fbtn'))){ const same=pop&&pop.btn===b; closePop(); if(!same) openPop(b); return; }
    if(hit('[data-reset]')){ reset(); return; }
    if((b=hit('[data-lv]'))){ st.lv=Number(b.dataset.lv); st.open=''; st.f={}; st.lim=STEP; closePop(); paintLevels(); update(); const on=root.querySelector('#kbLevels [aria-pressed="true"]'); if(on) on.focus({preventScroll:true}); return; }
    if((b=hit('[data-sort]'))){ const k=b.dataset.sort, chip=!!b.closest('#kbSorts'); setSort(k); if(chip){ const n=$('kbSorts').querySelector('[data-sort="'+k+'"]'); if(n) n.focus({preventScroll:true}); } return; }
    if(hit('#kbMore')){ st.lim+=STEP; paintRows(); return; }
    if(hit('[data-all]')){ st.all=!st.all; paintLog(); const n=root.querySelector('[data-all]'); if(n) n.focus({preventScroll:true}); return; }
    if((b=hit('[data-pod]'))){
      const id=b.dataset.pod;
      if(st.open===id){ toggle(id); return; }
      if(list.findIndex(o=>o.id===id)>=st.lim){ st.sort=''; st.dir=-1; update(); }
      toggle(id);
      const row=root.querySelector('[data-id="'+id+'"]'); if(row) row.scrollIntoView({block:'nearest',behavior:still()?'auto':'smooth'});
      return;
    }
    if((b=hit('[data-open]'))){ toggle(b.dataset.open); return; }
    if((b=hit('.kb-row'))&&!String(window.getSelection())&&b.querySelector('[data-open]')) toggle(b.dataset.id);
  });
  root.addEventListener('input',e=>{ if(!e.target.matches('[data-q]')) return; st.q=e.target.value; st.lim=STEP;
    root.querySelectorAll('[data-q]').forEach(i=>{ if(i!==e.target) i.value=st.q; }); update(); });
  document.addEventListener('click',e=>{ if(pop&&!e.target.closest('.kb-f')) closePop(); });
  document.addEventListener('keydown',e=>{
    if(e.key!=='Escape'||document.querySelector('.rk-modal:not([hidden])')) return;
    if(pop){ closePop(true); return; }
    if(st.open){ const b=root.querySelector('[data-open="'+st.open+'"]'); toggle(st.open); if(b) b.focus({preventScroll:true}); }
  });
  const relayout=()=>{ closePop(); paintPodium(); paintRows(); };
  if(phone.addEventListener) phone.addEventListener('change',relayout); else phone.addListener(relayout);

  // ── dialog: 使用说明 (auto-advancing steps, opens once on the first visit) ──
  const help=$('rkHelp');
  if(help){
    const btn=$('rkHelpBtn'), dlg=help.querySelector('.rk-dlg'), steps=[...help.querySelectorAll('.hp-step')], bars=[...help.querySelectorAll('.hp-bar')];
    const remember=()=>{ try{ localStorage.setItem(HELP_KEY,'1'); }catch(e){} };
    let step=0, timer=0, left=5000, since=0, from=null;
    help.dataset.tour=root.dataset.tour; document.body.appendChild(help);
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
    const open=()=>{ from=document.activeElement; help.hidden=false; document.body.style.overflow='hidden'; dlg.focus(); show(0); };
    const close=()=>{ if(help.hidden) return; clearTimeout(timer); help.hidden=true; document.body.style.overflow=''; if(from&&from!==document.body) from.focus({preventScroll:true}); else if(btn) btn.focus({preventScroll:true}); };
    if(btn) btn.addEventListener('click',open);
    $('rkHelpPrev').addEventListener('click',()=>show(step-1));
    $('rkHelpNext').addEventListener('click',()=>{ if(step===steps.length-1) close(); else show(step+1); });
    $('rkHelpMute').addEventListener('click',()=>{ remember(); close(); });
    dlg.addEventListener('pointerenter',e=>{ if(e.pointerType==='mouse'&&!bars[step].classList.contains('paused')) hold(); });
    dlg.addEventListener('pointerleave',e=>{ if(e.pointerType==='mouse'&&!help.hidden) run(left); });
    help.addEventListener('click',e=>{ if(e.target===help||e.target.closest('[data-close]')) close(); });
    help.addEventListener('keydown',e=>{
      if(e.key==='Escape'){ e.stopPropagation(); close(); return; }
      if(e.key!=='Tab') return;
      const f=[...help.querySelectorAll('button:not([disabled])')].filter(x=>x.offsetParent!==null), a=f[0], z=f[f.length-1];
      if(e.shiftKey&&(document.activeElement===a||document.activeElement===dlg)){ e.preventDefault(); z.focus(); }
      else if(!e.shiftKey&&document.activeElement===z){ e.preventDefault(); a.focus(); }
    });
    let seen=true; try{ seen=localStorage.getItem(HELP_KEY)==='1'; }catch(e){}
    if(!seen){ remember(); setTimeout(()=>{ if(help.hidden) open(); },600); }
  }

  // ── first paint ──
  if(!ranked(-1).length){
    root.querySelector('.kb-bar-lv').hidden=root.querySelector('.kb-q-m').hidden=$('kbPod').hidden=$('kbSorts').hidden=$('kbList').hidden=true;
    const s=$('kbSoon'); s.hidden=false;
    s.innerHTML='<b>'+W.soon+'</b><span>首个比赛日结束后开始统计</span>'+(C.season?'<a href="'+esc(C.allTime)+'">先看历年总榜 →</a>':'');
    $('kbCount').textContent=(C.season?C.season+' 赛季':'历年总榜')+' · 0 名球员';
    return;
  }
  paintLevels(); update();
});
})();
"""
