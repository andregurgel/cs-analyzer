"""Lê a demo com o awpy e entrega linhas simples. Único módulo que conhece o leitor."""

import math
from bisect import bisect_right
from dataclasses import dataclass, field

from .. import config  # noqa: F401  (define AWPY_DATA_DIR antes de importar o awpy)

import polars as pl
from awpy import Demo

SIDES = {"counter-terrorist": "CT", "terrorist": "T"}
# m_iCompetitiveRankType
MODES = {11: "premier", 12: "competitive", 7: "wingman"}


REPLAY_STEP = 8  # ticks entre posições do replay; o navegador interpola
REPLAY_BEFORE, REPLAY_AFTER = 3, 5  # segundos antes do fim da compra e depois do fim da rodada
THROW_TICKS = 64  # até onde procurar o chão antes de um arremesso com pulo
MOVING_SPEED = 40  # unidades por segundo; abaixo disso é só o resto de um passo


@dataclass
class MatchData:
    map_name: str
    duration: float
    mode: str
    tick_rate: float
    rounds: list[dict]  # num, start, freeze_end, end, winner, reason
    roster: dict[int, dict[int, str]]  # rodada -> steamid -> lado
    buys: dict[tuple[int, str], str]  # (rodada, lado) -> tipo de compra
    kills: list[dict] = field(default_factory=list)
    damages: list[dict] = field(default_factory=list)
    blinds: list[dict] = field(default_factory=list)
    shots: list[dict] = field(default_factory=list)
    names: dict[int, str] = field(default_factory=dict)
    ratings: dict[int, dict] = field(default_factory=dict)  # steamid -> now/win/loss/tie
    # Só para o replay 2D
    windows: dict[int, tuple[int, int]] = field(default_factory=dict)  # rodada -> (início, fim)
    frames: dict[int, dict[int, dict]] = field(default_factory=dict)  # tick -> steamid -> estado
    nades: list[dict] = field(default_factory=list)  # type, side, path [[tick, x, y, z]]
    smokes: list[dict] = field(default_factory=list)
    fires: list[dict] = field(default_factory=list)
    bomb: list[dict] = field(default_factory=list)


def _rows(df: pl.DataFrame, rounds: list[dict]) -> list[dict]:
    """Converte em dicts com `round` e lados CT/T, só com o que ocorreu durante a partida.

    O placar da Valve ignora mortes após o fim da última rodada (quedas, suicídios).
    """
    starts = [r["start"] for r in rounds]
    df = df.filter(pl.col("tick") <= rounds[-1]["end"]).sort("tick", maintain_order=True)
    out = []
    for row in df.iter_rows(named=True):
        i = bisect_right(starts, row["tick"]) - 1
        if i < 0:
            continue
        row["round"] = rounds[i]["num"]
        for key in ("side", "attacker_side", "victim_side", "assister_side"):
            if key in row:
                row[key] = SIDES.get(row[key])
        if "weapon" in row and row["weapon"]:
            row["weapon"] = row["weapon"].removeprefix("weapon_")
        out.append(row)
    return out


def _rounds(df: pl.DataFrame) -> list[dict]:
    rounds, previous_end = [], 0
    for r in df.filter(~pl.col("is_knife_round")).iter_rows(named=True):
        start = r["start_tick"] if r["start_tick"] is not None else previous_end
        rounds.append(
            {
                "num": r["round_num"],
                "start": start,
                "freeze_end": r["freeze_end_tick"] if r["freeze_end_tick"] is not None else start,
                "end": r["end_tick"],
                "winner": SIDES.get(r["winner_side"]),
                "reason": r["reason_name"],
            }
        )
        previous_end = r["official_end_tick"] or r["end_tick"]
    return rounds


def _ranks(demo: Demo) -> tuple[str, dict[int, dict]]:
    prefix = "m_iCompetitiveRanking"
    cols = {
        "now": prefix,
        "win": f"{prefix}Predicted_Win",
        "loss": f"{prefix}Predicted_Loss",
        "tie": f"{prefix}Predicted_Tie",
        "type": "m_iCompetitiveRankType",
    }
    # O valor "now" pode mudar no fim da partida; a primeira leitura válida é a de entrada.
    df = demo.ticks(list(cols.values())).filter(
        (pl.col("steamid") > 0) & (pl.col(cols["type"]) > 0)
    )
    first = df.sort("tick").group_by("steamid", maintain_order=True).first()
    ratings = {
        r["steamid"]: {k: r[c] for k, c in cols.items()} for r in first.iter_rows(named=True)
    }
    types = [r["type"] for r in ratings.values()]
    kind = max(set(types), key=types.count) if types else None
    return MODES.get(kind, "other"), ratings


