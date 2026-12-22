"""Sincronização automática, limpeza de demos, metas e diagnóstico, em um banco próprio."""

import subprocess
import time
from pathlib import Path

import pytest

from cs_analyzer import config, db, diagnostics, goals, jobs
from cs_analyzer.analysis.run import VERSION
from cs_analyzer.steam import boiler, download


@pytest.fixture
def data(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DEMOS_DIR", tmp_path / "demos")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "replays_dir", lambda: None)
    monkeypatch.setattr(jobs, "_last_sync", None)

    class Now:
        def submit(self, job, *args):
            job(*args)

    monkeypatch.setattr(jobs, "_worker", Now())
    db.init()
    return tmp_path


@pytest.fixture
def steam(monkeypatch):
    """Steam falsa; `calls` mostra se algo chegou a ser consultado."""
    calls = []
    monkeypatch.setattr(boiler, "_executable", lambda: calls.append("boiler") or pytest.fail("usou a Steam"))
    return calls


def add(folder: Path, n: int, status="done", version=VERSION) -> Path:
    folder.mkdir(exist_ok=True)
    demo = folder / f"match730_{n:021d}_1_1.dem"
    demo.write_bytes(b"x" * 10)
    Path(f"{demo}.info").write_bytes(b"")
    with db.connect() as con:
        con.execute(
            "INSERT INTO matches (id, path, status, version, played_at) VALUES (?, ?, ?, ?, ?)",
            (str(n), str(demo), status, version, n),
        )
    return demo


# --- Sincronização ---


def test_auto_sync_reports_open_game_and_never_touches_steam(data, steam, monkeypatch):
    monkeypatch.setattr(boiler, "cs2_running", lambda: True)
    assert jobs.start_sync(auto=True)
    state = jobs.sync_state()
    assert "CS2 está aberto" in state["error"] and "automática" in state["error"]
    assert not state["running"] and steam == []
    assert jobs.start_sync(auto=True)  # não deu certo: a próxima abertura tenta de novo


def test_unknown_game_state_also_stops(data, steam, monkeypatch):
    def broken(*_, **__):
        raise subprocess.CalledProcessError(1, "tasklist")

    monkeypatch.setattr(boiler.subprocess, "run", broken)
    jobs.start_sync(auto=True)
    assert "verificar se o CS2" in jobs.sync_state()["error"] and steam == []


def test_auto_sync_can_be_off_and_does_not_repeat(data, monkeypatch):
    monkeypatch.setattr(boiler, "fetch_matches", lambda: (None, []))
    assert jobs.start_sync(auto=True)
    assert not jobs.start_sync(auto=True) and jobs.start_sync()
    monkeypatch.setattr(jobs, "_last_sync", None)
    db.set_setting("auto_sync", "0")
    assert not jobs.start_sync(auto=True)


def test_opening_the_game_stops_downloads(data, monkeypatch):
    monkeypatch.setattr(boiler, "fetch_matches", lambda: (None, ["a", "b"]))
    monkeypatch.setattr(download, "match_id", str)
    monkeypatch.setattr(boiler, "cs2_running", lambda: True)
    monkeypatch.setattr(download, "download", lambda m, folder, check: check())
    jobs.start_sync()
    assert "CS2 está aberto" in jobs.sync_state()["error"]


def test_interrupted_download_leaves_nothing_behind(tmp_path, monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

    class Info:
        map = "http://replay1.valve.net/730/1_1.dem.bz2"

    monkeypatch.setattr(download, "last_round", lambda _: Info)
    monkeypatch.setattr(download, "demo_name", lambda _: "x.dem")
    monkeypatch.setattr(download.urllib.request, "urlopen", lambda *a, **k: Response())

    def check():
        raise boiler.GameOpen

    with pytest.raises(boiler.GameOpen):
        download.download(None, tmp_path, check)
    assert list(tmp_path.iterdir()) == []


# --- Limpeza ---


def test_cleaning_is_off_by_default(data):
    demos = [add(config.DEMOS_DIR, n) for n in range(3)]
    jobs.clean_demos()
    assert all(d.exists() for d in demos)


def test_cleaning_keeps_recent_pending_and_game_folder_demos(data):
    old, waiting, outdated, new = (
        add(config.DEMOS_DIR, 1), add(config.DEMOS_DIR, 2, "error"),
        add(config.DEMOS_DIR, 3, "done", VERSION - 1), add(config.DEMOS_DIR, 5),
    )  # fmt: skip
    game = add(data / "replays", 4)
    db.set_setting("keep_demos", "1")
    jobs.clean_demos()
    assert not old.exists() and not Path(f"{old}.info").exists()
    assert waiting.exists() and outdated.exists() and new.exists() and game.exists()


def test_match_without_demo_survives_a_new_analysis_version(data):
    add(config.DEMOS_DIR, 1, "done", VERSION - 1).unlink()
    jobs.start_import()
    with db.connect() as con:
        row = con.execute("SELECT status, error FROM matches").fetchone()
    assert tuple(row) == ("done", None)


# --- Metas ---


def played(n, when, rounds=20):
    return {"id": str(n), "played_at": when, "map": "de_nuke", "rounds_won": rounds, "rounds_lost": 0}


def test_goals_count_only_full_matches_after_creation(data):
    now = int(time.time())
    matches = [played(4, now + 30, 4), played(3, now + 20), played(2, now + 10), played(1, now - 100)]
    for n in range(1, 5):
        add(config.DEMOS_DIR, n)
    with db.connect() as con:
        for match, count in ((1, 5), (2, 2), (3, 1)):
            for _ in range(count):
                con.execute("INSERT INTO mistakes (match_id, steamid, kind) VALUES (?, 7, 'stowed')", (str(match),))
        con.execute("INSERT INTO mistakes (match_id, steamid, kind) VALUES ('3', 8, 'stowed')")  # outra pessoa
        assert goals.save(con, 7, "stowed", 1)
        view = goals.overview(con, 7, matches)
        kept = goals.by_match(con, 7, matches)
    (goal,) = view["goals"]
    assert (goal["met"], goal["total"]) == (1, 2)
    assert [(h["count"], h["met"], h["before"]) for h in goal["history"]] == [
        (5, False, True), (2, False, False), (1, True, False),
    ]  # fmt: skip
    assert kept["1"] == [] and kept["3"][0]["met"] and not kept["2"][0]["met"] and "4" not in kept
    assert view["options"][0]["kind"] == "stowed" and view["options"][0]["suggested"] == 1


def test_goal_limit(data):
    with db.connect() as con:
        assert all(goals.save(con, 7, k, 1) for k in ("stowed", "moving", "isolated"))
        assert not goals.save(con, 7, "blind", 1)
        assert goals.save(con, 7, "moving", 2)  # alterar uma existente pode
        goals.remove(con, 7, "stowed")
        assert goals.save(con, 7, "blind", 1)


# --- Diagnóstico ---


def test_diagnostics_hide_personal_data(data, monkeypatch):
    monkeypatch.setenv("USERNAME", "fulano")
    monkeypatch.setattr(config, "LOG_PATH", data / "x.log")
    home = str(Path.home())
    secret = "sk-ant-abcdefghijklmnop"
    config.LOG_PATH.write_text(
        f"ERROR {home}\\demos\\a.dem {home.lower()} 76561198000000001 {secret} fulano a@b.com motivo real", "utf-8"
    )
    text = diagnostics.report()
    assert "motivo real" in text and "%USERPROFILE%\\demos" in text
    for private in (home.lower(), "76561198000000001", secret, "fulano", "a@b.com"):
        assert private not in text.lower()
