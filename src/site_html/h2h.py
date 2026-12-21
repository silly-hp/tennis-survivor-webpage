"""对战记录 pages: every pick of a user × player, for ATP, WTA and 联合.

The browser does the work: each page loads ``data/gen/h2h_{atp,wta}.js`` (both on the
联合 page), decodes the picks into typed arrays and renders whatever is selected.
"""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from site_html.assets import _REPO_ROOT, write_data_js, write_page
from site_html.calendar_list import CSS_SURFACE, surface_code
from site_html.common import _inner_page_shell
from site_html.rank_ui import _HELP, _LINK, _SEARCH, _STAR, CSS_RANK, help_button_html, help_modal_html

_PAGES = {"ATP": "h2h_atp.html", "WTA": "h2h_wta.html", "ALL": "combined_h2h.html"}
_TOUR_CODE = {"ATP": "MS", "WTA": "WS"}
_LEVELS = ("大满贯", "年终总决赛", "奥运会", "1000", "500", "250")  # chip order
_TITLE = "对战记录"

_CHEV = ('<svg class="h2-chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
         'stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>')

_B36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def _b36(n: int) -> str:
    """Two base-36 digits (0–1295)."""
    if not 0 <= n < 1296:
        raise ValueError(f"index {n} does not fit two base-36 digits")
    return _B36[n // 36] + _B36[n % 36]


def _encode_runs(runs: list[list]) -> str:
    """``[event, first day, players, lost]`` runs → ``eed pp pp …`` + ``-`` (lost) or ``+``.

    One character per day number and two per index keep 90,000 picks under 300 KB.
    """
    return "".join(
        _b36(event) + _B36[day] + "".join(map(_b36, players)) + ("-" if lost else "+")
        for event, day, players, lost in runs
    )


def _decode_runs(text: str) -> list[list]:
    """Inverse of ``_encode_runs`` (the page script does the same)."""
    runs = []
    for chunk in text.replace("-", "-\n").replace("+", "+\n").split():
        players = [int(chunk[i:i + 2], 36) for i in range(3, len(chunk) - 1, 2)]
        runs.append([int(chunk[:2], 36), int(chunk[2], 36), players, int(chunk[-1] == "-")])
    return runs


def _data_js(lookup: dict[str, Any], tour: str) -> str:
    """``window.__H2H.ATP = {…}`` from one tour of ``h2h.prepare_h2h_lookup``."""
    code = _TOUR_CODE[tour]
    rounds: dict[str, int] = {"": 0}
    events = []
    for season, week, city, level, event_id, by_day in lookup["events"]:
        page = f"events/{season}/{code}_{event_id}.html"
        has_page = bool(event_id) and (_REPO_ROOT / page).exists()
        names = [by_day.get(d, "") for d in range(1, max(by_day, default=0) + 1)]
        events.append([
            season, week, city,
            _LEVELS.index(level) if level in _LEVELS else -1,
            surface_code(city, code, season),
            event_id if has_page else "",
            "".join(str(rounds.setdefault(name, len(rounds))) for name in names),
        ])
    picks = [_encode_runs(runs) for runs in lookup["picks"]]
    if [_decode_runs(text) for text in picks] != lookup["picks"]:
        raise AssertionError("H2H encode/decode mismatch")
    data = {
        "n": sum(len(run[2]) for runs in lookup["picks"] for run in runs),
        "events": events,
        "rounds": list(rounds),
        "players": lookup["players"],
        "users": [name for name, _ in lookup["users"]],
        "ranks": [rank or 0 for _, rank in lookup["users"]],
        "picks": picks,
    }
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"(window.__H2H=window.__H2H||{{}}).{tour}={blob};\n"


def _help_steps(tour: str) -> list[tuple[str, str, str]]:
    wl = '<em class="hp-h2-wl"><i>{}</i>-<i>{}</i></em>'.format
    res = '<em class="h2-res {}">{}</em>'.format
    win, loss = res("w", "胜"), res("l", "负")
    card = '<span class="hp-h2-card"><em>{}</em><b>{}</b>{}</span>'.format
    row = "<span><i>{}</i>{}</span>".format
    blocks = "".join(f'<i class="{c}"></i>' for c in "wwlwwlwwwwww")
    level = "1000" if tour == "ALL" else f"{tour}1000"
    return [
        ("选一位用户，或一名球员",
         "左右两个框都能直接打字搜索。点“选我自己”一步选中自己；关注的用户和最近查过的名字排在最前面。已经选好一边时，另一边的列表会直接显示战绩。",
         '<div class="hp-h2-vs"><span class="hp-h2-f"><b>用户<em class="hp-blue">选我自己<i class="hp-ping"></i></em></b>'
         '<span><u>用户C</u></span></span><em>VS</em><span class="hp-h2-f on"><b>球员</b><span>球员甲</span>'
         f'<span class="hp-h2-opt"><b>球员甲</b>{wl(14, 2)}</span></span></div>'),
        ("三种看法，看你选了哪边",
         "只选用户，看这位用户选过的每名球员；只选球员，看哪些用户选过这名球员；两边都选，看这一对的每一次选择。点表格里的“查看完整对战”也能直接进入。",
         '<div class="hp-h2-cards">'
         + card("只选用户", "看每名球员", row("球员甲", wl(14, 2)) + row("球员乙", wl(12, 1)) + row("球员丙", wl(11, 3)))
         + card("只选球员", "看每位用户", row("用户C", wl(14, 2)) + row("用户B", wl(13, 1)) + row("用户G", wl(7, 1)))
         + card("两边都选", "看每次选择", row("2026 温网", win) + row("2026 罗马", win) + row("2024 北京", loss))
         + "</div>"),
        ("看懂小结",
         "“胜”是所选球员当天赢球、用户晋级；“负”是球员输球、用户出局。下面依次是存活率、首次和最近一次选择、最长连胜，以及由旧到新的每次结果：绿色是胜，红色是负。",
         f'<div class="hp-h2-sum"><span class="hp-h2-top"><b>用户C</b>{wl(14, 2)}<b>球员甲</b></span>'
         '<span class="h2-split"><i style="width:87.5%"></i></span>'
         '<span class="hp-h2-tiles"><span>存活率<b>87.5%</b></span><span>首次选择<b>2024 多哈</b></span>'
         '<span>最近一次<b>2026 温网</b></span><span>最长连胜<b>10 连胜</b></span></span>'
         f'<span class="hp-h2-tape">由旧到新{blocks}</span></div>'),
        ("换赛季、换显示方式、展开记录",
         "赛季可以多选，上方数字会一起更新。“按战绩”把相同胜负的名字放在一起，“逐条记录”列出每次选择，可以按赛事级别和场地筛选。点表头排序，点“展开”看这一行的记录，点赛事名看当站战报。",
         '<div class="hp-row"><span class="hp-chip">全部赛季</span><span class="hp-chip on">2026<i class="hp-ping"></i></span>'
         '<span class="hp-seg"><i class="on">按球员</i><i>按战绩</i><i>逐条记录</i></span></div>'
         f'<div class="hp-h2-tbl"><span class="th"><b>球员 ↕</b><b>战绩 ↓</b><b>存活率 ↕</b><b></b></span>'
         f'<span><b>球员甲</b>{wl(6, 0)}<em>100.0%</em><b class="hp-blue">收起{_CHEV}</b></span>'
         f'<span class="hp-h2-drw"><b>2026 温网</b><i class="h2-lv" data-sf="g">大满贯</i><i>Day 4 · R2</i>{win}</span>'
         f'<span class="hp-h2-drw"><b>2026 罗马</b><i class="h2-lv" data-sf="c">{level}</i><i>Day 4 · R2</i>{win}</span></div>'),
        ("关注、合并账号与分享",
         "点 ☆ 把用户加入关注列表或设为“我”。有多个账号时打开“多选”，战绩会合并计算。“复制链接”把当前的用户、球员和赛季一起分享给别人。",
         '<div class="hp-h2-cards">'
         + card("关注", "点 ☆ 图标",
                '<span><i class="hp-gold">★</i><b>用户B</b><em class="hp-tag">★好友</em></span>' + row("设为“我”", "") + row("加入列表", ""))
         + card("合并账号", "打开“多选”",
                '<span class="hp-ck on">用户C</span><span class="hp-ck on">用户H</span><span class="hp-h2-in">合并 2 个账号</span>')
         + card("分享", "发给别人",
                f'<span class="hp-chip">{_LINK}&nbsp;复制链接<i class="hp-ping"></i></span><span class="hp-h2-in hp-h2-ok">已复制链接</span>')
         + "</div>"),
    ]


def _field(key: str, eye: str, label: str, placeholder: str) -> str:
    me = '<button type="button" class="h2-link" data-act="me" id="h2Me">选我自己</button>' if key == "u" else ""
    return f"""\
<div class="h2-f" data-k="{key}">
        <div class="h2-f-hd"><label for="h2In-{key}"><span class="rk-eye">{eye}</span><b>{label}</b></label>{me}</div>
        <div class="h2-box">{_SEARCH}<span class="h2-sels" id="h2Sel-{key}"></span>
          <input id="h2In-{key}" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="h2Lb" autocomplete="off" spellcheck="false" placeholder="{placeholder}">
          <button type="button" class="h2-open" data-act="open" aria-haspopup="dialog">选择{label}</button>
          <button type="button" class="h2-tog" data-act="open" tabindex="-1" aria-label="展开{label}列表">{_CHEV}</button></div>
      </div>"""


def _render_page(tour: str, *, seasons: list[int], updated: str, data_hrefs: dict[str, str],
                 output_path: Path) -> str:
    tours = ["ATP", "WTA"] if tour == "ALL" else [tour]
    cfg = {
        "tours": tours,
        "data": {t: data_hrefs[t] for t in tours},
        "levels": _LEVELS,
        "seasons": seasons,
    }
    cfg_json = json.dumps(cfg, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    preload = "\n  ".join(
        f'<link rel="preload" as="script" href="{html.escape(data_hrefs[t], quote=True)}">' for t in tours
    )
    body = f"""\
<div class="rk h2" id="h2" data-tour="{tour}">
  {preload}
  <script type="application/json" id="h2Cfg">{cfg_json}</script>
  <section class="rk-card h2-sel" aria-label="选择用户和球员">
    <div class="h2-fields">
      {_field("u", "User", "用户", "搜索用户名")}
      <span class="h2-vs" aria-hidden="true">VS</span>
      {_field("p", "Player", "球员", "搜索球员")}
    </div>
    <div class="h2-bar">
      <span class="h2-lbl" id="h2SeL">赛季</span><div class="h2-chips" id="h2Seasons" role="group" aria-labelledby="h2SeL"></div>
      <span class="h2-acts"><button type="button" class="rk-btn-text" data-act="clear" id="h2Clear" hidden>清空选择</button>
      <button type="button" class="rk-btn rk-btn-sm" data-act="copy">{_LINK}<span id="h2Copy" aria-live="polite">复制链接</span></button></span>
    </div>
  </section>
  <div id="h2Hint" aria-live="polite"></div>
  <section class="h2-sum" id="h2Sum" aria-label="对战小结" hidden></section>
  <section class="h2-list" id="h2List" aria-label="记录列表" hidden>
    <div class="h2-list-hd" id="h2Tools"></div>
    <div class="h2-panel" id="h2Panel" role="region" aria-label="筛选" hidden></div>
    <div id="h2Body"></div>
    <div class="h2-foot"><span id="h2Foot" aria-live="polite"></span><button type="button" class="h2-link" data-act="more" id="h2More" hidden></button></div>
  </section>
  <div class="rk-pop rk-picker" id="rkPicker" role="dialog" aria-label="加入哪个列表" hidden></div>
  {help_modal_html(_TITLE, steps=_help_steps(tour))}
</div>"""
    hint = (f'<span class="h2-tip">点击【<span class="h2-tip-ic" role="img" aria-label="使用说明图标">{_HELP}</span>】查看页面介绍</span>')
    html_str = _inner_page_shell(
        page_title=_TITLE,
        title=_TITLE,
        tour="",
        eyebrow=f"Head to Head · {'ATP + WTA' if tour == 'ALL' else tour} · All Time",
        updated=updated,
        extra_tags=None,
        body_content=body,
        css_assets=[("rank.css", CSS_RANK), ("h2h.css", CSS_SURFACE + CSS_H2H)],
        late_js=JS_H2H.replace("__STAR__", _STAR).replace("__SEARCH__", _SEARCH).replace("__CHEV__", _CHEV),
        late_asset="h2h.js",
        title_extra=help_button_html() + hint,
        page=str(output_path),
    )
    write_page(output_path, html_str)
    return html_str


def render_h2h_pages(lookups: dict[str, dict], *, updated: str, out_dir: str | Path = "..") -> list[Path]:
    """Write the ATP, WTA and 联合 pages from ``h2h.prepare_h2h_lookup``."""
    out = Path(out_dir)
    hrefs = {
        tour: write_data_js(f"h2h_{tour.lower()}.js", _data_js(lookup, tour))[0]
        for tour, lookup in lookups.items()
    }
    seasons = sorted({e[0] for lookup in lookups.values() for e in lookup["events"]}, reverse=True)
    paths = []
    for tour, name in _PAGES.items():
        path = out / name
        _render_page(tour, seasons=seasons, updated=updated, data_hrefs=hrefs, output_path=path)
        paths.append(path)
    return paths


CSS_H2H = """\
body:has(.h2) .page-header{--tour:var(--secondary);}
body:has(.h2[data-tour="WTA"]) .page-header{--tour:var(--primary);}
body:has(.h2[data-tour="ALL"]) .page-header{--tour:#1c3f94;}
body.dark:has(.h2[data-tour="ALL"]) .page-header{--tour:#8fb0ff;}
.page-eye{font-size:11px;font-weight:700;letter-spacing:.24em;margin-bottom:6px;color:color-mix(in srgb,var(--tour) 68%,var(--ink));}
.page-title .ttag:empty{display:none;}
.page-title .rk-help-btn{width:44px;height:44px;}
.h2-tip{flex-basis:100%;margin-top:-6px;font-family:"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;font-size:13px;
    font-weight:400;color:var(--muted);display:inline-flex;align-items:center;}
.h2-tip-ic{display:inline-flex;color:#1c3f94;}
.h2-tip-ic svg{width:14px;height:14px;}
body.dark .h2-tip-ic{color:#8fb0ff;}

.h2,.rk-modal{--mono:'Space Mono',monospace;--serif:"Songti SC","STSong",serif;--on-me:#fff;--lose:#d9826f;}
.h2{gap:20px;color:var(--ink);}
body.dark .h2,body.dark .rk-modal{--on-me:#06142a;--lose:#b65f4c;}
.h2[data-tour="ALL"],.rk-modal[data-tour="ALL"]{--tour:var(--me);}
.h2 [hidden],.h2-sheet [hidden]{display:none !important;}
.h2-chev{flex-shrink:0;transition:transform .2s ease-out;}
[aria-expanded="true"]>.h2-chev{transform:rotate(180deg);}
:is(.h2,.h2-sheet) .h2-link{display:inline-flex;align-items:center;gap:4px;min-height:44px;padding:0;border:0;background:transparent;color:var(--me);
    font-size:13px;font-weight:700;white-space:nowrap;}
:is(.h2,.h2-sheet) .h2-link:hover{text-decoration:underline;text-underline-offset:3px;}
.h2-num{font-family:var(--mono);font-size:13px;}
.h2-dim{color:var(--muted);}
.h2-lbl{flex-shrink:0;font-size:12px;font-weight:700;color:var(--muted);}
.h2 .rk-eye,.h2-sheet .rk-eye{letter-spacing:.14em;}
.h2-tour{flex-shrink:0;font-size:11px;font-style:normal;font-weight:700;line-height:1.6;padding:0 7px;border-radius:999px;}
.h2-tour::after{content:attr(data-t);}
.h2-tour[data-t="ATP"]{background:var(--secondary-dim);color:color-mix(in srgb,var(--secondary) 62%,var(--ink));}
.h2-tour[data-t="WTA"]{background:var(--primary-dim);color:var(--primary-dark);}
.h2-wl{font-family:var(--mono);font-weight:700;color:var(--muted);white-space:nowrap;}
.h2-wl b{color:var(--ok);}
.h2-wl i{font-style:normal;color:var(--bad);}
.h2-res{flex-shrink:0;justify-self:start;font-size:12px;font-style:normal;font-weight:700;line-height:1.6;padding:1px 10px;border-radius:999px;background:var(--bad-bg);color:var(--bad);}
.h2-res.w{background:var(--ok-bg);color:var(--ok);}
.h2-lv{flex-shrink:0;font-size:11px;font-style:normal;font-weight:700;line-height:1.6;padding:0 7px;border-radius:6px;background:color-mix(in srgb,var(--sf) 12%,transparent);
    color:color-mix(in srgb,var(--sf-ink) 80%,var(--ink));}
.h2-who,.h2-ev{display:flex;align-items:center;gap:6px;min-width:0;}
.h2-ev{gap:8px;}
:is(.h2-who>b,.h2-ev>a,.h2-ev>b,.h2-cut){min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.h2-who .rk-mebadge{flex-shrink:0;}
.h2-ev a{font-weight:700;color:var(--primary-dark);text-decoration:none;}
.h2-ev a:hover{text-decoration:underline;text-underline-offset:3px;}
.h2-meta{font-size:13px;color:var(--muted);}
.h2-meta b{margin-right:8px;color:var(--ink2);}
.h2 .rk-star{flex-shrink:0;width:44px;height:44px;margin:-6px 0 -6px -8px;}

/* pills: seasons, levels, surfaces, sorting, 只看关注 */
.h2-chips{display:flex;align-items:center;gap:8px;min-width:0;}
.h2 .rk-chip{min-height:36px;padding:0 14px;font-size:13px;}
.h2 .rk-chip:not([aria-pressed="true"]):hover{border-color:var(--me-rim);color:var(--me);}
.h2-fol{flex-shrink:0;display:inline-flex;align-items:center;gap:6px;min-height:36px;padding:0 14px;border-radius:999px;border:1px solid var(--border);
    background:var(--surface);color:var(--muted);font-size:13px;font-weight:700;white-space:nowrap;}
.h2-fol svg{width:16px;height:16px;fill:none;stroke:var(--star);}
.h2-fol[aria-pressed="true"]{border-color:var(--star-rim);background:var(--star-dim);color:var(--ink);}
.h2-fol[aria-pressed="true"] svg{fill:var(--star);}

/* selection card */
.h2-sel{position:relative;z-index:8;padding:16px 20px 12px;display:flex;flex-direction:column;gap:12px;}
.h2-fields{display:grid;grid-template-columns:minmax(0,1fr) 32px minmax(0,1fr);gap:12px;align-items:start;}
.h2-vs{margin-top:32px;font-family:var(--mono);font-size:13px;font-weight:700;line-height:50px;color:var(--muted);text-align:center;}
.h2-f{position:relative;min-width:0;display:flex;flex-direction:column;gap:8px;}
.h2-f-hd{display:flex;align-items:center;justify-content:space-between;gap:8px;height:24px;}
.h2-f-hd label{display:flex;align-items:baseline;gap:8px;font-size:13px;}
.h2-f-hd .rk-eye{color:var(--me);}
.h2-box{display:flex;align-items:center;flex-wrap:wrap;gap:6px;min-height:50px;padding:6px 12px;border:1px solid var(--border);border-radius:12px;background:var(--surface);
    transition:border-color .15s;}
.h2-box:focus-within,.h2-f.open .h2-box{border-color:var(--me);}
.h2-box>svg{flex-shrink:0;color:var(--muted);}
.h2-sels,.h2-spread{display:contents;}
.h2-sels .rk-selchip{font-size:14px;min-height:34px;max-width:100%;white-space:nowrap;}
.h2-sels .rk-selchip>button:not(.h2-all){flex-shrink:0;}
.h2 .h2-all{display:inline-flex;align-items:center;gap:4px;width:auto;border-radius:0;font-size:14px;font-weight:700;}
.h2-spread{display:flex;flex-wrap:wrap;gap:6px;flex-basis:100%;order:9;max-height:160px;overflow-y:auto;}
.h2-box input{flex:1;min-width:60px;min-height:36px;padding:0;border:0;outline:0;background:transparent;color:var(--ink);font:inherit;font-size:14px;}
.h2 .h2-box input:focus-visible{outline:0;}
.h2-box input::placeholder{color:var(--muted);}
.h2-tog{display:flex;align-items:center;justify-content:center;width:32px;height:36px;border:0;background:transparent;color:var(--muted);}
.h2-f.open .h2-tog .h2-chev{transform:rotate(180deg);}
.h2-open{display:none;}
.h2-bar{display:flex;align-items:center;gap:10px;}
.h2-acts{margin-left:auto;display:flex;align-items:center;gap:12px;}
.h2-bar .rk-btn-text{font-size:13px;min-height:44px;}
.h2-bar .rk-btn-sm svg{width:14px;height:14px;}

/* picker: popover, bottom sheet on phones */
.h2-pop{top:calc(100% + 6px);left:0;right:0;gap:0;}
.h2-pop .h2-fol,.h2-sheet .h2-fol{align-self:flex-start;margin:2px 6px 0;}
.h2-lb{max-height:min(380px,60vh);overflow-y:auto;overscroll-behavior:contain;}
.h2-lb [role="group"]{display:flex;flex-direction:column;}
.h2-lbh{display:flex;align-items:baseline;gap:8px;padding:8px 10px 4px;font-size:12px;color:var(--muted);}
.h2-lb .rk-opt{gap:8px;width:100%;content-visibility:auto;contain-intrinsic-size:auto 40px;}
.h2-lb .rk-opt.hi{background:var(--row-hover);}
.h2-lb .rk-opt[aria-selected="true"]{background:var(--me-dim);}
.h2-lb .rk-opt.dim{color:var(--muted);}
.h2-lb .rk-mebadge{flex-shrink:0;}
.h2-ol{min-width:0;font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.h2-or{margin-left:auto;display:flex;align-items:center;gap:10px;font-size:12px;color:var(--muted);white-space:nowrap;}
.h2-or .h2-wl{font-size:13px;}
.h2-or svg{color:var(--me);}
.h2-ork{font-family:var(--mono);min-width:44px;text-align:right;}
.h2-pft{gap:12px;}
.h2-pft .h2-multi{font-size:13px;gap:8px;padding:0 6px;color:var(--ink2);white-space:nowrap;}
.h2-pft .rk-btn-pri{margin-left:auto;min-height:40px;}
.h2-none{display:block;padding:14px 10px;font-size:13px;}

/* one-line hints */
#h2Hint{display:flex;flex-direction:column;gap:12px;}
#h2Hint:empty{display:none;}
.h2-hint{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;min-height:48px;padding:0 16px;border:1px dashed color-mix(in srgb,var(--ink) 22%,transparent);border-radius:12px;
    font-size:13px;color:var(--muted);}
.h2-hint b{color:var(--ink2);}
.h2-hint>:is(a,span,b)+:is(a,button),.h2-hint>b+button{margin-left:auto;}
.h2-hint a{display:inline-flex;align-items:center;min-height:44px;font-weight:700;color:var(--me);text-decoration:none;}
.h2-list .h2-hint{margin:14px 20px;}
.h2-skel{display:flex;flex-direction:column;gap:12px;}
.h2-skel i{height:52px;border-radius:12px;background:var(--surface);animation:h2Skel 1.2s ease-in-out infinite alternate;}
.h2-skel i:first-child{height:170px;}
@keyframes h2Skel{from{opacity:1}to{opacity:.5}}

/* summary */
.h2-sum,.h2-list{background:var(--surface);border-radius:12px;min-width:0;}
.h2-sum{padding:18px 24px 16px;display:flex;flex-direction:column;gap:14px;}
.h2-hero{display:grid;grid-template-columns:minmax(0,1fr) 360px minmax(0,1fr);gap:24px;align-items:center;}
.h2-side{min-width:0;display:flex;flex-direction:column;gap:2px;}
.h2-side.r{align-items:flex-end;text-align:right;}
.h2-name{display:flex;align-items:center;gap:6px;min-width:0;max-width:100%;min-height:32px;}
.h2-name>b{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-family:var(--serif);font-size:17px;}
.h2-name :is(.rk-mebadge,.rk-tags){flex-shrink:0;}
.h2-name .rk-star{margin-right:-4px;}
.h2-sub{font-size:12px;color:var(--muted);}
.h2-nb{white-space:nowrap;}
.h2-score{min-height:94px;display:flex;flex-direction:column;align-items:center;gap:8px;min-width:0;}
.h2-score .h2-wl{min-height:47px;display:flex;align-items:baseline;gap:4px;font-size:24px;padding-top:6px;}
.h2-split{display:block;width:100%;height:8px;border-radius:4px;background:var(--lose);overflow:hidden;}
.h2-split i{display:block;height:100%;background:var(--ok);border-right:2px solid var(--surface);box-sizing:border-box;}
.h2-split i[style="width:100%"]{border-right:0;}
.h2-tiles{margin:0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-top:1px solid var(--border2);padding-top:14px;}
.h2-tiles>div{min-width:0;padding:0 16px;display:flex;flex-direction:column;gap:4px;border-left:1px solid var(--border2);}
.h2-tiles>div:first-child{padding-left:0;border-left:0;}
.h2-tiles dt,.h2-tiles .s{font-size:12px;color:var(--muted);}
.h2-tiles dd{margin:0;}
.h2-tiles .v{font-size:17px;font-weight:700;line-height:30px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.h2-tiles .v.num{font-family:var(--mono);font-size:20px;}
.h2-tape{display:flex;align-items:flex-end;gap:12px;border-top:1px solid var(--border2);padding-top:12px;}
.h2-tape>span{flex-shrink:0;font-size:12px;line-height:20px;color:var(--muted);}
.h2-tape ol{list-style:none;margin:0;padding:0;display:flex;gap:4px;min-width:0;overflow-x:auto;scrollbar-width:none;}
.h2-tape ol::-webkit-scrollbar{display:none;}
.h2-tape li{flex-shrink:0;width:28px;display:flex;flex-direction:column;gap:2px;}
.h2-tape li span{height:14px;font-family:var(--mono);font-size:11px;line-height:14px;color:var(--muted);white-space:nowrap;}
.h2-tape li i{height:20px;border-radius:5px;background:var(--lose);}
.h2-tape li i.w{background:var(--ok);}

/* list */
.h2-list-hd{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;padding:12px 20px;min-height:68px;}
.h2-ttl{display:flex;flex-direction:column;gap:2px;margin-right:6px;}
.h2-ttl h2{margin:0;font-family:var(--serif);font-size:15px;font-weight:700;line-height:1.4;color:var(--ink);}
.h2-seg{display:flex;gap:3px;padding:3px;background:var(--surface2);border:1px solid var(--border);border-radius:999px;}
.h2-seg button{min-height:36px;padding:0 16px;border:0;border-radius:999px;background:transparent;color:var(--muted);font-size:13px;font-weight:700;white-space:nowrap;
    transition:background-color .18s,color .18s;}
.h2-seg button:hover{color:var(--me);}
.h2-seg button[aria-pressed="true"]{background:var(--me);color:var(--on-me);}
.h2-facets{display:flex;flex-direction:column;gap:8px;min-width:0;}
.h2-facets .h2-chips{flex-wrap:wrap;}
.h2-table{width:100%;table-layout:fixed;border-collapse:separate;border-spacing:0;font-size:14px;color:var(--ink);}
.h2-table .c-dt{width:104px;}.h2-table .c-d{width:17%;}.h2-table .c-r{width:120px;}.h2-table :is(.c-u,.c-p){width:20%;}
.h2-table .c-rk{width:92px;}.h2-table .c-wl{width:112px;}.h2-table .c-rate{width:17%;}.h2-table .c-n{width:104px;}.h2-table .c-best{width:112px;}.h2-table .c-lt{width:18%;}.h2-table .c-act{width:104px;}
.h2-table[data-v="score"] .c-wl{width:118px;}
.h2-table th,.h2-table td{padding:0 7px;text-align:left;font-weight:400;vertical-align:middle;}
.h2-table tr>:first-child{padding-left:20px;}.h2-table tr>:last-child{padding-right:20px;}
.h2-th th{position:sticky;top:0;z-index:6;height:44px;background:var(--th-bg);color:#c4dbe8;font-size:12px;font-weight:700;}
.h2-th th:not(:last-child){box-shadow:1px 0 0 var(--th-bg);}
.h2-th button{display:inline-flex;align-items:center;gap:4px;min-height:44px;padding:0;border:0;background:transparent;color:inherit;font-size:12px;font-weight:700;white-space:nowrap;}
.h2-th button:hover,.h2-th th:is([aria-sort="ascending"],[aria-sort="descending"]) button{color:#fff;}
.h2-filters th{position:sticky;top:44px;z-index:5;height:48px;background:var(--filter-bg);border-bottom:1px solid var(--border2);}
.h2-filters th:not(:last-child){box-shadow:1px 0 0 var(--filter-bg);}
.h2-filters th:has([aria-expanded="true"]){z-index:7;}
.h2-filters .h2-link{min-height:36px;}
.h2-q{display:flex;align-items:center;gap:6px;min-height:36px;padding:0 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);color:var(--muted);}
.h2-q svg{flex-shrink:0;width:14px;height:14px;}
.h2-q input{flex:1;min-width:0;width:100%;border:0;outline:0;background:transparent;color:var(--ink);font:inherit;font-size:13px;-webkit-appearance:none;appearance:none;}
:is(.h2,.h2-sheet) .h2-q input:focus-visible{outline:0;}
.h2-q:focus-within,.h2-q.on{border-color:var(--me);}
.h2-fbtn{display:flex;align-items:center;justify-content:space-between;gap:4px;width:100%;min-height:36px;padding:0 8px;border:1px solid var(--border);border-radius:8px;
    background:var(--surface);color:var(--muted);font-size:12px;white-space:nowrap;transition:border-color .15s,color .15s;}
.h2-fbtn span{overflow:hidden;text-overflow:ellipsis;}
.h2-fbtn.on,.h2-fbtn[aria-expanded="true"]{border-color:var(--me);}
.h2-fbtn.on{background:linear-gradient(var(--me-dim),var(--me-dim)) var(--surface);color:var(--me);font-weight:700;}
.h2-fpop{top:46px;left:7px;width:240px;gap:6px;font-size:13px;}
.h2-fpop.r{left:auto;right:7px;}
.h2-fpop>.rk-eye{padding:4px 4px 0;color:var(--me);}
.h2-fpop .rk-opt{width:100%;flex-shrink:0;}
.h2-fpop .n{font-family:var(--mono);font-size:12px;color:var(--muted);}
.h2-fpop .h2-link{align-self:flex-start;margin-left:4px;min-height:36px;}
.h2-fpop .rk-pop-ft{margin-top:0;}
.h2-fpop .rk-btn-text{font-size:13px;min-height:40px;}
.h2-fpop .rk-btn-pri{min-height:40px;}
.h2-range{display:flex;align-items:center;gap:8px;padding:0 4px;color:var(--muted);}
.h2-range input{flex:1;width:0;padding:0 8px;font-family:var(--mono);}
.h2-table tbody td{height:48px;border-top:1px solid var(--border2);}
.h2-table tbody tr:first-child td{border-top:0;}
.h2-row{cursor:pointer;}
.h2-row td{height:52px;transition:background-color .15s;}
.h2-table tbody tr:not(.h2-drw-r):hover>td{background:var(--row-hover);}
.h2-row.mine td{background:var(--me-dim);}
.h2-row.open td{background:var(--me-dim);}
.h2-row.open td:first-child{box-shadow:inset 3px 0 0 var(--me);}
.h2-row .h2-num{font-size:14px;}
.h2-row .h2-wl{font-size:15px;}
.h2-row .h2-res{font-size:11px;padding:0 7px;}
.h2-rate{display:grid;grid-template-columns:62px minmax(0,1fr);gap:10px;align-items:center;padding-right:8px;font-family:var(--mono);}
.h2-barc{height:6px;border-radius:3px;background:var(--border2);overflow:hidden;}
.h2-barc i{display:block;height:100%;border-radius:3px;background:var(--ok);}
.h2-table[data-v="score"] td{vertical-align:top;padding-top:4px;padding-bottom:4px;}
.h2-table[data-v="score"] .h2-wl{font-size:15px;line-height:44px;}
.h2-table[data-v="score"] tbody tr:hover>td{background:transparent;}
.h2-nms{display:flex;flex-wrap:wrap;align-items:center;gap:0 18px;}
.h2 .h2-nm{display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:0;border:0;background:transparent;color:var(--ink);font-size:14px;}
.h2-nm:hover{color:var(--me);text-decoration:underline;text-underline-offset:3px;}

/* record drawer */
.h2-table .h2-drw-r>td{height:auto;padding:0 20px 14px;border-top:0;}
.h2-drw{padding:10px 20px 6px 22px;border:1px solid var(--me-rim);border-top:0;border-radius:0 0 12px 12px;background:var(--surface);
    box-shadow:inset 3px 0 0 var(--me),0 10px 24px rgba(5,20,32,.10);transform-origin:top;animation:h2Drw .24s cubic-bezier(.22,.68,0,1) both;}
body.dark .h2-drw{box-shadow:inset 3px 0 0 var(--me),0 10px 24px rgba(0,0,0,.4);}
.h2-drw-h{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 12px;align-items:center;padding-bottom:6px;}
.h2-drw-h .rk-eye{color:var(--me);}
.h2-drw-h b{grid-row:2;font-family:var(--serif);font-size:15px;}
.h2-drw-h .h2-link{grid-area:1/2/3/3;}
.h2-drw ol{list-style:none;margin:0;padding:0;}
.h2-drw li{display:grid;grid-template-columns:72px minmax(0,1fr) 200px 80px;gap:14px;align-items:center;min-height:44px;border-top:1px solid var(--border2);}
.h2-drw-f{display:flex;justify-content:space-between;gap:12px;}
@keyframes h2Drw{from{opacity:0;transform:translateY(-8px)}to{opacity:1;transform:none}}
.h2-foot{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:44px;padding:0 20px;border-top:1px solid var(--border2);border-radius:0 0 12px 12px;
    background:var(--surface2);font-size:12px;color:var(--muted);}

/* 使用说明 previews */
.hp-h2-vs{display:grid;grid-template-columns:minmax(0,1fr) 22px minmax(0,1fr);gap:10px;align-items:start;font-size:13px;}
.hp-h2-vs>em{margin-top:34px;font-family:'Space Mono',monospace;font-size:11px;font-style:normal;font-weight:700;text-align:center;color:var(--muted);}
.hp-h2-f{display:flex;flex-direction:column;gap:8px;min-width:0;}
.hp-h2-f>b{display:flex;justify-content:space-between;}
.hp-h2-f em{position:relative;font-style:normal;}
.hp-h2-f .hp-ping{inset:-4px -8px;}
.hp-h2-f>span{display:flex;align-items:center;min-height:40px;padding:0 10px;border:1px solid var(--border);border-radius:10px;background:var(--surface);}
.hp-h2-f.on>span{border-color:var(--me);}
.hp-h2-f u{text-decoration:none;font-weight:700;padding:2px 10px;border-radius:999px;background:var(--me-dim);color:var(--me);border:1px solid var(--me-rim);}
.hp-h2-f>.hp-h2-opt{justify-content:space-between;border-color:var(--border);box-shadow:0 8px 20px rgba(5,20,32,.14);animation:hpMenu 2.4s ease-in-out infinite alternate;}
.hp-h2-wl{font-style:normal;font-family:'Space Mono',monospace;font-weight:700;color:var(--muted);white-space:nowrap;}
.hp-h2-wl i{font-style:normal;color:var(--bad);}
.hp-h2-wl i:first-child{color:var(--ok);}
.hp-h2-cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;height:100%;}
.hp-h2-card{display:flex;flex-direction:column;gap:4px;min-width:0;padding:10px 12px;border:1px solid var(--border);border-top:3px solid var(--me);border-radius:10px;background:var(--surface);font-size:13px;}
.hp-h2-card:nth-child(2){border-top-color:var(--secondary);}
.hp-h2-card:nth-child(3){border-top-color:var(--ok);}
.hp-h2-card>em{font-size:12px;font-style:normal;font-weight:700;color:var(--muted);}
.hp-h2-card>b{font-family:"Songti SC","STSong",serif;font-size:15px;padding-bottom:2px;}
.hp-h2-card>span{display:flex;align-items:center;justify-content:space-between;gap:6px;min-height:30px;}
.hp-h2-card>span:not(:last-child,.hp-chip){border-bottom:1px solid var(--border2);}
.hp-h2-card i:not([class]){font-style:normal;white-space:nowrap;}
.hp-h2-card .hp-gold{font-style:normal;}.hp-h2-card .hp-tag{margin-left:auto;font-style:normal;}
.hp-h2-card .hp-chip{align-self:flex-start;min-height:32px;}
.hp-h2-card .hp-chip svg{width:13px;height:13px;}
.hp-h2-card .hp-ck{justify-content:flex-start;gap:0;}
.hp-h2-card .hp-h2-in{border:0;color:var(--me);font-size:12px;font-weight:700;animation:hpMenu 2.4s ease-in-out infinite alternate;}
.hp-h2-card .hp-h2-ok{color:var(--ok);}
.hp-h2-sum{display:flex;flex-direction:column;gap:12px;padding:14px;border-radius:10px;border:1px solid var(--border);background:var(--surface);font-size:12px;}
.hp-h2-top{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;}
.hp-h2-top b{font-family:"Songti SC","STSong",serif;font-size:15px;}
.hp-h2-top b:last-child{text-align:right;}
.hp-h2-top em{font-size:20px;}
.hp-h2-tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;color:var(--muted);}
.hp-h2-tiles span{display:flex;flex-direction:column;gap:2px;white-space:nowrap;}
.hp-h2-tiles b{font-size:13px;color:var(--ink);}
.hp-h2-tape{display:flex;align-items:center;gap:3px;color:var(--muted);}
.hp-h2-tape i{flex:1;max-width:24px;height:14px;border-radius:4px;background:var(--lose);}
.hp-h2-tape i:first-of-type{margin-left:6px;}
.hp-h2-tape i.w{background:var(--ok);}
.hp-h2-tbl{border:1px solid var(--border);border-radius:10px;background:var(--surface);overflow:hidden;font-size:13px;}
.hp-h2-tbl>span{display:grid;grid-template-columns:1.4fr 1fr 1fr 64px;gap:10px;align-items:center;min-height:36px;padding:0 12px;}
.hp-h2-tbl>.th{min-height:30px;background:var(--th-bg);color:#fff;font-size:12px;}
.hp-h2-tbl em:not([class]){font-style:normal;font-family:'Space Mono',monospace;}
.hp-h2-tbl .hp-blue{display:flex;align-items:center;gap:4px;}
.hp-h2-tbl .hp-blue svg{transform:rotate(180deg);}
.hp-h2-tbl>.hp-h2-drw{grid-template-columns:auto auto minmax(0,1fr) auto;gap:8px;min-height:32px;margin:0 10px;border-left:3px solid var(--me);border-top:1px solid var(--border2);animation:hpMenu 2.4s ease-in-out infinite alternate;}
.hp-h2-drw i:not([class]){font-style:normal;font-size:12px;color:var(--muted);text-align:right;}

@media(min-width:721px) and (max-width:1000px){
    .h2-hero{grid-template-columns:minmax(0,1fr) 220px minmax(0,1fr);gap:16px;}
    .h2-table .c-rk,.h2-table .c-wl,.h2-table .c-n{width:78px;}.h2-table .c-rate,.h2-table .c-act{width:84px;}.h2-table .c-best{width:90px;}.h2-table .c-lt{width:19%;}
    .h2-rate{display:block;}.h2-rate .h2-barc{display:none;}.h2-row .rk-tags{display:none;}
    .h2-drw li{grid-template-columns:52px minmax(0,1fr) 150px 50px;}
}
@media(max-width:720px){
    .page-eye{font-size:13px;letter-spacing:.06em;margin-bottom:4px;}
    .page-title{font-size:26px;gap:8px;}
    .page-header{padding-left:14px;margin-bottom:16px;}
    .h2{gap:14px;}
    .h2 .rk-eye,.h2-sheet .rk-eye{font-size:13px;letter-spacing:.06em;}
    .h2-sel{padding:12px 14px;gap:10px;}
    .h2-fields{grid-template-columns:minmax(0,1fr);gap:10px;}
    .h2-vs{display:none;}
    .h2-f-hd label{font-size:14px;}
    .h2-box{padding:4px 12px;}
    .h2-box input,.h2-tog{display:none;}
    .h2 .h2-open{display:block;flex:1;min-height:44px;padding:0;border:0;background:transparent;color:var(--muted);font-size:14px;text-align:left;}
    .h2 .h2-f.has .h2-open{flex:0 0 auto;margin-left:auto;color:var(--me);font-weight:700;}
    .h2-sels .rk-selchip{min-height:40px;}
    .h2-sels .rk-selchip button{width:36px;height:40px;}
    .h2-bar{flex-wrap:wrap;gap:4px 10px;}
    .h2-bar>.h2-lbl{display:none;}
    .h2-bar .h2-acts{width:100%;margin:0;justify-content:space-between;flex-direction:row-reverse;}
    .h2-chips{gap:6px;overflow-x:auto;scrollbar-width:none;}
    .h2-chips::-webkit-scrollbar{display:none;}
    .h2-bar .h2-chips{flex-basis:100%;}
    .h2 .rk-chip,.h2-fol,.h2-bar .rk-btn-sm{min-height:44px;}
    /* bottom sheets */
    .h2-sheet .rk-dlg{height:min(680px,88dvh);overflow:hidden;border-top:3px solid var(--me);padding-bottom:env(safe-area-inset-bottom);animation:h2Sheet .24s cubic-bezier(.22,.68,0,1) both;}
    .h2-sheet .rk-dlg-hd{padding:14px 16px 8px;}
    .h2-sheet .rk-dlg-ttl h2{font-size:17px;}
    .h2-sheet .h2-q{min-height:48px;margin:0 12px 6px;border-radius:12px;}
    .h2-sheet .h2-q input{font-size:16px;}
    .h2-sheet .h2-fol{margin:0 12px 2px;}
    .h2-sheet .h2-lb{flex:1;max-height:none;min-height:0;padding:0 6px;}
    .h2-sheet .rk-opt{min-height:48px;font-size:15px;contain-intrinsic-size:auto 48px;}
    .h2-sheet .h2-pft{margin:0;padding:8px 12px;}
    .h2-sheet .h2-multi{font-size:13px;}
    .h2-sheet .rk-btn-pri{min-height:44px;}
    .rk-picker.h2-low{position:fixed;inset:auto 0 0 0;z-index:9000;width:auto;max-height:80dvh;overflow-y:auto;padding:12px 12px calc(12px + env(safe-area-inset-bottom));border-radius:16px 16px 0 0;
        box-shadow:0 0 0 100vmax rgba(5,20,32,.45);animation:h2Sheet .24s cubic-bezier(.22,.68,0,1) both;}
    .rk-picker.h2-low :is(.rk-opt,.rk-pick-act){min-height:48px;}
    .rk-picker.h2-low .rk-input{font-size:16px;min-height:44px;}
    .rk-picker.h2-low .rk-btn{min-height:44px;}
    /* summary */
    .h2-sum{padding:14px 14px 12px;}
    .h2-hero{grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 12px;align-items:start;}
    .h2-side.r{order:1;}.h2-score{order:2;grid-column:1/-1;min-height:0;}
    .h2-score .h2-wl{min-height:0;padding-top:0;}
    .h2-name{flex-wrap:wrap;}
    .h2-name .rk-tags{display:none;}
    .h2-tiles{display:flex;flex-direction:column;padding:0;border:0;}
    .h2-tiles>div,.h2-tiles>div:first-child{display:grid;grid-template-columns:auto minmax(0,1fr);gap:2px 12px;align-items:center;padding:8px 0;border:0;border-top:1px solid var(--border2);}
    .h2-tiles dt{grid-row:1/3;font-size:13px;}
    .h2-tiles dd{text-align:right;}
    .h2-tiles .v,.h2-tiles .v.num{font-size:17px;line-height:1.4;}
    /* list */
    .h2-list{background:transparent;display:flex;flex-direction:column;gap:10px;}
    .h2-list-hd{flex-flow:column nowrap;align-items:stretch;gap:10px;padding:0;min-height:0;}
    .h2-ttl h2{font-size:17px;}
    .h2-seg button{flex:1;min-height:44px;padding:0 4px;font-size:14px;}
    .h2-list-hd .h2-chips{margin-right:-12px;padding-right:12px;}
    .h2-list-hd>.h2-acts{display:none;}
    .h2 .h2-pbtn{flex:0 0 auto;width:auto;min-height:44px;padding:0 14px;border-radius:999px;font-size:13px;font-weight:700;}
    .h2-panel{position:relative;z-index:3;display:flex;flex-direction:column;gap:8px;padding:12px;border:1px solid var(--me-rim);border-radius:12px;background:var(--surface);
        animation:h2Drw .2s ease-out both;}
    .h2-prow{display:grid;grid-template-columns:64px minmax(0,1fr);gap:6px;align-items:center;font-size:13px;}
    .h2-prow b{color:var(--ink2);}
    .h2-fcell{position:relative;min-width:0;}
    .h2-panel>.h2-link{align-self:flex-end;}
    .h2-panel :is(.h2-q,.h2-fbtn){min-height:44px;font-size:14px;}
    .h2-panel .h2-q input{font-size:16px;}
    .h2-fpop,.h2-fpop.r{top:48px;left:0;right:0;width:auto;}
    .h2-fpop .rk-opt{min-height:44px;}
    .h2-fpop .rk-input{font-size:16px;min-height:44px;}
    .h2-cards{list-style:none;margin:0;padding:0;}
    .h2-list[data-v="group"] .h2-cards{display:flex;flex-direction:column;gap:8px;}
    .h2-card{border-color:transparent;}
    .h2-card.mine{border-color:var(--me-rim);}
    .h2-card.open{border-color:var(--me-rim);box-shadow:inset 3px 0 0 var(--me);}
    .h2-card-m{display:flex;align-items:center;}
    .h2 .h2-card .rk-star{margin:0 -10px 0 4px;}
    .h2-card-b{flex:1;min-width:0;display:grid;grid-template-columns:minmax(0,1fr) auto 16px;gap:2px 10px;align-items:center;min-height:64px;padding:10px 12px;border:0;
        background:transparent;color:var(--ink);text-align:left;}
    .h2-card-b .h2-who>b{font-size:16px;}
    .h2-card-b .h2-wl{font-size:17px;}
    .h2-card-b .s{grid-column:1/-1;font-size:12px;color:var(--muted);}
    .h2-drw,body.dark .h2-drw{margin:0 12px;padding:0 0 4px;border:0;border-radius:0;background:transparent;box-shadow:none;}
    .h2-list:not([data-v="group"]) .h2-cards{background:var(--surface);border-radius:12px;padding:0 14px;}
    .h2-cards li,.h2-drw li{position:relative;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 12px;align-items:center;min-height:56px;padding:10px 0;border-top:1px solid var(--border2);}
    .h2-list[data-v="rec"] .h2-cards>li:first-child{border-top:0;}
    :is(.h2-cards,.h2-drw) li .h2-res{grid-area:1/2/3/3;align-self:center;}
    :is(.h2-cards,.h2-drw) li .h2-meta{grid-area:2/1;display:flex;flex-wrap:wrap;align-items:center;gap:0 8px;}
    .h2-cards .h2-meta b{margin:0;}
    .h2-cards li .h2-ev{font-size:15px;}
    .h2-cover::after{content:"";position:absolute;inset:0;}
    .h2-sc{display:grid;grid-template-columns:60px minmax(0,1fr);gap:10px;padding:4px 0;border-top:1px solid var(--border2);}
    .h2-sc:first-child{border-top:0;}
    .h2-sc .h2-wl{font-size:15px;line-height:44px;}
    .h2-list .h2-hint{margin:0;}
    .h2-hint{padding:8px 14px;}
    .h2-foot{flex-direction:column;justify-content:center;gap:2px;padding:0;border:0;background:transparent;}
    .h2-foot .h2-link{font-size:14px;padding:0 12px;}
    .hp-h2-cards{gap:6px;}
    .hp-h2-card{padding:8px;font-size:12px;white-space:nowrap;}
    .hp-h2-card .h2-res{font-size:11px;padding:0 6px;}
    .hp-h2-card .hp-ck::before{margin-right:6px;}
    .hp-h2-tbl .hp-h2-drw:last-child{display:none;}
    .hp-h2-card>b{font-size:13px;}
    .hp-h2-card .hp-chip{padding:0 8px;font-size:11px;}
    .hp-h2-tiles b{font-size:12px;}
    .hp-h2-vs{grid-template-columns:minmax(0,1fr) 16px minmax(0,1fr);gap:6px;}
}
@keyframes h2Sheet{from{transform:translateY(40px);opacity:0}to{transform:none;opacity:1}}
@media(prefers-reduced-motion:reduce){.h2-panel,.h2-skel i,.rk-picker.h2-low{animation:none;}}
"""


JS_H2H = r"""
(function(){
function ready(fn){ if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',fn); else fn(); }
ready(function(){
  const root=document.getElementById('h2'); if(!root) return;
  const $=id=>document.getElementById(id);
  let C; try{ C=JSON.parse($('h2Cfg').textContent); }catch(e){ return; }
  const T=C.tours, ALL=T.length>1, LV=C.levels, SF={h:'硬地',c:'红土',g:'草地'};
  const KEY='ts.watch.v1', RECENT_KEY='ts.h2h.recent.v1', HELP_KEY='ts.help.h2h.v1';
  const STEP=50, TOP=5, MAX_OPEN=200, OPTS=60, LINK_NAMES=60;
  const phone=window.matchMedia('(max-width:720px)');
  const still=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const STAR='__STAR__', SEARCH='__SEARCH__', CHEV='__CHEV__';
  const CLOSE='<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  const CHECK='<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>';
  const collator=new Intl.Collator('zh');
  // re-render without losing keyboard focus: [data-fk] names the same control before and after
  function put(el,markup){
    if(el._m===markup) return; el._m=markup;   // unchanged: no re-render, so nothing flickers
    const a=document.activeElement, k=a&&el.contains(a)&&a.dataset?a.dataset.fk:'';
    el.innerHTML=markup;
    if(k){ const n=el.querySelector('[data-fk="'+CSS.escape(k)+'"]'); if(n) n.focus({preventScroll:true}); }
  }

  // ── "我" and watch lists, shared with the ranking pages (storage throws on data: URLs) ──
  function loadS(){ try{ const v=JSON.parse(localStorage.getItem(KEY)||'null'); if(v&&Array.isArray(v.lists)) return v; }catch(e){} return {me:'',lists:[]}; }
  let S=loadS();
  const saveS=()=>{ try{ localStorage.setItem(KEY,JSON.stringify(S)); }catch(e){} };
  const tagsOf=name=>S.lists.filter(l=>l.users.includes(name)).map(l=>'★'+l.name).join(' ');
  const inList=name=>S.lists.some(l=>l.users.includes(name));
  let recent={u:[],p:[]};
  try{ const v=JSON.parse(localStorage.getItem(RECENT_KEY)||'null'); if(v&&Array.isArray(v.u)&&Array.isArray(v.p)) recent=v; }catch(e){}
  function remember(k,id){
    const n=k==='u'?UN[id]:PN[id]+'@'+PT[id];
    recent[k]=[n].concat(recent[k].filter(x=>x!==n)).slice(0,8);
    try{ localStorage.setItem(RECENT_KEY,JSON.stringify(recent)); }catch(e){}
  }

  // ── data ──
  // rows are columns of numbers, newest first: user, player, event, day, 1 = the player won
  let N=0, U, P, E, D, W;
  let UN=[], UID=new Map(), UORD=[], RK={}, PN=[], PT=[], PID=new Map(), EV=[], PORD, EORD, ELBL=[], ready_=false;
  const b36=(s,i)=>{ const c=s.charCodeAt(i); return c<58?c-48:c-87; };
  function decode(packs){
    UN=[]; UID=new Map(); PN=[]; PT=[]; PID=new Map(); EV=[]; RK={};
    N=T.reduce((a,t)=>a+packs[t].n,0);
    const u=new Uint16Array(N), p=new Uint16Array(N), e=new Uint16Array(N), d=new Uint8Array(N), w=new Uint8Array(N);
    let n=0;
    T.forEach(t=>{
      const k=packs[t], p0=PN.length, e0=EV.length;
      const ids=k.users.map(name=>{ if(!UID.has(name)){ UID.set(name,UN.length); UN.push(name); } return UID.get(name); });
      RK[t]={}; ids.forEach((id,i)=>{ if(k.ranks[i]) RK[t][id]=k.ranks[i]; });
      k.players.forEach(name=>{ PID.set(name+'@'+t,PN.length); PN.push(name); PT.push(t); });
      k.events.forEach(v=>EV.push({t,y:v[0],dt:v[1],city:v[2],lv:v[3],sf:v[4],id:v[5],rd:v[6],rounds:k.rounds}));
      // "eed" then one "pp" per day, closed by "-" (lost, out) or "+"
      k.picks.forEach((s,i)=>{
        for(let j=0;j<s.length;j++){
          const ev=e0+b36(s,j)*36+b36(s,j+1); let day=b36(s,j+2), c=s.charCodeAt(j+=3);
          for(;c!==43&&c!==45;c=s.charCodeAt(j+=2)){ u[n]=ids[i]; p[n]=p0+b36(s,j)*36+b36(s,j+1); e[n]=ev; d[n]=day++; w[n++]=1; }
          if(c===45) w[n-1]=0;
        }
      });
    });
    UORD=UN.map((_,i)=>i).sort((a,b)=>(bestRank(a)||1e6)-(bestRank(b)||1e6)||a-b);
    // newest first: event date, then day, wins before losses (counting sort, 166k rows in a few ms)
    const order=EV.map((_,i)=>i).sort((a,b)=>EV[a].dt<EV[b].dt?1:EV[a].dt>EV[b].dt?-1:a-b), at=new Uint16Array(EV.length);
    order.forEach((ev,i)=>{ at[ev]=i; });
    const slot=i=>(at[e[i]]<<5)|(Math.max(0,15-d[i])<<1)|(1-w[i]), start=new Uint32Array((EV.length<<5)+1);
    for(let i=0;i<N;i++) start[slot(i)+1]++;
    for(let i=1;i<start.length;i++) start[i]+=start[i-1];
    U=new Uint16Array(N); P=new Uint16Array(N); E=new Uint16Array(N); D=new Uint8Array(N); W=new Uint8Array(N);
    for(let i=0;i<N;i++){ const to=start[slot(i)]++; U[to]=u[i]; P[to]=p[i]; E[to]=e[i]; D[to]=d[i]; W[to]=w[i]; }
    // alphabetical positions, so name columns sort as numbers
    const rankBy=(n,cmp)=>{ const out=new Uint16Array(n); Array.from({length:n},(_,i)=>i).sort(cmp).forEach((x,i)=>{ out[x]=i; }); return out; };
    PORD=rankBy(PN.length,(a,b)=>collator.compare(PN[a],PN[b]));
    ELBL=[]; const seen=new Map();   // events with the same label ("2026 罗马" in both tours) filter as one
    order.forEach(i=>{ const v=EV[i]; v.label=v.y+' '+v.city; if(!seen.has(v.label)){ seen.set(v.label,ELBL.length); ELBL.push(v.label); } v.lb=seen.get(v.label); });
    EORD=rankBy(ELBL.length,(a,b)=>collator.compare(ELBL[a],ELBL[b]));
    UALPHA=null; ready_=true;
  }
  let UALPHA=null;
  const uAlpha=()=>UALPHA||(UALPHA=(()=>{ const o=new Uint16Array(UN.length); UN.map((_,i)=>i).sort((a,b)=>collator.compare(UN[a],UN[b])).forEach((x,i)=>{ o[x]=i; }); return o; })());

  const bestRank=u=>Math.min(...T.map(t=>RK[t][u]||Infinity))===Infinity?0:Math.min(...T.map(t=>RK[t][u]||Infinity));
  // on the 联合 page a user has two ranks: use the selected players' tour, else the better one
  function rankOf(u){ const t=X&&X.tour; return t?RK[t][u]||0:bestRank(u); }
  function rankText(u){
    if(!ALL) return RK[T[0]][u]?'#'+RK[T[0]][u]:'';
    return T.filter(t=>RK[t][u]).map(t=>t+' #'+RK[t][u]).join(' · ');
  }
  const day=i=>'Day '+D[i];
  const round=i=>{ const v=EV[E[i]], c=v.rd[D[i]-1]; return c?v.rounds[c]:''; };
  const dayRound=i=>day(i)+(round(i)?' · '+round(i):'');
  const date=i=>{ const m=EV[E[i]].dt; return Number(m.slice(5,7))+'/'+Number(m.slice(8)); };
  const lvName=(l,t)=>l<0?'':(/^\d/.test(LV[l])&&t?t:'')+LV[l];

  // ── state ──
  // u / p / s = selected users, players, seasons; f = column filters; the rest is how the list is shown
  const FRESH=()=>({view:'',lv:[],sf:[],sort:'',dir:-1,f:{},open:'',all:false,lim:STEP});
  const st=Object.assign({u:[],p:[],s:[],fol:false,panel:false,spread:{},multi:{u:false,p:false},note:''},FRESH());
  let X=null;   // what the selection resolves to, see select()

  const flags=(n,ids)=>{ const f=new Uint8Array(n); ids.forEach(i=>{ f[i]=1; }); return f; };
  const seasonFlags=()=>Uint8Array.from(EV,v=>!st.s.length||st.s.includes(v.y)?1:0);
  function pickRows(us,ps,se){
    const fu=us.length?flags(UN.length,us):null, fp=ps.length?flags(PN.length,ps):null, out=new Uint32Array(N); let n=0;
    for(let i=0;i<N;i++) if((!fu||fu[U[i]])&&(!fp||fp[P[i]])&&se[E[i]]) out[n++]=i;
    return out.subarray(0,n);
  }
  function agg(rows){
    const ys=new Set(), es=new Set(); let w=0, run=0, best=0;
    for(let j=rows.length-1;j>=0;j--){ const i=rows[j]; ys.add(EV[E[i]].y); es.add(E[i]); if(W[i]){ w++; run++; if(run>best) best=run; } else run=0; }
    let cur=0; while(cur<rows.length&&W[rows[cur]]===W[rows[0]]) cur++;
    return {n:rows.length,w,l:rows.length-w,best,cur,events:es.size,first:rows[rows.length-1],last:rows[0]};
  }
  function group(rows,col){
    const at=new Int32Array(col===U?UN.length:PN.length).fill(-1), out=[];
    for(let j=rows.length-1;j>=0;j--){
      const i=rows[j], k=col[i]; let g=at[k]<0?null:out[at[k]];
      if(!g){ at[k]=out.length; out.push(g={k,n:0,w:0,l:0,run:0,best:0,last:i}); }
      g.n++; g.last=i; if(W[i]){ g.w++; if(++g.run>g.best) g.best=g.run; } else { g.l++; g.run=0; }
    }
    out.forEach(g=>{ g.rate=g.w/g.n*100; });
    return out;
  }
  const wlKey=g=>g.w*1000-g.l;
  function select(){
    const tours=new Set(st.p.map(i=>PT[i]));
    X={mode:st.u.length&&st.p.length?'pair':st.u.length?'user':st.p.length?'player':'none', tour:!ALL?T[0]:tours.size===1?[...tours][0]:''};
    X.rows=X.mode==='none'?new Uint32Array(0):pickRows(st.u,st.p,seasonFlags());
    X.a=agg(X.rows);
    // one side open (or several names on it): the list groups by that side
    X.by=X.mode==='user'?'p':X.mode==='player'?'u':st.p.length>1?'p':st.u.length>1?'u':'';
    X.groups=X.by?group(X.rows,X.by==='u'?U:P):[];
  }
  const nameOf=(k,id)=>k==='u'?UN[id]:PN[id];
  const view=()=>X.by?st.view||'group':'rec';
  const canFol=()=>X.by==='u';
  const fresh=()=>{ closeFlt(); Object.assign(st,FRESH()); };
  // push = a drill-down the browser's back button should undo
  function setSel(o,push){ Object.assign(st,o); st.note=''; fresh(); update(); writeHash(push); }

  // ── link: #u=name,name&p=name&s=2026 ("*" = everyone, "@WTA" when both tours share a name) ──
  const pKey=id=>PN[id]+(ALL&&T.every(t=>PID.has(PN[id]+'@'+t))?'@'+PT[id]:'');
  const tooMany=()=>[['u',UN],['p',PN]].some(([k,n])=>st[k].length>LINK_NAMES&&st[k].length<n.length);
  function hashOf(){
    const part=(k,all,name)=>st[k].length?k+'='+(st[k].length===all.length?'*':st[k].map(i=>encodeURIComponent(name(i))).join(',')):'';
    const h=tooMany()?'':[part('u',UN,i=>UN[i]),part('p',PN,pKey),st.s.length?'s='+st.s.join(','):''].filter(Boolean).join('&');
    return h?'#'+h:'';
  }
  function writeHash(push){
    const h=hashOf();
    try{ history[push?'pushState':'replaceState'](null,'',location.pathname+location.search+h); }catch(e){}
    document.querySelectorAll('.hd-seg a').forEach(a=>{ a.href=a.getAttribute('href').split('#')[0]+h; });
  }
  const findP=n=>{ const m=/^(.*)@(ATP|WTA)$/.exec(n); if(m) return PID.get(n); const t=T.find(t=>PID.has(n+'@'+t)); return t&&PID.get(n+'@'+t); };
  function readHash(){
    const q={}, miss=[];
    location.hash.slice(1).split('&').forEach(x=>{ const i=x.indexOf('='); if(i>0) q[x.slice(0,i)]=x.slice(i+1); });
    const ids=(v,all,find)=>{
      if(!v) return []; if(v==='*') return all.map((_,i)=>i);
      const out=[]; v.split(',').forEach(x=>{ let n=x; try{ n=decodeURIComponent(x); }catch(e){}
        // some chat apps encode the commas too
        (find(n)===undefined&&n.includes(',')?n.split(','):[n]).forEach(m=>{ const id=find(m); if(id===undefined) miss.push(m.replace(/@(ATP|WTA)$/,'')); else if(!out.includes(id)) out.push(id); }); });
      return out;
    };
    st.u=ids(q.u,UN,n=>UID.get(n)); st.p=ids(q.p,PN,findP);
    st.s=(q.s||'').split(/,|%2C/).map(Number).filter(y=>C.seasons.includes(y));
    st.note=miss.length?'<b>'+(ALL?'':T[0]+' ')+'记录里没有“'+esc(miss.slice(0,3).join('、'))+'”</b><span>名字可能改过，或只出现在另一个巡回赛</span>':'';
  }

  // ── small markup ──
  const ME='<span class="rk-mebadge">我</span>';
  const tourChip=t=>'<i class="h2-tour" data-t="'+t+'"></i>';
  const wl=(w,l)=>'<span class="h2-wl"><b>'+w+'</b>-<i>'+l+'</i></span>';
  const res=i=>'<span class="h2-res '+(W[i]?'w">胜':'l">负')+'</span>';
  const star=u=>'<button type="button" class="rk-star'+(inList(UN[u])?' on':'')+'" data-act="star" data-u="'+u+'" data-fk="star'+u+'" aria-label="关注 '+esc(UN[u])+'" aria-haspopup="dialog" aria-expanded="false">'+STAR+'</button>';
  const tags=u=>{ const t=tagsOf(UN[u]); return t?'<span class="rk-tags" data-t="'+esc(t)+'"></span>':''; };
  const isMe=u=>!!S.me&&UN[u]===S.me;
  function evCell(i,cover){
    const v=EV[E[i]], lv=lvName(v.lv,v.t);
    return '<span class="h2-ev">'+(v.id?'<a'+(cover?' class="h2-cover"':'')+' href="events/'+v.y+'/'+(v.t==='WTA'?'WS':'MS')+'_'+esc(v.id)+'.html" title="查看赛事战报">'+esc(v.label)+'</a>':'<b>'+esc(v.label)+'</b>')
      +(lv?'<span class="h2-lv" data-sf="'+v.sf+'">'+esc(lv)+'</span>':'')+'</span>';
  }
  const chip=(act,v,label,on,n)=>'<button type="button" class="rk-chip" data-act="'+act+'" data-v="'+esc(v)+'" data-fk="'+act+esc(v)+'" aria-pressed="'+on+'">'+esc(label)+(n===undefined?'':'<span class="n">'+n+'</span>')+'</button>';

  // ── selection card ──
  function paintFields(){
    ['u','p'].forEach(k=>{
      const ids=st[k], many=ids.length>3, box=$('h2Sel-'+k);
      const one=id=>'<span class="rk-selchip">'+esc(nameOf(k,id))+'<button type="button" data-act="rm" data-k="'+k+'" data-v="'+id+'" data-fk="rm'+k+id+'" aria-label="移除 '+esc(nameOf(k,id))+'">'+CLOSE+'</button></span>';
      let h='';
      if(many) h='<span class="rk-selchip"><button type="button" class="h2-all" data-act="spread" data-k="'+k+'" data-fk="spread'+k+'" aria-expanded="'+!!st.spread[k]+'" title="'+esc(ids.slice(0,8).map(i=>nameOf(k,i)).join('、')+(ids.length>8?'…':''))+'">已选 '+ids.length+(k==='u'?' 位用户':' 名球员')+CHEV+'</button>'
        +'<button type="button" data-act="rmall" data-k="'+k+'" aria-label="清空已选'+(k==='u'?'用户':'球员')+'">'+CLOSE+'</button></span>';
      if(!many||st.spread[k]) h+=many?'<span class="h2-spread">'+ids.slice(0,200).map(one).join('')+(ids.length>200?'<span class="h2-dim">等 '+(ids.length-200)+' 个</span>':'')+'</span>':ids.map(one).join('');
      put(box,h);
      const f=box.closest('.h2-f'), inp=$('h2In-'+k), who=k==='u'?'用户':'球员';
      f.classList.toggle('has',ids.length>0);
      inp.placeholder=ids.length?'':k==='u'?'搜索用户名':'搜索球员';
      f.querySelector('.h2-open').textContent=ids.length?'更换':'选择'+who;
    });
    $('h2Me').hidden=st.u.length===1&&isMe(st.u[0]);
    put($('h2Seasons'),chip('se','','全部赛季',!st.s.length)+C.seasons.map(y=>chip('se',y,String(y),st.s.includes(y))).join(''));
    $('h2Clear').hidden=!(st.u.length||st.p.length||st.s.length);
    const eye=document.querySelector('.page-eye');
    if(eye) eye.textContent='Head to Head · '+T.join(' + ')+' · '+(st.s.length?st.s.slice().sort().join(' / '):'All Time');
  }
  const who=k=>{ const v=st[k]; return v.length===1?nameOf(k,v[0]):k==='u'?'这些用户':'这些球员'; };
  function paintHint(){
    const line=h=>h?'<div class="h2-hint">'+h+'</div>':'';
    let h='';
    if(X.mode==='none') h='<b>先选一位用户或一名球员</b><span>只选一边看汇总，两边都选看这一对的完整记录</span><button type="button" class="h2-link" data-act="me">从我自己开始</button>';
    else if(!X.a.n){
      const other=st.s.length?pickRows(st.u,st.p,new Uint8Array(EV.length).fill(1)).length:0;
      h='<b>'+esc(X.mode==='player'?who('p')+(st.s.length?' 在 '+st.s.join('、')+' 赛季':'')+'没有被选过':who('u')+(st.s.length?' 在 '+st.s.join('、')+' 赛季':' ')+'没有选'+(X.mode==='pair'?'过 '+who('p'):'人记录'))+'</b>'
        +(other?'<span>其他赛季有 '+other+' 次</span><button type="button" class="h2-link" data-act="se" data-v="">看全部赛季</button>'
          :X.mode==='pair'?'<button type="button" class="h2-link" data-act="only" data-k="u">看 '+esc(who('u'))+' 选过的球员</button><button type="button" class="h2-link" data-act="only" data-k="p">看谁选过 '+esc(who('p'))+'</button>':'');
    }
    put($('h2Hint'),line(st.note)+line(h));
  }

  // ── summary card ──
  function tile(label,value,sub,num){ return '<div><dt>'+label+'</dt><dd class="v'+(num?' num':'')+'">'+esc(value)+'</dd><dd class="s">'+(sub||'')+'</dd></div>'; }
  function tiles(){
    const a=X.a, rate=tile('存活率',(a.w/a.n*100).toFixed(1)+'%',a.w+'-'+a.l,1);
    if(!X.by){
      const at=i=>date(i)+' · '+day(i)+' · '+(W[i]?'胜':'负'), ev=i=>EV[E[i]].label;
      return rate+tile('首次选择',ev(a.first),at(a.first))+tile('最近一次',ev(a.last),at(a.last))
        +tile('最长连胜',a.best+' 连胜','目前 '+a.cur+(W[a.last]?' 连胜':' 连败'),1);
    }
    const g=X.groups, pl=X.by==='p', name=x=>nameOf(X.by,x.k);
    const most=g.reduce((m,x)=>x.n>m.n||(x.n===m.n&&x.w>m.w)?x:m), lost=g.reduce((m,x)=>x.l>m.l||(x.l===m.l&&x.rate<m.rate)?x:m);
    return rate+tile(pl?'选过的球员':'选过的用户',g.length+(pl?' 名':' 位'),(pl?'平均每名 ':'平均每人 ')+(a.n/g.length).toFixed(1)+' 次',1)
      +tile(pl?'选得最多':'选得最多的用户',name(most),most.n+' 次 · '+most.w+'-'+most.l)
      +tile(pl?'输得最多':'输得最多的用户',lost.l?name(lost):'还没输过',lost.l?lost.l+' 次因该球员出局':'');
  }
  const uniq=(rows,col)=>{ const s=new Set(); for(let j=0;j<rows.length;j++) s.add(col[rows[j]]); return s.size; };
  function paintSum(){
    const box=$('h2Sum'), a=X.a; box.hidden=!a.n; if(!a.n){ box.innerHTML=''; return; }
    const join=k=>st[k].slice(0,2).map(i=>nameOf(k,i)).join('、')+(st[k].length>2?' 等':'');
    const u1=st.u.length===1?st.u[0]:-1, p1=st.p.length===1?st.p[0]:-1;
    const uS=u1>=0?(rankText(u1)?'当前排名 <span class="h2-nb">'+rankText(u1)+'</span>':'当前未排名'):st.u.length?st.u.length+' 个账号合并统计':uniq(X.rows,U)+' 位用户选过';
    const pS=p1>=0?(X.mode==='player'?a.events+' 站赛事中被选过':'共被 '+uniq(pickRows([],st.p,new Uint8Array(EV.length).fill(1)),U)+' 位用户选过')
      :st.p.length?st.p.length+' 名球员合并统计':uniq(X.rows,P)+' 名球员';
    let tape='';
    if(!X.by&&a.n>1){ let y=0;
      for(let j=a.n-1;j>=0;j--){ const i=X.rows[j], v=EV[E[i]], tip=v.label+' '+day(i)+' '+(W[i]?'胜':'负');
        tape+='<li title="'+esc(tip)+'"><span>'+(v.y!==y?v.y:'')+'</span><i class="'+(W[i]?'w':'l')+'" role="img" aria-label="'+esc(tip)+'"></i></li>'; y=v.y; }
      tape='<div class="h2-tape"><span>由旧到新</span><ol aria-label="每次选择的胜负，由旧到新" tabindex="0">'+tape+'</ol></div>';
    }
    put(box,'<div class="h2-hero"><div class="h2-side"><span class="rk-eye">Survivor</span><span class="h2-name'+(st.u.length?'':' h2-dim')+'"><b>'+esc(st.u.length?join('u'):'全部用户')+'</b>'
      +(u1>=0?(isMe(u1)?ME:'')+star(u1)+tags(u1):'')+'</span><span class="h2-sub">'+uS+'</span></div>'
      +'<div class="h2-score"><span class="h2-wl" role="img" aria-label="'+a.w+' 胜 '+a.l+' 负"><b>'+a.w+'</b>-<i>'+a.l+'</i></span><span class="h2-split" aria-hidden="true"><i style="width:'+(a.w/a.n*100)+'%"></i></span></div>'
      +'<div class="h2-side r"><span class="rk-eye">Player</span><span class="h2-name'+(st.p.length?'':' h2-dim')+'">'+(p1>=0?tourChip(PT[p1]):'')+'<b>'+esc(st.p.length?join('p'):'全部球员')+'</b></span><span class="h2-sub">'+pS+'</span></div></div>'
      +'<dl class="h2-tiles">'+tiles()+'</dl>'+tape);
  }

  // ── list: columns, filters, sorting ──
  function columns(){
    if(view()==='rec') return [{k:'dt',l:'开赛周'}].concat(st.u.length===1?[]:[{k:'u',l:'用户',t:'pick'}],st.p.length===1?[]:[{k:'p',l:'球员',t:'pick'}],
      [{k:'ev',l:'赛事',t:'pick'},{k:'d',l:'天数',t:'num'},{k:'r',l:'结果',t:'pick'}]);
    return (X.by==='u'?[{k:'rk',l:'排名',t:'num'}]:[]).concat([{k:'nm',l:X.by==='u'?'用户':'球员',t:'text'},{k:'wl',l:'战绩'},{k:'rate',l:'存活率',t:'num'},{k:'n',l:'次数',t:'num'},{k:'best',l:'最长连胜',t:'num'},{k:'lt',l:'最近一次'}]);
  }
  const NONE=1e6;   // unranked: always sorted last, never inside a rank range
  const VAL={dt:i=>-i,u:i=>uAlpha()[U[i]],p:i=>PORD[P[i]],ev:i=>EORD[EV[E[i]].lb],d:i=>D[i],r:i=>W[i],
    rk:g=>rankOf(g.k)||NONE,nm:g=>X.by==='u'?uAlpha()[g.k]:PORD[g.k],wl:wlKey,rate:g=>g.rate,n:g=>g.n,best:g=>g.best,lt:g=>-g.last};
  const PICK={u:i=>U[i],p:i=>P[i],ev:i=>EV[E[i]].lb,r:i=>W[i]};
  const PICK_NAME={u:v=>UN[v],p:v=>PN[v],ev:v=>ELBL[v],r:v=>v?'胜':'负'};
  const terms=q=>q.toLowerCase().split(/[,，、;；\s]+/).filter(Boolean);
  // a whole name (spaces included) or any of several names
  const matcher=q=>{ const full=q.trim().toLowerCase(), ts=terms(q); return n=>{ const s=n.toLowerCase(); return s.includes(full)||ts.some(t=>s.includes(t)); }; };
  let L={rows:[],list:[],lv:[],sf:[],lvAll:0,sfAll:0};   // rows before / after the column filters, chip counts
  const folFlags=()=>{ const f=new Uint8Array(UN.length); S.lists.forEach(l=>l.users.forEach(n=>{ if(UID.has(n)) f[UID.get(n)]=1; })); if(UID.has(S.me)) f[UID.get(S.me)]=1; return f; };
  function compute(){
    const v=view(), fol=st.fol&&canFol()?folFlags():null;
    L={rows:[],list:[],lv:[],sf:[],lvAll:0,sfAll:0};
    if(v!=='rec'){ L.rows=fol?X.groups.filter(g=>fol[g.k]):X.groups; }
    else{
      let rows=fol?X.rows.filter(i=>fol[U[i]]):X.rows;
      // each chip's number counts what is left after the other row's filter
      const per=new Uint32Array(EV.length); for(let j=0;j<rows.length;j++) per[E[rows[j]]]++;
      const okLv=ev=>!st.lv.length||st.lv.includes(ev.lv), okSf=ev=>!st.sf.length||st.sf.includes(ev.sf), lv=new Map(), sf=new Map();
      EV.forEach((ev,i)=>{ if(!per[i]) return;
        if(ev.lv>=0) lv.set(ev.lv,(lv.get(ev.lv)||0)+(okSf(ev)?per[i]:0)); sf.set(ev.sf,(sf.get(ev.sf)||0)+(okLv(ev)?per[i]:0));
        L.lvAll+=okSf(ev)?per[i]:0; L.sfAll+=okLv(ev)?per[i]:0; });
      L.lv=[...lv].sort((a,b)=>a[0]-b[0]); L.sf=Object.keys(SF).filter(k=>sf.has(k)).map(k=>[k,sf.get(k)]);
      if(st.lv.length||st.sf.length){ const ok=Uint8Array.from(EV,ev=>okLv(ev)&&okSf(ev)?1:0); rows=rows.filter(i=>ok[E[i]]); }
      L.rows=rows;
    }
    const tests=columns().filter(c=>st.f[c.k]!==undefined).map(c=>{ const f=st.f[c.k], val=VAL[c.k], of=PICK[c.k];
      if(c.t==='num') return x=>{ const n=val(x); return n!==NONE&&n>=f[0]&&n<=f[1]; };
      if(c.t==='pick') return x=>f.has(of(x));
      const hit=matcher(f); return x=>hit(nameOf(X.by,x.k)); });
    let list=tests.length?L.rows.filter(x=>tests.every(t=>t(x))):L.rows;
    const k=st.sort||(v==='rec'?'dt':'wl'), dir=st.sort?st.dir:-1, val=VAL[k];
    if(v==='rec'&&k==='dt') L.list=dir<0?list:Array.from(list).reverse();
    else{
      const keyed=Array.from(list,x=>[val(x),x]);
      keyed.sort((a,b)=>(a[0]===NONE||b[0]===NONE?a[0]-b[0]:(a[0]-b[0])*dir)||(v==='rec'?a[1]-b[1]:wlKey(b[1])-wlKey(a[1])||VAL.nm(a[1])-VAL.nm(b[1])));
      L.list=keyed.map(x=>x[1]);
    }
  }
  const dirty=()=>Object.keys(st.f).length>0||st.lv.length>0||st.sf.length>0||(st.fol&&canFol());

  // ── list: toolbar ──
  function paintTools(){
    const v=view(), ph=phone.matches, by=X.by==='p'?'球员':'用户';
    const eye=v==='rec'?'Pick log':v==='score'?'By record':X.by==='p'?'By player':'By user', title=v==='rec'?'选人记录':v==='score'?'战绩分布':'各'+by+'战绩';
    const seg=X.by?'<div class="h2-seg" role="group" aria-label="显示方式">'+[['group','按'+by],['score','按战绩'],['rec','逐条记录']].map(([k,l])=>
      '<button type="button" data-act="view" data-v="'+k+'" data-fk="view'+k+'" aria-pressed="'+(v===k)+'">'+l+'</button>').join('')+'</div>':'';
    const lv=L.lv.length>1||st.lv.length?chip('lv','','全部',!st.lv.length,L.lvAll)+L.lv.map(([l,n])=>chip('lv',l,lvName(l,ALL?'':T[0]),st.lv.includes(l),n)).join(''):'';
    const sf=L.sf.length>1||st.sf.length?chip('sf','','全部',!st.sf.length,L.sfAll)+L.sf.map(([s,n])=>chip('sf',s,SF[s],st.sf.includes(s),n)).join(''):'';
    const row=(label,chips,lead)=>chips||lead?'<div class="h2-chips" role="group" aria-label="'+label+'，可多选">'+(lead||'')+(chips?'<span class="h2-lbl">'+label+'</span>'+chips:'')+'</div>':'';
    const fol=canFol()?'<button type="button" class="h2-fol" data-act="fol" data-fk="fol" aria-pressed="'+st.fol+'">'+STAR+'只看关注</button>':'';
    const nf=Object.keys(st.f).length;
    const flt=ph&&v!=='score'?'<button type="button" class="h2-fbtn h2-pbtn'+(nf?' on':'')+'" data-act="panel" data-fk="panel" aria-expanded="'+st.panel+'" aria-controls="h2Panel"><span>筛选'+(nf?' '+nf:'')+'</span>'+CHEV+'</button>':'';
    const sorts=ph&&v==='group'?'<span class="h2-lbl">排序</span>'+sortChips():'';
    put($('h2Tools'),'<div class="h2-ttl"><span class="rk-eye">'+eye+'</span><h2>'+title+'</h2></div>'+seg
      +(ph?row('级别',lv,flt+fol+sorts)+row('场地',sf):(lv||sf?'<div class="h2-facets">'+row('级别',lv)+row('场地',sf)+'</div>':'')
        +'<span class="h2-acts">'+(v==='rec'?'<button type="button" class="h2-link" data-act="reset" data-reset hidden>清除筛选</button>':'')+fol+'</span>'));
  }
  function sortChips(){
    const v=view(), cur=st.sort||(v==='rec'?'dt':'wl'), up=!!st.sort&&st.dir>0;
    const keys=v==='rec'?[['dt','时间'],['ev','赛事'],['d','天数'],['r','结果']]:[['wl','战绩'],['rate','存活率'],['n','次数'],['best','连胜'],['lt','最近']].concat(X.by==='u'?[['rk','排名']]:[]);
    return keys.map(([k,l])=>chip('sort',k,l+(k===cur?(up?' ↑':' ↓'):''),k===cur)).join('');
  }
  function filterCell(c){
    if(!c.t) return '';
    if(c.t==='text') return '<label class="h2-q">'+SEARCH+'<input type="search" data-q="'+c.k+'" autocomplete="off" aria-label="搜索'+c.l+'，可输入多个名字" placeholder="搜索，可多个"></label>';
    return '<button type="button" class="h2-fbtn" data-act="flt" data-v="'+c.k+'" aria-expanded="false" aria-haspopup="dialog" aria-label="按'+c.l+'筛选"><span>全部</span>'+CHEV+'</button>';
  }
  // the table head (or the phone's filter panel) is rebuilt only when the columns change, so typing keeps its focus
  let shape='';
  function paintFrame(){
    const v=view(), ph=phone.matches, cs=v==='score'?[]:columns(), id=[v,X.by,ph,cs.map(c=>c.k)].join('|');
    $('h2List').dataset.v=v;
    if(id!==shape){
      shape=id; closeFlt();
      if(ph){
        $('h2Panel').innerHTML=(v==='rec'?'<div class="h2-prow"><b>排序</b><div class="h2-chips" id="h2PSort" role="group" aria-label="排序"></div></div>':'')
          +cs.filter(c=>c.t).map(c=>'<div class="h2-prow"><b>'+c.l+'</b><div class="h2-fcell">'+filterCell(c)+'</div></div>').join('')+'<button type="button" class="h2-link" data-act="reset" data-reset hidden>清除筛选</button>';
        $('h2Body').innerHTML='<'+(v==='rec'?'ol':'div')+' class="h2-cards" id="h2Rows"></'+(v==='rec'?'ol':'div')+'><div id="h2None" hidden></div>';
      } else {
        const head=v==='score'?'<tr class="h2-th"><th scope="col">战绩</th><th scope="col">名单</th></tr>'
          :'<tr class="h2-th">'+cs.map(c=>'<th scope="col" data-c="'+c.k+'" aria-sort="none"><button type="button" data-act="sort" data-v="'+c.k+'">'+c.l+'<span aria-hidden="true">↕</span></button></th>').join('')+(v==='group'?'<th scope="col">选人记录</th>':'')+'</tr>'
           +'<tr class="h2-filters">'+cs.map(c=>'<th class="h2-fcell">'+filterCell(c)+'</th>').join('')+(v==='group'?'<th><button type="button" class="h2-link" data-act="reset" data-reset hidden>清除筛选</button></th>':'')+'</tr>';
        $('h2Body').innerHTML='<table class="h2-table" data-v="'+v+'"><colgroup>'+(v==='score'?['wl','names']:cs.map(c=>c.k).concat(v==='group'?['act']:[])).map(k=>'<col class="c-'+k+'">').join('')+'</colgroup><thead>'+head+'</thead><tbody id="h2Rows"></tbody></table><div id="h2None" hidden></div>';
      }
    }
    $('h2Panel').hidden=!(ph&&st.panel&&v!=='score');
    syncFrame();
  }
  function filterText(c){
    const f=st.f[c.k]; if(f===undefined) return '全部';
    if(c.t==='num') return f[0]+' ~ '+f[1];
    return f.size===1?PICK_NAME[c.k]([...f][0]):'已选 '+f.size+' 项';
  }
  function syncFrame(){
    const list=$('h2List'), v=view(), cur=st.sort||(v==='rec'?'dt':'wl'), up=!!st.sort&&st.dir>0, cs=v==='score'?[]:columns();
    list.querySelectorAll('.h2-th th[data-c]').forEach(th=>{ const on=th.dataset.c===cur;
      th.setAttribute('aria-sort',on?(up?'ascending':'descending'):'none'); th.querySelector('span').textContent=on?(up?'↑':'↓'):'↕'; });
    if($('h2PSort')) put($('h2PSort'),sortChips());
    cs.forEach(c=>{
      if(c.t==='text'){ const i=list.querySelector('[data-q="'+c.k+'"]'), q=st.f[c.k]||''; if(i&&i!==document.activeElement) i.value=q; if(i) i.closest('.h2-q').classList.toggle('on',!!q); return; }
      const b=list.querySelector('[data-act="flt"][data-v="'+c.k+'"]'); if(!b) return;
      b.classList.toggle('on',st.f[c.k]!==undefined); b.firstElementChild.textContent=filterText(c); });
    list.querySelectorAll('[data-reset]').forEach(b=>{ b.hidden=!dirty(); });
  }

  // ── list: rows ──
  const bar=r=>'<span class="h2-barc" aria-hidden="true"><i style="width:'+Math.round(r)+'%"></i></span>';
  function recRow(i){
    return '<tr><td class="h2-num h2-dim">'+date(i)+'</td>'
      +(st.u.length===1?'':'<td><span class="h2-who"><b title="'+esc(UN[U[i]])+'">'+esc(UN[U[i]])+'</b>'+(isMe(U[i])?ME:'')+'</span></td>')
      +(st.p.length===1?'':'<td><span class="h2-who"><b>'+esc(PN[P[i]])+'</b>'+(ALL?tourChip(PT[P[i]]):'')+'</span></td>')
      +'<td>'+evCell(i)+'</td><td class="h2-meta">'+dayRound(i)+'</td><td>'+res(i)+'</td></tr>';
  }
  function recCard(i){
    return '<li>'+evCell(i,1)+res(i)+'<span class="h2-meta">'+(st.u.length===1?'':'<b>'+esc(UN[U[i]])+'</b>')+(st.p.length===1?'':'<b>'+esc(PN[P[i]])+'</b>'+(ALL?tourChip(PT[P[i]]):''))
      +'<span>'+date(i)+' · '+dayRound(i)+'</span></span></li>';
  }
  const openAttrs=g=>' data-act="open-row" data-v="'+g.k+'" data-fk="row'+g.k+'" aria-expanded="'+(st.open===String(g.k))+'"';
  function groupRow(g){
    const isU=X.by==='u', n=nameOf(X.by,g.k), rk=isU?rankOf(g.k):0;
    return '<tr class="h2-row'+(isU&&isMe(g.k)?' mine':'')+'" data-id="'+g.k+'">'
      +(isU?'<td class="h2-num h2-dim"'+(ALL&&rankText(g.k)?' title="'+rankText(g.k)+'"':'')+'><b>'+(rk||'–')+'</b></td>':'')
      +'<td><span class="h2-who">'+(isU?star(g.k):'')+'<b title="'+esc(n)+'">'+esc(n)+'</b>'+(isU?(isMe(g.k)?ME:'')+tags(g.k):ALL?tourChip(PT[g.k]):'')+'</span></td>'
      +'<td>'+wl(g.w,g.l)+'</td><td><span class="h2-rate"><span>'+g.rate.toFixed(1)+'%</span>'+bar(g.rate)+'</span></td><td class="h2-num">'+g.n+'</td><td class="h2-num">'+g.best+'</td>'
      +'<td><span class="h2-who">'+res(g.last)+'<span class="h2-cut">'+esc(EV[E[g.last]].label)+'</span></span></td>'
      +'<td><button type="button" class="h2-link"'+openAttrs(g)+' aria-label="'+esc(n)+'的选人记录"><span>展开</span>'+CHEV+'</button></td></tr>';
  }
  function groupCard(g){
    const isU=X.by==='u';
    return '<article class="rk-card-row h2-card'+(isU&&isMe(g.k)?' mine':'')+'" data-id="'+g.k+'"><div class="h2-card-m">'+(isU?star(g.k):'')
      +'<button type="button" class="h2-card-b"'+openAttrs(g)+'><span class="h2-who"><b>'+esc(nameOf(X.by,g.k))+'</b>'+(isU?(isMe(g.k)?ME:'')+tags(g.k):ALL?tourChip(PT[g.k]):'')+'</span>'+wl(g.w,g.l)+CHEV
      +'<span class="s">'+(isU&&rankOf(g.k)?'#'+rankOf(g.k)+' · ':'')+'存活率 '+g.rate.toFixed(1)+'% · 最长 '+g.best+' 连胜'+(isU?'':' · <span class="h2-nb">最近 '+esc(EV[E[g.last]].label)+'</span>')+'</span></button></div></article>';
  }
  function drawer(g){
    const col=X.by==='u'?U:P, all=X.rows.filter(i=>col[i]===g.k), top=Math.min(all.length,MAX_OPEN), recs=all.subarray(0,st.all?top:TOP), ph=phone.matches, n=nameOf(X.by,g.k);
    const names=X.by==='p'&&st.u.length>1;
    const items=ph?[...recs].map(i=>'<li>'+evCell(i,1)+res(i)+'<span class="h2-meta">'+(names?'<b>'+esc(UN[U[i]])+'</b>':'')+'<span>'+date(i)+' · '+dayRound(i)+'</span></span></li>')
      :[...recs].map(i=>'<li><span class="h2-num h2-dim">'+date(i)+'</span>'+evCell(i)+'<span class="h2-meta">'+(names?'<b>'+esc(UN[U[i]])+'</b>':'')+dayRound(i)+'</span>'+res(i)+'</li>');
    const pair='<button type="button" class="h2-link h2-pair" data-act="pair" data-v="'+g.k+'">查看完整对战</button>';
    return '<div class="h2-drw" id="h2Drw" role="region" aria-label="'+esc(n)+'的选人记录">'+(ph?'':'<div class="h2-drw-h"><span class="rk-eye">Pick log</span><b>'+esc(n)+' · '+g.w+'-'+g.l+'</b>'+pair+'</div>')
      +'<ol>'+items.join('')+'</ol><div class="h2-drw-f">'+(all.length>TOP?'<button type="button" class="h2-link" data-act="all" data-fk="all" aria-expanded="'+st.all+'"><span>'+(st.all?'收起，只看最近 '+TOP+' 条':all.length>MAX_OPEN?'展开最近 '+MAX_OPEN+' 条':'展开全部 '+all.length+' 条')+'</span>'+CHEV+'</button>':'')+(ph?pair:'')+'</div></div>';
  }
  function scoreRows(){
    const by=new Map(), most=phone.matches?6:10;
    L.list.forEach(g=>{ const k=g.w+'-'+g.l; if(!by.has(k)) by.set(k,{k,w:g.w,l:g.l,gs:[]}); by.get(k).gs.push(g); });
    const rows=[...by.values()].sort((a,b)=>b.w-a.w||a.l-b.l);
    return {n:rows.length, html:rows.map(r=>{
      r.gs.sort((a,b)=>X.by==='u'?(rankOf(a.k)||NONE)-(rankOf(b.k)||NONE):PORD[a.k]-PORD[b.k]);
      const cap=r.gs.length>most+2?most:r.gs.length, open=st.open===r.k, names=(open?r.gs:r.gs.slice(0,cap)).map(g=>'<button type="button" class="h2-nm" data-act="pair" data-v="'+g.k+'"'+(X.by==='u'?' title="'+(rankText(g.k)?'当前排名 '+rankText(g.k):'当前未排名')+'"':'')+'>'+esc(nameOf(X.by,g.k))+(X.by==='p'&&ALL?tourChip(PT[g.k]):'')+'</button>').join('')
        +(r.gs.length>cap?'<button type="button" class="h2-link" data-act="open-score" data-v="'+r.k+'" data-fk="sc'+r.k+'" aria-expanded="'+open+'"><span>'+(open?'收起':'等 '+(r.gs.length-cap)+(X.by==='p'?' 名':' 位'))+'</span>'+CHEV+'</button>':'');
      return phone.matches?'<div class="h2-sc">'+wl(r.w,r.l)+'<span class="h2-nms">'+names+'</span></div>':'<tr><td>'+wl(r.w,r.l)+'</td><td><span class="h2-nms">'+names+'</span></td></tr>';
    }).join('')};
  }
  function paintRows(){
    const v=view(), ph=phone.matches, box=$('h2Rows'), unit=v==='rec'?'条记录':X.by==='p'?'名球员':'位用户';
    const total=v==='rec'?(st.fol&&canFol()?L.lvAll:X.rows.length):L.rows.length, shown=Math.min(st.lim,L.list.length);
    if(v==='score'){ const s=scoreRows(); put(box,s.html); $('h2Foot').textContent=s.n+' 种战绩 · 点名字查看这一对的记录'; $('h2More').hidden=true; }
    else{
      const f=v==='rec'?(ph?recCard:recRow):(ph?groupCard:groupRow);
      put(box,Array.from(L.list.slice(0,shown),f).join(''));
      $('h2Foot').textContent='显示 '+shown+' / '+(L.list.length<total?L.list.length+' '+unit+'（共 '+total+'）':total+' '+unit);
      $('h2More').hidden=L.list.length<=shown;
      $('h2More').innerHTML='再显示 '+Math.min(STEP,L.list.length-shown)+(v==='rec'?' 条':X.by==='p'?' 名':' 位')+CHEV;
    }
    const none=$('h2None'); none.hidden=L.list.length>0; $('h2Rows').hidden=!L.list.length&&ph;
    if(!none.hidden) none.innerHTML='<div class="h2-hint">'+(st.fol&&canFol()&&!L.rows.length?'<b>关注的人里没有记录</b><span>点用户名旁的 ☆ 可以加入关注</span>':'<b>没有符合条件的'+(v==='rec'?'记录':X.by==='p'?'球员':'用户')+'</b><span>放宽条件，或清除筛选</span>')+'<button type="button" class="h2-link" data-act="reset">清除筛选</button></div>';
    paintDrawer();
  }
  // the open row's records sit right under that row / inside that card
  function paintDrawer(){
    const old=$('h2Drw'); if(old) (old.closest('.h2-drw-r')||old).remove();
    const box=$('h2Rows');
    box.querySelectorAll('[data-id].open').forEach(x=>x.classList.remove('open'));
    box.querySelectorAll('[data-act="open-row"]').forEach(b=>{ const on=b.dataset.v===st.open; b.setAttribute('aria-expanded',String(on)); if(!phone.matches) b.firstElementChild.textContent=on?'收起':'展开'; });
    if(view()!=='group'||!st.open) return;
    const g=L.list.find(x=>String(x.k)===st.open), host=g&&box.querySelector('[data-id="'+g.k+'"]'); if(!host) return;
    host.classList.add('open');
    if(phone.matches) host.insertAdjacentHTML('beforeend',drawer(g));
    else host.insertAdjacentHTML('afterend','<tr class="h2-drw-r"><td colspan="'+host.cells.length+'">'+drawer(g)+'</td></tr>');
  }
  function paintList(){
    $('h2List').hidden=!X.a.n; if(!X.a.n) return;
    compute(); paintTools(); paintFrame(); paintRows();
  }
  const refine=()=>{ st.lim=STEP; compute(); paintRows(); syncFrame(); if(phone.matches) paintTools(); };
  function update(){ select(); paintFields(); paintHint(); paintSum(); paintList(); if(pick) paintPick(); }
  function setSort(k){
    const first=['rk','nm','u','p','ev'].includes(k)?1:-1, cur=st.sort||(view()==='rec'?'dt':'wl'), dir=st.sort?st.dir:-1;
    st.dir=cur===k?-dir:first; st.sort=k; st.lim=STEP; compute(); paintRows(); syncFrame(); if(phone.matches) paintTools();
  }

  // ── column filter popover ──
  let flt=null;
  function closeFlt(focus){ if(!flt) return; const b=flt.btn; flt.el.remove(); b.setAttribute('aria-expanded','false'); flt=null; if(focus) b.focus({preventScroll:true}); }
  function openFlt(btn){
    const k=btn.dataset.v, c=columns().find(x=>x.k===k), el=document.createElement('div');
    el.className='rk-pop h2-fpop'+(k==='r'||btn.closest('th:nth-last-child(-n+2)')?' r':''); el.setAttribute('role','dialog'); el.setAttribute('aria-label',c.l+'筛选');
    const foot='<div class="rk-pop-ft"><button type="button" class="rk-btn-text" data-clear>清除</button><button type="button" class="rk-btn rk-btn-pri" data-done>完成</button></div>';
    if(c.t==='num'){
      const vs=Array.from(L.rows,VAL[k]).filter(v=>v!==NONE), lo=Math.floor(vs.reduce((a,b)=>Math.min(a,b),Infinity)), hi=Math.ceil(vs.reduce((a,b)=>Math.max(a,b),-Infinity)), span=vs.length?[lo,hi]:[0,0], cur=st.f[k]||span;
      el.innerHTML='<span class="rk-eye">'+c.l+(k==='rate'?'（%）':'')+' · Range</span><div class="h2-range">'+[0,1].map(i=>'<input class="rk-input" type="number" inputmode="decimal" data-i="'+i+'" value="'+cur[i]+'" aria-label="'+(i?'最大值':'最小值')+'">').join('<span>~</span>')+'</div>'+foot;
      el.addEventListener('input',()=>{ const v=[...el.querySelectorAll('input')].map((x,i)=>x.value===''||isNaN(x.valueAsNumber)?span[i]:x.valueAsNumber);
        if(v[0]<=span[0]&&v[1]>=span[1]) delete st.f[k]; else st.f[k]=v; refine(); });
    } else {
      const n=new Map(), of=PICK[k]; for(let j=0;j<L.rows.length;j++){ const v=of(L.rows[j]); n.set(v,(n.get(v)||0)+1); }
      const opts=[...n.keys()]; if(k==='u'||k==='p') opts.sort((a,b)=>n.get(b)-n.get(a)); if(k==='r') opts.sort((a,b)=>b-a);
      let q='', cap=OPTS;
      const hits=()=>{ const m=matcher(q); return q.trim()?opts.filter(v=>m(PICK_NAME[k](v))):opts; };
      const draw=()=>{ const f=st.f[k], h=hits(), box=el.querySelector('.rk-opts');
        box.innerHTML=h.slice(0,cap).map(v=>'<button type="button" class="rk-opt" role="option" data-v="'+v+'" aria-selected="'+!!(f&&f.has(v))+'"><span class="rk-box" aria-hidden="true"></span><span class="rk-opt-l">'+esc(PICK_NAME[k](v))+(k==='p'&&ALL?tourChip(PT[v]):'')+'</span><span class="n">'+n.get(v)+'</span></button>').join('')||'<span class="rk-note h2-none">没有找到“'+esc(q.trim())+'”</span>';
        const a=el.querySelector('[data-all]'); if(a) a.textContent=h.length&&f&&h.every(v=>f.has(v))?'取消全选':q.trim()?'全选搜索结果':'全选'; };
      el.innerHTML=(opts.length>8?'<label class="h2-q">'+SEARCH+'<input type="search" autocomplete="off" aria-label="搜索'+c.l+'，可输入多个" placeholder="搜索，可多个"></label><button type="button" class="h2-link" data-all></button>':'')
        +'<div class="rk-opts" role="listbox" aria-multiselectable="true" aria-label="'+c.l+'"></div>'+foot;
      const save=f=>{ if(f.size) st.f[k]=f; else delete st.f[k]; refine(); };
      el.addEventListener('input',e=>{ q=e.target.value; cap=OPTS; draw(); });
      el.querySelector('.rk-opts').addEventListener('scroll',e=>{ const b=e.target; if(cap<opts.length&&b.scrollTop+b.clientHeight>b.scrollHeight-200){ cap+=OPTS; const y=b.scrollTop; draw(); b.scrollTop=y; } });
      el.addEventListener('click',e=>{
        const f=new Set(st.f[k]||[]), o=e.target.closest('.rk-opt');
        if(o){ const v=Number(o.dataset.v); f.has(v)?f.delete(v):f.add(v); save(f); o.setAttribute('aria-selected',String(f.has(v))); }
        else if(e.target.closest('[data-all]')){ const h=hits(), on=h.every(v=>f.has(v)); h.forEach(v=>on?f.delete(v):f.add(v)); save(f); draw(); } });
      draw();
    }
    el.addEventListener('click',e=>{ if(e.target.closest('[data-clear]')){ delete st.f[k]; refine(); closeFlt(true); } else if(e.target.closest('[data-done]')) closeFlt(true); });
    btn.parentNode.appendChild(el); btn.setAttribute('aria-expanded','true'); flt={el,btn};
    const i=el.querySelector('input'); if(i&&!phone.matches) i.focus({preventScroll:true});
  }

  // ── user / player picker: popover under the field, bottom sheet on phones ──
  let pick=null;
  function counts(k){
    const n=k==='u'?UN.length:PN.length, w=new Uint32Array(n), l=new Uint32Array(n), other=st[k==='u'?'p':'u'], col=k==='u'?U:P, oc=k==='u'?P:U;
    const fo=other.length?flags(k==='u'?PN.length:UN.length,other):null, se=seasonFlags();
    for(let i=0;i<N;i++) if((!fo||fo[oc[i]])&&se[E[i]]) (W[i]?w:l)[col[i]]++;
    return {w,l,other:other.length>0};
  }
  function openPick(k){
    if(pick&&pick.k===k) return;
    closePick(); closeFlt(); closeStar();
    const ph=phone.matches, isU=k==='u', title=isU?'选择用户':'选择球员', el=document.createElement('div');
    const inner=(isU?'<button type="button" class="h2-fol" data-act="pfol" aria-pressed="false">'+STAR+'只看关注</button>':'')+'<div class="h2-lb" id="h2Lb" role="listbox" aria-label="'+title+'"'+(st.multi[k]?' aria-multiselectable="true"':'')+'></div>'
      +'<div class="rk-pop-ft h2-pft"><button type="button" class="rk-opt h2-multi" data-act="multi"><span class="rk-box" aria-hidden="true"></span>'+(isU?'多选（合并多个账号）':'多选')+'</button><button type="button" class="h2-link" data-act="pall" hidden></button><button type="button" class="rk-btn rk-btn-pri" data-act="pdone">完成</button></div>';
    if(ph){
      el.className='rk-modal h2-sheet'; el.dataset.tour=root.dataset.tour;
      el.innerHTML='<div class="rk-dlg" role="dialog" aria-modal="true" aria-label="'+title+'" tabindex="-1"><div class="rk-dlg-hd"><div class="rk-dlg-ttl"><span class="rk-eye rk-eye-me">'+(isU?'User':'Player')+'</span><h2>'+title+'</h2></div><button type="button" class="rk-x" data-act="pdone" aria-label="关闭">'+CLOSE+'</button></div>'
        +'<label class="h2-q">'+SEARCH+'<input type="search" role="combobox" aria-expanded="true" aria-controls="h2Lb" autocomplete="off" aria-label="'+title+'" placeholder="'+(isU?'搜索用户名':'搜索球员')+'"></label>'+inner+'</div>';
      document.body.appendChild(el); document.body.style.overflow='hidden';
      el.addEventListener('click',e=>{ if(e.target===el){ closePick(true); return; } onAct(e); });
    } else {
      el.className='rk-pop h2-pop'; el.innerHTML=inner;
      const f=root.querySelector('.h2-f[data-k="'+k+'"]'); f.appendChild(el); f.classList.add('open');
    }
    const input=ph?el.querySelector('input'):$('h2In-'+k);
    pick={k,q:'',hi:0,cap:OPTS,fol:false,el,input,ph,recent:recent[k].slice()};
    input.setAttribute('aria-expanded','true');
    if(ph){ input.addEventListener('input',onType); input.addEventListener('keydown',onKey); el.querySelector('.rk-dlg').focus({preventScroll:true}); }
    el.querySelector('.h2-lb').addEventListener('scroll',e=>{ const b=e.target; if(pick&&pick.cap<pick.flat.length&&b.scrollTop+b.clientHeight>b.scrollHeight-300){ pick.cap+=OPTS; drawOpts(); } });
    paintPick();
  }
  function closePick(focus){
    if(!pick) return; const p=pick; pick=null; p.el.remove();
    const i=$('h2In-'+p.k); i.value=''; i.setAttribute('aria-expanded','false'); i.removeAttribute('aria-activedescendant');
    root.querySelectorAll('.h2-f.open').forEach(f=>f.classList.remove('open'));
    if(p.ph){ document.body.style.overflow=''; if(focus) root.querySelector('.h2-f[data-k="'+p.k+'"] .h2-open').focus({preventScroll:true}); }
  }
  function paintPick(){
    const p=pick, k=p.k, isU=k==='u';
    p.el.querySelector('.h2-multi').setAttribute('aria-pressed',String(st.multi[k]));
    if(!ready_){ p.flat=[]; p.secs=[]; p.el.querySelector('.h2-lb').innerHTML='<span class="rk-note h2-none">'+(failed?'对战数据没有加载成功':'正在读取数据…')+'</span>'; return; }
    const c=p.c=counts(k), n=i=>c.w[i]+c.l[i], fol=isU?folFlags():null;
    let uni=isU?UORD:PN.map((_,i)=>i).sort((a,b)=>n(b)-n(a)||PORD[a]-PORD[b]);
    if(p.fol) uni=uni.filter(i=>fol[i]);
    const q=p.q.trim().toLowerCase();
    p.secs=[]; const add=(eye,zh,ids)=>{ if(ids.length) p.secs.push({eye,zh,ids}); };
    if(q){
      const hit=matcher(q), byRank=/^#\d+$/.test(q)?Number(q.slice(1)):0, full=i=>nameOf(k,i).toLowerCase().includes(q)?0:1;
      p.hits=uni.filter(i=>byRank&&isU?T.some(t=>RK[t][i]===byRank):hit(nameOf(k,i))).sort((a,b)=>full(a)-full(b));   // stable: keeps rank / popularity order
      add('Results',p.hits.length+' 个结果',p.hits);
    } else {
      p.hits=uni; const used=new Set(), has=new Set(uni), take=ids=>[...new Set(ids)].filter(i=>has.has(i)&&!used.has(i));
      if(isU) add('Following','我和关注',take([UID.get(S.me)].concat(uni.filter(i=>fol[i]))));
      p.secs.forEach(s=>s.ids.forEach(i=>used.add(i)));
      add('Recent','最近查询',take(p.recent.map(x=>isU?UID.get(x):PID.get(x))).slice(0,4));
      p.secs.forEach(s=>s.ids.forEach(i=>used.add(i)));
      add('All',isU?'全部用户 · 按排名':c.other?'全部球员 · 按选择次数':'全部球员 · 按热度',uni.filter(i=>!used.has(i)));
    }
    p.flat=[].concat(...p.secs.map(s=>s.ids)); p.hi=Math.min(p.hi,Math.max(0,p.flat.length-1));
    const all=p.el.querySelector('[data-act="pall"]'), sel=new Set(st[k]);
    all.hidden=!st.multi[k]||!p.hits.length; all.textContent=p.hits.every(i=>sel.has(i))?'取消全选':q?'全选搜索结果':'全选';
    const pf=p.el.querySelector('[data-act="pfol"]'); if(pf) pf.setAttribute('aria-pressed',String(p.fol));
    drawOpts();
  }
  function drawOpts(){
    const p=pick, k=p.k, isU=k==='u', c=p.c, sel=new Set(st[k]), box=p.el.querySelector('.h2-lb'), y=box.scrollTop; let i=0;
    box.innerHTML=p.secs.map(s=>{
      const ids=s.ids.slice(0,Math.max(0,p.cap-i)), from=i; i+=s.ids.length;
      if(!ids.length) return '';
      return '<div role="group" aria-label="'+s.zh+'"><span class="h2-lbh"><span class="rk-eye">'+s.eye+'</span>'+s.zh+'</span>'+ids.map((id,j)=>{
        const on=sel.has(id), n=c.w[id]+c.l[id], at=from+j;
        return '<button type="button" role="option" tabindex="-1" class="rk-opt'+(c.other&&!n?' dim':'')+(at===p.hi?' hi':'')+'" id="h2O'+at+'" data-act="opt" data-v="'+id+'" aria-selected="'+on+'">'+(st.multi[k]?'<span class="rk-box" aria-hidden="true"></span>':'')
          +'<span class="h2-ol">'+esc(nameOf(k,id))+'</span>'+(isU?(isMe(id)?ME:'')+tags(id):ALL?tourChip(PT[id]):'')
          +'<span class="h2-or">'+(c.other?(n?wl(c.w[id],c.l[id]):'没选过'):isU?'':'<span>'+n+' 次</span>')+(isU?'<span class="h2-ork">'+(rankText(id)||'未排名')+'</span>':'')+(on&&!st.multi[k]?CHECK:'')+'</span></button>'; }).join('')+'</div>';
    }).join('')||'<span class="rk-note h2-none">'+(p.q.trim()?'没有找到“'+esc(p.q.trim())+'”，换个写法，或输入名字的一部分':'还没有关注的用户，点用户名旁的 ☆ 加入')+'</span>';
    box.scrollTop=y;
    if(p.flat.length) p.input.setAttribute('aria-activedescendant','h2O'+p.hi); else p.input.removeAttribute('aria-activedescendant');
  }
  function moveHi(d){
    const p=pick, n=p.flat.length; if(!n) return;
    p.hi=(p.hi+d+n)%n; if(p.hi>=p.cap){ p.cap=p.hi+OPTS; drawOpts(); }
    p.el.querySelectorAll('.rk-opt.hi').forEach(o=>o.classList.remove('hi'));
    const o=$('h2O'+p.hi); if(o){ o.classList.add('hi'); o.scrollIntoView({block:'nearest'}); } p.input.setAttribute('aria-activedescendant','h2O'+p.hi);
  }
  function take(id){
    const k=pick.k, cur=st[k];
    if(st.multi[k]){ remember(k,id); setSel({[k]:cur.includes(id)?cur.filter(x=>x!==id):cur.concat(id)}); }
    else { remember(k,id); closePick(true); setSel({[k]:[id]}); }
  }
  function onType(e){ if(!pick) return; pick.q=e.target.value; pick.hi=0; pick.cap=OPTS; paintPick(); pick.el.querySelector('.h2-lb').scrollTop=0; }
  function onKey(e){
    if(e.isComposing) return;
    const k=pick?pick.k:e.target.id.slice(5);
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){ e.preventDefault(); if(!pick) openPick(k); else moveHi(e.key==='ArrowDown'?1:-1); }
    else if(e.key==='Enter'){ e.preventDefault(); if(pick&&pick.flat.length) take(pick.flat[pick.hi]); }
    else if(e.key==='Escape'){ if(pick){ e.stopPropagation(); closePick(true); } }
    else if(e.key==='Tab'){ if(pick&&!pick.ph&&e.shiftKey) closePick(); }
    else if(e.key==='Backspace'&&!e.target.value&&st[k].length&&!phone.matches) setSel({[k]:st[k].slice(0,-1)});
  }
  ['u','p'].forEach(k=>{ const i=$('h2In-'+k);
    i.addEventListener('focus',()=>{ openPick(k); });
    i.addEventListener('click',()=>openPick(k));
    i.addEventListener('input',e=>{ openPick(k); onType(e); });
    i.addEventListener('keydown',onKey); });

  // ── ☆ menu (same lists and markup as the ranking pages) ──
  const picker=$('rkPicker'); let starU=-1;
  document.body.appendChild(picker);
  function openStar(btn){
    const u=Number(btn.dataset.u); if(starU===u&&!picker.hidden){ closeStar(true); return; }
    closePick(); closeFlt(); starU=u; drawStar(); picker.hidden=false; btn.setAttribute('aria-expanded','true');
    const r=btn.getBoundingClientRect();
    picker.classList.toggle('h2-low',phone.matches);
    picker.style.left=phone.matches?'':Math.max(12,Math.min(window.scrollX+r.left,window.scrollX+document.documentElement.clientWidth-244))+'px';
    picker.style.top=phone.matches?'':(window.scrollY+r.bottom+6)+'px';
    picker.querySelector('button').focus({preventScroll:true});
  }
  function closeStar(focus){ if(picker.hidden) return; picker.hidden=true; const b=root.querySelector('[data-act="star"][data-u="'+starU+'"]'); root.querySelectorAll('[data-act="star"][aria-expanded="true"]').forEach(x=>x.setAttribute('aria-expanded','false')); if(focus&&b) b.focus({preventScroll:true}); starU=-1; }
  function drawStar(){
    const n=UN[starU];
    picker.innerHTML='<span class="rk-eye rk-pop-eye">Add to list · '+esc(n)+'</span>'
      +S.lists.map(l=>'<button type="button" class="rk-opt" data-l="'+esc(l.id)+'" aria-pressed="'+l.users.includes(n)+'"><span class="rk-box" aria-hidden="true"></span><span class="rk-opt-l">'+esc(l.name)+'</span></button>').join('')
      +'<form class="rk-pick-new"><input class="rk-input" name="n" placeholder="新建列表名" aria-label="新建列表名"><button type="submit" class="rk-btn rk-btn-sm">新建</button></form>'
      +'<button type="button" class="rk-pick-act rk-pick-me" data-me="1">'+(S.me===n?'取消设为“我”':'设为“我”')+'</button>';
  }
  function changed(){ saveS(); repaintS(); }
  function repaintS(){ if(!ready_) return; st.note=''; paintFields(); paintHint(); paintSum(); paintList(); }
  picker.addEventListener('click',e=>{ e.stopPropagation(); const b=e.target.closest('button'), n=UN[starU]; if(!b) return;
    if(b.dataset.l){ const l=S.lists.find(x=>x.id===b.dataset.l), i=l.users.indexOf(n); i<0?l.users.push(n):l.users.splice(i,1); changed(); drawStar(); picker.querySelector('[data-l="'+CSS.escape(l.id)+'"]').focus(); }
    else if(b.dataset.me){ S.me=S.me===n?'':n; changed(); closeStar(true); } });
  picker.addEventListener('submit',e=>{ e.preventDefault(); const v=e.target.n.value.trim(); if(!v) return;
    S.lists.push({id:'l'+Date.now().toString(36),name:v,users:[UN[starU]]}); changed(); drawStar(); picker.querySelector('button').focus(); });
  picker.addEventListener('keydown',e=>{ if(e.key==='Escape'){ e.stopPropagation(); closeStar(true); } });
  window.addEventListener('resize',()=>{ if(!phone.matches) closeStar(); });

  // ── actions ──
  function chooseMe(){
    const id=UID.get(S.me);
    if(id!==undefined){ closePick(); remember('u',id); setSel({u:[id]}); return; }
    st.note=S.me?'<b>'+esc(S.me)+' 还没有'+(ALL?'':' '+T[0]+' ')+'选人记录</b>':'<b>还没有设置“我”</b><span>在任意用户的 ☆ 菜单里设为“我”，之后可一键选中自己</span><a href="watchlist.html">去我的关注 →</a>';
    paintHint();
  }
  function copyLink(){
    const out=$('h2Copy'), say=t=>{ out.textContent=t; clearTimeout(out._t); out._t=setTimeout(()=>{ out.textContent='复制链接'; },1600); };
    if(tooMany()){ say('名字太多，放不进链接'); return; }
    const url=location.href.split('#')[0]+hashOf();
    const old=()=>{ const t=document.createElement('textarea'); t.value=url; t.style.cssText='position:fixed;opacity:0'; document.body.appendChild(t); t.select(); let ok=false; try{ ok=document.execCommand('copy'); }catch(e){} t.remove(); say(ok?'已复制链接':'复制失败'); };
    try{ navigator.clipboard.writeText(url).then(()=>say('已复制链接'),old); }catch(e){ old(); }
  }
  const flip=(a,v)=>a.includes(v)?a.filter(x=>x!==v):a.concat(v);
  const ACT={
    open:b=>{ const k=b.closest('.h2-f').dataset.k; if(phone.matches) openPick(k); else if(pick&&pick.k===k) closePick(); else $('h2In-'+k).focus({preventScroll:true}), openPick(k); },
    me:chooseMe, copy:copyLink,
    clear:()=>{ st.spread={}; setSel({u:[],p:[],s:[]}); },
    rm:b=>setSel({[b.dataset.k]:st[b.dataset.k].filter(x=>x!==Number(b.dataset.v))}),
    rmall:b=>{ st.spread[b.dataset.k]=false; setSel({[b.dataset.k]:[]}); },
    spread:b=>{ st.spread[b.dataset.k]=!st.spread[b.dataset.k]; paintFields(); },
    se:b=>setSel({s:b.dataset.v?flip(st.s,Number(b.dataset.v)):[]}),
    only:b=>setSel({[b.dataset.k==='u'?'p':'u']:[],s:[]},true),
    pair:b=>{ setSel({[X.by]:[Number(b.dataset.v)]},true); root.scrollIntoView({block:'start',behavior:still()?'auto':'smooth'}); },
    view:b=>{ const v=b.dataset.v; if(v===view()) return; fresh(); st.view=v; st.panel=false; paintList(); },
    lv:b=>{ st.lv=b.dataset.v===''?[]:flip(st.lv,Number(b.dataset.v)); st.f={}; st.lim=STEP; closeFlt(); paintList(); },
    sf:b=>{ st.sf=b.dataset.v===''?[]:flip(st.sf,b.dataset.v); st.f={}; st.lim=STEP; closeFlt(); paintList(); },
    fol:()=>{ st.fol=!st.fol; st.open=''; st.lim=STEP; closeFlt(); paintList(); },
    sort:b=>setSort(b.dataset.v),
    panel:()=>{ st.panel=!st.panel; closeFlt(); paintTools(); $('h2Panel').hidden=!st.panel; },
    flt:b=>{ const same=flt&&flt.btn===b; closeFlt(); if(!same) openFlt(b); },
    reset:()=>{ closeFlt(); st.f={}; st.lv=[]; st.sf=[]; st.fol=false; st.lim=STEP; paintList(); root.querySelectorAll('[data-q]').forEach(i=>{ i.value=''; }); },
    more:()=>{ st.lim+=STEP; paintRows(); },
    'open-row':b=>{ st.open=st.open===b.dataset.v?'':b.dataset.v; st.all=false; paintDrawer(); },
    'open-score':b=>{ st.open=st.open===b.dataset.v?'':b.dataset.v; paintRows(); },
    all:()=>{ st.all=!st.all; paintDrawer(); const n=root.querySelector('[data-act="all"]'); if(n) n.focus({preventScroll:true}); },
    star:b=>openStar(b), retry:()=>load(),
    opt:b=>take(Number(b.dataset.v)), pdone:()=>closePick(true),
    pfol:()=>{ pick.fol=!pick.fol; pick.hi=0; pick.cap=OPTS; paintPick(); },
    multi:()=>{ const k=pick.k; st.multi[k]=!st.multi[k]; paintPick(); },
    pall:()=>{ const k=pick.k, sel=new Set(st[k]), on=pick.hits.every(i=>sel.has(i)); pick.hits.forEach(i=>on?sel.delete(i):sel.add(i)); setSel({[k]:[...sel]}); }
  };
  const NO_DATA=new Set(['open','pdone','retry','multi','copy']);
  function onAct(e){
    const b=e.target.closest('[data-act]');
    if(b){ if(!ready_&&!NO_DATA.has(b.dataset.act)) return; if(!picker.hidden&&b.dataset.act!=='star') closeStar(); ACT[b.dataset.act](b); return; }
    const row=e.target.closest('.h2-row'); if(row&&!e.target.closest('a')&&!String(window.getSelection())) ACT['open-row'](row.querySelector('[data-act="open-row"]'));
  }
  root.addEventListener('click',onAct);
  root.addEventListener('input',e=>{ const k=e.target.dataset&&e.target.dataset.q; if(!k) return; if(e.target.value.trim()) st.f[k]=e.target.value; else delete st.f[k]; refine(); });
  // pressing outside closes whatever is open (pointerdown: a click may have already re-rendered its target)
  document.addEventListener('pointerdown',e=>{
    if(pick&&!pick.ph&&!e.target.closest('.h2-f.open')) closePick();
    if(flt&&!e.target.closest('.h2-fcell')) closeFlt();
    if(!picker.hidden&&!picker.contains(e.target)&&!e.target.closest('[data-act="star"]')) closeStar();
  });
  document.addEventListener('keydown',e=>{
    if(e.key!=='Escape'||document.querySelector('#rkHelp:not([hidden])')) return;
    if(pick){ closePick(true); return; } if(flt){ closeFlt(true); return; }
    if(st.open){ const b=root.querySelector('[data-act="open-row"][data-v="'+CSS.escape(st.open)+'"]'); if(b){ ACT['open-row'](b); b.focus({preventScroll:true}); } }
  });
  const relayout=()=>{ closePick(); closeFlt(); closeStar(); if(ready_) paintList(); };
  if(phone.addEventListener) phone.addEventListener('change',relayout); else phone.addListener(relayout);
  window.addEventListener('storage',e=>{ if(e.key===KEY){ S=loadS(); repaintS(); } });
  window.addEventListener('popstate',()=>{ if(!ready_) return; closePick(); readHash(); fresh(); update(); writeHash(); });

  // ── loading ──
  let failed=false;
  function fetchPack(t){
    return new Promise((ok,no)=>{
      if(window.__H2H&&window.__H2H[t]){ ok(); return; }
      const s=document.createElement('script'); s.src=C.data[t]; s.async=true;
      s.onload=()=>window.__H2H&&window.__H2H[t]?ok():no(new Error('empty')); s.onerror=()=>{ s.remove(); no(new Error('load failed')); };
      document.head.appendChild(s);
    });
  }
  function load(){
    failed=false;
    put($('h2Hint'),location.hash.length>1?'<div class="h2-skel" aria-label="正在读取数据" role="status"><i></i><i></i><i></i></div>':'<div class="h2-hint"><b>正在读取数据…</b></div>');
    Promise.all(T.map(fetchPack)).then(()=>{ decode(window.__H2H); window.__H2H=null; readHash(); update(); writeHash(); })
      .catch(()=>{ failed=true; ready_=false; put($('h2Hint'),'<div class="h2-hint"><b>对战数据没有加载成功</b><span>检查网络后重试，链接里的选择会保留</span><button type="button" class="h2-link" data-act="retry">重试</button></div>'); if(pick) paintPick(); });
  }
  put($('h2Seasons'),chip('se','','全部赛季',true)+C.seasons.map(y=>chip('se',y,String(y),false)).join(''));
  load();

  // ── dialog: 使用说明 (auto-advancing steps, opens once on the first visit) ──
  const help=$('rkHelp');
  if(help){
    const btn=$('rkHelpBtn'), dlg=help.querySelector('.rk-dlg'), steps=[...help.querySelectorAll('.hp-step')], bars=[...help.querySelectorAll('.hp-bar')];
    const seenIt=()=>{ try{ localStorage.setItem(HELP_KEY,'1'); }catch(e){} };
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
    const open=()=>{ closePick(); closeFlt(); closeStar(); from=document.activeElement; help.hidden=false; document.body.style.overflow='hidden'; dlg.focus(); show(0); };
    const close=()=>{ if(help.hidden) return; clearTimeout(timer); help.hidden=true; document.body.style.overflow=''; if(from&&from!==document.body) from.focus({preventScroll:true}); else if(btn) btn.focus({preventScroll:true}); };
    if(btn) btn.addEventListener('click',open);
    $('rkHelpPrev').addEventListener('click',()=>show(step-1));
    $('rkHelpNext').addEventListener('click',()=>{ if(step===steps.length-1) close(); else show(step+1); });
    $('rkHelpMute').addEventListener('click',()=>{ seenIt(); close(); });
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
    // a shared link goes straight to its result; the guide then waits for the next plain visit
    let seen=true; try{ seen=localStorage.getItem(HELP_KEY)==='1'; }catch(e){}
    if(!seen&&location.hash.length<2) setTimeout(()=>{ if(help.hidden&&!pick){ seenIt(); open(); } },600);
  }
});
})();
"""
