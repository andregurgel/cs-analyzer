import gzip
import json

import pytest
from fastapi.testclient import TestClient

from cs_analyzer import config, db, places, practice
from cs_analyzer.analysis.parse import _describe_throw
from cs_analyzer.api import app
from cs_analyzer.lineups import parse_command
from cs_analyzer.steam.boiler import SyncError

ACTION = {"X-CS-Analyzer": "1"}
URL = "/api/grenades"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50
POSITION = "setpos -160.03 887.97 -71.27;setang -41.05 -151.84 0.00"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DEMOS_DIR", tmp_path / "demos")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    db.init()
    return TestClient(app, base_url="http://127.0.0.1", headers=ACTION)  # sem lifespan: nada é importado


def body(**extra):
    return {"map": "de_mirage", "side": "T", "type": "smoke", "name": "Jungle"} | extra


def add(client, **extra):
    r = client.post(URL, json=body(**extra))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def lineups(client):
    return {x["id"]: x for x in client.get(URL).json()["lineups"]}


def test_command_is_rebuilt_from_numbers_only():
    assert parse_command(POSITION) == ("setpos -160.03 887.97 -71.27;setang -41.05 -151.84 0", [-160.03, 887.97, -71.27])
    assert parse_command("setpos_exact 1 2 3; setang 4 5")[0] == "setpos_exact 1 2 3;setang 4 5 0"
    for bad in (POSITION + ";quit", "quit", "setpos 1 2 3", POSITION + "\nexec x", 'setpos 1 2 3;setang 1 "2" 3'):
        assert parse_command(bad) is None


def test_keeps_how_to_throw(client):
    how = {"button": "both", "movement": "run", "direction": "WD", "jump": True, "detail": "2 passos"}
    id_ = add(client, command=POSITION, **how)
    saved = lineups(client)[id_]
    assert {k: saved[k] for k in how} == how and saved["start"] == [-160.03, 887.97, -71.27]
    assert client.post(URL, json=body(button="middle")).status_code == 422


@pytest.mark.parametrize("bad", [{"link": "javascript:alert(1)"}, {"map": "../x"}, {"command": "quit"}, {"name": " "}])
def test_rejects_unsafe_values(client, bad):
    assert client.post(URL, json=body(**bad)).status_code == 422


def test_actions_need_the_app_header(client):
    for method, path in (("POST", ""), ("PUT", "/1"), ("DELETE", "/1"), ("POST", "/practice"), ("POST", "/import")):
        assert client.request(method, URL + path, headers={"X-CS-Analyzer": ""}, json=body()).status_code == 403


def box(name, x0, x1, z0, z1):
    planes = [[1, 0, 0, x1], [-1, 0, 0, -x0], [0, 1, 0, 100], [0, -1, 0, 0], [0, 0, 1, z1], [0, 0, -1, -z0]]
    return {"name": name, "planes": planes}


def test_place_names(client, monkeypatch):
    areas = [box("BombsiteB", 0, 100, -800, -700), box("BombsiteA", 0, 100, -400, -300), box("SnipersNest", 500, 600, 0, 90)]
    monkeypatch.setattr(places, "_areas", lambda: {"de_nuke": areas, "de_mirage": areas})
    assert places.find("de_nuke", 50, 50, lower=-495) == "Bomb A"
    assert places.find("de_nuke", 50, 50, level="lower", lower=-495) == "Bomb B"
    assert places.find("de_nuke", 50, 50, z=-690) == "Bomb B"  # o getpos traz a altura
    assert places.find("de_nuke", 550, 50) == "Snipers Nest"
    assert places.find("de_nuke", 550, 50, level="lower", lower=-495) == "Snipers Nest"  # só há nome no outro andar
    assert places.find("de_mirage", 550, 150) == "Janela"  # logo ao lado da área
    assert places.find("de_mirage", 3000, 50) is None
    assert places.find("de_desconhecido", 0, 0) is None


def test_marks_on_the_map(client):
    marks = {"from_mark": {"x": 10.5, "y": -20, "level": "upper"}, "to_mark": {"x": 1, "y": 2, "level": "lower"}}
    id_ = add(client, **marks)
    saved = lineups(client)[id_]
    assert {k: saved[k] for k in marks} == marks
    exported = client.get(f"{URL}/export").json()["lineups"][0]
    assert exported["to_mark"] == marks["to_mark"]
    assert client.put(f"{URL}/{id_}", json=body(to_mark=marks["to_mark"])).status_code == 204
    saved = lineups(client)[id_]
    assert saved["from_mark"] is None and saved["to_mark"] == marks["to_mark"]
    assert client.post(URL, json=body(to_mark={"x": 1e9, "y": 0})).status_code == 422


