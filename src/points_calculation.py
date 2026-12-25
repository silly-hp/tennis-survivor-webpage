from __future__ import annotations

import re
from typing import Literal

import pandas as pd

# ── Constants ──────────────────────────────────────────────────────────────
TourType = Literal["WTA", "ATP"]
GRAND_SLAMS = {"澳网", "法网", "温网", "美网"}
WTA1000_COMBINED = {
    "印第安维尔斯",
    "迈阿密",
    "马德里",
    "罗马",
    "蒙特利尔",
    "多伦多",
    "辛辛那提",
    "北京",
}
WTA1000_NON_COMBINED = {"多哈", "迪拜", "武汉"}
# Points key of the year-end finals: these host cities stand for the finals on
# their own; any other host gets the suffix, as in 印第安维尔斯年终 (the 2026 WTA
# finals), so a regular event in the same city keeps its own key.
FINALS_ONLY_CITIES = {"WTA": frozenset({"利雅得"}), "ATP": frozenset({"都灵"})}
FINALS_SUFFIX = "年终"

ATP_MANDATORY = {
    "印第安维尔斯",
    "迈阿密",
    "马德里",
    "罗马",
    "蒙特利尔",
    "多伦多",
    "辛辛那提",
    "上海",
    "巴黎",
}
# Olympics score on top of the 18, same as the year-end final.
OLYMPICS = {"奥运会"}

WTA_SPECIALS = GRAND_SLAMS | WTA1000_COMBINED | WTA1000_NON_COMBINED
ATP_SPECIALS = GRAND_SLAMS | ATP_MANDATORY

MAX_TOURNAMENTS = 18
MIN_COMBINED = 6
MIN_NON_COMBINED = 1
MIN_MANDATORY = 5  # ATP


def is_finals_name(name: object, tour: str | None = None) -> bool:
    """True when a points key is a year-end final; no ``tour`` = either one."""
    text = str(name or "").strip()
    if len(text) > len(FINALS_SUFFIX) and text.endswith(FINALS_SUFFIX):
        return True
    if tour is None:
        return any(text in cities for cities in FINALS_ONLY_CITIES.values())
    return text in FINALS_ONLY_CITIES["ATP" if tour.upper() in {"ATP", "MS"} else "WTA"]


def _split_zeros_nonzeros(values: list[int]) -> tuple[list[int], list[int]]:
    """Split a list into zero and non-zero (descending) sub-lists."""
    zeros = [v for v in values if v == 0]
    nonzeros = sorted([v for v in values if v > 0], reverse=True)
    return zeros, nonzeros


def _mandatory_slots(values: list[int], min_slots: int) -> tuple[list[int], list[int]]:
    """
    Given attended scores and a minimum slot count:
        - 0s are always mandatory first.
        - Remaining slots (up to min_slots) filled by highest non-zero scores.
        - Scores beyond min_slots go to the optional pool.
    Returns (mandatory, optional).
    """

    zeros, nonzeros = _split_zeros_nonzeros(values)
    remaining = max(0, min_slots - len(zeros))
    mandatory = zeros + nonzeros[:remaining]
    optional = nonzeros[remaining:]
    return mandatory, optional


def _mandatory_slots_with_names(
    tournament_scores: dict[str, int], min_slots: int
) -> tuple[dict[str, int], dict[str, int]]:
    """
    Named variant of _mandatory_slots.

    Returns:
        (mandatory_dict, optional_dict)
    """
    zeros = sorted(
        [(name, pts) for name, pts in tournament_scores.items() if pts == 0],
        key=lambda x: x[0],
    )
    nonzeros = sorted(
        [(name, pts) for name, pts in tournament_scores.items() if pts > 0],
        key=lambda x: (-x[1], x[0]),
    )

    remaining = max(0, min_slots - len(zeros))
    mandatory = zeros + nonzeros[:remaining]
    optional = nonzeros[remaining:]

    return dict(mandatory), dict(optional)


