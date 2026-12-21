from __future__ import annotations

import json
import numpy as np
import os
import pandas as pd
import re
from datetime import datetime, timedelta
from event_calendar import load_draw_matches
from home_weeks import load_calendar_json
from logger import get_logger
from parser import fetch_survivor_calendar_event_df, fetch_table
from pathlib import Path
from site_html.types_meta import champion_type_label

try:
    from tqdm.auto import tqdm
except Exception:  # pragma: no cover
    tqdm = None

H2H_COLS = [
    "user_id",
    "username",
    "player",
    "tour",
    "tournament",
    "day",
    "season",
    "week_start_date",
    "result",
]

SEASONS = [2024, 2025, 2026]
logger = get_logger(__name__)


def build_h2h_records(
    event_df: pd.DataFrame,
    city: str,
    tour: str,
    week_start_date,
    season: int,
) -> pd.DataFrame:
    if event_df is None or event_df.empty:
        return pd.DataFrame(
            columns=[
                "user_id",
                "username",
                "player",
                "tour",
                "tournament",
                "day",
                "season",
                "week_start_date",
                "result",
            ]
        )

    df = event_df.copy()

    # keep only rows with non-empty players list
    # (assumes players is already list-like per row)
    df = df[
        df["players"].apply(lambda x: isinstance(x, (list, tuple)) and len(x) > 0)
    ].copy()
    if df.empty:
        return pd.DataFrame(
            columns=[
                "user_id",
                "username",
                "player",
                "tour",
                "tournament",
                "day",
                "season",
                "week_start_date",
                "result",
            ]
        )

    # stable source id per original row
    df = df.reset_index(drop=True)
    df["_src_id"] = df.index

    # explode players — assign day and total count BEFORE filtering byes
    out = df.explode("players", ignore_index=True).rename(columns={"players": "player"})
    out["day"] = out.groupby("_src_id").cumcount() + 1
    out["n_players"] = out.groupby("_src_id")["player"].transform("size")

    out = out[out["player"].astype(str).str.strip() != "轮空"].copy()
    if out.empty:
        return pd.DataFrame(columns=H2H_COLS)

    # is_last: this pick was the final pick in the original list
    out["is_last"] = out["day"].eq(out["n_players"])

    # result logic: status only controls the last pick
    out["result"] = pd.Series(pd.NA, index=out.index, dtype="object")
    out.loc[~out["is_last"], "result"] = "W"
    out.loc[out["is_last"] & out["status"].eq(2), "result"] = "W"
    out.loc[out["is_last"] & out["status"].eq(-2), "result"] = "L"

    # drop invalid last entries
    out = out.dropna(subset=["result"]).copy()
    # metadata
    out["tour"] = tour
    out["tournament"] = city
    out["week_start_date"] = week_start_date
    out["season"] = season

    # final columns
    out = out[
        [
            "user_id",
            "username",
            "player",
            "tour",
            "tournament",
            "day",
            "season",
            "week_start_date",
            "result",
        ]
    ].reset_index(drop=True)

    return out


def build_season_h2h(year: int):
    calendar, _ = fetch_survivor_calendar_event_df(year)

    all_parts = []
    failed_events = []
    total_events = len(calendar)

    logger.info(f"[H2H] Start building season={year}, events={total_events}")

    iterator = calendar.iterrows()
    if tqdm is not None:
        iterator = tqdm(
            iterator,
            total=total_events,
            desc=f"H2H {year}",
            unit="event",
        )

    success_cnt = 0
    skipped_cnt = 0

    for idx, row in iterator:
        event_id = row["event_id"]
        city = row["city"]
        week = row["week_start_date"]
        tour = row["tour"]  # "MS" or "WS"
        season = row["year"]  # or use `year`

        try:
            event_df, _ = fetch_table(
                option="score",
                page_size=1000,
                event_id=event_id,
                year=season,
                tour=tour,
            )

            h2h_event = build_h2h_records(
                event_df=event_df,
                city=city,
                tour=tour,
                week_start_date=week,
                season=season,
            )

            if h2h_event.empty:
                skipped_cnt += 1
                logger.info(
                    f"[H2H] Empty event skipped: year={season} tour={tour} city={city} event_id={event_id}"
                )
                continue

            all_parts.append(h2h_event)
            success_cnt += 1

            if (idx + 1) % 10 == 0:
                logger.info(
                    f"[H2H] Progress {idx + 1}/{total_events} | success={success_cnt} skipped={skipped_cnt} failed={len(failed_events)}"
                )

        except Exception as e:
            failed_events.append(
                {
                    "event_id": event_id,
                    "tour": tour,
                    "city": city,
                    "error": str(e),
                }
            )
            logger.exception(
                f"[H2H] Failed event: year={season} tour={tour} city={city} event_id={event_id}"
            )
            continue

    h2h_all = (
        pd.concat(all_parts, ignore_index=True)
        if all_parts
        else pd.DataFrame(columns=H2H_COLS)
    )

    logger.info(
        f"[H2H] Done season={year} | events={total_events} success={success_cnt} skipped={skipped_cnt} failed={len(failed_events)} rows={len(h2h_all)}"
    )

    return h2h_all, pd.DataFrame(failed_events)