def _windows(rounds: list[dict], rate: float) -> dict[int, tuple[int, int]]:
    out = {}
    for i, r in enumerate(rounds):
        stop = r["end"] + round(REPLAY_AFTER * rate)
        if i + 1 < len(rounds):
            stop = min(stop, rounds[i + 1]["start"] - 1)
        out[r["num"]] = (max(r["start"], r["freeze_end"] - round(REPLAY_BEFORE * rate)), stop)
    return out


def _frames(demo: Demo, windows: dict[int, tuple[int, int]]) -> dict[int, dict[int, dict]]:
    ticks = sorted({t for a, b in windows.values() for t in range(a, b + 1, REPLAY_STEP)})
    cols = ["tick", "steamid", "x", "y", "z", "yaw", "health", "active_weapon", "has_bomb"]
    frames: dict[int, dict[int, dict]] = {}
    place = "m_szLastPlaceName"  # nome que o jogo dá ao lugar: Banana, Jungle...
    places = demo.ticks([place]).filter(pl.col("tick").is_in(ticks)).select("tick", "steamid", place)
    named = {(t, s): p or None for t, s, p in places.iter_rows()}
    snaps = demo.snapshots(ticks=ticks).filter(pl.col("steamid") > 0).select(cols)
    for s in snaps.iter_rows(named=True):
        s["place"] = named.get((s["tick"], s["steamid"]))
        frames.setdefault(s["tick"], {})[s["steamid"]] = s
    return frames


def _describe_throw(first: dict, second: dict, states: dict, rate: float) -> dict | None:
    """Como a granada foi jogada: posição, mira, botão, movimento e pulo.

    A posição é a do chão antes do pulo. O botão sai da velocidade com que ela deixa a mão, sem o
    impulso do jogador: cerca de 675 (esquerdo), 440 (os dois) e 205 (direito) unidades por segundo.
    """
    tick, who = first["start_tick"], first["thrower_steamid"]
    now = states.get((tick, who))
    seconds = (second["tick"] - first["tick"]) / rate
    if not now or seconds <= 0 or any(p[c] is None for p in (first, second) for c in "xyz"):
        return None
    body = [now[f"velocity_{c}"] or 0 for c in "xyz"]
    speed = math.dist([(second[c] - first[c]) / seconds for c in "xyz"], [1.25 * v for v in body])
    moving = math.hypot(*body[:2])
    ground = now
    if now["is_jumping"]:
        before = (states.get((t, who)) for t in range(tick - 1, tick - THROW_TICKS - 1, -1))
        ground = next((s for s in before if s and not s["is_jumping"]), now)
    direction = ""
    if moving >= MOVING_SPEED:
        turn = math.degrees(math.atan2(body[1], body[0])) - now["yaw"]
        direction = ("W", "WA", "A", "SA", "S", "SD", "D", "WD")[round(turn / 45) % 8]
    movement = "crouch" if ground["is_crouched"] else "stand"
    if direction and movement == "stand":
        movement = "walk" if now["is_walking"] else "run"
    return {
        **{c: round(ground[c], 2) for c in "xyz"},
        "pitch": round(now["pitch"], 2), "yaw": round(now["yaw"], 2),
        "button": "left" if speed > 555 else "both" if speed > 320 else "right",
        "movement": movement, "direction": direction, "jump": bool(now["is_jumping"]),
    }  # fmt: skip


def _throws(demo: Demo, df: pl.DataFrame, rate: float) -> dict[tuple, dict | None]:
    start: dict[tuple, list[dict]] = {}
    for n in df.filter(pl.col("tick") - pl.col("start_tick") < 8).iter_rows(named=True):
        start.setdefault((n["entity_id"], n["entity_serial"], n["start_tick"]), []).append(n)
    ticks = {t for k in start for t in range(k[2] - THROW_TICKS, k[2] + 1)}
    cols = ["tick", "steamid", "x", "y", "z", "velocity_x", "velocity_y", "velocity_z", "pitch", "yaw"]
    cols += ["is_jumping", "is_crouched", "is_walking"]
    snaps = demo.snapshots(ticks=sorted(ticks)).filter(pl.col("x").is_not_null()).select(cols)
    states = {(s["tick"], s["steamid"]): s for s in snaps.iter_rows(named=True)}
    return {k: _describe_throw(p[0], p[1], states, rate) for k, p in start.items() if len(p) > 1}


