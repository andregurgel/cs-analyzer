"""Uso de granadas."""

from collections import Counter

from .parse import MatchData

MIN_BLIND_SECONDS = 1.0  # cegueiras menores quase não afetam o adversário
FIRE = {"inferno", "molotov", "incgrenade"}


def tally(match: MatchData, t: dict[tuple[int, int], Counter]) -> None:
    for s in match.shots:
        if s["weapon"] == "flashbang" and s["steamid"]:
            t[s["round"], s["steamid"]]["flashes"] += 1
    for b in match.blinds:
        thrower = b["attacker_steamid"]
        if not thrower or thrower == b["victim_steamid"] or b["duration"] < MIN_BLIND_SECONDS:
            continue
        if not (b["attacker_side"] and b["victim_side"]):
            continue
        who = "mates" if b["attacker_side"] == b["victim_side"] else "enemies"
        c = t[b["round"], thrower]
        c[f"{who}_flashed"] += 1
        c[f"{who}_blind_seconds"] += b["duration"]
    for d in match.damages:
        if d["enemy"] and d["attacker_steamid"]:
            c = t[d["round"], d["attacker_steamid"]]
            if d["weapon"] == "hegrenade":
                c["he_damage"] += d["real"]
            elif d["weapon"] in FIRE:
                c["fire_damage"] += d["real"]
