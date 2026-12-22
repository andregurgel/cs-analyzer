"""API HTTP local e entrega do frontend compilado."""

import json
from collections import Counter, defaultdict
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, config, db, diagnostics, goals, insights, jobs, lineups, places, practice, review, updates
from .ai import service
from .analysis.mistakes import KINDS
from .deps import local_action
from .ai.providers import AIError

from awpy import data as awpy_data


@asynccontextmanager
async def lifespan(_: FastAPI):
    jobs.startup()
    practice.cleanup()
    yield
    jobs.shutdown()


app = FastAPI(title="CS Analyzer", lifespan=lifespan)
# Sem login: só aceita o próprio computador e recusa ações disparadas por outros sites.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.include_router(lineups.router)


@app.exception_handler(AIError)
def ai_error(_, exc: AIError):
    return JSONResponse({"detail": str(exc)}, 400)


def steam_id() -> int | None:
    saved = db.get_setting("steam_id")
    return int(saved) if saved else config.active_steam_id()


def require_steam_id() -> int:
    if (me := steam_id()) is None:
        raise HTTPException(409, "Abra a Steam e sincronize para identificar sua conta.")
    return me


def my_matches(con, me: int, mode: str = "premier", map_: str | None = None, last: int = 0):
    rows = con.execute(
        """SELECT m.id, m.played_at, m.map, m.mode, m.duration, p.name, p.team, p.rounds_won,
                  p.rounds_lost, p.rating, p.rating_after
           FROM matches m JOIN players p ON p.match_id = m.id AND p.steamid = ?
           WHERE m.status = 'done' AND (? = 'all' OR m.mode = ?) AND (? IS NULL OR m.map = ?)
           ORDER BY m.played_at DESC LIMIT ?""",
        (me, mode, mode, map_, map_, last or -1),
    )
    return [dict(r) for r in rows]


def load_tallies(con, ids: list[str]) -> list[dict]:
    marks = ",".join("?" * len(ids))
    rows = con.execute(f"SELECT * FROM tallies WHERE match_id IN ({marks})", ids)
    return [{**dict(r), "counts": Counter(json.loads(r["counts"]))} for r in rows]


def total(rows) -> Counter:
    out = Counter()
    for r in rows:
        out.update(r["counts"])
    return out


def split(rows: list[dict], me: int) -> tuple[Counter, Counter]:
    """(minhas contagens, contagens dos outros jogadores)."""
    mine = total(r for r in rows if r["steamid"] == me)
    return mine, total(r for r in rows if r["steamid"] != me)


def summary(counts: Counter) -> dict:
    c = insights.complete(counts)
    values = {m.key: m.value(c) for m in insights.METRICS}
    return {k: c[k] for k in ("kills", "deaths", "assists")} | {
        k: values[k] for k in ("adr", "kast", "hs", "kd")
    }


def result(m: dict) -> str:
    diff = m["rounds_won"] - m["rounds_lost"]
    return "win" if diff > 0 else "loss" if diff < 0 else "tie"


@app.get("/api/status")
def status():
    me = steam_id()
    with db.connect() as con:
        counts = dict(con.execute("SELECT status, COUNT(*) FROM matches GROUP BY status").fetchall())
        name = con.execute(
            "SELECT p.name FROM players p JOIN matches m ON m.id = p.match_id"
            " WHERE p.steamid = ? ORDER BY m.played_at DESC LIMIT 1",
            (me,),
        ).fetchone()
        errors = con.execute("SELECT id, path, error FROM matches WHERE status='error'").fetchall()
    return {
        "steam_id": str(me) if me else None,
        "name": name["name"] if name else None,
        "sync": jobs.sync_state(),
        "pending": counts.get("queued", 0) + counts.get("processing", 0),
        "done": counts.get("done", 0),
        "errors": [dict(e) for e in errors],
    }


@app.post("/api/sync", status_code=202, dependencies=[Depends(local_action)])
def sync():
    if not jobs.start_sync():
        raise HTTPException(409, "Já existe uma sincronização em andamento.")


@app.post("/api/sync/auto", dependencies=[Depends(local_action)])
def sync_on_open():
    """Chamado quando a página abre. Não faz nada se estiver desligado ou se acabou de sincronizar."""
    return {"started": jobs.start_sync(auto=True)}


class SettingsChanges(BaseModel):
    auto_sync: bool | None = None
    keep_demos: int | None = Field(None, ge=1, le=1000)