def _nades(demo: Demo, rate: float) -> list[dict]:
    """Trajetória de cada granada, do arremesso até estourar ou parar."""
    entity = ["entity_id", "entity_serial"]
    age = pl.col("tick") - pl.col("start_tick")
    df = demo.grenades.sort("tick")
    throws = _throws(demo, df, rate)
    df = df.filter(
        (age % REPLAY_STEP == 0) | (pl.col("tick") == pl.col("tick").max().over(entity))
    )
    out: dict[tuple, dict] = {}
    for n in df.iter_rows(named=True):
        if n["x"] is None:
            continue
        key = (n["entity_id"], n["entity_serial"], n["start_tick"])
        nade = out.setdefault(
            key,
            {
                "type": n["type"], "side": SIDES.get(n["thrower_side"]),
                "thrower": n["thrower_steamid"], "path": [], "throw": throws.get(key),
            },  # fmt: skip
        )
        nade["path"].append([n["tick"], round(n["x"]), round(n["y"]), round(n["z"])])
    return list(out.values())


def _death_context(kill: dict, players: dict[int, dict]) -> None:
    """Anota a situação da vítima logo antes de morrer."""
    victim = players.get(kill["victim_steamid"])
    if not victim or victim["side"] not in SIDES:
        return
    alive = [
        p
        for sid, p in players.items()
        if sid != kill["victim_steamid"] and p["health"] > 0 and p["side"] in SIDES
    ]
    mates = [p for p in alive if p["side"] == victim["side"]]
    here = [victim[c] for c in "xyz"]
    kill["mates_alive"] = len(mates)
    kill["enemies_alive"] = len(alive) - len(mates)
    kill["mate_distance"] = (
        min(math.dist(here, [p[c] for c in "xyz"]) for p in mates) * 0.0254 if mates else None
    )
    kill["victim_weapon"] = victim["active_weapon"]
    kill["victim_reloading"] = bool(victim["is_reloading"])


def parse(path: str) -> MatchData:
    demo = Demo(path)
    demo.load("rounds", "kills", "damages", "blinds", "shots", "round_economy", "players")
    rounds = _rounds(demo.rounds)
    if not rounds:
        raise ValueError("A demo não contém rodadas completas.")
    kills = _rows(demo.kills, rounds)
    shots = _rows(demo.shots, rounds)

    ticks = {r["freeze_end"] for r in rounds} | {r["end"] for r in rounds}
    ticks |= {s["tick"] for s in shots} | {k["tick"] - 1 for k in kills}
    snaps = demo.snapshots(ticks=sorted(ticks)).filter(pl.col("steamid") > 0)
    state = {(s["tick"], s["steamid"]): s for s in snaps.iter_rows(named=True)}

    by_tick: dict[int, dict[int, dict]] = {}
    for (tick, sid), s in state.items():
        by_tick.setdefault(tick, {})[sid] = s

    for shot in shots:
        s = state.get((shot["tick"], shot["steamid"]))
        has_speed = s and s["velocity_x"] is not None and s["velocity_y"] is not None
        shot["speed"] = math.hypot(s["velocity_x"], s["velocity_y"]) if has_speed else None
    for kill in kills:
        s = state.get((kill["tick"] - 1, kill["victim_steamid"]))
        nades = ("flashbangs", "smoke_grenades", "he_grenades", "fire_grenades")
        kill["victim_util"] = sum(s[n] or 0 for n in nades) if s else 0
        _death_context(kill, by_tick.get(kill["tick"] - 1, {}))

    roster: dict[int, dict[int, str]] = {r["num"]: {} for r in rounds}
    for r in rounds:
        for tick in (r["end"], r["freeze_end"]):  # o fim do freeze time tem prioridade
            for s in by_tick.get(tick, {}).values():
                if s["side"] in SIDES:
                    roster[r["num"]][s["steamid"]] = SIDES[s["side"]]

    mode, ratings = _ranks(demo)
    header = demo.header
    duration = header["playback_time"]
    rate = header["playback_ticks"] / duration if duration else 64.0
    windows = _windows(rounds, rate)
    return MatchData(
        map_name=header["map_name"],
        duration=duration,
        mode=mode,
        tick_rate=rate,
        rounds=rounds,
        roster=roster,
        buys={
            (e["round_num"], SIDES[e["side"]]): e["buy_type"]
            for e in demo.round_economy.iter_rows(named=True)
        },
        kills=kills,
        damages=_rows(demo.damages, rounds),
        blinds=_rows(demo.blinds, rounds),
        shots=shots,
        names={p["steamid"]: p["name"] for p in demo.players.iter_rows(named=True) if p["steamid"]},
        ratings=ratings,
        windows=windows,
        frames=_frames(demo, windows),
        nades=_nades(demo, rate),
        smokes=demo.smokes.filter(pl.col("x").is_not_null()).to_dicts(),
        fires=demo.fires.filter(pl.col("x").is_not_null()).to_dicts(),
        bomb=demo.bomb.sort("tick").to_dicts(),
    )