def parse_events(s: str) -> dict[str, int]:
    """Parse details string into {tournament: points}.

    Supports both formats:
    - 【赛事(分数)】 -> points=int(分数)
    - 【赛事】 -> points=0
    """
    # normalize non-string inputs (NaN/None/etc.)
    if not isinstance(s, str):
        if pd.isna(s):
            s = ""
        else:
            s = str(s)

    # Step 1: tokenize by each full bracket block first, to avoid cross-token capture
    # such as: 【印第安维尔斯】 【罗马(390)】 being merged incorrectly.
    block_pattern = re.compile(r"【([^】]*)】")
    # Step 2: parse each token block as "event" or "event(points)"
    event_pattern = re.compile(r"^\s*(.*?)\s*(?:\((\d+)\))?\s*$")
    parsed: dict[str, int] = {}

    for block in block_pattern.findall(s or ""):
        m = event_pattern.match(block)
        if not m:
            continue
        event_raw, points_raw = m.groups()
        event = (event_raw or "").strip()
        if not event:
            continue
        points = int(points_raw) if points_raw else 0

        # Keep non-zero score if same event appears in mixed formats.
        if event in parsed:
            parsed[event] = max(parsed[event], points)
        else:
            parsed[event] = points

    return parsed


def _calculate_points_wta(tournament_scores: dict):
    """
    Calculate WTA ranking points based on tournament results.

    Args:
        tournament_scores: dict where key is tournament name and value is points earned.
                        A value of 0 means the player attended but earned 0 points
                        (mandatory 0 — counts as a used slot).
                        Absent keys mean the player did not attend.

    Returns:
        dict with total points and a detailed breakdown
    """
    # Step 1: Year-end Final (bonus on top of 18, never part of the 18)
    year_end_results = {
        k: v for k, v in tournament_scores.items() if is_finals_name(k, "WTA")
    }
    year_end_points = sum(year_end_results.values())
    olympic_results = {
        k: v for k, v in tournament_scores.items() if k in OLYMPICS
    }
    olympic_points = sum(olympic_results.values())

    # Step 2: Grand Slams (only count attended ones; absent = no slot used)
    grand_slam_results = {
        k: v for k, v in tournament_scores.items() if k in GRAND_SLAMS
    }
    grand_slam_points = sum(grand_slam_results.values())
    slam_count = len(grand_slam_results)

    # Step 3: WTA-1000 Combined
    # Rules:
    #   0-point entries are mandatory and consume a slot first.
    #   After placing all 0s, fill remaining mandatory slots with the
    #     highest non-zero scores (up to MIN_COMBINED total slots).
    #   Attended tournaments beyond MIN_COMBINED flow to the optional pool.
    combined_results = {
        k: v for k, v in tournament_scores.items() if k in WTA1000_COMBINED
    }
    mandatory_combined_named, opt_c_named = _mandatory_slots_with_names(
        combined_results, MIN_COMBINED
    )
    mandatory_count_combined = len(mandatory_combined_named)

    # Step 4: WTA-1000 Non-Combined
    # Same rule: 0-point entries are mandatory first, then top scores fill the rest.
    non_combined_results = {
        k: v for k, v in tournament_scores.items() if k in WTA1000_NON_COMBINED
    }
    mandatory_non_combined_named, opt_nc_named = _mandatory_slots_with_names(
        non_combined_results, MIN_NON_COMBINED
    )
    mandatory_count_non_combined = len(mandatory_non_combined_named)

    # Step 5: Fill remaining slots with best from optional pool
    # Optional pool = leftover WTA1000 scores + all genuinely "other" tournaments
    mandatory_slots_used = (
        slam_count + mandatory_count_combined + mandatory_count_non_combined
    )
    remaining_slots = MAX_TOURNAMENTS - mandatory_slots_used

    optional_pool: list[tuple[str, int]] = list(opt_c_named.items()) + list(
        opt_nc_named.items()
    )
    for name, pts in tournament_scores.items():
        if (
            name not in WTA_SPECIALS
            and name not in OLYMPICS
            and not is_finals_name(name, "WTA")
        ):
            optional_pool.append((name, pts))
    optional_pool.sort(key=lambda x: (-x[1], x[0]))
    best_others_named = dict(optional_pool[:remaining_slots])

    # Step 6: Total
    total = (
        year_end_points
        + olympic_points
        + grand_slam_points
        + sum(mandatory_combined_named.values())
        + sum(mandatory_non_combined_named.values())
        + sum(best_others_named.values())
    )

    counted_tournaments = {
        **year_end_results,
        **olympic_results,
        **grand_slam_results,
        **mandatory_combined_named,
        **mandatory_non_combined_named,
        **best_others_named,
    }

    return {
        "tour": "WTA",
        "total_points": total,
        "counted_tournaments": dict(
            sorted(counted_tournaments.items(), key=lambda x: (-x[1], x[0]))
        ),
        "breakdown": {
            "year_end_final": {
                "tournaments": year_end_results,
                "points": year_end_points,
            },
            "grand_slams": {
                "tournaments": grand_slam_results,
                "points": grand_slam_points,
                "slots_used": slam_count,
            },
            "wta1000_combined": {
                "tournaments": dict(
                    sorted(combined_results.items(), key=lambda x: x[1], reverse=True)
                ),
                "counted_tournaments": mandatory_combined_named,
                "slots_used": mandatory_count_combined,
                "points": sum(mandatory_combined_named.values()),
            },
            "wta1000_non_combined": {
                "tournaments": dict(
                    sorted(
                        non_combined_results.items(), key=lambda x: x[1], reverse=True
                    )
                ),
                "counted_tournaments": mandatory_non_combined_named,
                "slots_used": mandatory_count_non_combined,
                "points": sum(mandatory_non_combined_named.values()),
            },
            "others": {
                "slots_available": remaining_slots,
                "tournaments_counted": best_others_named,
                "points_counted": list(best_others_named.values()),
                "points": sum(best_others_named.values()),
            },
        },
    }