@app.get("/api/settings")
def app_settings():
    return {
        "version": __version__, "auto_sync": jobs.auto_sync(), "keep_demos": jobs.keep_demos(),
        "demos": [d["size"] for d in jobs.stored_demos()],
    }  # fmt: skip


@app.patch("/api/settings", dependencies=[Depends(local_action)])
def update_settings(body: SettingsChanges):
    if body.auto_sync is not None:
        db.set_setting("auto_sync", "1" if body.auto_sync else "0")
    if "keep_demos" in body.model_fields_set:
        db.set_setting("keep_demos", str(body.keep_demos or ""))
        jobs.start_cleaning()
    return app_settings()


@app.get("/api/updates")
def get_updates(force: bool = False):
    return updates.overview(force)


@app.get("/api/diagnostics", response_class=PlainTextResponse)
def get_diagnostics():
    return diagnostics.report()


class Goal(BaseModel):
    max: int = Field(ge=0, le=20)


@app.get("/api/goals")
def get_goals(me: int = Depends(require_steam_id)):
    with db.connect() as con:
        return goals.overview(con, me, my_matches(con, me))


@app.put("/api/goals/{kind}", dependencies=[Depends(local_action)])
def save_goal(kind: str, body: Goal, me: int = Depends(require_steam_id)):
    if kind not in KINDS:
        raise HTTPException(404, "Meta desconhecida.")
    with db.connect() as con:
        if not goals.save(con, me, kind, body.max):
            raise HTTPException(409, f"Você já tem {goals.MAX_GOALS} metas. Remova uma antes de criar outra.")
    return get_goals(me)


@app.delete("/api/goals/{kind}", dependencies=[Depends(local_action)])
def remove_goal(kind: str, me: int = Depends(require_steam_id)):
    with db.connect() as con:
        goals.remove(con, me, kind)
    return get_goals(me)


@app.post("/api/import", status_code=202, dependencies=[Depends(local_action)])
def import_demos():
    jobs.start_import(retry_errors=True)


@app.get("/api/matches")
def matches(mode: str = "premier", me: int = Depends(require_steam_id)):
    with db.connect() as con:
        rows = my_matches(con, me, mode)
        mine = defaultdict(list)
        for t in load_tallies(con, [m["id"] for m in rows]):
            if t["steamid"] == me:
                mine[t["match_id"]].append(t)
        kept = goals.by_match(con, me, rows)
    return [
        {**m, "result": result(m), **summary(total(mine[m["id"]])), "goals": kept.get(m["id"], [])}
        for m in rows
    ]


@app.get("/api/matches/{match_id}")
def match(match_id: str, me: int = Depends(require_steam_id)):
    with db.connect() as con:
        history = my_matches(con, me, "all")
        info = next((m for m in history if m["id"] == match_id), None)
        if info is None:
            raise HTTPException(404, "Partida não encontrada.")
        tallies = load_tallies(con, [match_id])
        previous = [
            m["id"]
            for m in history
            if m["mode"] == info["mode"] and m["played_at"] < info["played_at"]
        ][:20]
        past, _ = split(load_tallies(con, previous), me)
        players = con.execute("SELECT * FROM players WHERE match_id = ?", (match_id,)).fetchall()
        rounds = con.execute(
            "SELECT * FROM rounds WHERE match_id = ? ORDER BY num", (match_id,)
        ).fetchall()
        kills = con.execute(
            "SELECT * FROM kills WHERE match_id = ? ORDER BY tick", (match_id,)
        ).fetchall()
        mistakes = review.load(con, [match_id], me)
        kept = goals.by_match(con, me, [info] if info["mode"] == "premier" else [])
    # O lado do time em cada rodada vem de qualquer companheiro que matou ou morreu nela.
    mates = {p["steamid"] for p in players if p["team"] == info["team"]}
    sides = {}
    for k in kills:
        for who in ("attacker", "victim"):
            if k[who] in mates and k[f"{who}_side"]:
                sides[k["round"]] = k[f"{who}_side"]
    my_kills = [k for k in kills if me in (k["attacker"], k["victim"])]
    by_player = defaultdict(list)
    for t in tallies:
        by_player[t["steamid"]].append(t)
    mine, lobby = split(tallies, me)
    return {
        "info": {**info, "result": result(info)},
        "goals": kept.get(match_id, []),
        "radar": _radar_scale(info["map"]),
        "scoreboard": sorted(
            (
                {
                    "steamid": str(p["steamid"]), "name": p["name"], "rating": p["rating"],
                    "mine": p["team"] == info["team"], "me": p["steamid"] == me,
                    **summary(total(by_player[p["steamid"]])),
                }
                for p in players
            ),
            key=lambda p: (not p["mine"], -(p["adr"] or 0)),
        ),
        "rounds": [
            {
                "num": r["num"], "winner": r["winner"], "reason": r["reason"],
                "side": sides.get(r["num"]),
                "buy_ct": r["buy_ct"], "buy_t": r["buy_t"],
                "mistakes": [review.describe(m) for m in mistakes if m["round"] == r["num"]],
                "events": [_event(k, me) for k in my_kills if k["round"] == r["num"]],
            }
            for r in rounds
        ],
        "metrics": insights.table(mine, lobby),
        "history": {m["key"]: m["value"] for m in insights.table(past, Counter())},
        "history_matches": len(previous),
        "review": review.match(
            mistakes, mine, lobby, {r["num"]: sides.get(r["num"]) == r["winner"] for r in rounds}
        ),
    }  # fmt: skip