def build_h2h_for_target_day(
    event_df: pd.DataFrame,
    city: str,
    tour: str,
    week_start_date,
    season: int,
    target_day: int,
) -> pd.DataFrame:
    """
    Build records only for one explicit target_day from one event_df.
    """
    if target_day < 1 or event_df.empty:
        return pd.DataFrame(columns=H2H_COLS)

    df = event_df.copy()
    df["n_players"] = df["players"].str.len()

    # only rows that have at least target_day picks
    df = df[df["n_players"] >= target_day].copy()
    if df.empty:
        return pd.DataFrame(columns=H2H_COLS)

    # player at target_day (1-based day)
    df["player"] = df["players"].str[target_day - 1]
    df = df[df["player"].astype(str).str.strip() != "轮空"].copy()
    if df.empty:
        return pd.DataFrame(columns=H2H_COLS)

    # result rule
    before_last = target_day < df["n_players"]
    at_last = target_day == df["n_players"]

    df["result"] = pd.Series(pd.NA, index=df.index, dtype="object")
    df.loc[before_last, "result"] = "W"
    df.loc[at_last & (df["status"] == 2), "result"] = "W"
    df.loc[at_last & (df["status"] == -2), "result"] = "L"

    # invalid last status dropped
    df = df.dropna(subset=["result"]).copy()
    if df.empty:
        return pd.DataFrame(columns=H2H_COLS)

    df["tournament"] = city
    df["tour"] = tour
    df["day"] = target_day
    df["season"] = season
    df["week_start_date"] = week_start_date

    return df[H2H_COLS].reset_index(drop=True)


def build_h2h_for_single_day(
    event_df: pd.DataFrame,
    city: str,
    tour: str,
    week_start_date,
    season: int,
    current_day: int,
) -> pd.DataFrame:
    """
    Compatibility helper: build rows for target_day = current_day - 1.
    """
    target_day = current_day - 1
    return build_h2h_for_target_day(
        event_df=event_df,
        city=city,
        tour=tour,
        week_start_date=week_start_date,
        season=season,
        target_day=target_day,
    )


def update_h2h_csv_for_partition(
    csv_path: str,
    event_df: pd.DataFrame,
    city: str,
    tour: str,
    week_start_date,
    season: int,
    target_day: int,
    save: bool = True,
) -> pd.DataFrame:
    """
    Replace partition (season, week_start_date, tournament, day=target_day)
    with newly computed rows, then save.
    """
    if target_day < 1:
        raise ValueError("target_day must be >= 1")

    new_rows = build_h2h_for_target_day(
        event_df=event_df,
        city=city,
        tour=tour,
        week_start_date=week_start_date,
        season=season,
        target_day=target_day,
    )

    if os.path.exists(csv_path):
        hist = pd.read_csv(csv_path)
    else:
        hist = pd.DataFrame(columns=H2H_COLS)

    for c in H2H_COLS:
        if c not in hist.columns:
            hist[c] = pd.Series(dtype="object")

    before_rows = len(hist)

    # remove old rows for same event/day partition
    mask = (
        (hist["season"] == season)
        & (hist["week_start_date"].astype(str) == str(week_start_date))
        & (hist["tour"] == tour)
        & (hist["tournament"] == city)
        & (hist["day"] == target_day)
    )
    partition_before = int(mask.sum())
    hist = hist.loc[~mask, H2H_COLS]

    updated = pd.concat([hist, new_rows], ignore_index=True)

    # safety dedup
    updated = updated.drop_duplicates(
        subset=[
            "user_id",
            "season",
            "week_start_date",
            "tour",
            "tournament",
            "day",
        ],
        keep="last",
    ).reset_index(drop=True)

    logger.info(
        "[H2H] Upsert partition season=%s tour=%s week=%s tournament=%s day=%s | removed=%s added=%s total_before=%s total_after=%s",
        season,
        tour,
        week_start_date,
        city,
        target_day,
        partition_before,
        len(new_rows),
        before_rows,
        len(updated),
    )

    if save:
        updated.to_csv(csv_path, index=False)

    return updated


