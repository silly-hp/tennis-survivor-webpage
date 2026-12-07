"""Homepage entry points to the 2026 annual report."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from site_html.index import WRAPPED_HREF, _nav_cards, _this_week_html  # noqa: E402

LIVE = {"tours": {"ATP": {"this": SimpleNamespace(city="布里斯班", empty_label="")}}}


def test_off_week_shows_hero_and_match_week_shows_banner():
    off = _this_week_html({"tours": {}}, None, None, promo=True)
    live = _this_week_html(LIVE, None, None, promo=True)
    assert "wr-hero" in off and "wrBanner" not in off
    assert "wrBanner" in live and "wr-hero" not in live


def test_after_promotion_the_homepage_is_back_to_normal():
    assert "off-week" in _this_week_html({"tours": {}}, None, None)
    assert "wrBanner" not in _this_week_html(LIVE, None, None)


def test_top_entry_is_the_only_one_and_points_to_an_existing_page():
    for cards in _nav_cards(2027).values():
        assert all(card.get("href") != WRAPPED_HREF for card in cards)
    assert (ROOT / WRAPPED_HREF).exists()