@app.get("/api/matches/{match_id}/replay/{num}")
def replay(match_id: str, num: int):
    with db.connect() as con:
        row = con.execute(
            "SELECT data FROM replays WHERE match_id = ? AND round = ?", (match_id, num)
        ).fetchone()
    if row is None:
        raise HTTPException(404, "O replay desta rodada ainda não está disponível.")
    # Já está compactado no banco: o navegador descompacta.
    return Response(row["data"], media_type="application/json", headers={"Content-Encoding": "gzip"})


class Connection(BaseModel):
    provider: str
    key: str | None = Field(None, repr=False)
    base_url: str | None = None


class AIChanges(BaseModel):
    provider: str | None = None
    model: str | None = None
    limit: int | None = Field(None, ge=0, le=10000)


@app.get("/api/ai/config")
def ai_config():
    return service.public_config()


@app.get("/api/ai/models")
def ai_models(provider: str):
    return service.models(provider)


@app.post("/api/ai/connect", dependencies=[Depends(local_action)])
def ai_connect(body: Connection):
    return service.connect(body.provider, body.key, body.base_url)


@app.patch("/api/ai/config", dependencies=[Depends(local_action)])
def ai_update(body: AIChanges):
    service.update(body.model_dump(exclude_unset=True))
    return service.public_config()


@app.delete("/api/ai/key/{provider}", dependencies=[Depends(local_action)])
def ai_remove_key(provider: str):
    service.remove_key(provider)
    return service.public_config()


@app.get("/api/matches/{match_id}/ai")
def match_ai(match_id: str, me: int = Depends(require_steam_id)):
    detail = match(match_id, me)
    provider, model = service.current()
    return {
        **service.state(match_id),
        "configured": service.ready(), "provider": provider, "model": model,
        "estimate": service.match_estimate(detail),
        "review": service.review(match_id, detail["scoreboard"]),
    }  # fmt: skip


@app.post("/api/matches/{match_id}/ai", status_code=202, dependencies=[Depends(local_action)])
def start_match_ai(match_id: str, me: int = Depends(require_steam_id)):
    service.start_match(match_id, match(match_id, me))


@app.get("/api/ai/evolution")
def evolution_ai(me: int = Depends(require_steam_id)):
    with db.connect() as con:
        found = my_matches(con, me)
    provider, model = service.current()
    return {
        **service.state("evolution"), "configured": service.ready(), "provider": provider,
        **service.evolution(found),
    }  # fmt: skip


@app.post("/api/ai/evolution", status_code=202, dependencies=[Depends(local_action)])
def start_evolution_ai(me: int = Depends(require_steam_id)):
    with db.connect() as con:
        found = my_matches(con, me)
        mine, lobby = split(load_tallies(con, [m["id"] for m in found[:20]]), me)
    service.start_evolution(found, insights.table(mine, lobby))


def _radar_scale(name: str) -> dict | None:
    """Como converter coordenadas do jogo em posição no radar."""
    try:
        meta = map_data().get(name)
    except (OSError, RuntimeError):
        return None
    if not meta:
        return None
    return {**{k: meta[k] for k in ("pos_x", "pos_y", "scale")}, "lower": _lower_limit(name)}