def update_h2h_csv_for_new_day(
    csv_path: str,
    event_df: pd.DataFrame,
    city: str,
    tour: str,
    week_start_date,
    season: int,
    current_day: int,
    save: bool = True,
) -> pd.DataFrame:
    """
    Backward compatible wrapper.
    Replace partition (season, week_start_date, tournament, day=current_day-1),
    then save.
    """
    target_day = current_day - 1
    if target_day < 1:
        raise ValueError("current_day must be >= 2")
    return update_h2h_csv_for_partition(
        csv_path=csv_path,
        event_df=event_df,
        city=city,
        tour=tour,
        week_start_date=week_start_date,
        season=season,
        target_day=target_day,
        save=save,
    )


def _upsert_champion_rows(
    event_df: pd.DataFrame,
    city: str,
    tour: str,
    season: int,
    week_start_date: str,
    champions_path: str,
) -> None:
    """Write winner rows from event_df into champions.csv if not already recorded."""
    from champion_stats import extract_champion_rows, save_champions

    # Skip if this week is already in the file
    if Path(champions_path).exists():
        existing = pd.read_csv(champions_path, encoding="utf-8-sig")
        tour_label = "ATP" if tour.upper() == "MS" else "WTA"
        already = set(
            existing.loc[existing["tour"] == tour_label, "week"]
            .dropna()
            .astype(str)
            .str[:10]
        )
        if week_start_date[:10] in already:
            return

    winner_df = extract_champion_rows(
        event_df=event_df,
        city=city,
        tour_code=tour,
        season=season,
        week_start_date=week_start_date,
    )
    if winner_df.empty:
        logger.info("[Champion] No winners yet for %s %s, skipping.", tour, city)
        return

    save_champions(winner_df, file_path=champions_path)
    logger.info(
        "[Champion] Saved %d winner(s) for %s %s to %s",
        len(winner_df),
        tour,
        city,
        champions_path,
    )


def backfill_recent_h2h_partitions(
    csv_path: str,
    calendar_year: int,
    tour: str,
    reference_date,
    backfill_events: int = 1,
    max_events_per_tour: int = 2,
    champions_path: str | None = None,
) -> dict:
    """
    Recompute and upsert all completed day partitions for the most recent
    backfill_events events (sorted by week_start_date descending).
    """
    summary = {"attempted": 0, "succeeded": 0, "failed": 0}
    if backfill_events < 1 or max_events_per_tour < 1:
        return summary

    calendar_df, _ = fetch_survivor_calendar_event_df(calendar_year)
    if calendar_df is None or calendar_df.empty:
        return summary

    d0 = pd.to_datetime(reference_date).normalize()

    c = calendar_df.copy()
    c = c[c["tour"].astype(str).str.upper() == str(tour).upper()].copy()
    c["week_start_date"] = pd.to_datetime(c["week_start_date"], errors="coerce")
    c = c.dropna(subset=["week_start_date", "event_id"]).copy()
    if c.empty:
        return summary

    c = c[c["week_start_date"] <= d0].copy()
    c = c.sort_values("week_start_date", ascending=False).head(backfill_events)
    if c.empty:
        return summary

    for _, row in c.iterrows():
        event_id = row["event_id"]
        city = row["city"]
        week_start_date = row["week_start_date"]
        season = int(row["year"])
        try:
            event_df, _ = fetch_table(
                option="score",
                page_size=1000,
                event_id=event_id,
                year=season,
                tour=tour,
            )
            if event_df is None or event_df.empty:
                continue

            if (champions_path is not None) & (row["page_type"] == "score"):
                logger.info(f"Update champions info for {tour}{city}...")
                _upsert_champion_rows(
                    event_df=event_df,
                    city=city,
                    tour=tour,
                    season=season,
                    week_start_date=week_start_date.date().isoformat(),
                    champions_path=champions_path,
                )

            max_day = int(event_df["players"].str.len().max())
            for target_day in range(1, max_day + 1):
                summary["attempted"] += 1
                try:
                    update_h2h_csv_for_partition(
                        csv_path=csv_path,
                        event_df=event_df,
                        city=city,
                        tour=tour,
                        week_start_date=week_start_date.date().isoformat(),
                        season=season,
                        target_day=target_day,
                        save=True,
                    )
                    summary["succeeded"] += 1
                except Exception:
                    summary["failed"] += 1
                    logger.exception(
                        "[H2H] Backfill partition failed: season=%s tour=%s week=%s city=%s day=%s",
                        season,
                        tour,
                        week_start_date,
                        city,
                        target_day,
                    )
        except Exception:
            logger.exception(
                "[H2H] Backfill event fetch failed: season=%s tour=%s event_id=%s city=%s",
                season,
                tour,
                event_id,
                city,
            )

    return summary


