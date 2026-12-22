"""Acervo pessoal de granadas: arremessos, prints e execuções."""

import base64
import binascii
import gzip
import json
import math
import re
import time
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, ValidationError, field_validator

from . import db, places, practice
from .deps import local_action

MAX_PHOTO = 8 * 1024 * 1024
MAX_IMPORT = 300 * 1024 * 1024
MAGIC = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png"}
PLACE_DISTANCE = 400  # unidades do jogo até o lugar com nome mais próximo

Kind = Literal["stand", "aim", "result"]
Side = Literal["CT", "T", ""]
Text = Field("", max_length=2000)
Short = Field("", max_length=120)

_NUMBER = r"(-?\d{1,6}(?:\.\d+)?)"
_COMMAND = re.compile(
    rf"\s*(setpos|setpos_exact)\s+{_NUMBER}\s+{_NUMBER}\s+{_NUMBER}\s*;\s*"
    rf"setang(?:_exact)?\s+{_NUMBER}\s+{_NUMBER}(?:\s+{_NUMBER})?\s*;?\s*"
)


def parse_command(text: str) -> tuple[str, list[float]] | None:
    """Lê a saída do getpos. O comando é remontado: nada além de números vai para o console."""
    if not (found := _COMMAND.fullmatch(text)):
        return None
    x, y, z, pitch, yaw = found.group(2, 3, 4, 5, 6)
    return f"{found[1]} {x} {y} {z};setang {pitch} {yaw} 0", [float(x), float(y), float(z)]


class Mark(BaseModel):
    """Ponto no mapa, em unidades do jogo."""

    x: float = Field(ge=-20000, le=20000, allow_inf_nan=False)
    y: float = Field(ge=-20000, le=20000, allow_inf_nan=False)
    level: Literal["upper", "lower"] = "upper"


class Lineup(BaseModel):
    map: str = Field(pattern=f"^{practice.MAP_NAME.pattern}$")
    side: Side = ""
    type: Literal["smoke", "flashbang", "he", "molotov", "decoy"]
    name: str = Field(min_length=1, max_length=120)
    origin: str = Short
    button: Literal["left", "right", "both"] = "left"
    movement: Literal["stand", "crouch", "walk", "run"] = "stand"
    direction: Literal["", "W", "A", "S", "D", "WA", "WD", "SA", "SD"] = ""
    jump: bool = False
    detail: str = Short
    notes: str = Text
    link: str = Field("", max_length=500, pattern=r"^(https?://\S+)?$")
    video_start: int = Field(0, ge=0, le=36000)
    command: str = Field("", max_length=300)
    from_mark: Mark | None = None  # só vale sem o getpos, que é exato
    to_mark: Mark | None = None  # vale mais que o fim da trajetória gravada
    status: Literal["learn", "ready", "broken"] = "learn"
    favorite: bool = False

    @field_validator("name", "origin", "detail", "notes", "link", "command", mode="before")
    @classmethod
    def strip(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("command")
    @classmethod
    def only_position(cls, value: str) -> str:
        if not value:
            return ""
        if not (found := parse_command(value)):
            raise ValueError("Cole o resultado do getpos, no formato setpos …;setang …")
        return found[0]


class LineupChanges(BaseModel):
    status: Literal["learn", "ready", "broken"] | None = None
    favorite: bool | None = None


class Step(BaseModel):
    lineup: int
    note: str = Short


class Execution(BaseModel):
    map: str = Field(pattern=f"^{practice.MAP_NAME.pattern}$")
    side: Side = ""
    name: str = Field(min_length=1, max_length=120)
    notes: str = Text
    favorite: bool = False
    steps: list[Step] = Field(max_length=20)


class FromReplay(BaseModel):
    match_id: str
    round: int
    nade: int = Field(ge=0)


class Practice(BaseModel):
    map: str


router = APIRouter(prefix="/api/grenades")
action = [Depends(local_action)]


def photo_type(data: bytes) -> str | None:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((mime for magic, mime in MAGIC.items() if data.startswith(magic)), None)


def _lineups(con, where: str = "", args: tuple = ()) -> list[dict]:
    photos: dict[int, dict] = {}
    for p in con.execute("SELECT lineup_id, kind, at FROM lineup_photos"):
        photos.setdefault(p["lineup_id"], {})[p["kind"]] = p["at"]
    out = []
    for r in con.execute(f"SELECT * FROM lineups {where} ORDER BY favorite DESC, name, id", args):
        row = dict(r)
        row |= {
            "jump": bool(row["jump"]), "favorite": bool(row["favorite"]),
            **{c: json.loads(row[c]) if row[c] else None for c in ("path", "from_mark", "to_mark")},
            "photos": photos.get(row["id"], {}),
        }  # fmt: skip
        position = parse_command(row["command"]) if row["command"] else None
        row["start"] = position[1] if position else None
        out.append(row)
    return out


def _executions(con) -> list[dict]:
    steps: dict[int, list] = {}
    for s in con.execute("SELECT * FROM execution_steps ORDER BY execution_id, position"):
        steps.setdefault(s["execution_id"], []).append({"lineup": s["lineup_id"], "note": s["note"]})
    rows = con.execute("SELECT * FROM executions ORDER BY favorite DESC, name, id")
    return [{**dict(r), "favorite": bool(r["favorite"]), "steps": steps.get(r["id"], [])} for r in rows]


def _insert(con, table: str, row: dict) -> int:
    cols = list(row)
    sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})"
    return con.execute(sql, [row[c] for c in cols]).lastrowid


