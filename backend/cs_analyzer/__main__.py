"""python -m cs_analyzer: inicia o servidor local e abre o navegador."""

import argparse
import ctypes
import json
import logging
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from cs_analyzer import config

IDLE_MINUTES = 10
CHECK_SECONDS = 15


def is_running(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/api/status", timeout=3) as r:
            return "steam_id" in json.load(r)
    except (OSError, ValueError):
        return False


def open_when_ready(url: str, server: uvicorn.Server) -> None:
    while not server.started and not server.should_exit:
        time.sleep(0.1)
    if server.started:
        webbrowser.open(url)


class IdleTimer:
    """Conta o tempo sem nenhuma página aberta: a interface consulta o servidor o tempo todo."""

    def __init__(self, app):
        self.app, self.idle = app, 0.0

    async def __call__(self, scope, receive, send):
        self.idle = 0.0
        await self.app(scope, receive, send)

    def tick(self, seconds: float, busy: bool) -> bool:
        """Soma `seconds` e diz se já passou do limite. O PC suspenso não conta."""
        self.idle = 0.0 if busy else self.idle + seconds
        return self.idle >= IDLE_MINUTES * 60


def stop_when_idle(timer: IdleTimer, server: uvicorn.Server) -> None:
    from cs_analyzer import jobs

    while not server.should_exit:
        time.sleep(CHECK_SECONDS)
        if timer.tick(CHECK_SECONDS, jobs.busy()):
            server.should_exit = True


def main() -> None:
    parser = argparse.ArgumentParser(prog="cs_analyzer")
    parser.add_argument("--port", type=int, default=8730)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--background", action="store_true", default=config.FROZEN,
        help=f"sem janela: registra em arquivo e encerra após {IDLE_MINUTES} min sem página aberta",
    )  # fmt: skip
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}"

    if is_running(url):
        if not args.no_browser:
            webbrowser.open(url)
        return

    if args.background:  # o pythonw não tem saída padrão
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        if config.LOG_PATH.exists():  # guarda o da vez anterior para o diagnóstico
            config.LOG_PATH.replace(config.OLD_LOG_PATH)
        sys.stdout = sys.stderr = open(  # noqa: SIM115
            config.LOG_PATH, "w", encoding="utf-8", buffering=1
        )
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    from cs_analyzer.api import app

    timer = IdleTimer(app)
    server = uvicorn.Server(
        uvicorn.Config(timer, host="127.0.0.1", port=args.port, log_level="warning")
    )
    if not args.no_browser:
        threading.Thread(target=open_when_ready, args=(url, server), daemon=True).start()
    if args.background:
        threading.Thread(target=stop_when_idle, args=(timer, server), daemon=True).start()
    server.run()
    if not server.started:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as exc:
        if (config.FROZEN or "--background" in sys.argv) and getattr(exc, "code", 1):
            logging.exception("Falha ao iniciar")
            text = f"O CS Analyzer não conseguiu iniciar.\n\nDetalhes em {config.DATA_DIR / 'cs-analyzer.log'}"
            ctypes.windll.user32.MessageBoxW(None, text, "CS Analyzer", 0x10)
        raise