def prepare_h2h_for_render(
    rank_df: pd.DataFrame | None = None,
    tour: str = "MS",
    csv_path: str = "../data/h2h_records.csv",
) -> pd.DataFrame:
    """
    Filter H2H records to one tour and enrich with rank/username from that tour's rank table.

    Parameters
    ----------
    h2h_df : pd.DataFrame
        Combined H2H records (all tours). tour column values: "MS" / "WS".
    rank_df : pd.DataFrame | None
        Ranking table for the target tour (MS or WS).
    tour : str
        Tour code to filter by: "MS" (ATP) or "WS" (WTA).

    Returns
    -------
    pd.DataFrame
        Tour-filtered H2H records with refreshed username and added "rank" column.
    """
    h2h_df = pd.read_csv(csv_path)
    if h2h_df.empty:
        return pd.DataFrame(columns=[*H2H_COLS, "rank"])

    out = h2h_df[h2h_df["tour"].astype(str).eq(tour)].copy()
    if out.empty:
        return pd.DataFrame(columns=[*H2H_COLS, "rank"])

    if "rank" not in out.columns:
        out["rank"] = pd.NA

    if rank_df is None or rank_df.empty:
        out = out.reset_index(drop=True)
        ordered_cols = [*H2H_COLS, "rank"]
        for c in out.columns:
            if c not in ordered_cols:
                ordered_cols.append(c)
        return out[ordered_cols]

    if "user_id" not in rank_df.columns or "username" not in rank_df.columns:
        out = out.reset_index(drop=True)
        ordered_cols = [*H2H_COLS, "rank"]
        for c in out.columns:
            if c not in ordered_cols:
                ordered_cols.append(c)
        return out[ordered_cols]

    def _pick_rank_col(df: pd.DataFrame) -> str | None:
        for c in ("current_rank", "rank", "当前排名"):
            if c in df.columns:
                return c
        return None

    rank_col = _pick_rank_col(rank_df)
    keep_cols = ["user_id", "username"] + ([rank_col] if rank_col else [])
    r = (
        rank_df[keep_cols]
        .dropna(subset=["user_id"])
        .drop_duplicates(subset=["user_id"], keep="first")
        .rename(
            columns={
                "username": "new_username",
                **({rank_col: "new_rank"} if rank_col else {}),
            }
        )
    )

    out = out.merge(r, on="user_id", how="left")

    need_update = (out["username"] != out["new_username"]) & out["new_username"].notna()
    out.loc[need_update, "username"] = out.loc[need_update, "new_username"]

    if "new_rank" in out.columns:
        out["rank"] = out["new_rank"].combine_first(out["rank"])

    out = out.drop(
        columns=[c for c in ["new_username", "new_rank"] if c in out.columns]
    )
    out = out.reset_index(drop=True)

    ordered_cols = [*H2H_COLS, "rank"]
    for c in out.columns:
        if c not in ordered_cols:
            ordered_cols.append(c)
    return out[ordered_cols]


FINALS_TYPE = "年终总决赛"


def _event_key(season, tour: str, city: str, week_start_date) -> tuple:
    """Event identity shared by the calendar cache and h2h_records.csv.

    The city alone is not enough: in 2026 the March WTA1000 and the year-end
    finals are both 印第安维尔斯, so the start date is part of the key.
    """
    return int(season), tour, city, str(week_start_date)[:10]


