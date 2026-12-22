"""Junta as análises de uma partida no formato gravado no banco."""

from collections import Counter, defaultdict

from . import aim, duels, mistakes, positions, replay, utility
from .parse import MatchData, parse

# Aumente ao mudar qualquer métrica: as partidas são reprocessadas na próxima abertura.
VERSION = 5


def _players(match: MatchData) -> list[dict]:
    won, played, first_side = Counter(), Counter(), {}
    for r in match.rounds:
        for sid, side in match.roster[r["num"]].items():
            first_side.setdefault(sid, (r["num"], side))
            played[sid] += 1
            won[sid] += r["winner"] == side
    # Times pelo lado na primeira rodada; quem entrou depois é comparado a quem já estava lá.
    opening = match.roster[match.rounds[0]["num"]]
    teams = {sid: 0 if side == "CT" else 1 for sid, side in opening.items()}
    for sid, (num, side) in first_side.items():
        if sid not in teams:
            mate = next(
                (p for p, s in match.roster[num].items() if s == side and p in opening), None
            )
            teams[sid] = teams[mate] if mate else (0 if side == "CT" else 1)

    score = Counter()
    for r in match.rounds:
        roster = match.roster[r["num"]]
        winners = Counter(teams[p] for p, side in roster.items() if side == r["winner"])
        if winners:
            score[winners.most_common(1)[0][0]] += 1

    rows = []
    for sid in played:
        team = teams[sid]
        mine, theirs = score[team], score[1 - team]
        rank = match.ratings.get(sid, {})
        outcome = "win" if mine > theirs else "loss" if mine < theirs else "tie"
        premier = match.mode == "premier" and rank.get("now")
        rows.append(
            {
                "steamid": sid,
                "name": match.names.get(sid, str(sid)),
                "team": team,
                "rounds_won": mine,
                "rounds_lost": theirs,
                "rating": rank["now"] if premier else None,
                "rating_after": (rank[outcome] or None) if premier else None,
            }
        )
    return rows


def analyze(match: MatchData) -> dict:
    duels.capped_damage(match.damages)
    duels.mark_openings(match.kills)
    per_round: dict[tuple[int, int], Counter] = defaultdict(Counter)
    for module in (duels, utility, aim):
        module.tally(match, per_round)
    found = mistakes.find(match)
    mistakes.tally(found, per_round)

    grouped: dict[tuple, Counter] = defaultdict(Counter)
    for (num, sid), counts in per_round.items():
        side = match.roster[num].get(sid)
        if side:
            grouped[sid, side, match.buys.get((num, side), "unknown")].update(counts)
    return {
        "map": match.map_name,
        "mode": match.mode,
        "duration": match.duration,
        "rounds": [
            {
                "num": r["num"],
                "winner": r["winner"],
                "reason": r["reason"],
                "buy_ct": match.buys.get((r["num"], "CT")),
                "buy_t": match.buys.get((r["num"], "T")),
            }
            for r in match.rounds
        ],
        "players": _players(match),
        "tallies": [
            {"steamid": sid, "side": side, "buy": buy, "counts": dict(c)}
            for (sid, side, buy), c in grouped.items()
        ],
        "mistakes": found,
        "replays": replay.build(match),
        "kills": positions.kill_rows(match),
    }


def analyze_file(path: str) -> dict:
    return analyze(parse(path))
