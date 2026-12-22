"""The court theme follows the events without manual edits."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import court_theme  # noqa: E402
import main  # noqa: E402
from court_theme import active_theme, resolve_theme  # noqa: E402
from site_html.calendar_list import surface_code  # noqa: E402
from themes import THEMES  # noqa: E402
from tournament_meta import (  # noqa: E402
    SURFACE_CLAY,
    SURFACE_GRASS,
    SURFACE_HARD,
    classify_surface,
)
from write_config import ConfigManager  # noqa: E402


def _calendar(*rows):
    frame = pd.DataFrame(
        rows, columns=["tour", "city", "week_start_date", "page_type", "type"]
    )
    frame["year"] = 2027
    frame["event_id"] = [str(i) for i in range(len(frame))]
    frame["week_start_date"] = pd.to_datetime(frame["week_start_date"])
    return frame


MIAMI = ("MS", "迈阿密", "2027-03-15", "score", "ATP1000")
HOUSTON = ("MS", "休斯顿", "2027-03-29", "my", "ATP250")
CHARLESTON = ("WS", "查尔斯顿", "2027-03-29", "my", "WTA500")
RG_MEN = ("MS", "法网", "2027-05-24", "my", "大满贯")
QUEENS = ("WS", "伦敦", "2027-06-07", "my", "WTA500")
GSTAAD = ("MS", "格施塔德", "2027-07-12", "my", "ATP250")
ATHENS = ("WS", "雅典", "2027-07-12", "my", "WTA250")


@pytest.mark.parametrize(
    "today, current, rows, expected",
    [
        # settled week, clay already open for picks
        ("2027-03-28", "hard", [MIAMI, CHARLESTON], "clay"),
        ("2027-03-29", "hard", [MIAMI, HOUSTON, CHARLESTON], "clay"),
        # one tour is still in the Paris final while the other opens on grass
        ("2027-06-06", "clay", [RG_MEN, QUEENS], "clay"),
        ("2027-06-07", "clay", [(*RG_MEN[:3], "score", RG_MEN[4]), QUEENS], "grass"),
        # second week of a Slam
        ("2027-06-02", "hard", [RG_MEN], "clay"),
        # level events on different surfaces keep the current theme
        ("2027-07-12", "grass", [GSTAAD, ATHENS], "grass"),
        ("2027-07-12", "clay", [GSTAAD, ATHENS], "clay"),
        # one tour idle
        ("2027-07-12", "grass", [GSTAAD], "clay"),
        # off week: nothing listed next, then the next event listed
        ("2027-03-28", "grass", [MIAMI], "grass"),
        ("2027-05-20", "hard", [MIAMI, (*RG_MEN[:3], "detail", RG_MEN[4])], "clay"),
        ("2027-01-01", "grass", [], "grass"),
    ],
)
def test_theme_follows_the_biggest_event(today, current, rows, expected):
    calendar = _calendar(*rows) if rows else pd.DataFrame()
    assert resolve_theme(calendar, current, pd.Timestamp(today)) == expected


def test_unlisted_city_is_reported_and_does_not_set_the_theme(caplog, monkeypatch):
    monkeypatch.setattr(court_theme.logger, "propagate", True)
    new = ("MS", "新城市", "2027-07-12", "my", "ATP500")
    with caplog.at_level(logging.WARNING):
        assert resolve_theme(_calendar(new), "clay", pd.Timestamp("2027-07-12")) == "clay"
        assert resolve_theme(_calendar(new, ATHENS), "clay", pd.Timestamp("2027-07-12")) == "hard"
    assert "新城市" in caplog.text


def test_surface_lists_do_not_overlap_and_follow_the_season():
    assert not SURFACE_HARD & SURFACE_CLAY
    assert not SURFACE_HARD & SURFACE_GRASS
    assert not SURFACE_CLAY & SURFACE_GRASS
    assert (classify_surface("奥运会", 2024), classify_surface("奥运会", 2028)) == ("红土", "硬地")
    assert (classify_surface("林茨", 2025), classify_surface("林茨", 2026)) == ("硬地", "红土")
    assert (surface_code("斯图加特", "MS"), surface_code("斯图加特", "WS")) == ("g", "c")


def test_active_theme():
    assert active_theme({"theme": "clay", "theme_now": "grass"}) == "clay"  # fixed by hand
    assert active_theme({"theme": "auto", "theme_now": "grass"}) == "grass"
    assert active_theme({"theme": "auto"}) == "hard"
    assert active_theme({"theme": "auto", "theme_now": "typo"}) == "hard"


@pytest.fixture
def config(tmp_path):
    def make(**values):
        path = tmp_path / "config.yaml"
        path.write_text(yaml.safe_dump(values), encoding="utf-8")
        return ConfigManager(path)

    return make


def test_refresh_saves_the_theme_only_in_auto(config, monkeypatch):
    monkeypatch.setattr(main, "resolve_theme", lambda *_: "clay")
    auto = config(theme="auto", theme_now="hard")
    main.refresh_theme(auto, pd.DataFrame())
    assert auto.load() == {"theme": "auto", "theme_now": "clay"}
    fixed = config(theme="grass", theme_now="hard")
    main.refresh_theme(fixed, pd.DataFrame())
    assert fixed.load() == {"theme": "grass", "theme_now": "hard"}


def test_failed_refresh_keeps_the_theme(config, monkeypatch):
    def fail(*_):
        raise ValueError("bad calendar")

    monkeypatch.setattr(main, "resolve_theme", fail)
    saved = config(theme="auto", theme_now="clay")
    main.refresh_theme(saved, pd.DataFrame())
    assert active_theme(saved.load()) == "clay"


def test_committed_config_is_usable():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    assert active_theme(cfg) in THEMES