def _event(k, me: int) -> dict:
    killed = k["attacker"] == me and k["victim"] != me
    return {
        "type": "kill" if killed else "death",
        "other": k["victim_name"] if killed else k["attacker_name"],
        "side": k["attacker_side"] if killed else k["victim_side"],
        "weapon": k["weapon"], "headshot": bool(k["headshot"]), "opening": bool(k["opening"]),
        "is_trade": bool(k["is_trade"]), "traded": bool(k["traded"]),
        "tick": k["tick"], "seconds": k["seconds"], "distance": k["distance"], "util_left": k["victim_util"],
    }  # fmt: skip


@app.get("/api/overview")
def overview(
    map: str | None = None,
    side: str | None = Query(None, pattern="^(CT|T)$"),
    buy: str | None = Query(None, pattern="^(pistol|eco|force|full)$"),
    last: int = Query(20, ge=0),
    me: int = Depends(require_steam_id),
):
    with db.connect() as con:
        found = my_matches(con, me, "premier", map, last)
        ids = [m["id"] for m in found]
        everything = load_tallies(con, ids)
        marks = ",".join("?" * len(ids))
        kills = con.execute(
            f"SELECT * FROM kills WHERE match_id IN ({marks}) AND (attacker = ? OR victim = ?)",
            (*ids, me, me),
        ).fetchall()
        mistakes = review.load(con, ids, me)
    maps = {m["id"]: m["map"] for m in found}
    rows = [r for r in everything if side in (None, r["side"]) and buy in (None, r["buy"])]

    segments = [("no geral", *split(rows, me), insights.OVERALL)]
    if not side:
        segments += [
            (f"de {s}", *split([r for r in rows if r["side"] == s], me), insights.BY_SIDE)
            for s in ("CT", "T")
        ]
    for name in sorted(set(maps.values())) if not map else []:
        in_map = [r for r in rows if maps[r["match_id"]] == name]
        segments.append((f"na {pretty(name)}", *split(in_map, me), insights.BY_MAP))
        for s in ("CT", "T") if not side else ():
            part = [r for r in in_map if r["side"] == s]
            segments.append((f"de {s} na {pretty(name)}", *split(part, me), insights.BY_MAP))

    by_match = defaultdict(list)
    for r in rows:
        if r["steamid"] == me:
            by_match[r["match_id"]].append(r)
    trend = []
    for m in reversed(found):
        c = insights.complete(total(by_match[m["id"]]))
        trend.append(
            {
                "id": m["id"], "played_at": m["played_at"], "map": m["map"], "result": result(m),
                "rating": m["rating_after"] or m["rating"],
                **{x.key: x.value(c) for x in insights.METRICS},
            }  # fmt: skip
        )
    return {
        "matches": len(found),
        "metrics": insights.table(segments[0][1], segments[0][2]),
        "insights": insights.generate(segments, "média do lobby"),
        "habits": review.habits(
            segments[0][1],
            segments[0][2],
            [m for m in mistakes if side in (None, m["side"]) and buy in (None, m["buy"])],
            {m["id"]: m for m in found},
        ),
        "trend": trend,
        "maps": _maps(found, rows, me),
        "weapons": _weapons(kills, me, side),
        "distances": _distances(kills, me, side),
    }


def pretty(map_name: str) -> str:
    return map_name.split("_", 1)[-1].replace("_", " ").title()


def _maps(found: list[dict], rows: list[dict], me: int) -> list[dict]:
    out = []
    for name in sorted({m["map"] for m in found}):
        played = [m for m in found if m["map"] == name]
        ids = {m["id"] for m in played}
        mine = [r for r in rows if r["steamid"] == me and r["match_id"] in ids]
        entry = {"map": name, "matches": len(played), "wins": sum(result(m) == "win" for m in played)}
        entry |= summary(total(mine))
        for s in ("CT", "T"):
            c = total(r for r in mine if r["side"] == s)
            entry[f"rounds_{s.lower()}"] = c["rounds"]
            entry[f"win_{s.lower()}"] = 100 * c["rounds_won"] / c["rounds"] if c["rounds"] else None
        out.append(entry)
    return sorted(out, key=lambda e: -e["matches"])


def _mine(kills, me: int, side: str | None):
    """Meus duelos: (é kill, linha), sem fogo amigo, suicídio ou queda."""
    for k in kills:
        killed = k["attacker"] == me
        my_side = k["attacker_side"] if killed else k["victim_side"]
        if k["attacker_side"] and k["attacker_side"] != k["victim_side"] and side in (None, my_side):
            yield killed, k


