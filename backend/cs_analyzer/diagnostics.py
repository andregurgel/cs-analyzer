"""Texto para pedir ajuda: o que deu errado, sem nomes, contas nem chaves."""

import os
import platform
import re
import shutil
from pathlib import Path

from . import __version__, config, db, jobs
from .analysis.run import VERSION
from .steam import boiler

LOG_LINES = 80


def redact(text: str) -> str:
    home = str(Path.home())
    for form in (home.replace("\\", "\\\\"), home, home.replace("\\", "/")):
        text = re.sub(re.escape(form), lambda _: "%USERPROFILE%", text, flags=re.IGNORECASE)
    for name in (os.environ.get("USERNAME"), os.environ.get("COMPUTERNAME")):
        if name:
            text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "<usuario>", text, flags=re.IGNORECASE)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "<email>", text)
    text = re.sub(r"\b(sk|key|AIza)[-_\w]{12,}", "<chave>", text)
    return re.sub(r"\d{15,}", "<id>", text)  # SteamIDs e códigos de partida


def _tail(path: Path) -> str:
    try:
        return "\n".join(path.read_text("utf-8", "replace").splitlines()[-LOG_LINES:]) or "(vazio)"
    except OSError:
        return "(não existe)"


def _game() -> str:
    try:
        return "aberto" if boiler.cs2_running() else "fechado"
    except boiler.SyncError as exc:
        return str(exc)


def report() -> str:
    with db.connect() as con:
        counts = dict(con.execute("SELECT status, COUNT(*) FROM matches GROUP BY status").fetchall())
        errors = [r["error"] for r in con.execute("SELECT error FROM matches WHERE status = 'error'")]
    sync = jobs.sync_state()
    has_boiler = any(
        (f / "bin" / "boiler-writter.exe").exists() for f in (config.BUNDLED_BOILER, config.BOILER_DIR)
    )
    radars = any(Path(os.environ["AWPY_DATA_DIR"]).glob("*/radars/*.png"))
    lines = [
        f"CS Analyzer {__version__} ({'instalado' if config.FROZEN else 'projeto'}), análise v{VERSION}",
        f"Windows {platform.version()}, Python {platform.python_version()}",
        f"Conta Steam ativa: {'sim' if config.active_steam_id() else 'não'}; CS2: {_game()}",
        f"Pasta de replays do CS2: {'encontrada' if config.replays_dir() else 'não encontrada'}",
        f"boiler-writter: {'presente' if has_boiler else 'ausente'}; radares: {'presentes' if radars else 'ausentes'}",
        f"Espaço livre: {shutil.disk_usage(config.DATA_DIR).free / 1e9:.0f} GB",
        f"Partidas: {counts or 'nenhuma'}",
        f"Última sincronização: {sync['error'] or sync['message'] or 'nenhuma desde que o app abriu'}",
        *(f"Erro em demo: {e}" for e in errors[:5]),
        "",
        "--- Registro atual ---",
        _tail(config.LOG_PATH),
        "",
        "--- Registro da vez anterior ---",
        _tail(config.OLD_LOG_PATH),
    ]
    return redact("\n".join(lines))
