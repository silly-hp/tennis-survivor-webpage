"""2026 WTA finals share a city name with the March 1000 in the rank details."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from parser import label_wta_finals  # noqa: E402
from points_calculation import calculate_points, parse_events  # noqa: E402

ENTRANTS = {"32322"}
# Trimmed from a real details string: finals first, March 1000 later.
DETAILS = "【印第安维尔斯(150)】 【美网(1300)】 【印第安维尔斯(10)】"


def test_finals_and_march_event_stay_separate():
    scores = parse_events(label_wta_finals(DETAILS, 32322, ENTRANTS))
    assert scores == {"印第安维尔斯年终": 150, "美网": 1300, "印第安维尔斯": 10}


def test_adding_the_finals_again_does_not_double_count():
    scores = parse_events(label_wta_finals(DETAILS, 32322, ENTRANTS))
    scores["印第安维尔斯年终"] = 150  # what the live ranking does for this week
    assert calculate_points(scores, tour="WTA")["total_points"] == 1460


def test_non_entrant_keeps_march_event():
    text = "【印第安维尔斯(650)】 【迈阿密(10)】"
    assert label_wta_finals(text, 1, ENTRANTS) == text


def test_entrant_without_leading_city_is_unchanged():
    text = "【美网(1300)】 【印第安维尔斯(10)】"
    assert label_wta_finals(text, 32322, ENTRANTS) == text