def _calculate_points_atp(tournament_scores: dict):
    """
    Calculate ATP ranking points.

    tournament_scores: key = tournament name, value = points earned.
        A value of 0 means attended with 0 points (mandatory 0, uses a slot).
        Absent key means did not attend (no slot used).
    """
    # Step 1: Year-end Final (bonus, not part of the 18)
    year_end_results = {
        k: v for k, v in tournament_scores.items() if is_finals_name(k, "ATP")
    }
    year_end_points = sum(year_end_results.values())
    olympic_results = {
        k: v for k, v in tournament_scores.items() if k in OLYMPICS
    }
    olympic_points = sum(olympic_results.values())

    # Step 2: Grand Slams
    grand_slam_results = {
        k: v for k, v in tournament_scores.items() if k in GRAND_SLAMS
    }
    grand_slam_points = sum(grand_slam_results.values())
    slam_count = len(grand_slam_results)

    # Step 3: ATP Mandatory tournaments (must count at least 5; 0s are mandatory)
    mandatory_results = {
        k: v for k, v in tournament_scores.items() if k in ATP_MANDATORY
    }
    mandatory_atp_named, opt_mandatory_named = _mandatory_slots_with_names(
        mandatory_results, MIN_MANDATORY
    )
    mandatory_count_atp = len(mandatory_atp_named)

    # Step 4: Optional pool → fill remaining slots
    mandatory_slots_used = slam_count + mandatory_count_atp
    remaining_slots = MAX_TOURNAMENTS - mandatory_slots_used

    optional_pool: list[tuple[str, int]] = list(opt_mandatory_named.items())
    for name, pts in tournament_scores.items():
        if (
            name not in ATP_SPECIALS
            and name not in OLYMPICS
            and not is_finals_name(name, "ATP")
        ):
            optional_pool.append((name, pts))
    optional_pool.sort(key=lambda x: (-x[1], x[0]))
    best_others_named = dict(optional_pool[:remaining_slots])

    # Step 5: Total
    total = (
        year_end_points
        + olympic_points
        + grand_slam_points
        + sum(mandatory_atp_named.values())
        + sum(best_others_named.values())
    )
    counted_tournaments = {
        **year_end_results,
        **olympic_results,
        **grand_slam_results,
        **mandatory_atp_named,
        **best_others_named,
    }

    return {
        "tour": "ATP",
        "total_points": total,
        "counted_tournaments": dict(
            sorted(counted_tournaments.items(), key=lambda x: (-x[1], x[0]))
        ),
        "breakdown": {
            "year_end_final": {
                "tournaments": year_end_results,
                "points": year_end_points,
            },
            "grand_slams": {
                "tournaments": grand_slam_results,
                "points": grand_slam_points,
                "slots_used": slam_count,
            },
            "atp_mandatory": {
                "tournaments": {
                    k: v
                    for k, v in sorted(
                        mandatory_results.items(), key=lambda x: x[1], reverse=True
                    )
                },
                "counted_tournaments": mandatory_atp_named,
                "slots_used": mandatory_count_atp,
                "points": sum(mandatory_atp_named.values()),
            },
            "others": {
                "slots_available": remaining_slots,
                "tournaments_counted": best_others_named,
                "points_counted": list(best_others_named.values()),
                "points": sum(best_others_named.values()),
            },
        },
    }