def _load_event_index(
    calendar_dir: str, seasons: tuple[int, ...]
) -> dict[tuple, tuple[str, str]]:
    """``_event_key`` -> (event_id, event type) from the calendar cache."""
    events: dict[tuple, tuple[str, str]] = {}
    for year in seasons:
        path = Path(calendar_dir) / f"calendar_{year}.json"
        if not path.exists():
            continue
        for row in load_calendar_json(path).itertuples():
            events[_event_key(row.year, row.tour, row.city, row.week_start_date)] = (
                str(row.event_id),
                str(row.type),
            )
    return events


ROUND_NAMES = {
    "R1": "R1",
    "R2": "R2",
    "R3": "R3",
    "R4": "R4",
    "QF": "1/4决赛",
    "SF": "半决赛",
    "F": "决赛",
}


def _load_pick_rounds(
    tour: str, event_id: str, season: int, cache_dir: str = "../data/event_day_rounds"
) -> dict[int, str]:
    """Pick day → the round played that day (``R1/2``, ``QF``, ``F``)."""
    from parser import load_day_rounds

    path = Path(cache_dir) / f"{tour}_{event_id}_{int(season)}.json"
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        days = {int(k): str(v).strip() for k, v in raw.items() if str(v).strip()}
    except (OSError, ValueError):
        return {}
    return load_day_rounds(days)


def round_name(label: str, day: int) -> str:
    """Display name for a pick-round label; falls back to ``Day N``."""
    name = ROUND_NAMES.get(str(label or "").split("/", 1)[0].upper())
    return name or f"Day {int(day)}"


def exclude_finals(
    h2h_df: pd.DataFrame,
    calendar_dir: str = "../data",
    seasons: tuple[int, ...] = tuple(SEASONS),
) -> pd.DataFrame:
    """Drop year-end finals rows (round-robin, 8 players, 2 matches a day)."""
    events = _load_event_index(calendar_dir, seasons)
    finals = {key for key, (_, kind) in events.items() if kind == FINALS_TYPE}
    if not finals:
        return h2h_df
    keys = map(
        _event_key,
        h2h_df["season"],
        h2h_df["tour"],
        h2h_df["tournament"],
        h2h_df["week_start_date"],
    )
    return h2h_df.loc[[key not in finals for key in keys]]


def build_disaster_table(
    csv_path: str = "../data/h2h_records.csv",
    calendar_dir: str = "../data",
    seasons: tuple[int, ...] = tuple(SEASONS),
) -> pd.DataFrame:
    """
    One row per (season, tour, tournament, week_start_date, player) 惨案: the
    player lost on a pick day and took ``kills`` pickers with them.

    ``opponent`` is the winner of the match the player lost, read from the draw
    cache (empty when no loss is found). Year-end finals are excluded: they are
    round-robin and the draw cache only holds the knockout matches.
    A player normally loses once per event; if the draw shows several losses
    (Olympic bronze match) the earliest one is the pick-day loss.
    """
    h2h_all = pd.read_csv(csv_path)
    lost = h2h_all.loc[h2h_all["result"] == "L"]
    disasters = (
        lost.groupby(["season", "tour", "tournament", "week_start_date", "player"])
        .agg(day=("day", "first"), kills=("user_id", "size"))
        .reset_index()
    )

    events = _load_event_index(calendar_dir, seasons)

    draw_cache: dict[tuple, list[dict]] = {}
    keep, opponents, rounds = [], [], []
    for row in disasters.itertuples():
        event = events.get(
            _event_key(row.season, row.tour, row.tournament, row.week_start_date)
        )
        if event is not None and event[1] == FINALS_TYPE:
            keep.append(False)
            opponents.append("")
            rounds.append("")
            continue
        keep.append(True)
        opponent = ""
        label = ""
        if event is not None:
            label = _load_pick_rounds(row.tour, event[0], int(row.season)).get(
                int(row.day), ""
            )
            key = (row.tour, event[0], int(row.season))
            if key not in draw_cache:
                draw_cache[key] = load_draw_matches(*key)
            wins = [m["winner"] for m in draw_cache[key] if m["loser"] == row.player]
            if len(wins) > 1:
                logger.warning(
                    "[Disaster] %s %s %s %s lost %s times in draw; using the first",
                    row.season,
                    row.tour,
                    row.tournament,
                    row.player,
                    len(wins),
                )
            opponent = wins[0] if wins else ""
        opponents.append(opponent)
        rounds.append(round_name(label, row.day))

    disasters["opponent"] = opponents
    disasters["round"] = rounds
    return disasters.loc[keep].reset_index(drop=True)


