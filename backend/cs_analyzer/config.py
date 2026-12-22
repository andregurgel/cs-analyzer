"""Caminhos locais e descoberta da instalação da Steam (Windows)."""

import os
import re
import sys
import winreg
from pathlib import Path

import truststore

# Valida certificados pelo Windows, que busca as raízes que faltam. O Python só usa as já instaladas,
# e em alguns PCs isso impedia baixar do GitHub.
truststore.inject_into_ssl()

DATA_DIR = Path(
    os.environ.get("CS_ANALYZER_DATA") or Path(os.environ["LOCALAPPDATA"]) / "cs-analyzer"
)
DEMOS_DIR = DATA_DIR / "demos"
DB_PATH = DATA_DIR / "cs-analyzer.db"
LOG_PATH = DATA_DIR / "cs-analyzer.log"
OLD_LOG_PATH = DATA_DIR / "cs-analyzer.anterior.log"
BOILER_DIR = DATA_DIR / "boiler-writter-1.7.0"
FROZEN = getattr(sys, "frozen", False)  # versão instalada, empacotada pelo PyInstaller
# "key": IA só por chave de API. "account": conta do Claude via Claude Code, só a partir do código.
AI_EDITION = "key" if FROZEN else os.environ.get("CS_ANALYZER_AI", "account")
_ROOT = Path(sys._MEIPASS) if FROZEN else Path(__file__).resolve().parents[2]
BUNDLED_BOILER = _ROOT / "boiler-writter"  # só existe na versão instalada
FRONTEND_DIST = _ROOT / "frontend" / "dist"

# O awpy lê esta variável ao ser importado; os radares ficam junto dos outros dados.
os.environ.setdefault("AWPY_DATA_DIR", str(DATA_DIR / "awpy-data"))

STEAM_ID_BASE = 76561197960265728
GAME_SUBDIR = "steamapps/common/Counter-Strike Global Offensive/game/csgo"


def _steam_registry(subkey: str, name: str):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\Valve\Steam{subkey}") as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def active_steam_id() -> int | None:
    """SteamID64 da conta logada no cliente Steam, se houver."""
    account = _steam_registry(r"\ActiveProcess", "ActiveUser")
    return STEAM_ID_BASE + account if account else None


def steam_exe() -> Path | None:
    exe = _steam_registry("", "SteamExe")
    return Path(exe) if exe and Path(exe).is_file() else None


def _game_folder(name: str) -> Path | None:
    """Subpasta do CS2, em qualquer biblioteca da Steam."""
    steam = _steam_registry("", "SteamPath")
    if not steam:
        return None
    libraries = [steam]
    try:
        vdf = (Path(steam) / "steamapps/libraryfolders.vdf").read_text("utf-8", "replace")
        libraries += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', vdf)]
    except OSError:
        pass
    return next((p for lib in libraries if (p := Path(lib) / GAME_SUBDIR / name).is_dir()), None)


def replays_dir() -> Path | None:
    """Onde o CS2 salva as demos baixadas dentro do jogo."""
    return _game_folder("replays")


def cfg_dir() -> Path | None:
    return _game_folder("cfg")
