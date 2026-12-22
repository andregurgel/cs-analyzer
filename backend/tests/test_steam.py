import bz2
import io
import subprocess
import urllib.error

import pytest

from cs_analyzer.steam import boiler, download
from cs_analyzer.steam.matchlist_pb2 import MatchInfo, MatchList


def match(url="http://replay201.valve.net/730/003860986526053695495_1322848805.dem.bz2"):
    m = MatchInfo(matchid=1, matchtime=1700000000)
    m.watchablematchinfo.tv_port = 294321695
    m.watchablematchinfo.server_ip = 202
    m.roundstatsall.add()
    m.roundstatsall.add(reservationid=3860986526053695495, map=url)
    return m


@pytest.fixture
def fake_boiler(monkeypatch, tmp_path):
    def setup(code=0, cs2=False):
        monkeypatch.setattr(boiler, "cs2_running", lambda: cs2)
        monkeypatch.setattr(boiler, "_executable", lambda: tmp_path / "boiler.exe")

        def run(args, **_):
            if code == 0:
                with open(args[1], "wb") as f:
                    f.write(MatchList(matches=[match()]).SerializeToString())
            return subprocess.CompletedProcess(args, code, b"log\r\nSTEAMID:76561190000000001\r\n")

        monkeypatch.setattr(boiler.subprocess, "run", run)

    return setup


def test_fetch_matches(fake_boiler):
    fake_boiler()
    steam_id, matches = boiler.fetch_matches()
    assert steam_id == 76561190000000001
    assert download.demo_name(matches[0]) == "match730_003860986526053695495_0294321695_202.dem"


@pytest.mark.parametrize("code,text", [(6, "Abra a Steam"), (3, "não respondeu"), (99, "código 99")])
def test_exit_codes_become_messages(fake_boiler, code, text):
    fake_boiler(code)
    with pytest.raises(boiler.SyncError, match=text):
        boiler.fetch_matches()


def test_bundled_boiler_needs_no_download(monkeypatch, tmp_path):
    exe = tmp_path / "bin" / "boiler-writter.exe"
    exe.parent.mkdir()
    exe.touch()
    monkeypatch.setattr(boiler.config, "BUNDLED_BOILER", tmp_path)
    monkeypatch.setattr(boiler.urllib.request, "urlopen", lambda *a, **k: pytest.fail("baixou"))
    assert boiler._executable() == exe


def test_download_failure_says_why(monkeypatch, tmp_path):
    def fail(*_, **__):
        raise boiler.urllib.error.URLError("certificado inválido")

    monkeypatch.setattr(boiler.urllib.request, "urlopen", fail)
    with pytest.raises(boiler.SyncError, match="certificado inválido"):
        boiler.install(tmp_path)


def test_refuses_while_cs2_is_open(fake_boiler):
    fake_boiler(cs2=True)
    with pytest.raises(boiler.SyncError, match="CS2 está aberto"):
        boiler.fetch_matches()


def serve(monkeypatch, body):
    monkeypatch.setattr(download.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(body))


def test_download_decompresses(monkeypatch, tmp_path):
    serve(monkeypatch, bz2.compress(b"demo"))
    path = download.download(match(), tmp_path)
    assert path.read_bytes() == b"demo"
    assert MatchInfo.FromString((tmp_path / f"{path.name}.info").read_bytes()).matchtime == 1700000000


def test_truncated_download_leaves_nothing(monkeypatch, tmp_path):
    serve(monkeypatch, bz2.compress(b"demo" * 1000)[:-10])
    with pytest.raises(OSError):
        download.download(match(), tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_expired_and_foreign_urls(monkeypatch, tmp_path):
    def gone(*a, **k):
        raise urllib.error.HTTPError("u", 404, "x", {}, None)

    monkeypatch.setattr(download.urllib.request, "urlopen", gone)
    with pytest.raises(download.DemoExpired):
        download.download(match(), tmp_path)
    with pytest.raises(download.DemoExpired):
        download.download(match("http://example.com/730/1_1.dem.bz2"), tmp_path)