def _level_label(event: tuple[str, str] | None, city: str, tour: str) -> str:
    """Event level without the tour prefix: ``大满贯`` / ``1000`` / ``500`` …"""
    label = event[1] if event is not None else ""
    return re.sub(r"^(ATP|WTA)", "", label.strip() or champion_type_label(city, tour))


def build_win_counts(
    calendar_dir: str = "../data", seasons: tuple[int, ...] = tuple(SEASONS)
) -> pd.DataFrame:
    """Matches won per (season, tour, level, player) in the draw cache, finals excluded."""
    rows = []
    for (season, tour, city, _), event in _load_event_index(
        calendar_dir, seasons
    ).items():
        if event[1] == FINALS_TYPE:
            continue
        level = _level_label(event, city, tour)
        for match in load_draw_matches(tour, event[0], season):
            rows.append((season, tour, level, match["winner"]))
    wins = pd.DataFrame(rows, columns=["season", "tour", "level", "player"])
    return (
        wins.groupby(["season", "tour", "level", "player"])
        .size()
        .rename("wins")
        .reset_index()
    )


def prepare_killer_boards(
    csv_path: str = "../data/h2h_records.csv",
    current_season: int = 2026,
    calendar_dir: str = "../data",
) -> dict[str, dict]:
    """
    Per tour (``ATP`` / ``WTA``), the rows behind 杀手榜 and 克星榜.

    The pages rank players in the browser, because the level filter re-ranks
    them, so this returns records instead of finished boards:

    ``events``  (season, city, level, event_id), referenced by index
    ``players`` names, referenced by index
    ``records`` [loser, event, round, winner or -1, pickers sent home], costliest first
    ``picks``   [player, 1 if current season, level, times picked]
    ``wins``    the same for matches won; only winners who sent a picker home

    杀手 = the picked player who lost, 杀人率 = sent home / picks.
    克星 = the winner of that match, 场均送走 = sent home / matches won.
    """
    picks_all = exclude_finals(pd.read_csv(csv_path), calendar_dir)
    picks_all = picks_all.loc[picks_all["tournament"].notna()]
    disasters_all = build_disaster_table(csv_path, calendar_dir).sort_values(
        ["kills", "season", "day"], ascending=[False, False, True], kind="stable"
    )
    wins_all = build_win_counts(calendar_dir)
    index = _load_event_index(calendar_dir, tuple(SEASONS))

    boards: dict[str, dict] = {}
    for code, tour in (("MS", "ATP"), ("WS", "WTA")):
        events: dict[tuple, int] = {}
        players: dict[str, int] = {}

        def player_id(name: str) -> int:
            return players.setdefault(name, len(players)) if name else -1

        def level_of(season: int, city: str, week: str) -> str:
            event = index.get(_event_key(season, code, city, week))
            return _level_label(event, city, code)

        def totals(df: pd.DataFrame, value: str) -> list[list]:
            grouped = df.assign(current=(df["season"] == current_season).astype(int))
            grouped = grouped.groupby(["player", "current", "level"])[value].sum()
            return [
                [player_id(name), int(current), level, int(n)]
                for (name, current, level), n in grouped.items()
            ]

        records = []
        nemeses = set()
        for row in disasters_all.loc[disasters_all["tour"] == code].itertuples():
            season, city = int(row.season), row.tournament
            event = index.get(_event_key(season, code, city, row.week_start_date))
            level = _level_label(event, city, code)
            key = (season, city, level, event[0] if event else "")
            records.append(
                [
                    player_id(row.player),
                    events.setdefault(key, len(events)),
                    row.round,
                    player_id(row.opponent),
                    int(row.kills),
                ]
            )
            nemeses.add(row.opponent)

        picks = picks_all.loc[picks_all["tour"] == code]
        by_event = ["season", "tournament", "week_start_date"]
        picks = picks.groupby(["player", *by_event]).size().rename("n").reset_index()
        picks["level"] = [
            level_of(*event) for event in picks[by_event].itertuples(index=False)
        ]
        wins = wins_all.loc[
            (wins_all["tour"] == code) & wins_all["player"].isin(nemeses)
        ]
        boards[tour] = {
            "season": current_season,
            "records": records,
            "picks": totals(picks, "n"),
            "wins": totals(wins, "wins"),
            "events": list(events),
            "players": list(players),
        }
    return boards


