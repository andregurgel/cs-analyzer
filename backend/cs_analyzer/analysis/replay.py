"""Replay 2D: o que o navegador precisa para desenhar cada rodada vista de cima.

Posições são inteiros em unidades do jogo, em colunas por jogador (comprimem bem). Jogadores são
citados pelo índice em `players`.
"""

from .aim import GUNS
from .parse import REPLAY_STEP, MatchData


def _number(v: float | None) -> int | None:
    return None if v is None else round(v)


def _players(
    match: MatchData, num: int, ticks: list[int], weapons: list[str], places: list[str]
) -> list[dict]:
    def code(name: str | None, names: list[str]) -> int | None:
        if name and name not in names:
            names.append(name)
        return names.index(name) if name else None

    out = []
    for sid, side in match.roster[num].items():
        p = {"id": str(sid), "name": match.names.get(sid, str(sid)), "side": side}
        p |= {c: [] for c in ("x", "y", "z", "yaw", "hp", "weapon", "place")}
        for tick in ticks:
            f = match.frames[tick].get(sid)
            for c in ("x", "y", "z", "yaw"):
                p[c].append(_number(f[c]) if f else None)
            p["hp"].append((f["health"] or 0) if f else 0)
            p["weapon"].append(code(f["active_weapon"] if f else None, weapons))
            p["place"].append(code(f.get("place") if f else None, places))
        out.append(p)
    return out


def build(match: MatchData) -> dict[int, dict]:
    """Rodada -> dados do replay."""
    out = {}
    for r in match.rounds:
        num = r["num"]
        first, last = match.windows.get(num, (0, -1))
        ticks = [t for t in range(first, last + 1, REPLAY_STEP) if t in match.frames]
        if not ticks:
            continue
        stop = ticks[-1]
        weapons: list[str] = []
        places: list[str] = []
        players = _players(match, num, ticks, weapons, places)
        index = {int(p["id"]): i for i, p in enumerate(players)}

        def inside(rows: list[dict], key: str = "tick", since: int = first, until: int = stop) -> list[dict]:
            return [e for e in rows if since <= e[key] <= until]

        def area(e: dict) -> dict:
            return {
                "start": e["start_tick"], "end": e["end_tick"],
                "x": round(e["x"]), "y": round(e["y"]), "z": round(e["z"]),
            }  # fmt: skip

        carriers = [
            next((index[s] for s, f in match.frames[t].items() if f["has_bomb"] and s in index), None)
            for t in ticks
        ]
        out[num] = {
            "num": num, "rate": match.tick_rate, "step": REPLAY_STEP,
            "start": first, "freeze_end": r["freeze_end"], "end": r["end"], "stop": stop,
            "exploded": r["reason"] == "target_bombed",
            "weapons": weapons, "places": places, "players": players, "carrier": carriers,
            "kills": [
                {
                    "tick": k["tick"], "attacker": index.get(k["attacker_steamid"]),
                    "victim": index.get(k["victim_steamid"]),
                    "weapon": k["weapon"], "headshot": bool(k["headshot"]),
                }
                for k in inside(match.kills)
            ],
            "shots": [
                [s["tick"], index[s["steamid"]], round(s["x"]), round(s["y"]), round(s["yaw"])]
                for s in inside(match.shots)
                if s["weapon"] in GUNS and s["steamid"] in index and s["x"] is not None
                and s["yaw"] is not None
            ],
            "blinds": [
                [index[b["victim_steamid"]], b["tick"], round(b["tick"] + b["duration"] * match.tick_rate)]
                for b in inside(match.blinds)
                if b["victim_steamid"] in index and b["duration"] >= 0.5
            ],
            "damages": [
                [d["tick"], index[d["attacker_steamid"]], index[d["victim_steamid"]], d["real"]]
                for d in inside(match.damages)
                if d["enemy"] and d["real"]
                and d["attacker_steamid"] in index and d["victim_steamid"] in index
            ],
            "nades": [
                {
                    "type": n["type"], "side": n["side"], "path": n["path"],
                    "thrower": index.get(n.get("thrower")), "throw": n.get("throw"),
                }
                for n in match.nades
                if first <= n["path"][0][0] <= stop
            ],
            "smokes": [area(e) for e in inside(match.smokes, "start_tick")],
            "fires": [area(e) for e in inside(match.fires, "start_tick")],
            # Desde o começo da rodada: a C4 pode ter sido largada durante a compra.
            "bomb": [
                {
                    "tick": b["tick"], "event": b["event"],
                    "x": _number(b["x"]), "y": _number(b["y"]), "z": _number(b["z"]),
                }
                for b in inside(match.bomb, since=r["start"])
                if b["event"] in ("drop", "pickup", "finish_plant", "defuse")
            ],
        }  # fmt: skip
    return out