def test_old_database_gains_the_marks(client):
    id_ = add(client)
    with db.connect() as con:
        con.execute("ALTER TABLE lineups DROP COLUMN from_mark")
        con.execute("ALTER TABLE lineups DROP COLUMN to_mark")
    db.init()
    assert lineups(client)[id_]["to_mark"] is None


def test_status_records_when_it_was_tested(client):
    id_ = add(client)
    assert lineups(client)[id_]["tested_at"] is None
    assert client.patch(f"{URL}/{id_}", json={"status": "ready"}).status_code == 204
    assert lineups(client)[id_]["tested_at"]
    assert client.patch(f"{URL}/999", json={"favorite": True}).status_code == 404


def test_photos(client):
    id_ = add(client)
    url = f"{URL}/{id_}/photos/aim"
    assert client.put(url, content=b"<svg onload=alert(1)>").status_code == 400
    assert client.put(url, content=b"\xff\xd8\xff" + b"0" * 9_000_000).status_code == 413
    assert client.put(url, content=PNG).status_code == 204
    got = client.get(url)
    assert got.content == PNG and got.headers["content-type"] == "image/png"
    assert list(lineups(client)[id_]["photos"]) == ["aim"]
    client.delete(f"{URL}/{id_}")
    assert client.get(url).status_code == 404


def test_execution_order_and_map(client):
    a, b, other = add(client), add(client, name="CT"), add(client, map="de_nuke")
    run = {"map": "de_mirage", "name": "A", "steps": [{"lineup": b, "note": "primeiro"}, {"lineup": a}, {"lineup": b}]}
    id_ = client.post(f"{URL}/executions", json=run).json()["id"]
    assert [s["lineup"] for s in client.get(URL).json()["executions"][0]["steps"]] == [b, a, b]
    wrong = run | {"steps": [{"lineup": other}]}
    assert client.put(f"{URL}/executions/{id_}", json=wrong).status_code == 400
    assert len(client.get(URL).json()["executions"][0]["steps"]) == 3  # nada mudou
    assert client.put(f"{URL}/{a}", json=body(map="de_nuke")).status_code == 400
    client.delete(f"{URL}/{b}")
    assert [s["lineup"] for s in client.get(URL).json()["executions"][0]["steps"]] == [a]


def test_export_and_import_do_not_duplicate(client):
    a = add(client, command=POSITION, jump=True)
    client.put(f"{URL}/{a}/photos/stand", content=PNG)
    run = {"map": "de_mirage", "name": "A", "steps": [{"lineup": a, "note": "x"}]}
    client.post(f"{URL}/executions", json=run)
    content = client.get(f"{URL}/export").content
    assert client.post(f"{URL}/import", content=content).json() == {"lineups": 0, "executions": 0}
    client.delete(f"{URL}/{a}")
    client.delete(f"{URL}/executions/1")
    assert client.post(f"{URL}/import", content=content).json() == {"lineups": 1, "executions": 1}
    (saved,) = lineups(client).values()
    assert saved["jump"] and client.get(f"{URL}/{saved['id']}/photos/stand").content == PNG


def test_bad_import_changes_nothing(client):
    good = {**body(), "uid": "1"}
    for bad in (b"x", b"[]", b"{}"):
        assert client.post(f"{URL}/import", content=bad).status_code == 400
    evil = {"app": "cs-analyzer", "format": 1, "executions": [], "lineups": [good, {**good, "uid": "2", "command": "quit"}]}
    assert client.post(f"{URL}/import", json=evil).status_code == 400
    assert lineups(client) == {}


