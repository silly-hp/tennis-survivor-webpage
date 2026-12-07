"""生成 2026 年度报告的数据文件 wrapped/data.js（只读仓库现有缓存，不联网）。

    python3 src/wrapped_data.py

赛季结束后一次性生成并提交，自动更新流程不需要运行它。
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "wrapped"
sys.path.insert(0, str(ROOT / "src"))
import points_calculation as pc  # noqa: E402

SEASONS = ("2025", "2026")
FINALS = pc.WTA_YEAR_END_FINAL | pc.ATP_YEAR_END_FINALS


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    cache = load(ROOT / "data/player_events.json")
    dates = load(ROOT / "data/tournament_dates.json")["events"]

    events, players, player_id = [], [], {}
    users = {}  # uid -> {"n": name, "p": {season: percentile}, "2026": [entry]}
    scores = defaultdict(dict)  # (season, uid, tour) -> {event name: points}

    def pid(name):
        if name == "轮空":
            return -1
        if not name:
            return -2
        if name not in player_id:
            player_id[name] = len(players)
            players.append(name)
        return player_id[name]

    keys = [
        (dates.get(k, {}).get("start", k), tour, k)
        for tour in ("atp", "wta")
        for k in cache[tour]
        if k.split(":")[0] in SEASONS
    ]
    for start, tour, key in sorted(keys):
        info = cache[tour][key]
        season, eid = key.split(":")
        code = "MS" if tour == "atp" else "WS"
        score_file = ROOT / f"data/event_scores/{code}_{eid}_{season}.json"
        draw_file = ROOT / f"data/event_draws/{code}_{eid}_{season}.json"
        if not score_file.exists():
            print("缺少得分缓存，跳过", key, info["name"])
            continue
        losses = {}
        if draw_file.exists() and info["name"] not in FINALS:
            for m in load(draw_file)["matches"]:
                if m.get("loser") and m.get("winner"):
                    losses[pid(m["loser"])] = pid(m["winner"])
        idx = len(events)
        events.append(
            [
                int(season),
                tour.upper(),
                info["name"],
                len(info["day_points"]),
                int(info["name"] in FINALS),
                losses,
            ]
        )
        for row in load(score_file)["rows"]:
            uid = str(row["user_id"])
            user = users.setdefault(uid, {"n": "", "p": {}})
            user["n"] = str(row.get("username") or uid).strip()
            picks = [pid(p) for p in row.get("players") or []]
            user.setdefault(season, []).append(
                [idx, int(row["day"] or 0), int(row["status"] or 0), picks]
            )
            scores[(season, uid, tour)][info["name"]] = int(row["score"] or 0)

    # 百分位 = 积分低于你的账号占比。
    # 2026 用网站联合冠军榜的快照 board_2026.json（{用户 ID: [名次, 积分]}）。新赛季开始后
    # 网站榜单会被覆盖，所以这里不直接读 data/gen/。
    # 2025 没有榜单存档，按 ATP 最佳 18 站 + WTA 最佳 18 站估算（缺少漏赛强制赛事的 0 分占位）。
    calc = {"atp": pc._calculate_points_atp, "wta": pc._calculate_points_wta}
    for season in SEASONS:
        total = defaultdict(int)
        if season == "2026":
            board = load(OUT / "board_2026.json")
            total.update({uid: points for uid, (_, points) in board.items() if uid in users})
            for uid, (rank, _) in board.items():
                if uid in users:
                    users[uid]["rank"] = rank
        else:
            for (s, uid, tour), by_event in scores.items():
                if s == season:
                    total[uid] += calc[tour](by_event)["total_points"]
        ordered = sorted(total.values())
        below = {}
        for i, value in enumerate(ordered):
            below.setdefault(value, i)
        for uid, value in total.items():
            users[uid]["p"][season] = int(below[value] / len(ordered) * 100)  # 向下取整，不会出现 100%

    out = {"events": events, "players": players, "users": users}
    text = "window.WRAPPED=" + json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    (OUT / "data.js").write_text(text + ";\n", encoding="utf-8")
    print(f"赛事 {len(events)}，账号 {len(users)}，data.js {len(text.encode()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
