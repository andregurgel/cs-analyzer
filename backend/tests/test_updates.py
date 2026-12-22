import io
import json
import urllib.error

import pytest

from cs_analyzer import __version__, updates

REPO = "alguem/app"


def release(tag, name="CS-Setup.exe", host=f"https://github.com/{REPO}/releases/download/", **extra):
    return {
        "tag_name": tag, "draft": False, "prerelease": False, "published_at": "2027-01-02T10:00:00Z",
        "body": "## Novo\n- Item *um*\n* <b>Dois</b>\n", "assets": [{"name": name, "browser_download_url": f"{host}{tag}/{name}"}],
    } | extra  # fmt: skip


@pytest.fixture
def github(monkeypatch):
    """Define a resposta do GitHub e conta as consultas."""
    calls = []
    monkeypatch.setattr(updates, "REPO", REPO)
    monkeypatch.setattr(updates, "_cache", {"at": None, "releases": [], "error": None})

    def answer(reply):
        def urlopen(request, timeout):
            calls.append(request.full_url)
            if isinstance(reply, Exception):
                raise reply
            return io.BytesIO(json.dumps(reply).encode())

        monkeypatch.setattr(updates.urllib.request, "urlopen", urlopen)
        return calls

    return answer


def test_changelog_describes_the_current_version():
    listed = [v["versao"] for v in updates._DATA["versoes"]]
    assert listed[0] == __version__ and listed == sorted(listed, key=updates.parse, reverse=True)


def test_newest_version_wins_numerically(github):
    calls = github([release("v99.9.0"), release("v99.10.0"), release("v1.0.0")])
    out = updates.overview()
    assert out["update"]["version"] == "99.10.0" and out["update"]["download"].endswith(".exe")
    assert [v["version"] for v in out["versions"][:3]] == ["99.10.0", "99.9.0", __version__]
    assert out["versions"][0]["items"] == ["Item *um*", "<b>Dois</b>"]
    updates.overview()
    assert len(calls) == 1  # guardado
    updates.overview(force=True)
    assert len(calls) == 2


def test_ignores_what_should_not_be_installed(github):
    github([
        release("v99.0.0", draft=True), release("v99.0.1", prerelease=True), release("beta"),
        release("v99.0.2", name="codigo.zip"), release("v99.0.3", host="https://exemplo.com/"),
        release(f"v{__version__}"),
    ])  # fmt: skip
    assert updates.overview()["update"] is None


@pytest.mark.parametrize(
    "failure,text",
    [
        (urllib.error.HTTPError("u", 403, "", {}, None), "limitou"),
        (urllib.error.HTTPError("u", 404, "", {}, None), "não foi encontrado"),
        (urllib.error.URLError("sem rede"), "conexão"),
    ],
)
def test_failures_keep_the_local_changelog(github, failure, text):
    github(failure)
    out = updates.overview()
    assert text in out["error"] and out["update"] is None and out["versions"][0]["version"] == __version__


def test_without_repository_nothing_is_requested(github, monkeypatch):
    calls = github([])
    monkeypatch.setattr(updates, "REPO", "")
    assert not updates.overview(force=True)["configured"] and calls == []