def _weapons(kills, me: int, side: str | None) -> list[dict]:
    stats = defaultdict(Counter)
    for killed, k in _mine(kills, me, side):
        stats[k["weapon"]]["kills" if killed else "deaths"] += 1
        stats[k["weapon"]]["headshots"] += killed and k["headshot"]
    rows = [{"weapon": w, **{x: c[x] for x in ("kills", "deaths", "headshots")}} for w, c in stats.items()]
    return sorted(rows, key=lambda r: (-r["kills"], -r["deaths"]))[:12]


def _distances(kills, me: int, side: str | None) -> list[dict]:
    bands = [("até 10 m", 0, 10), ("10 a 20 m", 10, 20), ("20 a 30 m", 20, 30), ("mais de 30 m", 30, 1e9)]
    duels = [(killed, k["distance"]) for killed, k in _mine(kills, me, side) if k["distance"] is not None]
    return [
        {
            "band": label,
            "kills": sum(killed for killed, d in duels if lo <= d < hi),
            "deaths": sum(not killed for killed, d in duels if lo <= d < hi),
        }
        for label, lo, hi in bands
    ]


@lru_cache(maxsize=1)
def map_data() -> dict:
    return awpy_data.map_data()


def _lower_limit(name: str) -> float | None:
    sections = map_data().get(name, {}).get("verticalsections") or {}
    return float(sections["lower"]["AltitudeMax"]) if "lower" in sections else None


@app.get("/api/positions")
def positions(
    map: str,
    side: str | None = Query(None, pattern="^(CT|T)$"),
    opening: bool = False,
    last: int = Query(0, ge=0),
    me: int = Depends(require_steam_id),
):
    try:
        meta = map_data().get(map)
    except (OSError, RuntimeError) as exc:
        raise HTTPException(502, "Não foi possível baixar os dados dos mapas.") from exc
    if meta is None:
        raise HTTPException(404, "Não há radar para este mapa.")
    with db.connect() as con:
        ids = [m["id"] for m in my_matches(con, me, "premier", map, last)]
        marks = ",".join("?" * len(ids))
        kills = con.execute(
            f"SELECT * FROM kills WHERE match_id IN ({marks}) AND (attacker = ? OR victim = ?)",
            (*ids, me, me),
        ).fetchall()
    limit, points = _lower_limit(map), []
    for killed, k in _mine(kills, me, side):
        x, y, z = (k["ax"], k["ay"], k["az"]) if killed else (k["vx"], k["vy"], k["vz"])
        if x is None or (opening and not k["opening"]):
            continue
        points.append(
            {
                "type": "kill" if killed else "death",
                # fração da largura do radar (1024 px na escala do mapa)
                "x": (x - meta["pos_x"]) / meta["scale"] / 1024,
                "y": (meta["pos_y"] - y) / meta["scale"] / 1024,
                "level": "lower" if limit is not None and z < limit else "upper",
                "side": k["attacker_side"] if killed else k["victim_side"],
                "weapon": k["weapon"], "round": k["round"], "seconds": k["seconds"],
                "opening": bool(k["opening"]), "traded": bool(k["traded"]),
                "match_id": k["match_id"],
                "other": k["victim_name"] if killed else k["attacker_name"],
            }  # fmt: skip
        )
    return {"matches": len(ids), "has_lower": limit is not None, "points": points}


@app.get("/api/maps/{name}")
def map_scale(name: str):
    return _radar_scale(name)


@app.get("/api/maps/{name}/place")
def map_place(name: str, x: float, y: float, z: float | None = None, level: str = "upper"):
    """Nome do lugar marcado no mapa; null quando o jogo não tem nome para ele."""
    try:
        return {"name": places.find(name, x, y, z, level, _lower_limit(name))}
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(502, "Não foi possível baixar os nomes dos lugares.") from exc


@app.get("/api/radar/{name}/{level}")
def radar(name: str, level: str):
    try:
        if name not in map_data():  # também impede caminhos arbitrários
            raise HTTPException(404, "Mapa desconhecido.")
        path = awpy_data.radar_path(name)
    except (OSError, RuntimeError) as exc:
        raise HTTPException(502, "Não foi possível baixar o radar.") from exc
    if level == "lower" and _lower_limit(name) is not None:
        path = path.with_name(f"{name}_lower.png")
    return FileResponse(path, headers={"Cache-Control": "max-age=86400"})


if config.FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIST, html=True))
