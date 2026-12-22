"""Linhas de kills com posição, distância e momento da rodada."""

import math

from .parse import MatchData

METERS_PER_UNIT = 0.0254


def kill_rows(match: MatchData) -> list[dict]:
    live = {r["num"]: r["freeze_end"] for r in match.rounds}
    rows = []
    for k in match.kills:
        a = [k[f"attacker_{c}"] for c in "xyz"]
        v = [k[f"victim_{c}"] for c in "xyz"]
        known = None not in a and None not in v
        rows.append(
            {
                "round": k["round"],
                "tick": k["tick"],
                "seconds": max(0.0, (k["tick"] - live[k["round"]]) / match.tick_rate),
                "attacker": k["attacker_steamid"],
                "attacker_name": k["attacker_name"],
                "attacker_side": k["attacker_side"],
                "victim": k["victim_steamid"],
                "victim_name": k["victim_name"],
                "victim_side": k["victim_side"],
                "ax": a[0], "ay": a[1], "az": a[2],
                "vx": v[0], "vy": v[1], "vz": v[2],
                "weapon": k["weapon"],
                "headshot": bool(k["headshot"]),
                "opening": k["opening"],
                "is_trade": bool(k["is_trade"]),
                "traded": bool(k["victim_traded"]),
                "distance": math.dist(a, v) * METERS_PER_UNIT if known else None,
                "victim_util": k["victim_util"],
            }
        )  # fmt: skip
    return rows
