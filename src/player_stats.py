"""
Player career / cycle stats for 签表幸存者.

Independent of the live ranking pipeline. Uses incremental cache
``data/player_events.json`` (seeded from chen_web) and frog's calendar /
score fetchers for weekly updates.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional, Sequence

import pandas as pd
import requests
from bs4 import BeautifulSoup

from draw_status import DAY_SCORE_RE, USER_AGENT, beijing_now, fetch_draw_dates
from finals_settlement import finals_score_name
from live_settlement import _as_key
from logger import get_logger
from parser import _strip_html, fetch_survivor_calendar_event_df, fetch_table
from points_calculation import (
    ATP_MANDATORY,
    GRAND_SLAMS,
    WTA1000_COMBINED,
    WTA1000_NON_COMBINED,
    _calculate_points_atp,
    _calculate_points_wta,
    is_finals_name,
    parse_events,
)
from season import FIRST_SEASON
from site_html.types_meta import champion_type_label
from tour_rules import TourRules, row_total

logger = get_logger(__name__)

# Montreal and Toronto alternate as the single Canadian 1000.
CANADA_EVENTS = {"蒙特利尔", "多伦多"}

STATS_CACHE = Path(__file__).resolve().parent.parent / "data" / "player_events.json"
ROLLING_SCORE_CACHE = Path(__file__).resolve().parent.parent / "data" / "rolling_scores.json"
TOUR_DATES_PATH = Path(__file__).resolve().parent.parent / "data" / "tournament_dates.json"
SCORE_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "event_scores"
TOUR_DATES_SOURCE = "https://www.live-tennis.cn/zh/calendar_list/{year} draw pages"
BYE_PICK = "轮空"
# Forced zeros start with 2026 Indian Wells. Rankings update every Monday
# except the Monday inside a two-week event.
FORCED_ZERO_START = datetime(2026, 3, 2)
TWO_WEEK_EVENTS = set(GRAND_SLAMS) | {
    "印第安维尔斯",
    "迈阿密",
    "马德里",
    "罗马",
    "辛辛那提",
    "上海",
}
PLAYED_STATUS = {"存活", "球员输球", "球员退赛", "自杀(退赛)", "自杀(重复)", "自杀(主备冲突)"}
# Bump when PLAYED_STATUS / who counts as played changes so snapshots refetch.
PLAYED_REV = 3
# Titles, runner-ups and streaks live in the career page's row drawer (not table columns).
DISPLAY_COLS = [
    "排名",
    "用户名",
    "周期参赛数",
    "周期冠军数",
    "历史冠军数",
    "历史亚军数",
    "历史最佳排名",
    "历史最长连胜天数",
    "历史最长连败天数",
    "世界第一周数",
    "历史最高得分",
    "赛季存活率",
    "历史存活率",
]
# Combined page drops best rank and the two streak columns. Those are
# per-tour notions; the combined board ranks the sum of the two tours.
COMBINED_DISPLAY_COLS = [
    "排名",
    "用户名",
    "周期参赛数",
    "周期冠军数",
    "历史冠军数",
    "历史亚军数",
    "世界第一周数",
    "历史最高得分",
    "赛季存活率",
    "历史存活率",
]
CAREER_DETAIL_COL = "_生涯明细"

TOUR_CODE = {"atp": "MS", "wta": "WS"}


def strip_username(raw: str | None) -> str:
    if not raw:
        return ""
    text = BeautifulSoup(str(raw), "html.parser").get_text()
    pos = text.rfind(">")
    return (text[pos + 1 :] if pos != -1 else text).strip()


def _day(row: dict[str, Any]) -> int:
    try:
        return int(row.get("day") or 0)
    except (TypeError, ValueError):
        return 0


def _score(row: dict[str, Any]) -> int:
    try:
        return int(row.get("score") or 0)
    except (TypeError, ValueError):
        return 0


def _played(row: dict[str, Any]) -> bool:
    # Include day==0 exits (一天没活). Old filter required day>0 and dropped them.
    status = str(row.get("fill_status") or "")
    return status in PLAYED_STATUS


def _win_streak(person: pd.DataFrame) -> tuple[int, list[tuple[str, int]]]:
    """Longest run of survived days, as (days, [(event label, days there)])."""
    rows = list(person.sort_values(["monday", "name"]).itertuples())
    best_days = -1
    best: list[tuple[str, int]] = []

    def consider(chain: list[tuple[str, int]]) -> None:
        nonlocal best_days, best
        total = sum(item[1] for item in chain)
        if chain and total > best_days:
            best_days = total
            best = chain

    index = 0
    while index < len(rows):
        row = rows[index]
        if row.champion:
            chain = [(row.label, int(row.day))]
            cursor = index + 1
            while cursor < len(rows):
                nxt = rows[cursor]
                chain.append((nxt.label, int(nxt.day)))
                if int(nxt.day) <= 0 or not nxt.champion:
                    break
                cursor += 1
            consider(chain)
        elif int(row.day) > 0:
            consider([(row.label, int(row.day))])
        index += 1
    return max(best_days, 0), best


def _longest_streak(
    flags: list[tuple[bool, str, int]], with_days: bool
) -> tuple[int, str]:
    best: list[tuple[str, int]] = []
    current: list[tuple[str, int]] = []
    best_days = -1
    for matched, label, days in flags:
        if matched:
            current.append((label, days))
            continue
        total = sum(item[1] for item in current)
        if current and total > best_days:
            best = current
            best_days = total
        current = []
    total = sum(item[1] for item in current)
    if current and total > best_days:
        best = current
        best_days = total
    if not best:
        return 0, ""
    if with_days:
        text = ", ".join(f"{name}({days})" for name, days in best)
    else:
        text = ", ".join(name for name, _ in best)
    return max(best_days, 0), text


def _normalize_players(raw: Any) -> list[str]:
    if raw is None:
        return []
    try:
        if isinstance(raw, float) and pd.isna(raw):
            return []
    except (TypeError, ValueError):
        pass
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(x) for x in parsed]
        except json.JSONDecodeError:
            return [text]
        return [text]
    if isinstance(raw, (list, tuple)):
        return [str(x) for x in raw]
    return []


def _score_players_map(tour: str, event_id: str, year: str) -> dict[str, list[str]]:
    """uid -> players[] from local event_scores cache."""
    path = SCORE_CACHE_DIR / f"{tour}_{event_id}_{year}.json"
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    out: dict[str, list[str]] = {}
    for row in payload.get("rows") or []:
        uid = _as_key(row.get("user_id"))
        if not uid:
            continue
        out[uid] = _normalize_players(row.get("players"))
    return out


def _pick_actions(
    players: list[str], *, champion: bool, day: int
) -> list[tuple[str, str]]:
    """Per-pick outcomes for lose-streak: bye / correct / wrong.

    轮空 neither extends nor breaks a lose streak. 选对 resets it. 选错 adds 1.
    """
    if players:
        actions: list[tuple[str, str]] = []
        last = len(players) - 1
        for index, name in enumerate(players):
            label = str(name or "")
            if label == BYE_PICK:
                actions.append(("bye", label))
            elif champion or index < last:
                actions.append(("correct", label))
            else:
                actions.append(("wrong", label))
        return actions
    # No pick list: champion = only corrects; day0 exit = one wrong;
    # deeper exits without picks can't see 轮空, so treat prior days as correct.
    if champion:
        return [("correct", "")] * max(int(day), 0)
    if int(day) <= 0:
        return [("wrong", "")]
    return [("correct", "")] * int(day) + [("wrong", "")]


def _lose_streak(person: pd.DataFrame) -> tuple[int, list[str]]:
    """Longest run of consecutive wrong-pick days, as (days, event label per day).

    选对打断；轮空不计；每站出局那天的选错 +1。
    """
    best = 0
    best_detail: list[str] = []
    streak = 0
    detail: list[str] = []
    rows = list(person.sort_values(["monday", "name"]).itertuples())
    for row in rows:
        players = _normalize_players(getattr(row, "players", None))
        actions = _pick_actions(
            players, champion=bool(row.champion), day=int(row.day)
        )
        for kind, pick in actions:
            if kind == "bye":
                continue
            if kind == "correct":
                if streak > best:
                    best = streak
                    best_detail = detail[:]
                streak = 0
                detail = []
                continue
            streak += 1
            detail.append(str(row.label))
    if streak > best:
        best = streak
        best_detail = detail[:]
    return best, best_detail


def _event_refs(tour: str, cache_path: Path) -> dict[str, tuple[str, str, str, str, str]]:
    """Record label -> (tour, event id, year, name, level), for the career page.

    The level comes from the champion's score: it is stored per edition, while
    the city tables go stale when a stop changes tier.
    """
    refs = {}
    for event in _load_cache(cache_path).get(tour, {}).values():
        if not isinstance(event, dict) or not event.get("records"):
            continue
        year, name = str(event.get("year") or ""), str(event.get("name") or "")
        level = re.sub(r"^(ATP|WTA)", "", champion_type_label(name, tour))
        points = event.get("day_points") or []
        if level in {"1000", "500", "250"} and points and int(points[-1]) in (1000, 500, 250):
            level = str(int(points[-1]))
        refs[str(event["records"][0]["label"])] = (tour.upper(), str(event.get("id") or ""), year, name, level)
    return refs


def _unique_event_name(name: str, year: str, used: set[str]) -> str:
    if name not in used:
        used.add(name)
        return name
    labeled = f"{name}{year}"
    used.add(labeled)
    return labeled


def _event_cache_key(info: dict[str, Any]) -> str:
    return f"{info.get('year')}:{info.get('id')}"


def _load_cache(path: Path = STATS_CACHE) -> dict[str, Any]:
    if not path.exists():
        return {"atp": {}, "wta": {}}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"atp": {}, "wta": {}}
    if not isinstance(payload, dict):
        return {"atp": {}, "wta": {}}
    payload.setdefault("atp", {})
    payload.setdefault("wta", {})
    return payload


def _save_cache(cache: dict[str, Any], path: Path = STATS_CACHE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")


def _hydrate_records(
    rows: list[dict[str, Any]], day_points: list[int] | None = None
) -> list[dict[str, Any]]:
    hydrated = []
    for row in rows:
        item = dict(row)
        monday = item.get("monday")
        if isinstance(monday, str):
            item["monday"] = datetime.strptime(monday[:10], "%Y-%m-%d")
        hydrated.append(item)
    _apply_outcome_flags(hydrated, day_points)
    return hydrated


def _serialize_records(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    serialized = []
    for row in rows:
        item = dict(row)
        monday = item.get("monday")
        if isinstance(monday, datetime):
            item["monday"] = monday.strftime("%Y-%m-%d")
        serialized.append(item)
    return serialized


def _apply_outcome_flags(
    records: list[dict[str, Any]], day_points: list[int] | None = None
) -> None:
    if not records:
        return
    runner_score = int(day_points[-2]) if day_points and len(day_points) >= 2 else None
    champions = {row.get("主键") for row in records if row.get("champion")}
    for row in records:
        uid = row.get("主键")
        row["runner"] = (
            uid not in champions
            and runner_score is not None
            and int(row.get("score") or 0) == runner_score
        )


def _records_from_event(
    info: dict[str, Any],
    rows: list[dict[str, Any]],
    in_progress: bool,
    day_points: list[int] | None = None,
) -> list[dict[str, Any]]:
    played_rows = [row for row in rows if _played(row)]
    if not played_rows:
        return []
    max_day = max(_day(row) for row in played_rows)
    champions = {
        _as_key(row.get("user_id"))
        for row in played_rows
        if row.get("fill_status") == "存活" and not in_progress
    }
    label = f"{info.get('year')}-{info.get('name')}"
    records = []
    for row in played_rows:
        uid = _as_key(row.get("user_id"))
        if not uid:
            continue
        records.append(
            {
                "主键": uid,
                "用户名": strip_username(row.get("username")),
                "name": info.get("name") or "",
                "year": str(info.get("year") or ""),
                "monday": info["monday"],
                "season_year": int(info.get("season_year") or info["monday"].year),
                "label": label,
                "day": _day(row),
                "score": _score(row),
                "max_day": max_day,
                "champion": uid in champions,
                "runner": False,
                "completed": not in_progress,
                "players": _normalize_players(row.get("players")),
                "fill_status": str(row.get("fill_status") or ""),
            }
        )
    _apply_outcome_flags(records, day_points)
    return records


def _list_tour_events(
    tennis_type: str, years: list[int] | None = None, season: Optional[int] = None
) -> list[dict[str, Any]]:
    """Build event catalog from frog calendar pages (primary event per week)."""
    tour = TOUR_CODE[tennis_type]
    current_year = season or beijing_now().year
    years = years or list(range(current_year - 2, current_year + 1))
    events: list[dict[str, Any]] = []
    for year in years:
        df, _ = fetch_survivor_calendar_event_df(year)
        if df is None or df.empty:
            continue
        # Prefer score/detail/my pages; keep one row per event_id
        sub = df[df["tour"].str.upper() == tour].copy()
        if sub.empty:
            continue
        sub = sub.dropna(subset=["event_id"])
        sub = sub.sort_values(["week_start_date", "page_type"]).drop_duplicates(
            subset=["event_id", "event_year"], keep="first"
        )
        for _, row in sub.iterrows():
            monday = row.get("week_start_date")
            if pd.isna(monday):
                continue
            if not isinstance(monday, datetime):
                monday = pd.Timestamp(monday).to_pydatetime()
            events.append(
                {
                    "id": str(row["event_id"]),
                    "name": finals_score_name(row.get("city"), row.get("event_id")),
                    "year": str(int(row["event_year"]) if pd.notna(row.get("event_year")) else year),
                    "gender": tour,
                    "monday": monday.replace(tzinfo=None)
                    if getattr(monday, "tzinfo", None)
                    else monday,
                    "season_year": year,
                }
            )
    events.sort(key=lambda item: (item["monday"], item.get("name") or ""))
    return events


def _fetch_event_score_rows(info: dict[str, Any]) -> list[dict[str, Any]]:
    tour = str(info.get("gender") or TOUR_CODE.get("atp")).upper()
    event_id = info.get("id")
    year = info.get("year")
    if not event_id or not year:
        return []
    try:
        df, _ = fetch_table(
            option="score", tour=tour, event_id=event_id, year=int(year)
        )
    except Exception as err:
        logger.warning(f"score fetch failed {event_id}/{year}: {err}")
        return []
    if df is None or df.empty:
        return []
    return df.to_dict(orient="records")


def _fetch_event_day_points(info: dict[str, Any]) -> list[int]:
    tour = str(info.get("gender") or "").upper()
    event_id = info.get("id")
    year = info.get("year")
    if not event_id or not year or tour not in {"MS", "WS"}:
        return []
    url = (
        f"https://www.live-tennis.cn/zh/survivor/event/"
        f"{event_id}/{year}/{tour}/my"
    )
    try:
        html = requests.get(
            url, headers={"User-Agent": USER_AGENT}, timeout=60
        ).text
    except requests.RequestException as err:
        logger.warning(f"day_points fetch failed {event_id}: {err}")
        return []
    return [int(value) for value in DAY_SCORE_RE.findall(html)]


def _snapshot_is_final(records: list[dict[str, Any]], day_points: list[int]) -> bool:
    """True when this score snapshot can be kept.

    The day ladder is published before the last day's results. If someone is
    still alive and the stored day has not reached that ladder, the score page
    was saved early and must be fetched again.
    """
    if len(day_points) < 2 or not records:
        return True
    max_day = max(int(row.get("day") or 0) for row in records)
    still_alive = any(row.get("champion") for row in records)
    return not (still_alive and max_day < len(day_points))


def _collect_history(
    tennis_type: str,
    current_event: Optional[dict[str, Any]] = None,
    cache_path: Path = STATS_CACHE,
    refresh: bool = True,
    season: Optional[int] = None,
) -> list[dict[str, Any]]:
    live_key = None
    if current_event and current_event.get("name"):
        live_key = (current_event.get("name"), str(current_event.get("year") or ""))

    cache = _load_cache(cache_path)
    tour_cache = cache.setdefault(tennis_type, {})
    records: list[dict[str, Any]] = []
    changed = False
    tour_code = TOUR_CODE[tennis_type]

    def _snapshot_fresh(cached: dict[str, Any] | None) -> bool:
        return bool(
            cached
            and cached.get("completed")
            and int(cached.get("played_rev") or 1) >= PLAYED_REV
        )

    def _hydrate_with_players(cached: dict[str, Any]) -> list[dict[str, Any]]:
        """Hydrate records and backfill players[] from event_scores when missing."""
        nonlocal changed
        points = list(cached.get("day_points") or [])
        event_records = _hydrate_records(cached.get("records") or [], points)
        need = [row for row in event_records if not _normalize_players(row.get("players"))]
        if not need:
            return event_records
        players_map = _score_players_map(
            tour_code, str(cached.get("id") or ""), str(cached.get("year") or "")
        )
        if not players_map:
            return event_records
        touched = False
        for row in event_records:
            if _normalize_players(row.get("players")):
                continue
            filled = players_map.get(str(row.get("主键") or ""))
            if filled is None:
                continue
            row["players"] = filled
            touched = True
        if touched:
            cached["records"] = _serialize_records(event_records)
            changed = True
        return event_records

    if not refresh:
        # Cache-only mode: hydrate everything already stored
        for cached in tour_cache.values():
            if not isinstance(cached, dict) or not cached.get("completed"):
                continue
            records.extend(_hydrate_with_players(cached))
        if changed:
            _save_cache(cache, cache_path)
            logger.info(f"backfilled players into stats cache {cache_path}")
        return records

    catalog = _list_tour_events(tennis_type, season=season)
    # Also keep cache-only events not in the (primary-only) calendar scan
    catalog_keys = {_event_cache_key(info) for info in catalog}
    for key, cached in list(tour_cache.items()):
        if key in catalog_keys or not isinstance(cached, dict):
            continue
        if cached.get("completed"):
            records.extend(_hydrate_with_players(cached))

    for index, info in enumerate(catalog, start=1):
        if not info.get("id") or not info.get("year"):
            continue
        key = _event_cache_key(info)
        in_progress = live_key == (info.get("name"), str(info.get("year") or ""))
        cached = tour_cache.get(key) if isinstance(tour_cache.get(key), dict) else None
        if in_progress:
            # The configured week stays "current" after the final. Include it
            # once the score ladder is complete; leave a live week out.
            rows = _fetch_event_score_rows(info)
            points = _fetch_event_day_points(info)
            event_records = _records_from_event(
                info, rows, in_progress=False, day_points=points
            )
            if (
                not event_records
                or len(points) < 2
                or not _snapshot_is_final(event_records, points)
            ):
                logger.info(f"skip in-progress {info.get('year')}-{info.get('name')}")
                continue
            logger.info(f"include finished {info.get('year')}-{info.get('name')}")
            tour_cache[key] = {
                "id": info.get("id"),
                "name": info.get("name"),
                "year": str(info.get("year") or ""),
                "completed": True,
                "event_days": len(points),
                "day_points": points,
                "played_rev": PLAYED_REV,
                "records": _serialize_records(event_records),
            }
            changed = True
            records.extend(event_records)
            continue
        if _snapshot_fresh(cached):
            points = list(cached.get("day_points") or [])
            if len(points) < 2:
                points = _fetch_event_day_points(info)
                cached["day_points"] = points
                cached["event_days"] = len(points)
                changed = True
            if _snapshot_is_final(cached.get("records") or [], points):
                event_records = _hydrate_with_players(cached)
                # The calendar owns the week; older snapshots can hold a wrong one.
                if any(row.get("monday") != info["monday"] for row in event_records):
                    for row in event_records:
                        row["monday"] = info["monday"]
                    cached["records"] = _serialize_records(event_records)
                    changed = True
                records.extend(event_records)
                continue
            logger.info(
                f"refetch unfinished {info.get('year')}-{info.get('name')}"
            )
        logger.info(
            f"incremental {tennis_type.upper()} {index}/{len(catalog)} "
            f"{info.get('year')}-{info.get('name')}"
        )
        rows = _fetch_event_score_rows(info)
        points = _fetch_event_day_points(info)
        event_records = _records_from_event(
            info, rows, in_progress=False, day_points=points
        )
        if not event_records:
            continue
        if len(points) < 2 or not _snapshot_is_final(event_records, points):
            logger.info(f"skip unfinished {info.get('year')}-{info.get('name')}")
            if isinstance(tour_cache.get(key), dict):
                tour_cache.pop(key, None)
                changed = True
            continue
        tour_cache[key] = {
            "id": info.get("id"),
            "name": info.get("name"),
            "year": str(info.get("year") or ""),
            "completed": True,
            "event_days": len(points),
            "day_points": points,
            "played_rev": PLAYED_REV,
            "records": _serialize_records(event_records),
        }
        changed = True
        records.extend(event_records)
        if index % 8 == 0:
            _save_cache(cache, cache_path)

    if changed:
        _save_cache(cache, cache_path)
        logger.info(f"wrote stats cache {cache_path}")
    else:
        logger.info("stats cache unchanged")
    return records


def _at_midnight(value: Any) -> datetime:
    if isinstance(value, datetime):
        stamp = value
    else:
        stamp = pd.Timestamp(value).to_pydatetime()
    return stamp.replace(hour=0, minute=0, second=0, microsecond=0)


def _is_two_week(name: str, start: datetime, nxt: Optional[datetime], tour: str) -> bool:
    if name in TWO_WEEK_EVENTS:
        return True
    if tour == "wta" and name == "北京":
        return True
    return nxt is not None and (nxt - start).days == 14


def _event_end(name: str, start: datetime, nxt: Optional[datetime], tour: str) -> datetime:
    days = 13 if _is_two_week(name, start, nxt, tour) else 6
    return start + timedelta(days=days)


def _load_calendar_rows(tour: str) -> list[dict[str, Any]]:
    code = "MS" if tour == "atp" else "WS"
    root = Path(__file__).resolve().parent.parent / "data"
    rows: list[dict[str, Any]] = []
    for path in sorted(root.glob("calendar_*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for item in payload.get("data") or []:
            if item.get("tour") != code or not item.get("week_start_date"):
                continue
            rows.append(item)
    rows.sort(key=lambda item: (item["week_start_date"], str(item.get("event_id"))))
    return rows


def _catalog_events(tour: str) -> list[dict[str, Any]]:
    """Calendar rows, collapsing a split week of the same event id."""
    pending: list[dict[str, Any]] = []
    for item in _load_calendar_rows(tour):
        start = datetime.strptime(item["week_start_date"][:10], "%Y-%m-%d")
        row = {
            "id": str(item.get("event_id") or ""),
            "year": str(item.get("event_year") or start.year),
            "name": finals_score_name(item.get("city"), item.get("event_id")),
            "start": start,
        }
        if (
            pending
            and row["id"]
            and pending[-1]["id"] == row["id"]
            and 0 < (start - pending[-1]["start"]).days <= 14
        ):
            pending[-1] = row
            continue
        pending.append(row)
    events = sorted(pending, key=lambda item: (item["start"], item["name"], item["id"]))
    dates = _tour_dates()
    for index, event in enumerate(events):
        nxt = events[index + 1]["start"] if index + 1 < len(events) else None
        event["survivor_end"] = _event_end(event["name"], event["start"], nxt, tour)
        event["two_week"] = _is_two_week(event["name"], event["start"], nxt, tour)
        event["draw_end"] = event["survivor_end"]
        found = dates.get(f"{event['year']}:{event['id']}")
        if found and found.get("start") and found.get("end"):
            event["open"] = datetime.strptime(found["start"], "%Y-%m-%d")
            event["draw_end"] = datetime.strptime(found["end"], "%Y-%m-%d")
        event["end"] = event["draw_end"]
    return events


def _on_board(event: dict[str, Any], monday: datetime) -> bool:
    """True when this edition is on the ranking board for ``monday``.

    It enters on the first ranking Monday after its survivor week ends, even
    if the draw-page end date is that Monday or later. It leaves 52 weeks
    after the draw-page end date.
    """
    entered = event["survivor_end"] < monday
    return entered and monday <= event["draw_end"] + timedelta(weeks=52)


def _tour_dates() -> dict[str, dict[str, str]]:
    """Start and end dates from each live-tennis draw page."""
    if not TOUR_DATES_PATH.exists():
        return {}
    try:
        payload = json.loads(TOUR_DATES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    events = payload.get("events")
    return events if isinstance(events, dict) else {}


def update_tour_dates(tours: Sequence[str] = ("atp", "wta")) -> int:
    """Add the draw-page dates of every started event that has none yet."""
    dates = _tour_dates()
    today = beijing_now()
    added = 0
    for tour in tours:
        for item in _load_calendar_rows(tour):
            start = datetime.strptime(item["week_start_date"][:10], "%Y-%m-%d")
            event_id, year = str(item.get("event_id") or ""), item.get("event_year")
            if not event_id or not year or int(year) < FIRST_SEASON or start > today:
                continue
            key = f"{int(year)}:{event_id}"
            if key in dates:
                continue
            found = fetch_draw_dates(event_id, int(year))
            if found:
                dates[key] = {"start": found[0], "end": found[1], "city": item.get("city") or ""}
                added += 1
    if added:
        payload = {"source": TOUR_DATES_SOURCE, "events": dates}
        TOUR_DATES_PATH.write_text(
            json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
        logger.info(f"tournament dates: {added} events added")
    return added


def _official_board(tour: str) -> tuple[dict[str, set[str]], dict[str, int], Optional[datetime]]:
    """Current official zeros, scores, and the board's Monday."""
    table = "MS" if tour == "atp" else "WS"
    frame, _ = fetch_table(option="rank", tour=table, year=str(beijing_now().year))
    zeros: dict[str, set[str]] = {}
    scores: dict[str, int] = {}
    board_monday: Optional[datetime] = None
    if frame is None or frame.empty or "details" not in frame.columns:
        return zeros, scores, board_monday
    for row in frame.itertuples(index=False):
        raw = getattr(row, "details", None) or ""
        deleted_html = re.findall(r"<del\b[^>]*>(.*?)</del>", raw, flags=re.I | re.S)
        kept_html = re.sub(r"<del\b[^>]*>.*?</del>", " ", raw, flags=re.I | re.S)
        merged = parse_events(_strip_html(" ".join(deleted_html)))
        merged.update(parse_events(_strip_html(kept_html)))
        uid = _as_key(getattr(row, "user_id", ""))
        names = {name for name, points in merged.items() if points == 0}
        if names:
            zeros[uid] = names
        score = getattr(row, "score", None)
        if uid and score is not None and not (isinstance(score, float) and pd.isna(score)):
            scores[uid] = int(score)
        if board_monday is None and getattr(row, "monday", None):
            board_monday = _at_midnight(getattr(row, "monday"))
    return zeros, scores, board_monday