def prepare_h2h_lookup(
    rank_dfs: dict[str, pd.DataFrame | None],
    csv_path: str = "../data/h2h_records.csv",
    calendar_dir: str = "../data",
    rounds_dir: str = "../data/event_day_rounds",
) -> dict[str, dict]:
    """
    Per tour (``ATP`` / ``WTA``), every pick behind the 对战记录 pages.

    ``events``  (season, week, city, level, event_id, {day: round}), newest first
    ``players`` names, referenced by index
    ``users``   (username, current rank or None), best rank first, unranked last
    ``picks``   per user, runs of consecutive days at one event:
                (event, first day, [player, …], 1 if the last pick lost)

    A user is out after a loss, so a whole event is one run. Rows without a
    tournament name repeat a named row and are dropped.
    """
    index = _load_event_index(calendar_dir, tuple(SEASONS))
    tours: dict[str, dict] = {}
    for code, tour in (("MS", "ATP"), ("WS", "WTA")):
        df = prepare_h2h_for_render(rank_dfs.get(tour), tour=code, csv_path=csv_path)
        df = df.dropna(subset=["tournament", "username", "player"])
        by_event = ["season", "week_start_date", "tournament"]

        keys = df[by_event].drop_duplicates()
        keys = keys.sort_values(["week_start_date", "tournament"], ascending=[False, True])
        events = []
        for season, week, city in keys.itertuples(index=False):
            event = index.get(_event_key(season, code, city, week))
            event_id = event[0] if event else ""
            labels = _load_pick_rounds(code, event_id, season, rounds_dir) if event_id else {}
            rounds = {d: ROUND_NAMES.get(v.split("/", 1)[0].upper(), "") for d, v in labels.items()}
            level = _level_label(event, city, code)
            events.append((int(season), str(week)[:10], city, level, event_id, rounds))
        event_ids = {key: i for i, key in enumerate(keys.itertuples(index=False, name=None))}

        users = df.assign(rank=pd.to_numeric(df["rank"], errors="coerce"))
        users = users.groupby("username")["rank"].min().reset_index()
        users = users.sort_values(["rank", "username"], na_position="last")
        user_ids = {name: i for i, name in enumerate(users["username"])}
        player_ids = {name: i for i, name in enumerate(sorted(df["player"].unique()))}

        rows = pd.DataFrame(
            {
                "u": df["username"].map(user_ids),
                "account": df["user_id"],
                "e": [event_ids[key] for key in df[by_event].itertuples(index=False, name=None)],
                "day": df["day"].astype(int),
                "p": df["player"].map(player_ids),
                "lost": df["result"].astype(str).str.upper().eq("L").astype(int),
            }
        ).sort_values(["u", "e", "account", "day"], kind="stable")
        picks: list[list[list]] = [[] for _ in user_ids]
        last = None
        for u, account, e, day, p, lost in rows.itertuples(index=False, name=None):
            # (user, account, event, day) right after the previous pick, which was won
            if last != (u, account, e, day, 0):
                picks[u].append([e, day, [], 0])
            run = picks[u][-1]
            run[2].append(p)
            run[3] = lost
            last = (u, account, e, day + 1, lost)

        tours[tour] = {
            "events": events,
            "players": list(player_ids),
            "users": [
                (name, None if pd.isna(rank) else int(rank))
                for name, rank in users.itertuples(index=False, name=None)
            ],
            "picks": picks,
        }
    return tours


if __name__ == "__main__":
    season_parts = []
    failed_parts = []
    for y in SEASONS:
        h2h_all, failed = build_season_h2h(y)
        season_parts.append(h2h_all)
        failed_parts.append(failed)

    h2h_all = (
        pd.concat(season_parts, ignore_index=True)
        if season_parts
        else pd.DataFrame(columns=H2H_COLS)
    )
    h2h_all.to_csv("../data/h2h_records.csv", index=False)

    failed_all = (
        pd.concat(failed_parts, ignore_index=True)
        if failed_parts
        else pd.DataFrame(columns=["event_id", "tour", "city", "error"])
    )
    failed_all.to_csv("../data/h2h_failed_events.csv", index=False)