def _update(con, table: str, id_: int, row: dict) -> None:
    if not row:
        return
    sets = ",".join(f"{c} = ?" for c in row)
    if not con.execute(f"UPDATE {table} SET {sets} WHERE id = ?", [*row.values(), id_]).rowcount:
        raise HTTPException(404, "Não encontrado no acervo.")


def _row(body: BaseModel) -> dict:
    row = body.model_dump(exclude={"steps"})
    return {k: json.dumps(v) if isinstance(v, dict) else v for k, v in row.items()}


def _new(body: BaseModel, uid: str | None = None, **extra) -> dict:
    row = _row(body)
    return {**row, "uid": uid or uuid.uuid4().hex, "created_at": int(time.time()), **extra}


def _save_steps(con, id_: int, map_: str, steps: list[tuple[int, str]]) -> None:
    known = {r["id"] for r in con.execute("SELECT id FROM lineups WHERE map = ?", (map_,))}
    if any(lineup not in known for lineup, _ in steps):
        raise HTTPException(400, "A execução tem uma granada de outro mapa ou que não existe mais.")
    con.execute("DELETE FROM execution_steps WHERE execution_id = ?", (id_,))
    con.executemany(
        "INSERT INTO execution_steps VALUES (?, ?, ?, ?)",
        [(id_, i, lineup, note) for i, (lineup, note) in enumerate(steps)],
    )


@router.get("")
def collection():
    with db.connect() as con:
        return {"lineups": _lineups(con), "executions": _executions(con)}


@router.post("", status_code=201, dependencies=action)
def create(body: Lineup):
    with db.connect() as con:
        tested = int(time.time()) if body.status == "ready" else None
        return {"id": _insert(con, "lineups", _new(body, tested_at=tested))}


@router.put("/{id_:int}", status_code=204, dependencies=action)
def update(id_: int, body: Lineup):
    with db.connect() as con:
        old = con.execute("SELECT * FROM lineups WHERE id = ?", (id_,)).fetchone()
        if old is None:
            raise HTTPException(404, "Granada não encontrada.")
        if old["map"] != body.map and con.execute(
            "SELECT 1 FROM execution_steps WHERE lineup_id = ?", (id_,)
        ).fetchone():
            raise HTTPException(400, "Esta granada faz parte de uma execução. Tire-a de lá para trocar o mapa.")
        row = _row(body)
        if old["map"] != body.map or old["command"] != body.command:
            row["path"] = None  # a trajetória gravada era da posição anterior
        if body.status == "ready" and old["status"] != "ready":
            row["tested_at"] = int(time.time())
        _update(con, "lineups", id_, row)


@router.patch("/{id_:int}", status_code=204, dependencies=action)
def change(id_: int, body: LineupChanges):
    row = body.model_dump(exclude_none=True)
    if body.status == "ready":
        row["tested_at"] = int(time.time())
    with db.connect() as con:
        _update(con, "lineups", id_, row)


