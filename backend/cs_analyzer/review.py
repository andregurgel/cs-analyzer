"""Transforma os erros gravados em textos: revisão de uma partida e hábitos entre partidas."""

import json
from collections import Counter, defaultdict

from .analysis.mistakes import KINDS

KEY_ROUNDS = 5


def load(con, ids: list[str], steamid: int) -> list[dict]:
    marks = ",".join("?" * len(ids))
    rows = con.execute(
        f"SELECT * FROM mistakes WHERE steamid = ? AND match_id IN ({marks}) ORDER BY tick",
        (steamid, *ids),
    )
    return [{**dict(r), "detail": json.loads(r["detail"])} for r in rows]


def _join(names: list) -> str:
    names = [str(n) for n in names]
    return " e ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _text(kind: str, d: dict) -> str:
    match kind:
        case "advantage":
            return f"Seu time estava em vantagem de {d['mates']} contra {d['enemies']}, e ninguém trocou sua morte."
        case "isolated":
            return f"O aliado mais próximo estava a {d['meters']} m, longe demais para trocar."
        case "first_death":
            return "Foi a primeira morte da rodada, sem troca."
        case "unused_util":
            return f"Você ainda tinha {d['count']} granadas."
        case "stowed":
            names = {"c4": "a C4"} | dict.fromkeys(
                ("flashbang", "smokegrenade", "hegrenade", "molotov", "incgrenade", "decoy"), "uma granada"
            )
            return f"Você estava com {names.get(d['weapon'], 'a faca')} na mão."
        case "reloading":
            return "Você estava recarregando."
        case "no_reply":
            return "Você não atirou nos 2 segundos antes de morrer."
        case "moving":
            return "Você atirava de rifle em movimento, sem parar para firmar a mira."
        case "blind":
            return f"Você estava cego por uma flash de {d['by']}."
        case "blind_mate":
            return f"Você estava cego por uma flash do aliado {d['by']}."
        case "no_impact":
            return "Com compra completa, você não causou dano, não cegou inimigos nem deu assistência."
        case "same_spot":
            word = "na rodada" if len(d["rounds"]) == 1 else "nas rodadas"
            return f"Você já tinha morrido quase no mesmo ponto {word} {_join(d['rounds'])}."
        case "team_flash":
            text = f"Sua flash cegou {_join(d['names'])}."
            return f"{text} {_join(d['died'])} morreu sem enxergar." if len(d["died"]) == 1 else (
                f"{text} {_join(d['died'])} morreram sem enxergar." if d["died"] else text
            )
        case "team_kill":
            return f"Você matou {d['name']}, do seu time."
    raise ValueError(kind)


def describe(m: dict) -> dict:
    kind = KINDS[m["kind"]]
    return {
        "kind": m["kind"], "label": kind.label, "on_death": kind.on_death, "seconds": m["seconds"],
        "tick": m["tick"], "text": _text(m["kind"], m["detail"]),
    }  # fmt: skip


def _weight(m: dict) -> int:
    return KINDS[m["kind"]].weight + (2 if m["detail"].get("died") else 0)


def _rate(kind: str, counts: Counter) -> float | None:
    total = counts["enemy_deaths"]
    return 100 * counts[f"m_{kind}"] / total if KINDS[kind].on_death and total else None


def _priority(kind: str, count: int, value: float | None, reference: float | None) -> float:
    """Peso vezes repetição, dobrado quando acontece bem mais com você do que com o lobby."""
    unusual = count > 1 and value is not None and value > 1.5 * (reference or 0)
    return KINDS[kind].weight * count * (2 if unusual else 1)


def match(mistakes: list[dict], mine: Counter, lobby: Counter, won: dict[int, bool]) -> dict:
    by_kind, by_round = defaultdict(list), defaultdict(list)
    for m in mistakes:
        by_kind[m["kind"]].append(m)
        by_round[m["round"]].append(m)
    patterns = [
        {
            "kind": kind, "label": KINDS[kind].label, "tip": KINDS[kind].tip, "count": len(found),
            "rounds": sorted({m["round"] for m in found}),
            "value": _rate(kind, mine), "reference": _rate(kind, lobby),
        }
        for kind, found in by_kind.items()
    ]  # fmt: skip
    patterns.sort(key=lambda p: -_priority(p["kind"], p["count"], p["value"], p["reference"]))

    def score(num: int) -> float:  # em rodadas perdidas o erro custou mais
        return sum(map(_weight, by_round[num])) * (0.5 if won.get(num) else 1)

    # Uma única situação leve não justifica rever a rodada.
    worst = sorted((n for n in by_round if score(n) >= 2), key=lambda n: (-score(n), n))[:KEY_ROUNDS]
    return {"deaths": mine["enemy_deaths"], "patterns": patterns, "key_rounds": worst}


def habits(mine: Counter, lobby: Counter, mistakes: list[dict], matches: dict[str, dict]) -> list[dict]:
    """Situações que mais se repetem nas mortes, com exemplos das partidas mais recentes."""
    examples = defaultdict(list)
    for m in sorted(mistakes, key=lambda m: (-matches[m["match_id"]]["played_at"], m["tick"])):
        examples[m["kind"]].append(
            {"match_id": m["match_id"], "map": matches[m["match_id"]]["map"], "round": m["round"],
             "tick": m["tick"]}
        )
    rows = [
        {
            "kind": kind, "label": k.label, "tip": k.tip, "count": mine[f"m_{kind}"],
            "value": _rate(kind, mine), "reference": _rate(kind, lobby),
            "examples": examples[kind][:4],
        }
        for kind, k in KINDS.items()
        if mine[f"m_{kind}"]
    ]  # fmt: skip
    return sorted(rows, key=lambda r: -_priority(r["kind"], r["count"], r["value"], r["reference"]))
