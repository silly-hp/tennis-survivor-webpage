"""Combined year-end finals points: which season's finals count, and until when.

The champion board counts only its own season's finals. The live board is a
rolling 52 weeks, so it keeps last season's finals until that tour's next
finals begin or 52 weeks have passed.

The 8-person field comes from the champion ranking before the finals, and
live-tennis.cn resets that ranking for the new season. Once both finals are
settled the result is therefore saved to ``data/year_end/{season}.json`` and
read back from there.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

from combined_finals import (
    TOUR_CODES,
    YearEndResult,
    load_year_end,
    select_field,
)
from finals_settlement import FINALS_TYPE
from home_weeks import load_calendar_json, week_monday
from logger import get_logger
from tournament_meta import (
    classify_surface,
    estimate_invalid_date,
    format_expires,
    format_expires_month,
)

logger = get_logger(__name__)

WINDOW = pd.Timedelta(weeks=52)
UNFINISHED = "未完赛"


def _snapshot_path(data_dir: Path, season: int) -> Path:
    return Path(data_dir) / "year_end" / f"{int(season)}.json"


def finals_events(season: int, data_dir: Path) -> Optional[dict[str, dict]]:
    """Each tour's listed final; ``None`` when no calendar is cached."""
    calendar = load_calendar_json(Path(data_dir) / f"calendar_{int(season)}.json")
    if calendar.empty:
        return None
    finals = calendar.loc[calendar["type"] == FINALS_TYPE].sort_values("week_start_date")
    events = {}
    for tour, code in TOUR_CODES.items():
        rows = finals.loc[finals["tour"] == code]
        if rows.empty:
            continue
        row = rows.iloc[0]
        week = pd.Timestamp(row["week_start_date"]).normalize()
        city = str(row["city"]).strip()
        expires = estimate_invalid_date(week)
        events[tour] = {
            "name": city,
            "event_id": str(row["event_id"]),
            "year": int(season),
            "week": str(week.date()),
            "surface": classify_surface(city, season),
            "expires": format_expires(expires),
            "expires_month": format_expires_month(expires),
        }
    return events


def _finals_closed(events: dict[str, dict], data_dir: Path) -> bool:
    """Both finals' score pages are frozen in the event cache."""
    for tour, code in TOUR_CODES.items():
        event = events.get(tour)
        if event is None:
            return False
        name = f"{code}_{event['event_id']}_{event['year']}.json"
        try:
            payload = json.loads(
                (Path(data_dir) / "event_scores" / name).read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            return False
        if not payload.get("completed") or not payload.get("rows"):
            return False
    return True


def _save(
    season: int,
    result: YearEndResult,
    roster: set[str],
    data_dir: Path,
) -> None:
    path = _snapshot_path(data_dir, season)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "season": int(season),
        "events": result.events,
        "field": {
            uid: {
                "name": result.names.get(uid, ""),
                "WTA": int(result.wta_half.get(uid, 0)),
                "ATP": int(result.atp_half.get(uid, 0)),
                "WTA_status": result.wta_status.get(uid, ""),
                "ATP_status": result.atp_status.get(uid, ""),
            }
            for uid in sorted(roster)
        },
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    logger.info("联合年终 %s 已定稿 → %s", season, path)


def _read(
    season: int, data_dir: Path
) -> Optional[tuple[YearEndResult, set[str]]]:
    try:
        payload = json.loads(_snapshot_path(data_dir, season).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    field = payload["field"]
    result = YearEndResult(
        wta_half={uid: row["WTA"] for uid, row in field.items()},
        atp_half={uid: row["ATP"] for uid, row in field.items()},
        wta_status={uid: row["WTA_status"] for uid, row in field.items()},
        atp_status={uid: row["ATP_status"] for uid, row in field.items()},
        names={uid: row["name"] for uid, row in field.items()},
        participated=set(field),
        locked=True,
        events=payload["events"],
    )
    return result, set(field)


def season_year_end(
    season: int,
    entries: Callable[[YearEndResult], list[tuple[str, int, str]]],
    data_dir: Path,
) -> tuple[YearEndResult, Optional[set[str]]]:
    """This season's finals and their field (``None`` = field not decided).

    ``entries`` returns the champion ranking the field is picked from.
    """
    saved = _read(season, data_dir)
    if saved is not None:
        return saved
    events = finals_events(season, data_dir)
    # Skip the requests until a final is listed; without a calendar, just try.
    if events is not None and not events:
        return YearEndResult(), None
    ids = {tour: event["event_id"] for tour, event in (events or {}).items()}
    result = load_year_end(int(season), ids or None)
    result.events = events or {}
    roster = select_field(entries(result), result.participated, locked=result.locked)
    if roster and events and _finals_closed(events, data_dir):
        waiting = [
            uid for uid in roster
            if UNFINISHED in (result.wta_status.get(uid), result.atp_status.get(uid))
        ]
        if waiting:
            # The score pages are final, so some match results were not served.
            logger.warning("联合年终 %s 有 %d 人未完赛，暂不定稿", season, len(waiting))
        else:
            _save(season, result, roster, data_dir)
    return result, roster


def rolling_year_end(
    season: int,
    current: YearEndResult,
    roster: Optional[set[str]],
    data_dir: Path,
    today: Optional[datetime] = None,
) -> YearEndResult:
    """Finals points inside the live board's 52 weeks, already cut to the field."""
    monday = week_monday(today)
    listed = current.events or finals_events(season, data_dir) or {}
    started = {tour for tour, event in listed.items() if pd.Timestamp(event["week"]) <= monday}
    previous = _read(season - 1, data_dir)
    out = YearEndResult(names=dict(current.names))
    for tour, attr in (("WTA", "wta_half"), ("ATP", "atp_half")):
        halves = getattr(current, attr)
        if roster is not None:
            halves = {uid: points for uid, points in halves.items() if uid in roster}
        event = listed.get(tour)
        if not halves and previous is not None and tour not in started:
            result, _field = previous
            if monday < pd.Timestamp(result.events[tour]["week"]) + WINDOW:
                halves, event = getattr(result, attr), result.events[tour]
                out.names = {**result.names, **out.names}
        setattr(out, attr, dict(halves))
        if event:
            out.events[tour] = event
    return out
