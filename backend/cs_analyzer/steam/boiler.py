"""Consulta as partidas recentes pelo cliente Steam aberto, usando o boiler-writter."""

import ctypes
import hashlib
import io
import logging
import re
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from .. import config
from . import matchlist_pb2

log = logging.getLogger(__name__)

URL = "https://github.com/akiver/boiler-writter/releases/download/v1.7.0/boiler-writter-win-1.7.0.zip"
SHA256 = "eda6ce361215c4c0427332e55811ffd621755b264ae7df0f5385ef5916331141"

ERRORS = {
    3: "A Steam não respondeu. Tente novamente em alguns minutos.",
    4: "Esta conta já está conectada ao CS2 em outro lugar. Feche o jogo e tente de novo.",
    5: "A Steam precisa ser reiniciada.",
    6: "Abra a Steam e entre na sua conta antes de sincronizar.",
    7: "Entre na sua conta da Steam antes de sincronizar.",
    8: "A Steam não retornou nenhuma partida recente.",
}


class SyncError(Exception):
    """Falha com mensagem pronta para o usuário."""


class GameOpen(SyncError):
    """O CS2 está aberto: sincronizar agora atrapalharia o jogo."""

    def __init__(self):
        super().__init__("O CS2 está aberto. Feche o jogo para sincronizar.")


def cs2_running() -> bool:
    """Na dúvida, falha: não é seguro sincronizar sem saber se o jogo está aberto."""
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq cs2.exe", "/NH"],
            capture_output=True,
            timeout=20,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise SyncError("Não foi possível verificar se o CS2 está aberto. Tente de novo.") from exc
    return b"cs2.exe" in out.stdout.lower()


def require_game_closed() -> None:
    if cs2_running():
        raise GameOpen


def install(folder: Path) -> None:
    """Baixa a versão fixada, confere o SHA-256 e extrai em `folder`."""
    try:
        with urllib.request.urlopen(URL, timeout=60) as response:
            data = response.read()
    except OSError as exc:
        log.exception("Falha ao baixar o boiler-writter")
        reason = getattr(exc, "reason", None) or exc
        raise SyncError(f"Não foi possível baixar o boiler-writter do GitHub. Motivo: {reason}") from exc
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SyncError("O boiler-writter baixado não confere com a versão esperada.")
    zipfile.ZipFile(io.BytesIO(data)).extractall(folder)


def _executable() -> Path:
    """O que veio no instalador ou, sem ele, o baixado do GitHub."""
    exe = Path("bin") / "boiler-writter.exe"
    if not (config.BUNDLED_BOILER / exe).exists():
        if not (config.BOILER_DIR / exe).exists():
            install(config.BOILER_DIR)
        return config.BOILER_DIR / exe
    return config.BUNDLED_BOILER / exe


def fetch_matches() -> tuple[int | None, list]:
    """Retorna o SteamID64 e as partidas recentes (MatchInfo)."""
    require_game_closed()
    exe = _executable()
    if config.FROZEN:  # senão o boiler-writter herdaria as DLLs empacotadas com o app
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "matches.info"
        try:
            run = subprocess.run(
                [str(exe), str(output)],
                cwd=exe.parent,
                capture_output=True,
                timeout=90,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired as exc:
            raise SyncError(ERRORS[3]) from exc
        if run.returncode != 0:
            raise SyncError(
                ERRORS.get(run.returncode, f"Falha ao consultar a Steam (código {run.returncode}).")
            )
        matches = matchlist_pb2.MatchList.FromString(output.read_bytes()).matches
    found = re.search(rb"STEAMID:(\d+)", run.stdout)
    return (int(found[1]) if found else None), list(matches)
