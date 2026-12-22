"""Kills, mortes, aberturas, trades, clutches, dano e KAST."""

from collections import Counter, defaultdict

from .parse import MatchData

OTHER = {"CT": "T", "T": "CT"}


def enemy_kill(k: dict) -> bool:
    return bool(k["attacker_side"] and k["victim_side"] and k["attacker_side"] != k["victim_side"])


def capped_damage(damages: list[dict]) -> None:
    """Anota `real`: dano limitado à vida que restava à vítima."""
    health: dict[tuple, int] = {}
    for d in damages:
        key = (d["round"], d["victim_steamid"] or d.get("victim_entity_id"))
        d["real"] = max(0, min(d["dmg_health"], health.get(key, 100)))
        health[key] = d["health_post"]
        sides = d["attacker_side"], d["victim_side"]
        d["enemy"] = bool(all(sides) and sides[0] != sides[1])


def mark_openings(kills: list[dict]) -> None:
    seen = set()
    for k in kills:
        k["opening"] = enemy_kill(k) and k["round"] not in seen
        if k["opening"]:
            seen.add(k["round"])


def clutches(match: MatchData, kills: dict[int, list[dict]]):
    """Gera (rodada, steamid, adversários vivos, venceu) para cada último sobrevivente."""
    for r in match.rounds:
        roster = match.roster[r["num"]]
        alive = {s: {p for p, side in roster.items() if side == s} for s in OTHER}
        started = {s for s in OTHER if len(alive[s]) < 2}
        for k in kills[r["num"]]:
            if k["tick"] > r["end"]:
                break
            for s in OTHER:
                alive[s].discard(k["victim_steamid"])
            for s in OTHER:
                if s not in started and len(alive[s]) == 1:
                    started.add(s)
                    if alive[OTHER[s]]:
                        yield r["num"], next(iter(alive[s])), len(alive[OTHER[s]]), r["winner"] == s


def tally(match: MatchData, t: dict[tuple[int, int], Counter]) -> None:
    by_round = defaultdict(list)
    for k in match.kills:
        by_round[k["round"]].append(k)

    for r in match.rounds:
        num, kast, dead = r["num"], set(), set()
        frags = Counter()
        for k in by_round[num]:
            attacker, victim = k["attacker_steamid"], k["victim_steamid"]
            if victim:
                dead.add(victim)
                c = t[num, victim]
                c["deaths"] += 1
                c["util_left"] += k["victim_util"]
                if enemy_kill(k):
                    c["enemy_deaths"] += 1
                    c["open_deaths"] += k["opening"]
                    if k["victim_traded"]:
                        c["traded_deaths"] += 1
                        kast.add(victim)
            if attacker and enemy_kill(k):
                c = t[num, attacker]
                c["kills"] += 1
                c["hs_kills"] += bool(k["headshot"])
                c["open_kills"] += k["opening"]
                c["trade_kills"] += bool(k["is_trade"])
                frags[attacker] += 1
                kast.add(attacker)
            assister = k["assister_steamid"]
            if assister and k["assister_side"] != k["victim_side"]:
                t[num, assister]["assists"] += 1
                t[num, assister]["flash_assists"] += bool(k["assist_flash"])
                kast.add(assister)
        for sid, side in match.roster[num].items():
            c = t[num, sid]
            c["rounds"] += 1
            c["rounds_won"] += r["winner"] == side
            c["kast"] += sid in kast or sid not in dead
            c["multi_kills"] += frags[sid] >= 2

    for num, sid, enemies, won in clutches(match, by_round):
        t[num, sid]["clutches"] += 1
        t[num, sid]["clutches_won"] += won

    for d in match.damages:
        if d["enemy"] and d["attacker_steamid"]:
            t[d["round"], d["attacker_steamid"]]["damage"] += d["real"]