@router.delete("/{id_:int}", status_code=204, dependencies=action)
def remove(id_: int):
    with db.connect() as con:
        con.execute("DELETE FROM lineups WHERE id = ?", (id_,))


@router.get("/{id_:int}/photos/{kind}")
def photo(id_: int, kind: Kind):
    with db.connect() as con:
        row = con.execute(
            "SELECT mime, data FROM lineup_photos WHERE lineup_id = ? AND kind = ?", (id_, kind)
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Print não encontrado.")
    headers = {"Cache-Control": "max-age=31536000", "X-Content-Type-Options": "nosniff"}
    return Response(row["data"], media_type=row["mime"], headers=headers)


async def _body(request: Request, limit: int) -> bytes:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, f"O arquivo passa de {limit // 1024 // 1024} MB.")
    return bytes(data)


def _save_photo(con, id_: int, kind: str, data: bytes) -> None:
    if (mime := photo_type(data)) is None:
        raise HTTPException(400, "Use uma imagem PNG, JPEG ou WebP.")
    con.execute(
        "INSERT OR REPLACE INTO lineup_photos VALUES (?, ?, ?, ?, ?)",
        (id_, kind, time.time_ns() // 1_000_000, mime, data),
    )


@router.put("/{id_:int}/photos/{kind}", status_code=204, dependencies=action)
async def save_photo(id_: int, kind: Kind, request: Request):
    data = await _body(request, MAX_PHOTO)
    with db.connect() as con:
        if not con.execute("SELECT 1 FROM lineups WHERE id = ?", (id_,)).fetchone():
            raise HTTPException(404, "Granada não encontrada.")
        _save_photo(con, id_, kind, data)


@router.delete("/{id_:int}/photos/{kind}", status_code=204, dependencies=action)
def remove_photo(id_: int, kind: Kind):
    with db.connect() as con:
        con.execute("DELETE FROM lineup_photos WHERE lineup_id = ? AND kind = ?", (id_, kind))


@router.post("/executions", status_code=201, dependencies=action)
def create_execution(body: Execution):
    with db.connect() as con:
        id_ = _insert(con, "executions", _new(body))
        _save_steps(con, id_, body.map, [(s.lineup, s.note) for s in body.steps])
        return {"id": id_}


@router.put("/executions/{id_:int}", status_code=204, dependencies=action)
def update_execution(id_: int, body: Execution):
    with db.connect() as con:
        _update(con, "executions", id_, body.model_dump(exclude={"steps"}))
        _save_steps(con, id_, body.map, [(s.lineup, s.note) for s in body.steps])


@router.delete("/executions/{id_:int}", status_code=204, dependencies=action)
def remove_execution(id_: int):
    with db.connect() as con:
        con.execute("DELETE FROM executions WHERE id = ?", (id_,))


def _place_near(map_name: str, replays: list[dict], point: list[float]) -> str:
    """Nome que o jogo dá ao lugar: o de quem passou mais perto dali na partida."""
    best, name = PLACE_DISTANCE, ""
    for r in replays:
        for p in r["players"]:
            for x, y, z, place in zip(p["x"], p["y"], p["z"], p.get("place") or []):
                if place is None or x is None or y is None:
                    continue
                distance = math.dist((x, y, z or 0), point)
                if distance < best:
                    best, name = distance, r["places"][place]
    return places.label(map_name, name) if name else ""


@router.post("/from-replay", status_code=201, dependencies=action)
def from_replay(body: FromReplay):
    with db.connect() as con:
        match = con.execute("SELECT map FROM matches WHERE id = ?", (body.match_id,)).fetchone()
        rows = con.execute("SELECT round, data FROM replays WHERE match_id = ?", (body.match_id,)).fetchall()
        replays = {r["round"]: json.loads(gzip.decompress(r["data"])) for r in rows}
        nades = replays.get(body.round, {}).get("nades", [])
        nade = nades[body.nade] if body.nade < len(nades) else None
        throw = nade and nade.get("throw")
        if not match or not throw:
            raise HTTPException(404, "Esta partida não tem os dados do arremesso.")
        path = [p[1:] for p in nade["path"]]
        found = list(replays.values())
        lineup = Lineup(
            map=match["map"], side=nade["side"] or "", type=nade["type"],
            name=_place_near(match["map"], found, path[-1]) or "Sem nome",
            origin=_place_near(match["map"], found, [throw["x"], throw["y"], throw["z"]]),
            button=throw["button"], movement=throw["movement"], direction=throw["direction"],
            jump=throw["jump"],
            command="setpos_exact {x:.2f} {y:.2f} {z:.2f};setang {pitch:.2f} {yaw:.2f} 0".format(**throw),
        )  # fmt: skip
        return {"id": _insert(con, "lineups", _new(lineup, path=json.dumps(path)))}


@router.post("/practice", dependencies=action)
def start_practice(body: Practice):
    try:
        return practice.start(body.map)
    except practice.PracticeError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/export")
def export():
    """Arquivo único com granadas, prints e execuções, para guardar ou mandar a um amigo."""
    with db.connect() as con:
        lineups, executions = _lineups(con), _executions(con)
        uid = {x["id"]: x["uid"] for x in lineups}
        photos: dict[int, dict] = {}
        for p in con.execute("SELECT lineup_id, kind, data FROM lineup_photos"):
            photos.setdefault(p["lineup_id"], {})[p["kind"]] = base64.b64encode(p["data"]).decode()
    fields = [*Lineup.model_fields, "uid", "path"]
    content = {
        "app": "cs-analyzer", "format": 1,
        "lineups": [{**{f: x[f] for f in fields}, "photos": photos.get(x["id"], {})} for x in lineups],
        "executions": [
            {
                **{f: x[f] for f in ("uid", "map", "side", "name", "notes", "favorite")},
                "steps": [{"lineup": uid[s["lineup"]], "note": s["note"]} for s in x["steps"]],
            }
            for x in executions
        ],
    }  # fmt: skip
    headers = {"Content-Disposition": f'attachment; filename="granadas-cs-analyzer-{time.strftime('%Y-%m-%d')}.json"'}
    return Response(json.dumps(content, ensure_ascii=False), media_type="application/json", headers=headers)


def _path(value) -> str | None:
    if not isinstance(value, list) or len(value) > 2000:
        return None
    points = [[int(v) for v in p] for p in value]
    return json.dumps(points) if points and all(len(p) == 3 for p in points) else None


@router.post("/import", dependencies=action)
async def import_file(request: Request):
    """Só acrescenta: o que já está no acervo (mesmo uid) fica como está."""
    data = await _body(request, MAX_IMPORT)
    added = {"lineups": 0, "executions": 0}
    try:
        content = json.loads(data)
        if content.get("app") != "cs-analyzer" or content.get("format") != 1:
            raise ValueError("formato")
        with db.connect() as con:
            known = {r["uid"]: r["id"] for r in con.execute("SELECT uid, id FROM lineups")}
            for x in content["lineups"]:
                if (uid := str(x["uid"])[:64]) in known:
                    continue
                known[uid] = id_ = _insert(con, "lineups", _new(Lineup(**x), uid, path=_path(x.get("path"))))
                for kind, photo_data in x.get("photos", {}).items():
                    if kind in ("stand", "aim", "result"):
                        _save_photo(con, id_, kind, base64.b64decode(photo_data, validate=True)[: MAX_PHOTO + 1])
                added["lineups"] += 1
            old = {r["uid"] for r in con.execute("SELECT uid FROM executions")}
            for x in content["executions"]:
                if (uid := str(x["uid"])[:64]) in old:
                    continue
                steps = [Step(lineup=known[s["lineup"]], note=s["note"]) for s in x["steps"]]
                body = Execution(**{**x, "steps": steps})
                id_ = _insert(con, "executions", _new(body, uid))
                _save_steps(con, id_, body.map, [(s.lineup, s.note) for s in steps])
                added["executions"] += 1
    except (ValueError, KeyError, TypeError, AttributeError, binascii.Error, ValidationError) as exc:
        raise HTTPException(400, "Este arquivo não é um acervo do CS Analyzer ou está danificado.") from exc
    return added
