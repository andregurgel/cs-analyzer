"""Novidades de cada versão e consulta às versões publicadas no GitHub."""

import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__, config

log = logging.getLogger(__name__)

API = "https://api.github.com"
CHECK_SECONDS = 6 * 3600  # o GitHub limita as consultas sem login
RETRY_SECONDS = 600
_DATA = json.loads(Path(__file__).with_name("novidades.json").read_text("utf-8"))
REPO = _DATA["repositorio"]

_lock = threading.Lock()
_cache: dict = {"at": None, "releases": [], "error": None}


def parse(version: str) -> tuple[int, ...] | None:
    """'v1.10.0' -> (1, 10, 0). None se não for uma versão nossa."""
    found = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version or "")
    return tuple(map(int, found.groups())) if found else None


def _items(notes: str | None) -> list[str]:
    """Itens de lista das notas da versão, como texto puro."""
    lines = (re.sub(r"^[-*]\s+", "", s) for line in (notes or "").splitlines() if (s := line.strip()))
    return [line for line in lines if not line.startswith("#")][:30]


def _releases() -> list[dict]:
    request = urllib.request.Request(
        f"{API}/repos/{REPO}/releases?per_page=30",
        headers={"User-Agent": "cs-analyzer", "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        found = json.load(response)
    out = []
    for r in found:
        version = parse(r.get("tag_name"))
        if version is None or r.get("draft") or r.get("prerelease"):
            continue
        prefix = f"https://github.com/{REPO}/releases/download/"  # nunca aponta para fora do projeto
        installer = next(
            (
                a["browser_download_url"]
                for a in r.get("assets", [])
                if a["name"].lower().endswith(".exe") and a["browser_download_url"].startswith(prefix)
            ),
            None,
        )
        if installer:
            out.append(
                {
                    "version": ".".join(map(str, version)), "date": (r.get("published_at") or "")[:10],
                    "items": _items(r.get("body")), "download": installer,
                }
            )  # fmt: skip
    return out


def _check(force: bool) -> dict:
    with _lock:
        wait = RETRY_SECONDS if _cache["error"] else CHECK_SECONDS
        if not force and _cache["at"] is not None and time.monotonic() - _cache["at"] < wait:
            return dict(_cache)
        try:
            _cache.update(releases=_releases(), error=None)
        except urllib.error.HTTPError as exc:
            reasons = {
                403: "O GitHub limitou as consultas. Tente mais tarde.",
                429: "O GitHub limitou as consultas. Tente mais tarde.",
                404: "O repositório das versões não foi encontrado.",
            }
            _cache["error"] = reasons.get(exc.code, f"O GitHub respondeu com erro {exc.code}.")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("Falha ao procurar versões: %s", exc)
            _cache["error"] = "Não foi possível consultar o GitHub. Verifique sua conexão."
        _cache["at"] = time.monotonic()
        return dict(_cache)


def overview(force: bool = False) -> dict:
    current = parse(__version__)
    versions = {
        v["versao"]: {"version": v["versao"], "date": v["data"], "items": v["itens"], "download": None}
        for v in _DATA["versoes"]
    }
    checked = _check(force) if REPO else {"releases": [], "error": None}
    for r in checked["releases"]:  # as já conhecidas usam o texto que veio no app
        if parse(r["version"]) > current:
            versions[r["version"]] = r
    ordered = sorted(versions.values(), key=lambda v: parse(v["version"]), reverse=True)
    newest = ordered[0]
    available = parse(newest["version"]) > current
    return {
        "current": __version__, "installed": config.FROZEN, "configured": bool(REPO),
        "error": checked["error"],
        "update": {"version": newest["version"], "download": newest["download"]} if available else None,
        "versions": [
            {**v, "status": "new" if (p := parse(v["version"])) > current else "current" if p == current else "old"}
            for v in ordered
        ],
    }  # fmt: skip
