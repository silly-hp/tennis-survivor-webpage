"""Pick the site's court theme (hard / clay / grass) from the events on now.

``theme`` in config.yaml is ``auto`` or a fixed palette name. With ``auto`` the
last choice is kept in ``theme_now``, so off weeks and failed fetches change
nothing.
"""
from __future__ import annotations

from typing import Any, Optional

import pandas as pd

from home_weeks import resolve_tour_week
from logger import get_logger
from site_html.calendar_list import SURFACE_THEME, surface_code
from themes import THEMES
from tournament_meta import has_known_surface

logger = get_logger(__name__)

AUTO = "auto"
DEFAULT_THEME = "hard"

# First match wins: the finals also carry a 1000 level.
_EVENT_SIZE = (("大满贯", 5), ("奥运", 4), ("年终", 4), ("1000", 3), ("500", 2), ("250", 1))


def active_theme(cfg: dict[str, Any]) -> str:
    """Palette name to render with."""
    theme = cfg.get("theme") or AUTO
    if theme != AUTO:
        return theme
    current = cfg.get("theme_now")
    return current if current in THEMES else DEFAULT_THEME


def _event_size(event: dict) -> int:
    label = f"{event.get('type') or ''} {event.get('level') or ''}"
    return next((size for key, size in _EVENT_SIZE if key in label), 0)


def _event_theme(event: dict) -> str:
    code = surface_code(str(event["city"]).strip(), event["tour"], event.get("year"))
    return SURFACE_THEME[code]


def resolve_theme(
    calendar: Optional[pd.DataFrame], current: str, today: Optional[pd.Timestamp] = None
) -> str:
    """Theme of the biggest event on now, or of the next one in an off week.

    Equally big events on different surfaces keep ``current``, and so does a
    week without events. Cities missing from the surface lists do not count.
    """
    if calendar is None or calendar.empty:
        return current
    unlisted = sorted(
        {c for c in calendar["city"].astype(str).str.strip() if not has_known_surface(c)}
    )
    if unlisted:
        logger.warning(
            "no court surface listed for %s; shown as hard court, add to tournament_meta.py",
            "、".join(unlisted),
        )
    weeks = [resolve_tour_week(calendar, tour, today) for tour in ("MS", "WS")]
    events = [e for week in weeks for e in week["current_events"]]
    if not events:
        upcoming = [e for week in weeks for e in week["next_events"]]
        first = min((e["week_start_date"] for e in upcoming), default=None)
        events = [e for e in upcoming if e["week_start_date"] == first]
    events = [e for e in events if has_known_surface(e["city"])]
    if not events:
        return current
    biggest = max(_event_size(e) for e in events)
    themes = {_event_theme(e) for e in events if _event_size(e) == biggest}
    return themes.pop() if len(themes) == 1 else current
