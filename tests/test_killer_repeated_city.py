"""2026 WTA: the March 1000 and the finals are both 印第安维尔斯 on 杀手榜 / 克星榜."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import h2h  # noqa: E402

CITY = "印第安维尔斯"
MARCH, FINALS = "2026-03-02", "2026-11-09"


def _boards(tmp_path, monkeypatch):
    calendar = pd.DataFrame(
        [
            (2026, "WS", CITY, "WTA1000", "1", MARCH),
            (2026, "WS", CITY, "年终总决赛", "2", FINALS),
        ],
        columns=["year", "tour", "city", "type", "event_id", "week_start_date"],
    )
    calendar.to_json(tmp_path / "calendar_2026.json", orient="table", force_ascii=False)
    picks = pd.DataFrame(
        [
            (1, "用户A", "球员甲", "WS", CITY, 1, 2026, MARCH, "L"),
            (2, "用户B", "球员甲", "WS", CITY, 1, 2026, MARCH, "L"),
            (3, "用户C", "球员乙", "WS", CITY, 1, 2026, MARCH, "W"),
            (1, "用户A", "球员甲", "WS", CITY, 1, 2026, FINALS, "L"),
        ],
        columns=h2h.H2H_COLS,
    )
    picks.to_csv(tmp_path / "h2h.csv", index=False)
    monkeypatch.setattr(
        h2h, "load_draw_matches", lambda *_: [{"winner": "球员乙", "loser": "球员甲"}]
    )
    return h2h.prepare_killer_boards(str(tmp_path / "h2h.csv"), str(tmp_path))


def test_march_event_counts_and_finals_do_not(tmp_path, monkeypatch):
    wta = _boards(tmp_path, monkeypatch)["WTA"]
    assert wta["events"] == [(2026, CITY, "1000", "1")]
    loser, winner = wta["players"].index("球员甲"), wta["players"].index("球员乙")
    assert [(r[0], r[3], r[4]) for r in wta["records"]] == [(loser, winner, 2)]
    assert sorted(wta["picks"]) == sorted([[loser, 2026, "1000", 2], [winner, 2026, "1000", 1]])
    assert wta["wins"] == [[winner, 2026, "1000", 1]]