def _points_cache() -> dict[str, Any]:
    if not ROLLING_SCORE_CACHE.exists():
        return {"atp": {}, "wta": {}}
    try:
        payload = json.loads(ROLLING_SCORE_CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"atp": {}, "wta": {}}
    payload.setdefault("atp", {})
    payload.setdefault("wta", {})
    return payload


def _score_rows(tour: str, event: dict[str, Any], cache: dict[str, Any]) -> list[tuple[str, int]]:
    key = f"{event['year']}:{event['id']}"
    stored = (cache.get(tour) or {}).get(key)
    if stored and stored.get("rows") is not None:
        return [(str(item["uid"]), int(item["score"])) for item in stored["rows"]]
    table = "MS" if tour == "atp" else "WS"
    frame, _ = fetch_table(
        option="score",
        tour=table,
        event_id=event["id"],
        year=event["year"],
    )
    rows: list[tuple[str, int]] = []
    if frame is not None and not frame.empty:
        for item in frame.itertuples(index=False):
            uid = _as_key(getattr(item, "user_id", ""))
            score = getattr(item, "score", None)
            if not uid or score is None or (isinstance(score, float) and pd.isna(score)):
                continue
            rows.append((uid, int(score)))
    if rows:
        cache.setdefault(tour, {})[key] = {
            "name": event["name"],
            "rows": [{"uid": uid, "score": score} for uid, score in rows],
        }
    return rows