def print_breakdown(result: dict):
    """Pretty-print the ranking calculation breakdown for both WTA and ATP."""
    tour = result["tour"]
    b = result["breakdown"]

    print("=" * 50)
    print(f"  {tour} TOTAL POINTS: {result['total_points']}")
    print("=" * 50)

    # Year-end Final
    yef = b["year_end_final"]
    print(f"\nYear-End Final: {yef['points']} pts")
    for name, pts in yef["tournaments"].items():
        print(f"  {name}: {pts}")

    # Grand Slams
    gs = b["grand_slams"]
    print(f"\nGrand Slams ({gs['slots_used']} attended): {gs['points']} pts")
    for name, pts in gs["tournaments"].items():
        print(f"  {name}: {pts}")

    # Tour-specific mandatory section(s)
    if tour == "WTA":
        c = b["wta1000_combined"]
        print(f"\nWTA-1000 Combined ({c['slots_used']} slots used): {c['points']} pts")
        for name, pts in c["tournaments"].items():
            print(f"  {name}: {pts}")

        nc = b["wta1000_non_combined"]
        print(
            f"\nWTA-1000 Non-Combined ({nc['slots_used']} slots used): {nc['points']} pts"
        )
        for name, pts in nc["tournaments"].items():
            print(f"  {name}: {pts}")

    elif tour == "ATP":
        am = b["atp_mandatory"]
        print(f"\nATP Mandatory ({am['slots_used']} slots used): {am['points']} pts")
        for name, pts in am["tournaments"].items():
            print(f"  {name}: {pts}")

    # Others
    oth = b["others"]
    print(f"\nOthers ({oth['slots_available']} slots): {oth['points']} pts")
    print(f"  Points counted: {oth['points_counted']}")

    print("=" * 50)


def _bonus_event(name: str) -> bool:
    """Slams, the year-end final, and the Olympics always count."""
    return (
        name in GRAND_SLAMS
        or is_finals_name(name)
        or name in OLYMPICS
    )


def _mandatory_has_room(name: str, tour: str, scores: dict) -> bool:
    """True when this event still has an open mandatory slot."""
    tour_upper = str(tour).upper()
    if tour_upper == "WTA" and name in WTA1000_COMBINED:
        attended = sum(1 for key in scores if key in WTA1000_COMBINED)
        return attended < MIN_COMBINED
    if tour_upper == "WTA" and name in WTA1000_NON_COMBINED:
        attended = sum(1 for key in scores if key in WTA1000_NON_COMBINED)
        return attended < MIN_NON_COMBINED
    if tour_upper == "ATP" and name in ATP_MANDATORY:
        attended = sum(1 for key in scores if key in ATP_MANDATORY)
        return attended < MIN_MANDATORY
    return False


def entry_floor(
    tournament_scores: dict | None,
    tour: str,
    event_name: str | None,
) -> int:
    """Lowest counted score this event can replace.

    Computed without this event's own points. An open slot, a slam, the
    year-end final, and the Olympics are 0. A 1000 whose mandatory quota is
    already full competes with the other counted events; a mandatory 0 from
    another event is not a score it can replace.
    """
    name = str(event_name or "").strip()
    scores = dict(tournament_scores or {})
    if name:
        scores.pop(name, None)
    if not name or _bonus_event(name):
        return 0
    if _mandatory_has_room(name, tour, scores):
        return 0
    others = calculate_points(scores, tour=tour)["breakdown"]["others"]
    counted = others.get("tournaments_counted") or {}
    slots = int(others.get("slots_available") or 0)
    if slots <= 0 or len(counted) < slots or not counted:
        return 0
    return int(min(counted.values()))


def calculate_points(
    detailed_dict: dict[str, int],
    debugging: bool = False,
    tour: TourType = "WTA",
):
    tour_upper = str(tour).upper()
    if tour_upper == "WTA":
        results = _calculate_points_wta(detailed_dict)
    if tour_upper == "ATP":
        results = _calculate_points_atp(detailed_dict)
    if debugging:
        print_breakdown(results)
    return results
