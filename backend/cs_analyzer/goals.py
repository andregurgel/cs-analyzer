"""Metas: no máximo N ocorrências de um erro por partida, conferidas a cada partida nova."""

import math
import time
from collections import Counter

from .analysis.mistakes import KINDS

MAX_GOALS = 3
HISTORY = 10
MIN_ROUNDS = 10  # partidas interrompidas cumpririam qualquer meta


def _counts(con, me: int) -> Counter:
    rows = con.execute(
        "SELECT match_id, kind, COUNT(*) n FROM mistakes WHERE steamid = ? GROUP BY match_id, kind", (me,)
    )
    return Counter({(r["match_id"], r["kind"]): r["n"] for r in rows})


def _complete(matches: list[dict]) -> list[dict]:
    return [m for m in matches if m["rounds_won"] + m["rounds_lost"] >= MIN_ROUNDS]


def _active(con, me: int) -> list[dict]:
    rows = con.execute(
        "SELECT kind, max, created_at FROM goals WHERE steamid = ? ORDER BY created_at, kind", (me,)
    )
    return [dict(r) for r in rows if r["kind"] in KINDS]


def by_match(con, me: int, matches: list[dict]) -> dict[str, list[dict]]:
    """Resultado das metas nas partidas jogadas depois de cada uma ser criada."""
    goals = _active(con, me)
    counts = _counts(con, me) if goals else Counter()
    return {
        m["id"]: [
            {
                "kind": g["kind"], "label": KINDS[g["kind"]].label, "max": g["max"],
                "count": counts[m["id"], g["kind"]], "met": counts[m["id"], g["kind"]] <= g["max"],
            }
            for g in goals
            if m["played_at"] >= g["created_at"]
        ]
        for m in _complete(matches)
    }  # fmt: skip


def overview(con, me: int, matches: list[dict]) -> dict:
    """`matches`: da mais recente para a mais antiga."""
    counts, recent = _counts(con, me), _complete(matches)
    goals = []
    for g in _active(con, me):
        kind = KINDS[g["kind"]]
        since = [m for m in recent if m["played_at"] >= g["created_at"]]
        goals.append(
            {
                "kind": g["kind"], "label": kind.label, "tip": kind.tip, "max": g["max"],
                "met": sum(counts[m["id"], g["kind"]] <= g["max"] for m in since), "total": len(since),
                "history": [
                    {
                        "match_id": m["id"], "map": m["map"], "count": counts[m["id"], g["kind"]],
                        "met": counts[m["id"], g["kind"]] <= g["max"],
                        "before": m["played_at"] < g["created_at"],
                    }
                    for m in reversed(recent[:HISTORY])
                ],
            }
        )  # fmt: skip
    sample = recent[:HISTORY]
    options = []
    for key, kind in KINDS.items():
        average = sum(counts[m["id"], key] for m in sample) / len(sample) if sample else 0
        options.append(
            {"kind": key, "label": kind.label, "average": average, "suggested": math.floor(average * 0.6)}
        )
    options.sort(key=lambda o: -o["average"] * KINDS[o["kind"]].weight)
    return {"goals": goals, "options": options, "limit": MAX_GOALS}


def save(con, me: int, kind: str, maximum: int) -> bool:
    """Cria ou altera uma meta; a contagem recomeça. Retorna False se já há metas demais."""
    active = {g["kind"] for g in _active(con, me)}
    if kind not in active and len(active) >= MAX_GOALS:
        return False
    con.execute("INSERT OR REPLACE INTO goals VALUES (?, ?, ?, ?)", (me, kind, maximum, int(time.time())))
    return True


def remove(con, me: int, kind: str) -> None:
    con.execute("DELETE FROM goals WHERE steamid = ? AND kind = ?", (me, kind))
