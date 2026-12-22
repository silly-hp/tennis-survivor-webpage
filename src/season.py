"""Which season the site is on, and how a season maps to calendar dates.

``year`` in config.yaml is the only season value the pages read. It moves to
the next season when that season's first event opens for picks or its week
begins, whichever comes first — not on January 1.
"""
from __future__ import annotations

from datetime import date
from typing import Callable, Optional

import pandas as pd

from logger import get_logger

logger = get_logger(__name__)

FIRST_SEASON = 2024
# The next season is never listed before the finals month.
NEXT_SEASON_FROM_MONTH = 11


def season_day(season: int, month: int, day: int) -> date:
    """Date of an ``MM/DD`` label on an event page of ``season``.

    A season can open in the last days of December (2025: 12/30), and no
    event is played in December otherwise.
    """
    year = int(season) - 1 if int(month) == 12 else int(season)
    return date(year, int(month), int(day))


def season_has_started(calendar: Optional[pd.DataFrame], today) -> bool:
    """True once the first listed event is open for picks or its week began."""
    if calendar is None or calendar.empty or "week_start_date" not in calendar.columns:
        return False
    starts = pd.to_datetime(calendar["week_start_date"]).dropna()
    if starts.empty:
        return False
    day = pd.Timestamp(today).normalize()
    if starts.min() <= day:
        return True
    if "page_type" not in calendar.columns:
        return False
    return bool(calendar["page_type"].astype(str).str.lower().eq("my").any())


def resolve_season(
    saved: Optional[int],
    today,
    load_calendar: Callable[[int], Optional[pd.DataFrame]],
) -> int:
    """The season to show today, starting from the one saved in config.yaml."""
    day = pd.Timestamp(today)
    season = int(saved) if saved else int(day.year)
    while (day.year, day.month) >= (season, NEXT_SEASON_FROM_MONTH):
        try:
            calendar = load_calendar(season + 1)
        except Exception as err:
            logger.warning("calendar %s unavailable, staying on %s: %s", season + 1, season, err)
            break
        if not season_has_started(calendar, day):
            break
        season += 1
    return season
