"""The site moves from one season to the next without manual edits."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import h2h  # noqa: E402
import home_weeks  # noqa: E402
import main  # noqa: E402
import parser as site_parser  # noqa: E402
import write_config  # noqa: E402
import year_end  # noqa: E402
from combined_finals import YearEndResult  # noqa: E402
from season import resolve_season, season_day  # noqa: E402
from site_html import assets, killer  # noqa: E402


def _calendar(*rows):
    cols = ["year", "tour", "city", "event_id", "week_start_date", "page_type", "type"]
    frame = pd.DataFrame(rows, columns=cols)
    frame["event_year"] = frame["year"]
    frame["event_tour"] = frame["tour"]
    frame["week_start_date"] = pd.to_datetime(frame["week_start_date"])
    return frame


TURIN = (2026, "MS", "都灵", "20605", "2026-11-16", "score", "年终总决赛")
IW_FINALS = (2026, "WS", "印第安维尔斯", "30808", "2026-11-09", "score", "年终总决赛")
HK = (2027, "MS", "香港", "20336", "2027-01-04", "my", "ATP250")
BRISBANE = (2027, "WS", "布里斯班", "30800", "2027-01-04", "my", "WTA500")
EMPTY = pd.DataFrame()


# ── season switch ────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "today, calendar, expected",
    [
        ("2026-12-28", EMPTY, 2026),
        ("2027-01-01", EMPTY, 2026),  # no calendar: January 1 alone changes nothing
        ("2027-01-02", _calendar(HK), 2027),  # open for picks before its Monday
        ("2027-01-03", _calendar((*HK[:5], "detail", HK[6])), 2026),
        ("2027-01-04", _calendar((*HK[:5], "detail", HK[6])), 2027),
        ("2026-12-28", _calendar((*HK[:4], "2026-12-28", "my", HK[6])), 2027),
    ],
)
def test_season_changes_with_the_first_event(today, calendar, expected):
    assert resolve_season(2026, today, lambda _year: calendar) == expected


def test_next_calendar_is_not_requested_mid_season_and_errors_keep_the_season():
    def fail(_year):
        raise RuntimeError("down")

    assert resolve_season(2026, "2026-07-01", lambda _y: pytest.fail("requested")) == 2026
    assert resolve_season(2026, "2027-01-05", fail) == 2026


def test_first_event_is_current_once_open_before_its_monday():
    week = home_weeks.resolve_tour_week(_calendar(HK), "MS", pd.Timestamp("2027-01-01"))
    assert [e["city"] for e in week["current_events"]] == ["香港"]


# ── event config ─────────────────────────────────────────────────────────────
@pytest.fixture
def config(tmp_path, monkeypatch):
    path = tmp_path / "config.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "year": 2026,
                "atp": {"event": "20605", "name": "都灵", "week_start_date": "2026-11-16",
                        "bye_rate": 0.0, "removed_tournament_name": None},
                "wta": {"event": "30808", "name": "印第安维尔斯", "week_start_date": "2026-11-09",
                        "bye_rate": 0.0, "removed_tournament_name": "利雅得"},
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    calendars = {2026: _calendar(TURIN, IW_FINALS), 2027: EMPTY}
    board = {"monday": "2026-11-23"}

    def run(day):
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls.fromisoformat(f"{day}T10:00:00")

            today = now

        monkeypatch.setattr(main, "datetime", Clock)
        monkeypatch.setattr(home_weeks, "datetime", Clock)
        error = None
        try:
            main.refresh_event_config()
        except RuntimeError as err:
            error = err
        return yaml.safe_load(path.read_text(encoding="utf-8")), error

    monkeypatch.setattr(main, "CONFIG_PATH", str(path))
    monkeypatch.setattr(
        main, "fetch_survivor_calendar_event_df", lambda y, language="zh": (calendars[y], {})
    )
    monkeypatch.setattr(
        main, "fetch_table", lambda **_: (pd.DataFrame({"monday": [board["monday"]]}), 1)
    )
    monkeypatch.setattr(write_config, "_resolve_removed_names", lambda *_: ["去年同周"])
    monkeypatch.setattr(write_config, "get_coordinates", lambda _city: None)
    monkeypatch.setattr(write_config, "get_draw_info", lambda *_: {"bye_rate": 0.25})
    return SimpleNamespace(run=run, calendars=calendars, board=board)


def test_off_season_clears_both_events(config):
    cfg, error = config.run("2026-12-22")
    assert error is None and cfg["year"] == 2026
    assert cfg["atp"]["event"] is None and cfg["wta"]["event"] is None
    assert cfg["wta"]["removed_tournament_name"] is None  # last year's finals


def test_finished_event_stays_until_the_ranking_board_has_it(config):
    config.board["monday"] = "2026-11-16"
    cfg, _ = config.run("2026-11-23")
    assert cfg["atp"]["event"] == "20605"  # board still predates Turin's result
    assert cfg["wta"]["event"] is None


def test_one_idle_tour_does_not_block_the_other_in_the_new_season(config):
    config.calendars[2027] = _calendar(BRISBANE)
    cfg, error = config.run("2027-01-02")
    assert error is None and cfg["year"] == 2027
    assert cfg["atp"]["event"] is None
    assert (cfg["wta"]["event"], cfg["wta"]["week_start_date"]) == ("30800", "2027-01-04")


def test_failed_tour_never_keeps_last_seasons_event(config, monkeypatch):
    config.calendars[2027] = _calendar(HK, BRISBANE)
    real = main.find_ongoing_event

    def broken(calendar, tour):
        if tour == "ms":
            raise ValueError("bad page")
        return real(calendar, tour)

    monkeypatch.setattr(main, "find_ongoing_event", broken)
    cfg, error = config.run("2027-01-04")
    assert "atp" in str(error)
    assert cfg["atp"]["event"] is None and cfg["wta"]["event"] == "30800"


# ── late-December start ──────────────────────────────────────────────────────
def test_december_weeks_at_the_top_belong_to_the_year_before(monkeypatch):
    def row(mmdd, event):
        return (
            f'<div class="cSurvivorCalendarRow"><div class="cSurvivorDateColumn">{mmdd}</div>'
            f'<div class="cSurvivorMSColumn"><a href="https://www.live-tennis.cn/zh/survivor/'
            f'event/{event}/2025/MS/score">城市</a></div></div>'
        )

    page = "<html>" + row("12/30", "1") + row("01/06", "2") + row("11/10", "3") + "</html>"
    monkeypatch.setattr(
        site_parser,
        "_request_with_retry",
        lambda *_a, **_k: SimpleNamespace(text=page, raise_for_status=lambda: None),
    )
    frame, _ = site_parser.fetch_survivor_calendar_event_df(2025)
    assert [str(d.date()) for d in frame["week_start_date"]] == [
        "2024-12-30", "2025-01-06", "2025-11-10",
    ]
    assert season_day(2025, 12, 30) == date(2024, 12, 30)
    assert season_day(2025, 1, 1) == date(2025, 1, 1)


def test_replaced_event_is_looked_up_by_season(monkeypatch):
    import event_calendar

    asked = []
    monkeypatch.setattr(
        event_calendar, "load_or_fetch_calendar", lambda y, **_: asked.append(y) or EMPTY
    )
    event = {"week_start_date": pd.Timestamp("2026-12-28"), "event_year": 2027}
    write_config._resolve_removed_names("MS", event, "20336")
    assert asked == [2026]


# ── finals points ────────────────────────────────────────────────────────────
RESULT = YearEndResult(
    wta_half={"1": 500, "9": 300}, atp_half={"1": 75}, names={"1": "甲", "9": "乙"},
    participated={"1"}, locked=True,
)


def _finals_data(tmp_path, *calendars):
    for season, rows in calendars:
        _calendar(*rows).to_json(
            tmp_path / f"calendar_{season}.json", orient="table", force_ascii=False
        )
    scores = tmp_path / "event_scores"
    scores.mkdir()
    for name in ("MS_20605_2026", "WS_30808_2026"):
        (scores / f"{name}.json").write_text('{"completed": true, "rows": [{}]}')


def test_finals_are_saved_once_settled_then_read_back(tmp_path, monkeypatch):
    _finals_data(tmp_path, (2026, [TURIN, IW_FINALS]))
    monkeypatch.setattr(year_end, "load_year_end", lambda *_a: RESULT)
    _, roster = year_end.season_year_end(2026, lambda _r: [("1", 9000, "甲")], tmp_path)
    assert roster == {"1"}
    saved = json.loads((tmp_path / "year_end" / "2026.json").read_text(encoding="utf-8"))
    assert saved["field"]["1"]["WTA"] == 500 and "9" not in saved["field"]
    assert saved["events"]["WTA"]["expires"] == "2027-11-22"
    # The champion ranking has been reset since: the saved field still stands.
    monkeypatch.setattr(year_end, "load_year_end", lambda *_a: pytest.fail("refetched"))
    result, roster = year_end.season_year_end(2026, lambda _r: [], tmp_path)
    assert roster == {"1"} and result.atp_half == {"1": 75}


@pytest.mark.parametrize(
    "today, finals_2027, wta, atp",
    [
        ("2027-01-04", [], 500, 75),
        ("2027-11-07", [], 500, 75),
        ("2027-11-08", [], None, 75),  # 52 weeks after the WTA finals week
        ("2027-11-15", [], None, None),
        ("2027-11-01", [("WS", "30808", "2027-11-01")], None, 75),  # replaced early
    ],
)
def test_live_board_keeps_finals_for_52_weeks(tmp_path, monkeypatch, today, finals_2027, wta, atp):
    listed = [(2027, t, "x", i, w, "my", "年终总决赛") for t, i, w in finals_2027]
    _finals_data(tmp_path, (2026, [TURIN, IW_FINALS]), (2027, [HK, *listed]))
    monkeypatch.setattr(year_end, "load_year_end", lambda *_a: RESULT)
    year_end.season_year_end(2026, lambda _r: [("1", 9000, "甲")], tmp_path)
    monkeypatch.setattr(year_end, "load_year_end", lambda *_a: YearEndResult())

    current, roster = year_end.season_year_end(2027, lambda _r: [], tmp_path)
    assert roster is None and not current.wta_half  # champion board starts clean
    out = year_end.rolling_year_end(2027, current, roster, tmp_path, pd.Timestamp(today))
    assert (out.wta_half.get("1"), out.atp_half.get("1")) == (wta, atp)
    assert "9" not in out.wta_half


# ── killer / nemesis boards ──────────────────────────────────────────────────
def test_new_season_boards_have_details_and_link_the_old_season(tmp_path, monkeypatch):
    madrid = [(y, "MS", "马德里", "20", f"{y}-04-27", "score", "ATP1000") for y in (2026, 2027)]
    for row in madrid:
        _calendar(row).to_json(
            tmp_path / f"calendar_{row[0]}.json", orient="table", force_ascii=False
        )
    picks = [
        (1, "用户A", "球员甲", "MS", "马德里", 1, row[0], row[4], "L") for row in madrid
    ]
    pd.DataFrame(picks, columns=h2h.H2H_COLS).to_csv(tmp_path / "h2h.csv", index=False)
    monkeypatch.setattr(
        h2h, "load_draw_matches", lambda *_: [{"winner": "球员乙", "loser": "球员甲"}]
    )
    boards = h2h.prepare_killer_boards(str(tmp_path / "h2h.csv"), str(tmp_path))
    atp = boards["ATP"]
    assert (2027, "马德里", "1000", "20") in atp["events"]
    assert all(r[3] >= 0 for r in atp["records"])
    assert sorted(p[1] for p in atp["picks"]) == [2026, 2027]

    monkeypatch.setattr(assets, "_ASSETS_DIR", tmp_path / "assets")
    monkeypatch.setattr(killer, "write_data_js", lambda name, *_a, **_k: (f"data/gen/{name}", ""))
    (tmp_path / "2026atpkiller.html").write_text("old")
    paths = killer.render_killer_pages(boards, season=2027, updated="x", out_dir=tmp_path)
    assert len(paths) == 18  # 2 boards × 3 tours × (2027, 2026, all time)
    page = (tmp_path / "2027atpkiller.html").read_text(encoding="utf-8")
    assert 'href="2026atpkiller.html"' in page and 'href="atpkiller.html"' in page
    assert '"season":2026' in (tmp_path / "2026atpkiller.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("workflow", ["update-daily.yml", "update-live.yml"])
def test_every_season_board_is_published(tmp_path, workflow):
    steps = yaml.safe_load((ROOT / ".github/workflows" / workflow).read_text("utf-8"))
    script = steps["jobs"]["update"]["steps"][-1]["run"]
    listing = script[script.index("paths=(") : script.index("existing=()")]
    names = [
        killer.killer_page_name(year, tour, board)
        for year in ("2026", "2027", "")
        for tour in ("ATP", "WTA", "ALL")
        for board in ("killer", "nemesis")
    ]
    for name in names:
        (tmp_path / name).touch()
    out = subprocess.run(
        ["bash", "-c", f'year=2027\n{listing}\nprintf "%s\\n" "${{paths[@]}}"'],
        cwd=tmp_path, capture_output=True, text=True, check=True,
    ).stdout.split()
    assert set(names) <= set(out)
