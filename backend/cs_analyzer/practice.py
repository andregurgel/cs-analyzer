"""Abre o CS2 em um servidor local de treino.

O jogo lê `gamemode_<modo>_server.cfg` depois de carregar o mapa. As regras de treino usam o
Casual, para não mexer no competitivo local, e só existem enquanto o treino está em uso. O modo
"custom" não serve: ele não aplica as regras básicas do jogo.

O mapa não é carregado com `+exec` na abertura: feito assim, o jogador ficou preso no lugar. O jogo
abre no menu e a pessoa cola o comando no console.
"""

import logging
import re
import subprocess
from pathlib import Path

from . import config
from .steam.boiler import SyncError, cs2_running

log = logging.getLogger(__name__)

MARK = "// Criado pelo CS Analyzer para o treino de granadas. Pode apagar."
START = "cs_analyzer_treino"
RULES = "gamemode_casual_server"
OLD_RULES = "gamemode_custom_server"  # usado antes; só para limpar
MAP_NAME = re.compile(r"(de|cs|ar)_[a-z0-9_]{2,40}")

SETTINGS = """sv_cheats 1
mp_warmuptime 9999
mp_warmuptime_all_players_connected 9999
mp_warmup_pausetimer 1
mp_freezetime 0
mp_roundtime 60
mp_roundtime_defuse 60
mp_roundtime_hostage 60
mp_timelimit 0
mp_ignore_round_win_conditions 1
mp_autoteambalance 0
mp_limitteams 0
mp_buy_anywhere 1
mp_buytime 9999
mp_startmoney 60000
mp_maxmoney 60000
mp_free_armor 2
ammo_grenade_limit_total 5
sv_infinite_ammo 1
sv_grenade_trajectory_prac_pipreview 1
sv_grenade_trajectory_prac_trailtime 8
bot_quota 0
bot_kick
"""


class PracticeError(Exception):
    """Falha com mensagem pronta para o usuário."""


def _write(folder: Path, map_name: str) -> None:
    files = {
        START: f"game_type 0\ngame_mode 0\nsv_cheats 1\nmap {map_name}\n",
        RULES: SETTINGS,
    }
    for name in files:
        if (path := folder / f"{name}.cfg").exists() and not _ours(path):
            raise PracticeError(f"Já existe um {name}.cfg seu na pasta do CS2. Renomeie-o para usar o treino.")
    for name, text in files.items():
        (folder / f"{name}.cfg").write_text(f"{MARK}\n{text}", "utf-8")


def _ours(path: Path) -> bool:
    return path.read_text("utf-8", "replace").startswith(MARK)


def start(map_name: str) -> dict:
    """Prepara o treino e, com o jogo fechado, abre o CS2 no menu. O mapa só carrega com o comando."""
    if not MAP_NAME.fullmatch(map_name):
        raise PracticeError("Mapa inválido.")
    folder, steam = config.cfg_dir(), config.steam_exe()
    if folder is None or steam is None:
        raise PracticeError("Não encontrei a Steam ou o CS2 neste PC.")
    try:
        running = cs2_running()
        _write(folder, map_name)
        if not running:
            subprocess.Popen([str(steam), "-applaunch", "730"], cwd=steam.parent)
    except SyncError as exc:
        raise PracticeError("Não foi possível verificar se o CS2 está aberto. Tente de novo.") from exc
    except OSError as exc:
        log.exception("Falha ao abrir o treino")
        raise PracticeError(f"Não foi possível abrir o treino. Motivo: {exc}") from exc
    return {"started": not running, "command": f"exec {START}"}


def cleanup() -> None:
    """Remove os arquivos do último treino, se o jogo já foi fechado."""
    try:
        found = [
            p
            for name in (START, RULES, OLD_RULES)
            if (folder := config.cfg_dir()) and (p := folder / f"{name}.cfg").exists() and _ours(p)
        ]
        if found and not cs2_running():
            for path in found:
                path.unlink()
    except (OSError, SyncError):
        log.warning("Os arquivos de treino não foram removidos", exc_info=True)
