"""Mira e movimento ao atirar. São aproximações: tiros sem alvo visível também contam."""

from collections import Counter

from .parse import MatchData

# Velocidade máxima com cada rifle (unidades/s). Até 34% dela o tiro mantém a precisão.
RIFLE_SPEED = {
    "ak47": 215, "m4a1": 225, "m4a1_silencer": 225, "galilar": 215,
    "famas": 220, "aug": 220, "sg556": 210,
}  # fmt: skip
ACCURATE_FRACTION = 0.34
BURST_GAP_SECONDS = 0.4  # pausa que caracteriza uma nova sequência de tiros

# Escopetas ficam fora: um disparo gera vários acertos.
GUNS = set(RIFLE_SPEED) | {
    "awp", "ssg08", "scar20", "g3sg1", "mac10", "mp9", "mp7", "mp5sd", "ump45", "p90", "bizon",
    "m249", "negev", "glock", "hkp2000", "usp_silencer", "p250", "elite", "fiveseven", "tec9",
    "cz75a", "deagle", "revolver",
}  # fmt: skip


def tally(match: MatchData, t: dict[tuple[int, int], Counter]) -> None:
    last_shot: dict[int, int] = {}
    for s in match.shots:
        sid, weapon = s["steamid"], s["weapon"]
        if not sid or weapon not in GUNS:
            continue
        c = t[s["round"], sid]
        c["shots"] += 1
        gap = s["tick"] - last_shot.get(sid, -(10**9))
        last_shot[sid] = s["tick"]
        new_burst = gap > BURST_GAP_SECONDS * match.tick_rate
        if weapon in RIFLE_SPEED and new_burst and not s["scoped"] and s["speed"] is not None:
            c["first_shots"] += 1
            c["still_shots"] += s["speed"] <= RIFLE_SPEED[weapon] * ACCURATE_FRACTION
    for d in match.damages:
        if d["enemy"] and d["attacker_steamid"] and d["weapon"] in GUNS:
            c = t[d["round"], d["attacker_steamid"]]
            c["hits"] += 1
            c["head_hits"] += d["hitgroup_name"] == "head"