def test_from_replay(client):
    throw = {"x": 1, "y": 2, "z": 3, "pitch": -40.5, "yaw": 90, "button": "right", "movement": "run", "direction": "W", "jump": True}
    replay = {
        "places": ["TRamp", "Jungle"],
        "players": [{"x": [0, 1000, None], "y": [0, 1000, 0], "z": [0, 0, 0], "place": [0, 1, 0]}],
        "nades": [{"type": "smoke", "side": "T", "path": [[5, 1, 2, 60], [9, 1010, 990, 5]], "throw": throw}, {"type": "he", "path": []}],
    }
    with db.connect() as con:
        con.execute("INSERT INTO matches (id, path, map) VALUES ('m', 'x', 'de_mirage')")
        con.execute("INSERT INTO replays VALUES ('m', 3, ?)", (gzip.compress(json.dumps(replay).encode()),))
    ask = {"match_id": "m", "round": 3, "nade": 0}
    id_ = client.post(f"{URL}/from-replay", json=ask).json()["id"]
    saved = lineups(client)[id_]
    assert (saved["name"], saved["origin"], saved["button"], saved["jump"]) == ("Jungle", "Rampa T", "right", True)
    assert saved["command"] == "setpos_exact 1.00 2.00 3.00;setang -40.50 90.00 0" and len(saved["path"]) == 2
    for missing in ({"nade": 1}, {"nade": 9}, {"round": 4}):
        assert client.post(f"{URL}/from-replay", json=ask | missing).status_code == 404


def state(**extra):
    base = dict.fromkeys(("x", "y", "z", "velocity_x", "velocity_y", "velocity_z", "pitch", "yaw"), 0.0)
    return base | {"is_jumping": False, "is_crouched": False, "is_walking": False} | extra


def throw(states, speed):
    points = [{"start_tick": 100, "thrower_steamid": 1, "tick": 100 + i, "x": speed * i / 64, "y": 0, "z": 0} for i in (0, 1)]
    return _describe_throw(*points, {(t, 1): s for t, s in states.items()}, 64)


def test_reads_the_throw_from_the_demo():
    assert [throw({100: state()}, v)["button"] for v in (675, 440, 205)] == ["left", "both", "right"]
    running = throw({100: state(velocity_y=240.0, yaw=0.0, is_walking=False)}, 0)
    assert (running["movement"], running["direction"]) == ("run", "A")
    jump = throw({90: state(z=5.0), 95: state(z=20.0, is_jumping=True), 100: state(z=50.0, is_jumping=True)}, 675)
    assert jump["jump"] and jump["z"] == 5 and jump["movement"] == "stand" and jump["direction"] == ""
    assert throw({}, 675) is None


@pytest.fixture
def game(tmp_path, monkeypatch):
    launched = []
    monkeypatch.setattr(config, "cfg_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "steam_exe", lambda: tmp_path / "steam.exe")
    monkeypatch.setattr(practice, "cs2_running", lambda: False)
    monkeypatch.setattr(practice.subprocess, "Popen", lambda args, **_: launched.append(args))
    return tmp_path, launched


def test_practice_opens_the_game_on_the_menu(client, game):
    folder, launched = game
    assert client.post(f"{URL}/practice", json={"map": "de_nuke"}).json()["started"]
    assert launched[0][1:] == ["-applaunch", "730"]  # carregar o mapa na abertura prende o jogador
    assert "game_type 0\ngame_mode 0\nsv_cheats 1\nmap de_nuke\n" in (folder / "cs_analyzer_treino.cfg").read_text()
    assert client.post(f"{URL}/practice", json={"map": "de_x;quit"}).status_code == 409
    practice.cleanup()
    assert list(folder.glob("*.cfg")) == []


def test_practice_never_launches_over_an_open_game(client, game, monkeypatch):
    folder, launched = game
    monkeypatch.setattr(practice, "cs2_running", lambda: True)
    out = client.post(f"{URL}/practice", json={"map": "de_nuke"}).json()
    assert not out["started"] and out["command"] == "exec cs_analyzer_treino" and launched == []
    practice.cleanup()
    assert len(list(folder.glob("*.cfg"))) == 2  # em uso

    def fail():
        raise SyncError("x")

    monkeypatch.setattr(practice, "cs2_running", fail)
    assert client.post(f"{URL}/practice", json={"map": "de_nuke"}).status_code == 409


def test_practice_keeps_the_users_own_files(client, game):
    folder, launched = game
    mine = folder / "gamemode_casual_server.cfg"
    mine.write_text("sv_gravity 100")
    assert client.post(f"{URL}/practice", json={"map": "de_nuke"}).status_code == 409
    practice.cleanup()
    assert mine.read_text() == "sv_gravity 100" and launched == []
