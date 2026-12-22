"""Persistência em SQLite."""

import gzip
import json
import sqlite3
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS matches (
    id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',   -- queued | processing | done | error
    error TEXT,
    version INTEGER,
    played_at INTEGER,
    map TEXT,
    mode TEXT,
    duration REAL
);
CREATE TABLE IF NOT EXISTS rounds (
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    num INTEGER NOT NULL, winner TEXT, reason TEXT,
    buy_ct TEXT, buy_t TEXT,
    PRIMARY KEY (match_id, num)
);
CREATE TABLE IF NOT EXISTS players (
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    steamid INTEGER NOT NULL, name TEXT, team INTEGER,
    rounds_won INTEGER, rounds_lost INTEGER,
    rating INTEGER, rating_after INTEGER,
    PRIMARY KEY (match_id, steamid)
);
-- Contagens somáveis por jogador, lado e tipo de compra. Toda métrica é uma razão entre somas.
CREATE TABLE IF NOT EXISTS tallies (
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    steamid INTEGER NOT NULL, side TEXT NOT NULL, buy TEXT NOT NULL,
    counts TEXT NOT NULL,
    PRIMARY KEY (match_id, steamid, side, buy)
);
CREATE TABLE IF NOT EXISTS kills (
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    round INTEGER, tick INTEGER, seconds REAL,
    attacker INTEGER, attacker_name TEXT, attacker_side TEXT,
    victim INTEGER, victim_name TEXT, victim_side TEXT,
    ax REAL, ay REAL, az REAL, vx REAL, vy REAL, vz REAL,
    weapon TEXT, headshot INTEGER, opening INTEGER, is_trade INTEGER, traded INTEGER,
    distance REAL, victim_util INTEGER
);
CREATE TABLE IF NOT EXISTS mistakes (
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    round INTEGER, tick INTEGER, seconds REAL, steamid INTEGER, side TEXT, buy TEXT,
    kind TEXT, detail TEXT
);
-- JSON compactado (gzip) com tudo que o replay 2D de uma rodada desenha.
CREATE TABLE IF NOT EXISTS replays (
    match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    round INTEGER NOT NULL, data BLOB NOT NULL,
    PRIMARY KEY (match_id, round)
);
-- Última análise por IA de cada partida; sobrevive ao reprocessamento da demo.
CREATE TABLE IF NOT EXISTS ai_reviews (
    match_id TEXT PRIMARY KEY REFERENCES matches(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL, provider TEXT, model TEXT, prompt_version INTEGER,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_usage (
    at INTEGER NOT NULL, provider TEXT, model TEXT, kind TEXT,
    input_tokens INTEGER, output_tokens INTEGER, cost REAL
);
-- No máximo `max` ocorrências do erro `kind` por partida, a partir de created_at.
CREATE TABLE IF NOT EXISTS goals (
    steamid INTEGER NOT NULL, kind TEXT NOT NULL, max INTEGER NOT NULL, created_at INTEGER NOT NULL,
    PRIMARY KEY (steamid, kind)
);
-- Acervo pessoal de granadas. `path`: trajetória [[x, y, z], ...], se veio de uma partida.
CREATE TABLE IF NOT EXISTS lineups (
    id INTEGER PRIMARY KEY, uid TEXT NOT NULL UNIQUE, created_at INTEGER NOT NULL,
    map TEXT NOT NULL, side TEXT, type TEXT NOT NULL, name TEXT NOT NULL, origin TEXT,
    button TEXT, movement TEXT, direction TEXT, jump INTEGER, detail TEXT, notes TEXT,
    link TEXT, video_start INTEGER, command TEXT, path TEXT,
    from_mark TEXT, to_mark TEXT,  -- pontos marcados no mapa: {"x", "y", "level"}
    status TEXT, favorite INTEGER, tested_at INTEGER
);
CREATE TABLE IF NOT EXISTS lineup_photos (
    lineup_id INTEGER NOT NULL REFERENCES lineups(id) ON DELETE CASCADE,
    kind TEXT NOT NULL, at INTEGER NOT NULL, mime TEXT NOT NULL, data BLOB NOT NULL,
    PRIMARY KEY (lineup_id, kind)
);
CREATE TABLE IF NOT EXISTS executions (
    id INTEGER PRIMARY KEY, uid TEXT NOT NULL UNIQUE, created_at INTEGER NOT NULL,
    map TEXT NOT NULL, side TEXT, name TEXT NOT NULL, notes TEXT, favorite INTEGER
);
CREATE TABLE IF NOT EXISTS execution_steps (
    execution_id INTEGER NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    lineup_id INTEGER NOT NULL REFERENCES lineups(id) ON DELETE CASCADE,
    note TEXT,
    PRIMARY KEY (execution_id, position)
);
CREATE INDEX IF NOT EXISTS mistakes_player ON mistakes(steamid, match_id);
CREATE INDEX IF NOT EXISTS kills_match ON kills(match_id);
"""


@contextmanager
def connect():
    con = sqlite3.connect(config.DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        with con:
            yield con
    finally:
        con.close()


def init() -> None:
    config.DEMOS_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        con.execute("PRAGMA journal_mode = WAL")
        con.executescript(SCHEMA)
        # Bancos criados antes das marcas no mapa.
        known = {r["name"] for r in con.execute("PRAGMA table_info(lineups)")}
        for column in {"from_mark", "to_mark"} - known:
            con.execute(f"ALTER TABLE lineups ADD COLUMN {column} TEXT")


def get_setting(key: str) -> str | None:
    with connect() as con:
        row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_setting(key: str, value: str) -> None:
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, value))


def _insert(con, table: str, rows: list[dict]) -> None:
    if rows:
        cols = list(rows[0])
        con.executemany(
            f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join(':' + c for c in cols)})",
            rows,
        )


def save_analysis(match_id: str, version: int, result: dict) -> None:
    """Substitui a análise de uma partida, tudo em uma transação."""
    with connect() as con:
        for table in ("rounds", "players", "tallies", "kills", "mistakes", "replays"):
            con.execute(f"DELETE FROM {table} WHERE match_id = ?", (match_id,))
        for table in ("rounds", "players", "kills"):
            _insert(con, table, [{"match_id": match_id, **r} for r in result[table]])
        _insert(
            con,
            "replays",
            [
                {
                    "match_id": match_id,
                    "round": num,
                    "data": gzip.compress(
                        json.dumps(r, ensure_ascii=False, separators=(",", ":")).encode()
                    ),
                }
                for num, r in result["replays"].items()
            ],
        )
        _insert(
            con,
            "mistakes",
            [
                {"match_id": match_id, **m, "detail": json.dumps(m["detail"])}
                for m in result["mistakes"]
            ],
        )
        _insert(
            con,
            "tallies",
            [
                {"match_id": match_id, **r, "counts": json.dumps(r["counts"])}
                for r in result["tallies"]
            ],
        )
        con.execute(
            "UPDATE matches SET status='done', error=NULL, version=?, map=?, mode=?, duration=?"
            " WHERE id=?",
            (version, result["map"], result["mode"], result["duration"], match_id),
        )
