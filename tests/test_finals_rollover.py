"""Finals are recognised by event and season, whatever city hosts them."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import draw_status  # noqa: E402
import finals_settlement  # noqa: E402
import parser as site_parser  # noqa: E402
import player_stats  # noqa: E402
import user_breakdown  # noqa: E402
import write_config  # noqa: E402
import year_end  # noqa: E402
from combined_finals import YearEndResult  # noqa: E402
from points_calculation import calculate_points, is_finals_name, parse_events  # noqa: E402
from site_html.breakdown_ui import breakdown_boot_script  # noqa: E402
from tour_rules import TourRules, _event_bucket  # noqa: E402

FINALS = "年终总决赛"


def _calendar(*rows) -> pd.DataFrame:
    """rows: (season, tour, city, event id, week, type)"""
    columns = ["year", "tour", "city", "event_id", "week_start_date", "type"]
    frame = pd.DataFrame(rows, columns=columns)
    frame["event_year"], frame["event_tour"] = frame["year"], frame["tour"]
    frame["week_start_date"] = pd.to_datetime(frame["week_start_date"])
    return frame


IW_2026 = (2026, "WS", "印第安维尔斯", "30808", "2026-11-09", FINALS)
TURIN_2026 = (2026, "MS", "都灵", "20605", "2026-11-16", FINALS)
CHARLOTTE = (2027, "WS", "夏洛特", "30808", "2027-11-08", FINALS)
TURIN_2027 = (2027, "MS", "都灵", "20605", "2027-11-15", FINALS)


@pytest.fixture(autouse=True)
def _own_registry(monkeypatch):
    ids = set(finals_settlement._finals_event_ids)
    monkeypatch.setattr(finals_settlement, "_finals_event_ids", ids)
    for name in ("_finals_hosts", "_regular_hosts"):
        monkeypatch.setattr(finals_settlement, name, set())


@pytest.mark.parametrize(
    "city, event_id, key",
    [
        ("夏洛特", "30808", "夏洛特年终"),
        ("印第安维尔斯", "30808", "印第安维尔斯年终"),
        ("印第安维尔斯", "30609", "印第安维尔斯"),
        ("利雅得", "30808", "利雅得"),
        ("都灵", "20605", "都灵"),
        ("米兰", "20605", "米兰年终"),
        ("夏洛特年终", "30808", "夏洛特年终"),
    ],
)
def test_points_key(city, event_id, key):
    assert finals_settlement.finals_score_name(city, event_id) == key
    assert is_finals_name(key) == (event_id != "30609")


def test_new_event_id_is_learnt_from_the_calendar_type():
    assert not finals_settlement.is_year_end_final("夏洛特", "39999")
    finals_settlement.register_finals(
        _calendar((2028, "WS", "夏洛特", "39999", "2028-11-06", FINALS))
    )
    assert finals_settlement.finals_score_name("夏洛特", "39999") == "夏洛特年终"
    assert not finals_settlement.is_year_end_final("夏洛特", "31111")


def test_finals_are_bonus_points_in_any_city():
    ordinary = {f"站{i}": 500 for i in range(30)}
    base = calculate_points(dict(ordinary), tour="WTA")["total_points"]
    with_finals = calculate_points({**ordinary, "夏洛特年终": 75}, tour="WTA")["total_points"]
    assert with_finals == base + 75
    rules = TourRules.for_tour("WTA")
    assert _event_bucket("夏洛特年终", rules) == "finals"


# ── ranking details ─────────────────────────────────────────────────────────
def _score_cache(folder: Path, tour: str, event_id: str, year: int, city: str, scores: dict):
    folder.mkdir(parents=True, exist_ok=True)
    rows = [{"user_id": uid, "score": score} for uid, score in scores.items()]
    payload = {"event_id": event_id, "year": year, "tour": tour, "city": city, "rows": rows}
    (folder / f"{tour}_{event_id}_{year}.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )


def test_details_follow_the_finals_from_city_to_city(tmp_path):
    _score_cache(tmp_path, "WS", "30808", 2025, "利雅得", {"1": 300})
    _score_cache(tmp_path, "WS", "30808", 2026, "印第安维尔斯", {"1": 150})
    _score_cache(tmp_path, "WS", "30808", 2027, "夏洛特", {"1": 500})
    finals = site_parser._finals_scores("WS", tmp_path)
    assert [key for key, _ in finals] == ["夏洛特年终", "印第安维尔斯年终"]
    label = site_parser.label_finals
    assert parse_events(label("【夏洛特(500)】 【印第安维尔斯(10)】", 1, finals)) == {
        "夏洛特年终": 500, "印第安维尔斯": 10,
    }
    # Before the 2027 finals, last year's edition still leads the list.
    assert parse_events(label("【印第安维尔斯(150)】 【美网(1300)】", 1, finals)) == {
        "印第安维尔斯年终": 150, "美网": 1300,
    }
    # Once it has gone, a leading March 1000 is the March 1000.
    text = "【印第安维尔斯(650)】 【迈阿密(10)】"
    assert label(text, 1, finals) == text


def test_host_without_a_regular_event_needs_no_score_cache():
    finals_settlement.register_finals(
        _calendar(IW_2026, CHARLOTTE, (2027, "WS", "印第安维尔斯", "30609", "2027-03-08", "WTA1000"))
    )
    hosts = finals_settlement.finals_only_hosts("WS")
    assert hosts == {"夏洛特"}
    label = site_parser.label_finals
    assert label("【夏洛特(500)】 【美网(10)】", 7, [], hosts).startswith("【夏洛特年终(500)】")
    text = "【印第安维尔斯(650)】 【迈阿密(10)】"
    assert label(text, 7, [], hosts) == text


# ── last year's event in the finals week ────────────────────────────────────
def test_finals_week_replaces_the_finals_not_the_march_event(monkeypatch):
    import event_calendar

    monkeypatch.setattr(
        event_calendar, "load_or_fetch_calendar", lambda *_a, **_k: _calendar(IW_2026, TURIN_2026)
    )
    event = {"week_start_date": pd.Timestamp("2027-11-08"), "event_year": 2027, "city": "夏洛特"}
    assert write_config._resolve_removed_names("WS", event, "30808") == ["印第安维尔斯年终"]


# ── combined boards and their breakdown ─────────────────────────────────────
def _write_calendars(folder: Path, *rows):
    for season in {row[0] for row in rows}:
        _calendar(*[row for row in rows if row[0] == season]).to_json(
            folder / f"calendar_{season}.json", orient="table", force_ascii=False
        )


def test_breakdown_gets_the_finals_behind_each_board(tmp_path, monkeypatch):
    _write_calendars(tmp_path, IW_2026, TURIN_2026, CHARLOTTE, TURIN_2027)
    for name in ("WS_30808_2026", "MS_20605_2026"):
        path = tmp_path / "event_scores" / f"{name}.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text('{"completed": true, "rows": [{}]}')
    old = YearEndResult(
        wta_half={"1": 150}, atp_half={"1": 75}, names={"1": "甲"}, participated={"1"}, locked=True
    )
    monkeypatch.setattr(year_end, "load_year_end", lambda *_a: old)
    year_end.season_year_end(2026, lambda _r: [("1", 9000, "甲")], tmp_path)

    asked = []
    new = YearEndResult(wta_half={"1": 500}, names={"1": "甲"}, participated={"1"})
    monkeypatch.setattr(year_end, "load_year_end", lambda *args: asked.append(args) or new)
    race, roster = year_end.season_year_end(2027, lambda _r: [], tmp_path)
    assert asked == [(2027, {"WTA": "30808", "ATP": "20605"})]
    live = year_end.rolling_year_end(2027, race, roster, tmp_path, pd.Timestamp("2027-11-10"))
    # WTA finals week: the new WTA final counts, last year's 都灵 still does.
    assert (live.wta_half, live.atp_half) == ({"1": 500}, {"1": 75})
    assert (live.events["WTA"]["name"], live.events["WTA"]["year"]) == ("夏洛特", 2027)
    assert live.events["WTA"]["expires_month"] == "2028.11"
    assert (live.events["ATP"]["name"], live.events["ATP"]["year"]) == ("都灵", 2026)
    assert race.events["ATP"]["year"] == 2027

    script = breakdown_boot_script("a.js", "b.js", live.events)
    cfg = json.JSONDecoder().raw_decode(script.split("window.__BREAKDOWN__ = ", 1)[1])[0]
    assert cfg["finals"]["WTA"]["expires"] == live.events["WTA"]["expires"]


def test_finals_with_missing_results_are_not_saved(tmp_path, monkeypatch):
    _write_calendars(tmp_path, IW_2026, TURIN_2026)
    monkeypatch.setattr(year_end, "_finals_closed", lambda *_a: True)
    result = YearEndResult(
        wta_half={"1": 150}, atp_half={"1": 75}, atp_status={"1": "未完赛"},
        names={"1": "甲"}, participated={"1"}, locked=True,
    )
    monkeypatch.setattr(year_end, "load_year_end", lambda *_a: result)
    year_end.season_year_end(2026, lambda _r: [("1", 9000, "甲")], tmp_path)
    assert not (tmp_path / "year_end").exists()
    result.atp_status = {"1": "存活"}
    year_end.season_year_end(2026, lambda _r: [("1", 9000, "甲")], tmp_path)
    assert (tmp_path / "year_end" / "2026.json").exists()


def test_saved_2026_finals_keep_their_dates():
    data = Path(__file__).resolve().parents[1] / "data"
    result, field = year_end._read(2026, data)
    assert len(field) == 8
    assert {t: (e["event_id"], e["expires"]) for t, e in result.events.items()} == {
        "WTA": ("30808", "2027-11-22"), "ATP": ("20605", "2027-11-29"),
    }


def test_breakdown_reads_every_cached_season(tmp_path):
    _write_calendars(
        tmp_path, TURIN_2026, (2028, "MS", "布里斯班", "20339", "2028-01-03", "ATP250")
    )
    assert user_breakdown._calendar_years(tmp_path) == [2026, 2028]
    assert set(user_breakdown._load_calendars([2026, 2028], tmp_path)["city"]) == {"都灵", "布里斯班"}


# ── tournament dates ────────────────────────────────────────────────────────
def test_missing_dates_are_added_and_known_ones_kept(tmp_path, monkeypatch):
    path = tmp_path / "tournament_dates.json"
    known = {"start": "2026-11-08", "end": "2026-11-15", "city": "印第安维尔斯"}
    path.write_text(json.dumps({"source": "x", "events": {"2026:30808": known}}))
    rows = {
        "atp": [
            {"event_id": "20605", "event_year": 2026, "week_start_date": "2026-11-16", "city": "都灵"},
            {"event_id": "20336", "event_year": 2027, "week_start_date": "2027-01-04", "city": "香港"},
            {"event_id": "20001", "event_year": 2023, "week_start_date": "2023-05-01", "city": "旧"},
        ],
        "wta": [
            {"event_id": "30808", "event_year": 2026, "week_start_date": "2026-11-09", "city": "x"},
            {"event_id": "31074", "event_year": 2026, "week_start_date": "2026-11-02", "city": "香港"},
        ],
    }
    shown = {"20605": ("2026-11-15", "2026-11-22"), "31074": None}
    monkeypatch.setattr(player_stats, "TOUR_DATES_PATH", path)
    monkeypatch.setattr(player_stats, "_load_calendar_rows", rows.get)
    monkeypatch.setattr(player_stats, "beijing_now", lambda: datetime(2026, 12, 22))
    # KeyError for any event that should not be asked about.
    monkeypatch.setattr(player_stats, "fetch_draw_dates", lambda eid, _year: shown[eid])
    assert player_stats.update_tour_dates() == 1
    events = json.loads(path.read_text())["events"]
    assert events == {
        "2026:30808": known,
        "2026:20605": {"start": "2026-11-15", "end": "2026-11-22", "city": "都灵"},
    }


def test_draw_header_gives_the_first_range(monkeypatch):
    html = "<div>2026-09-30 ~ 2026-10-06</div><div>2026-09-30 ~ 2026-10-11</div>"
    reply = SimpleNamespace(text=html, raise_for_status=lambda: None)
    monkeypatch.setattr(draw_status.requests, "get", lambda *_a, **_k: reply)
    assert draw_status.fetch_draw_dates("20747", 2026) == ("2026-09-30", "2026-10-06")
    reply.text = "<div>soon</div>"
    assert draw_status.fetch_draw_dates("20747", 2026) is None
