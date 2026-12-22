"""Integração com as demos da pasta do CS2; pulada se não houver nenhuma."""

import re
import time

import pytest
from fastapi.testclient import TestClient

from cs_analyzer import config, db, jobs
from cs_analyzer.ai import facts
from cs_analyzer.api import app
from cs_analyzer.steam.download import last_round
from cs_analyzer.steam.matchlist_pb2 import MatchInfo

folder = config.replays_dir()
DEMOS = [d for d in folder.glob("match730_*.dem") if (folder / f"{d.name}.info").exists()][:2] if folder else []
ACTION = {"X-CS-Analyzer": "1"}


def official(demo):
    """steamid -> (kills, mortes, assistências) segundo a Valve."""
    r = last_round(MatchInfo.FromString((folder / f"{demo.name}.info").read_bytes()))
    ids = (a + config.STEAM_ID_BASE for a in r.reservation.account_ids)
    return dict(zip(ids, zip(r.kills, r.deaths, r.assists))), sorted(r.team_scores)


@pytest.fixture(scope="module")
def client():
    if not DEMOS:
        pytest.skip("sem demos locais")
    patch = pytest.MonkeyPatch()
    patch.setattr(jobs, "import_folders", lambda: sum(jobs.register(d) for d in DEMOS))
    db.init()
    common = set.intersection(*(set(official(d)[0]) for d in DEMOS))
    db.set_setting("steam_id", str(min(common)))
    with TestClient(app, base_url="http://127.0.0.1") as c:
        deadline = time.time() + 60
        while c.get("/api/status").json()["done"] < len(DEMOS) and time.time() < deadline:
            time.sleep(0.2)
        yield c
    patch.undo()


def test_scoreboard_matches_valve(client):
    for demo in DEMOS:
        expected, score = official(demo)
        body = client.get(f"/api/matches/{int(demo.name.split('_')[1])}").json()
        board = {int(p["steamid"]): (p["kills"], p["deaths"], p["assists"]) for p in body["scoreboard"]}
        assert board == {k: v for k, v in expected.items() if k != config.STEAM_ID_BASE}
        assert sorted([body["info"]["rounds_won"], body["info"]["rounds_lost"]]) == score
        won = sum(r["side"] == r["winner"] for r in body["rounds"])
        assert won == body["info"]["rounds_won"]


def test_import_does_not_duplicate(client):
    assert jobs.import_folders() == 0


def test_overview_filters(client):
    both = client.get("/api/overview").json()
    ct = client.get("/api/overview?side=CT").json()
    t = client.get("/api/overview?side=T").json()
    rounds = [next(m for m in x["metrics"] if m["key"] == "adr")["sample"] for x in (both, ct, t)]
    assert rounds[0] == rounds[1] + rounds[2] > 0
    assert client.get("/api/overview?map=de_nada").json()["matches"] == 0


def test_positions_are_inside_radar(client):
    name = client.get("/api/matches").json()[0]["map"]
    points = client.get(f"/api/positions?map={name}").json()["points"]
    assert points and all(0 < p["x"] < 1 and 0 < p["y"] < 1 for p in points)


def test_rejects_foreign_requests(client):
    assert client.post("/api/import").status_code == 403
    assert client.get("/api/status", headers={"Host": "evil.example"}).status_code == 400
    assert client.post("/api/import", headers=ACTION).status_code == 202


def test_replay_agrees_with_kills_and_mistakes(client):
    for m in client.get("/api/matches").json():
        detail = client.get(f"/api/matches/{m['id']}").json()
        assert detail["radar"]["scale"] > 0
        with db.connect() as con:
            kills = con.execute("SELECT * FROM kills WHERE match_id = ?", (m["id"],)).fetchall()
        checked = 0
        for r in detail["rounds"]:
            replay = client.get(f"/api/matches/{m['id']}/replay/{r['num']}").json()
            assert len(replay["players"]) == 10
            for moment in r["mistakes"] + r["events"]:
                assert replay["start"] <= moment["tick"] <= replay["stop"]
            by_id = {p["id"]: p for p in replay["players"]}
            for k in kills:
                if k["round"] != r["num"] or k["vx"] is None or k["tick"] > replay["stop"]:
                    continue
                victim = by_id[str(k["victim"])]
                i = (k["tick"] - 1 - replay["start"]) // replay["step"]
                # Em 8 ticks ninguém anda mais que ~40 unidades (1 m); folga para quedas.
                assert abs(victim["x"][i] - k["vx"]) < 100 and abs(victim["y"][i] - k["vy"]) < 100
                assert victim["hp"][i] > 0
                checked += 1
        assert checked > 50
    assert client.get(f"/api/matches/{m['id']}/replay/99").status_code == 404


def test_ai_facts_hide_names_and_cite_real_moments(client):
    for m in client.get("/api/matches").json():
        detail = client.get(f"/api/matches/{m['id']}").json()
        with db.connect() as con:
            text, events = facts.build(detail, facts.load_replays(con, m["id"]))
        for p in detail["scoreboard"]:
            name = rf"(?<!\w){re.escape(p['name'])}(?!\w)"
            assert p["steamid"] not in text and (len(p["name"]) < 4 or not re.search(name, text))
        assert len(events) > 5 * len(detail["rounds"]) and text.count("Caminho de VOCÊ") == len(detail["rounds"])
        deaths = sum(e["text"].startswith("Morreu") for e in events.values())
        assert deaths == next(p["deaths"] for p in detail["scoreboard"] if p["me"])