def _counts_in_points(name: str, score: int, tour: str) -> bool:
    if score > 0:
        return True
    if name in GRAND_SLAMS:
        return True
    if tour == "atp":
        return name in ATP_MANDATORY
    return name in WTA1000_COMBINED or name in WTA1000_NON_COMBINED


def _player_total(scores: dict[str, int], tour: str) -> tuple[int, int]:
    raw = {
        name: score
        for name, score in scores.items()
        if _counts_in_points(name, score, tour)
    }
    raw = {name: score for name, score in raw.items() if score or not is_finals_name(name, tour)}
    if not raw:
        return 0, 0
    calc = _calculate_points_atp if tour == "atp" else _calculate_points_wta
    result = calc(raw)
    counted = result.get("counted_tournaments") or {}
    return int(result["total_points"]), len(counted)


def _rolling_peaks(
    history: pd.DataFrame,
    tour: str,
    this_monday: datetime,
) -> tuple[dict[str, int], dict[str, int], dict[str, int], list]:
    """Best rank, best score, weeks at No.1, and each Monday's point board.

    From Indian Wells 2026 onward, a 0 already on the current official board
    stays in that edition until it expires. Which equal-score event is kept
    is left to the existing points formula. A finished survivor week enters
    on the ranking Monday. Older editions leave 52 weeks after the draw-page
    end date.
    """
    events = _catalog_events(tour)
    if not events:
        return {}, {}, {}, []
    zero_names, official_scores, board_monday = _official_board(tour)
    edition = {}
    for event in events:
        if event["end"] < this_monday:
            edition[event["name"]] = event
    score_cache = _points_cache()
    by_event: dict[tuple[str, datetime], list[tuple[str, int]]] = {}
    if not history.empty:
        for name, monday, uid, score in history[["name", "monday", "主键", "score"]].itertuples(index=False):
            by_event.setdefault((str(name), _at_midnight(monday)), []).append(
                (_as_key(uid), int(score))
            )
    fetch_from = FORCED_ZERO_START - timedelta(weeks=52)
    fetched = 0
    for event in events:
        if event["end"] < fetch_from or event["start"] >= this_monday or not event["id"]:
            continue
        key = f"{event['year']}:{event['id']}"
        had = key in (score_cache.get(tour) or {})
        rows = _score_rows(tour, event, score_cache)
        if rows:
            by_event[(event["name"], event["start"])] = rows
        if rows and not had:
            fetched += 1
            try:
                ROLLING_SCORE_CACHE.write_text(
                    json.dumps(score_cache, ensure_ascii=False),
                    encoding="utf-8",
                )
            except OSError as exc:
                logger.warning(f"Could not save rolling score cache: {exc}")
    if fetched:
        logger.info(f"{tour} fetched {fetched} score pages for the rolling window")

    # The Monday a two-week event starts still updates. The Monday inside it does not.
    inside = {event["start"] + timedelta(days=7) for event in events if event["two_week"]}
    first = min(event["end"] for event in events) + timedelta(days=1)
    first_monday = first - timedelta(days=first.weekday())
    mondays: list[datetime] = []
    cursor = first_monday
    while cursor <= this_monday:
        if cursor not in inside:
            mondays.append(cursor)
        cursor += timedelta(weeks=1)
    if this_monday not in inside and this_monday not in mondays:
        mondays.append(this_monday)

    best_rank: dict[str, int] = {}
    best_score: dict[str, int] = {}
    weeks_at_one: dict[str, int] = defaultdict(int)
    board_totals: dict[str, int] = {}
    # (monday, uid -> points). Empty boards stay in the list so the gap
    # until the next Monday is not credited to the previous No.1.
    weeks: list[tuple[datetime, dict[str, int]]] = []
    for index, monday in enumerate(mondays):
        if monday < FORCED_ZERO_START:
            continue
        active: dict[str, dict[str, tuple[datetime, int]]] = defaultdict(dict)
        for event in events:
            if not _on_board(event, monday):
                continue
            for uid, score in by_event.get((event["name"], event["start"]), []):
                held = active[uid].get(event["name"])
                if held is None or event["end"] >= held[0]:
                    active[uid][event["name"]] = (event["end"], score)
        if monday >= FORCED_ZERO_START:
            for uid, names in zero_names.items():
                bucket = active[uid]
                for name in names:
                    event = edition.get(name)
                    if event is None or not _on_board(event, monday):
                        continue
                    if name in bucket:
                        continue
                    if name in CANADA_EVENTS and any(city in bucket for city in CANADA_EVENTS):
                        continue
                    bucket[name] = (event["end"], 0)
        totals: dict[str, int] = {}
        for uid, bucket in active.items():
            chosen = dict(bucket)
            canada = [city for city in CANADA_EVENTS if city in chosen]
            if len(canada) == 2:
                drop = min(canada, key=lambda city: chosen[city][0])
                chosen.pop(drop, None)
            scores = {name: score for name, (_end, score) in chosen.items()}
            total, _counted = _player_total(scores, tour)
            if total > 0 or scores:
                totals[uid] = total
        weeks.append((monday, dict(totals)))
        if not totals:
            continue
        ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
        rank = 0
        last_score = None
        for place, (uid, total) in enumerate(ordered, start=1):
            if total != last_score:
                rank = place
                last_score = total
            best_rank[uid] = min(best_rank.get(uid, rank), rank)
            best_score[uid] = max(best_score.get(uid, total), total)
            if rank == 1:
                nxt = mondays[index + 1] if index + 1 < len(mondays) else monday + timedelta(weeks=1)
                weeks_at_one[uid] += max(1, (nxt - monday).days // 7)
        if board_monday is not None and monday == board_monday:
            board_totals = totals
    if official_scores and board_totals:
        matched = sum(
            1
            for uid, score in official_scores.items()
            if board_totals.get(uid) == score
        )
        logger.info(
            f"{tour} rolling score vs official {board_monday.date() if board_monday else ''}: "
            f"{matched}/{len(official_scores)}"
        )
    logger.info(
        f"{tour} rolling ranks from {FORCED_ZERO_START.date()}: "
        f"{len(best_rank)} players, {len([m for m in mondays if m >= FORCED_ZERO_START])} Mondays"
    )
    return best_rank, best_score, dict(weeks_at_one), weeks


def build_player_stats(
    tennis_type: str,
    current_event: Optional[dict[str, Any]] = None,
    *,
    cache_path: Path = STATS_CACHE,
    refresh: bool = True,
    boards_out: Optional[dict[str, list]] = None,
    season: Optional[int] = None,
) -> pd.DataFrame:
    """Build the career-stats table for ``atp`` or ``wta``."""
    tennis_type = tennis_type.strip().lower()
    rules = TourRules.for_tour(tennis_type)
    forced: list[str] = []
    for name in rules.forced:
        name = "加拿大" if name in CANADA_EVENTS else name
        if name not in forced:
            forced.append(name)
    rules = TourRules(
        tennis_type=rules.tennis_type,
        slams=rules.slams,
        forced=forced,
        uncombined=rules.uncombined,
        finals=rules.finals,
        forced_keep=rules.forced_keep,
        uncombined_keep=rules.uncombined_keep,
        other_keep=rules.other_keep,
    )
    this_monday = beijing_now().replace(hour=0, minute=0, second=0, microsecond=0)
    this_monday = this_monday - timedelta(days=this_monday.weekday())
    season_year = season or this_monday.year
    window_start = this_monday - timedelta(weeks=52)
    records = _collect_history(
        tennis_type, current_event, cache_path=cache_path, refresh=refresh, season=season
    )

    if not records:
        if boards_out is not None:
            boards_out[tennis_type] = []
        return pd.DataFrame(columns=DISPLAY_COLS)

    history = pd.DataFrame(records)
    history = history.sort_values(["monday", "name"]).reset_index(drop=True)
    users = (
        history.groupby("主键", as_index=False)
        .agg(用户名=("用户名", "last"))
        .set_index("主键")
    )

    completed = history[history["completed"]]
    board_events = _catalog_events(tennis_type)
    event_mondays = sorted(
        {
            value
            for value in completed["monday"].tolist()
            if isinstance(value, datetime)
        }
    )
    best_rank: dict[str, int] = {}
    best_score: dict[str, int] = {}
    weeks_at_one: dict[str, int] = defaultdict(int)
    legacy_weeks: list[tuple[datetime, dict[str, int]]] = []
    rank_points: list[datetime] = []
    if event_mondays:
        rank_points = sorted(
            {
                value
                for start in event_mondays
                for value in (
                    start,
                    start + timedelta(weeks=1),
                    start + timedelta(weeks=53),
                    start + timedelta(weeks=54),
                )
                if event_mondays[0] < value <= this_monday
            }
            | {this_monday}
        )
    for index, monday in enumerate(rank_points):
        if monday >= FORCED_ZERO_START:
            continue
        # Same clock as the later board: a result stays until 52 weeks after
        # the draw end, not 52 weeks after the opening Monday.
        active_keys = {
            (event["name"], event["start"].date())
            for event in board_events
            if _on_board(event, monday)
        }
        starts = completed["monday"].map(
            lambda value: value.date() if isinstance(value, datetime) else None
        )
        mask = [
            (name, start) in active_keys
            for name, start in zip(completed["name"], starts)
        ]
        window = completed.loc[mask]
        if window.empty:
            legacy_weeks.append((monday, {}))
            continue
        canada = window[window["name"].isin(CANADA_EVENTS)]
        if not canada.empty:
            latest = canada.loc[canada.groupby("主键")["monday"].idxmax()].copy()
            latest["name"] = "加拿大"
            window = pd.concat(
                [window[~window["name"].isin(CANADA_EVENTS)], latest],
                ignore_index=True,
            )
        used_names: set[str] = set()
        rename: dict[tuple[str, str], str] = {}
        for _, event in window[["name", "year"]].drop_duplicates().iterrows():
            rename[(event["name"], event["year"])] = _unique_event_name(
                event["name"], event["year"], used_names
            )
        window = window.copy()
        window["col"] = window.apply(
            lambda row: rename[(row["name"], row["year"])], axis=1
        )
        scores = (
            window.pivot_table(index="主键", columns="col", values="score", aggfunc="max")
            .fillna(0)
        )
        events = list(scores.columns)
        totals = scores.apply(lambda row: row_total(row, rules, events), axis=1)
        legacy_weeks.append((monday, {uid: int(total) for uid, total in totals.items()}))
        ranks = totals.rank(ascending=False, method="min")
        nxt = (
            rank_points[index + 1]
            if index + 1 < len(rank_points)
            else monday + timedelta(weeks=1)
        )
        nweeks = max((nxt - monday).days // 7, 0)
        for uid, total in totals.items():
            total_int = int(total)
            rank_int = int(ranks.loc[uid])
            if uid not in best_score or total_int > best_score[uid]:
                best_score[uid] = total_int
            if uid not in best_rank or rank_int < best_rank[uid]:
                best_rank[uid] = rank_int
            if rank_int == 1:
                weeks_at_one[uid] += nweeks

    rolled_rank, rolled_score, rolled_weeks, rolling_weeks = _rolling_peaks(
        completed, tennis_type, this_monday
    )
    if boards_out is not None:
        boards_out[tennis_type] = [*legacy_weeks, *rolling_weeks]
    for uid, rank_int in rolled_rank.items():
        best_rank[uid] = min(best_rank.get(uid, rank_int), rank_int)
    for uid, total_int in rolled_score.items():
        best_score[uid] = max(best_score.get(uid, total_int), total_int)
    for uid, nweeks in rolled_weeks.items():
        weeks_at_one[uid] += nweeks

    refs = _event_refs(tennis_type, cache_path)
    rows_out: list[dict[str, Any]] = []
    for uid, meta in users.iterrows():
        person = history[history["主键"] == uid].sort_values("monday")
        cycle = person[person["monday"] > window_start]
        season = person[person["season_year"] == season_year]
        titles = person[person["champion"]]
        runners = person[person["runner"]]
        # 连败 = 连续选错天数：选对打断，轮空不计，每站出局那天选错 +1。
        win_days, win_detail = _win_streak(person)
        lose_days, lose_detail = _lose_streak(person)
        season_possible = int(season["max_day"].sum()) if not season.empty else 0
        all_possible = int(person["max_day"].sum()) if not person.empty else 0
        season_rate = (
            round(float(season["day"].sum()) / season_possible, 6)
            if season_possible
            else 0.0
        )
        all_rate = (
            round(float(person["day"].sum()) / all_possible, 6) if all_possible else 0.0
        )
        rows_out.append(
            {
                "主键": uid,
                "用户名": meta["用户名"],
                "周期参赛数": int(len(cycle)),
                # Current calendar year only (not the rolling 52-week window).
                "周期冠军数": int(season["champion"].sum()) if not season.empty else 0,
                "历史冠军数": int(titles.shape[0]),
                "历史亚军数": int(runners.shape[0]),
                "历史最佳排名": int(best_rank.get(uid, 0)),
                "历史最长连胜天数": int(win_days),
                "历史最长连败天数": int(lose_days),
                "世界第一周数": int(weeks_at_one.get(uid, 0)),
                "历史最高得分": int(best_score.get(uid, 0)),
                "赛季存活率": season_rate,
                "历史存活率": all_rate,
                CAREER_DETAIL_COL: {
                    "titles": [refs[label] for label in titles["label"]],
                    "runners": [refs[label] for label in runners["label"]],
                    "win_streak": [(refs[label], days) for label, days in win_detail],
                    "lose_streak": [refs[label] for label in lose_detail],
                },
            }
        )

    frame = pd.DataFrame(rows_out)
    frame["_最佳排名"] = frame["历史最佳排名"].replace(0, 10**9)
    frame = frame.sort_values(
        ["历史冠军数", "历史亚军数", "_最佳排名"],
        ascending=[False, False, True],
    ).reset_index(drop=True)
    frame = frame.drop(columns=["_最佳排名"])
    frame["排名"] = range(1, len(frame) + 1)
    view = frame[DISPLAY_COLS + [CAREER_DETAIL_COL]].copy()
    # Show rates as percent strings for readability
    for col in ("赛季存活率", "历史存活率"):
        view[col] = view[col].map(lambda v: f"{float(v) * 100:.1f}%")
    return view


def _combined_peaks(
    atp_weeks: list[tuple[datetime, dict[str, int]]],
    wta_weeks: list[tuple[datetime, dict[str, int]]],
) -> tuple[dict[str, int], dict[str, int]]:
    """Best combined score and weeks at No.1.

    Each tour keeps its own board. On a Monday, the combined score is that
    week's ATP total plus that week's WTA total (a tour with no new board
    keeps the total from its previous Monday). Rank is taken on the sum.
    """
    atp: dict[datetime, dict[str, int]] = {}
    for monday, totals in atp_weeks:
        atp[monday] = totals
    wta: dict[datetime, dict[str, int]] = {}
    for monday, totals in wta_weeks:
        wta[monday] = totals
    mondays = sorted(set(atp) | set(wta))
    carried = {"atp": {}, "wta": {}}
    series: dict[str, dict[datetime, dict[str, int]]] = {"atp": atp, "wta": wta}
    timeline: list[tuple[datetime, dict[str, int]]] = []
    for monday in mondays:
        for tour in ("atp", "wta"):
            if monday in series[tour]:
                carried[tour] = series[tour][monday]
        totals: dict[str, int] = {}
        for uid in set(carried["atp"]) | set(carried["wta"]):
            totals[uid] = int(carried["atp"].get(uid, 0)) + int(carried["wta"].get(uid, 0))
        timeline.append((monday, totals))

    best_score: dict[str, int] = {}
    weeks_at_one: dict[str, int] = defaultdict(int)
    for index, (monday, totals) in enumerate(timeline):
        if not totals:
            continue
        nxt = (
            timeline[index + 1][0]
            if index + 1 < len(timeline)
            else monday + timedelta(weeks=1)
        )
        nweeks = max((nxt - monday).days // 7, 0)
        ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
        rank = 0
        last_score = None
        for place, (uid, total) in enumerate(ordered, start=1):
            if total != last_score:
                rank = place
                last_score = total
            best_score[uid] = max(best_score.get(uid, int(total)), int(total))
            if rank == 1 and int(total) > 0 and nweeks:
                weeks_at_one[uid] += nweeks
    return best_score, dict(weeks_at_one)


def build_combined_player_stats(
    atp_boards: Optional[list] = None,
    wta_boards: Optional[list] = None,
    *,
    atp_event: Optional[dict[str, Any]] = None,
    wta_event: Optional[dict[str, Any]] = None,
    cache_path: Path = STATS_CACHE,
    refresh: bool = True,
    season: Optional[int] = None,
) -> pd.DataFrame:
    """Career table for one user across ATP and WTA.

    Counts add the two tours together. A survival rate is the days survived on
    both tours over the event days of both tours, not a mean of the two rates.
    Weekly score and
    the No.1 count come from the summed board. Best rank and the streak
    columns stay on the single-tour pages.
    """
    boards = {"atp": atp_boards, "wta": wta_boards}
    current = {"atp": atp_event, "wta": wta_event}
    frames: list[pd.DataFrame] = []
    for tour in ("atp", "wta"):
        if boards[tour] is None:
            sink: dict[str, list] = {}
            build_player_stats(
                tour,
                current[tour],
                cache_path=cache_path,
                refresh=refresh,
                boards_out=sink,
                season=season,
            )
            boards[tour] = sink.get(tour) or []
        records = _collect_history(
            tour, current[tour], cache_path=cache_path, refresh=refresh, season=season
        )
        if not records:
            continue
        frame = pd.DataFrame(records)
        frame["tour"] = tour
        frames.append(frame)

    if not frames:
        return pd.DataFrame(columns=COMBINED_DISPLAY_COLS)

    history = pd.concat(frames, ignore_index=True)
    history = history.sort_values(["monday", "tour", "name"]).reset_index(drop=True)
    users = (
        history.groupby("主键", as_index=False)
        .agg(用户名=("用户名", "last"))
        .set_index("主键")
    )
    best_score, weeks_at_one = _combined_peaks(boards["atp"] or [], boards["wta"] or [])
    this_monday = beijing_now().replace(hour=0, minute=0, second=0, microsecond=0)
    this_monday = this_monday - timedelta(days=this_monday.weekday())
    season_year = season or this_monday.year
    window_start = this_monday - timedelta(weeks=52)

    refs = {tour: _event_refs(tour, cache_path) for tour in ("atp", "wta")}
    rows_out: list[dict[str, Any]] = []
    for uid, meta in users.iterrows():
        person = history[history["主键"] == uid]
        cycle = person[person["monday"] > window_start]
        season = person[person["season_year"] == season_year]
        titles = person[person["champion"]]
        runners = person[person["runner"]]
        season_possible = int(season["max_day"].sum()) if not season.empty else 0
        all_possible = int(person["max_day"].sum()) if not person.empty else 0
        season_rate = (
            round(float(season["day"].sum()) / season_possible, 6)
            if season_possible
            else 0.0
        )
        all_rate = (
            round(float(person["day"].sum()) / all_possible, 6) if all_possible else 0.0
        )
        rows_out.append(
            {
                "主键": uid,
                "用户名": meta["用户名"],
                "周期参赛数": int(len(cycle)),
                "周期冠军数": int(season["champion"].sum()) if not season.empty else 0,
                "历史冠军数": int(titles.shape[0]),
                "历史亚军数": int(runners.shape[0]),
                "世界第一周数": int(weeks_at_one.get(uid, 0)),
                "历史最高得分": int(best_score.get(uid, 0)),
                "赛季存活率": season_rate,
                "历史存活率": all_rate,
                CAREER_DETAIL_COL: {
                    key: [refs[row.tour][row.label] for row in rows.itertuples()]
                    for key, rows in (("titles", titles), ("runners", runners))
                },
            }
        )

    frame = pd.DataFrame(rows_out)
    frame = frame.sort_values(
        ["历史冠军数", "历史亚军数", "历史最高得分", "用户名"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)
    frame["排名"] = range(1, len(frame) + 1)
    view = frame[COMBINED_DISPLAY_COLS + [CAREER_DETAIL_COL]].copy()
    for col in ("赛季存活率", "历史存活率"):
        view[col] = view[col].map(lambda v: f"{float(v) * 100:.1f}%")
    return view


def update_player_stats_pages(
    output_dir: str | Path = "..",
    *,
    tours: tuple[str, ...] = ("atp", "wta"),
    refresh: bool = True,
    atp_event: Optional[dict[str, Any]] = None,
    wta_event: Optional[dict[str, Any]] = None,
    updated: Optional[str] = None,
    season: Optional[int] = None,
) -> list[Path]:
    """Build ATP/WTA show pages, plus the combined page when both tours run."""
    from site_html.career import render_career_page

    output_dir = Path(output_dir)
    updated = updated or beijing_now().strftime("%Y年%m月%d日 %H:%M:%S")
    written: list[Path] = []
    current = {"atp": atp_event, "wta": wta_event}
    boards: dict[str, list] = {}
    # config ``year`` when called from main; else the year of this week's Monday
    now = beijing_now()
    season = season or (now - timedelta(days=now.weekday())).year
    if refresh:
        try:
            update_tour_dates()
        except Exception:
            logger.exception("tournament dates not updated")
    for tour in tours:
        logger.info(f"building {tour.upper()} player stats (refresh={refresh})")
        df = build_player_stats(
            tour, current.get(tour), refresh=refresh, boards_out=boards, season=season
        )
        out = output_dir / f"{tour}_show.html"
        render_career_page(df, tour.upper(), season=season, updated=updated, output_path=out)
        written.append(out)
        logger.info(f"wrote {out} ({len(df)} rows)")
    if "atp" in boards and "wta" in boards:
        logger.info(f"building combined player stats (refresh={refresh})")
        combined = build_combined_player_stats(
            boards.get("atp"),
            boards.get("wta"),
            atp_event=atp_event,
            wta_event=wta_event,
            refresh=refresh,
            season=season,
        )
        out = output_dir / "combined_show.html"
        render_career_page(combined, "ALL", season=season, updated=updated, output_path=out)
        written.append(out)
        logger.info(f"wrote {out} ({len(combined)} rows)")
    return written
