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
    ATP_FINALS_EVENT_ID,
    WTA_FINALS_EVENT_ID,
    YearEndResult,
    load_year_end,
    select_field,
)
from home_weeks import load_calendar_json, week_monday
from logger import get_logger

logger = get_logger(__name__)

WINDOW = pd.Timedelta(weeks=52)
_FINALS = {"WTA": ("WS", WTA_FINALS_EVENT_ID), "ATP": ("MS", ATP_FINALS_EVENT_ID)}


def _snapshot_path(data_dir: Path, season: int) -> Path:
    return Path(data_dir) / "year_end" / f"{int(season)}.json"


def finals_weeks(season: int, data_dir: Path) -> Optional[dict[str, pd.Timestamp]]:
    """Start Monday of each listed final; ``None`` when no calendar is cached."""
    calendar = load_calendar_json(Path(data_dir) / f"calendar_{int(season)}.json")
    if calendar.empty:
        return None
    weeks = {}
    for tour, (code, event_id) in _FINALS.items():
        rows = calendar.loc[
            (calendar["tour"] == code) & (calendar["event_id"].astype(str) == event_id)
        ]
        if not rows.empty:
            weeks[tour] = pd.Timestamp(rows["week_start_date"].min()).normalize()
    return weeks


def _finals_closed(season: int, data_dir: Path) -> bool:
    """Both finals' score pages are frozen in the event cache."""
    for code, event_id in _FINALS.values():
        path = Path(data_dir) / "event_scores" / f"{code}_{event_id}_{int(season)}.json"
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        if not payload.get("completed") or not payload.get("rows"):
            return False
    return True


def _save(
    season: int,
    result: YearEndResult,
    roster: set[str],
    weeks: dict[str, pd.Timestamp],
    data_dir: Path,
) -> None:
    path = _snapshot_path(data_dir, season)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "season": int(season),
        "weeks": {tour: str(week.date()) for tour, week in weeks.items()},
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
) -> Optional[tuple[YearEndResult, set[str], dict[str, pd.Timestamp]]]:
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
    )
    weeks = {tour: pd.Timestamp(week) for tour, week in payload["weeks"].items()}
    return result, set(field), weeks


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
        return saved[0], saved[1]
    weeks = finals_weeks(season, data_dir)
    # Skip the requests until a final is listed; without a calendar, just try.
    if weeks is not None and not weeks:
        return YearEndResult(), None
    result = load_year_end(int(season))
    roster = select_field(entries(result), result.participated, locked=result.locked)
    if roster and weeks and len(weeks) == len(_FINALS) and _finals_closed(season, data_dir):
        _save(season, result, roster, weeks, data_dir)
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
    started = {
        tour for tour, week in (finals_weeks(season, data_dir) or {}).items() if week <= monday
    }
    previous = _read(season - 1, data_dir)
    out = YearEndResult(names=dict(current.names))
    for tour, attr in (("WTA", "wta_half"), ("ATP", "atp_half")):
        halves = getattr(current, attr)
        if roster is not None:
            halves = {uid: points for uid, points in halves.items() if uid in roster}
        if not halves and previous is not None and tour not in started:
            result, _field, weeks = previous
            if monday < weeks[tour] + WINDOW:
                halves = getattr(result, attr)
                out.names = {**result.names, **out.names}
        setattr(out, attr, dict(halves))
    return out
