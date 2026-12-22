"""Importação, sincronização e análise em segundo plano."""

import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import config, db
from .ai import service
from .analysis.run import VERSION, analyze_file
from .steam import boiler, download
from .steam.matchlist_pb2 import MatchInfo

log = logging.getLogger(__name__)

_worker = ThreadPoolExecutor(max_workers=1)  # análises e sincronizações, uma por vez
_lock = threading.Lock()
AUTO_SYNC_SECONDS = 600  # reabrir a página logo depois não consulta a Steam de novo
_last_sync: float | None = None  # última sincronização que deu certo
_sync = {"running": False, "message": "", "error": None}


def sync_state() -> dict:
    with _lock:
        return dict(_sync)


def _set(**changes) -> None:
    with _lock:
        _sync.update(changes)


def _played_at(demo: Path) -> int:
    try:
        when = MatchInfo.FromString(Path(f"{demo}.info").read_bytes()).matchtime
    except Exception:  # sem .info ou arquivo inválido
        when = 0
    return when or int(demo.stat().st_mtime)


def register(demo: Path) -> bool:
    """Adiciona a demo ao banco. Retorna False se a partida já existe."""
    found = re.match(r"match730_(\d+)_", demo.name)
    match_id = str(int(found[1])) if found else demo.stem
    with db.connect() as con:
        cur = con.execute(
            "INSERT OR IGNORE INTO matches (id, path, played_at) VALUES (?, ?, ?)",
            (match_id, str(demo), _played_at(demo)),
        )
        return cur.rowcount > 0


def import_folders() -> int:
    folders = [config.replays_dir(), config.DEMOS_DIR]
    return sum(register(demo) for f in folders if f for demo in sorted(f.glob("*.dem")))


def _keep_old_analysis(match_id: str) -> None:
    """A demo foi apagada: a análise que já existe continua valendo."""
    with db.connect() as con:
        con.execute("UPDATE matches SET status='done', error=NULL WHERE id=?", (match_id,))


def keep_demos() -> int | None:
    """Quantas demos baixadas manter; None guarda todas."""
    saved = db.get_setting("keep_demos")
    return int(saved) if saved else None


def stored_demos() -> list[dict]:
    """Demos baixadas pelo app, da mais recente para a mais antiga. Nunca inclui a pasta do CS2."""
    with db.connect() as con:
        rows = con.execute("SELECT id, path, status, version FROM matches ORDER BY played_at DESC").fetchall()
    folder = config.DEMOS_DIR.resolve()
    out = []
    for r in rows:
        path = Path(r["path"])
        if path.resolve().parent == folder and path.exists():
            ready = r["status"] == "done" and r["version"] == VERSION
            out.append({"path": path, "size": path.stat().st_size, "ready": ready})
    return out


def clean_demos() -> None:
    """Apaga as demos além do limite. Só as já analisadas: o resto do histórico fica no banco."""
    if (keep := keep_demos()) is None:
        return
    for demo in stored_demos()[keep:]:
        if not demo["ready"]:
            continue
        try:
            demo["path"].unlink()
            Path(f"{demo['path']}.info").unlink(missing_ok=True)
        except OSError:  # aberta em outro programa: fica para a próxima
            log.warning("Não foi possível apagar %s", demo["path"].name)


def start_cleaning() -> None:
    _worker.submit(clean_demos)


def analyze_pending() -> None:
    with db.connect() as con:
        pending = con.execute(
            "SELECT id, path, version FROM matches WHERE status = 'queued' ORDER BY played_at DESC"
        ).fetchall()
    for row in pending:
        if row["version"] is not None and not Path(row["path"]).exists():
            _keep_old_analysis(row["id"])
            continue
        with db.connect() as con:
            con.execute("UPDATE matches SET status='processing' WHERE id=?", (row["id"],))
        try:
            db.save_analysis(row["id"], VERSION, analyze_file(row["path"]))
        except Exception as exc:
            log.exception("Falha ao analisar %s", row["path"])
            message = "Arquivo da demo não encontrado." if not Path(row["path"]).exists() else str(exc)
            with db.connect() as con:
                con.execute(
                    "UPDATE matches SET status='error', error=? WHERE id=?",
                    (message or type(exc).__name__, row["id"]),
                )


def _fetch(match: MatchInfo) -> Path:
    return download.download(match, config.DEMOS_DIR, boiler.require_game_closed)


def _sync_job(auto: bool = False) -> None:
    global _last_sync
    try:
        _set(message="Consultando a Steam…")
        steam_id, matches = boiler.fetch_matches()
        if steam_id:
            db.set_setting("steam_id", str(steam_id))
        import_folders()
        with db.connect() as con:
            known = {r["id"] for r in con.execute("SELECT id FROM matches")}
        new = [m for m in matches if download.match_id(m) not in known]
        done = expired = failed = 0
        stopped = None
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = [pool.submit(_fetch, m) for m in new]
            _set(message=f"Baixando demos: 0 de {len(new)}")
            for job in as_completed(jobs):
                try:
                    register(job.result())
                    done += 1
                except download.DemoExpired:
                    expired += 1
                except boiler.SyncError as exc:  # o jogo foi aberto: as outras também param
                    stopped = exc
                except Exception:
                    log.exception("Falha no download")
                    failed += 1
                _set(message=f"Baixando demos: {done + expired + failed} de {len(new)}")
                analyze_pending()
        if stopped:
            raise stopped
        analyze_pending()  # inclui o que veio da pasta do jogo
        clean_demos()
        parts = [f"{done} nova(s)" if done else "Nenhuma partida nova"]
        parts += [f"{expired} expirada(s)"] if expired else []
        _set(
            message=", ".join(parts),
            error=f"{failed} download(s) falharam. Sincronize de novo para tentar outra vez."
            if failed
            else None,
        )
        if not failed:
            _last_sync = time.monotonic()
    except boiler.GameOpen as exc:
        text = "O CS2 está aberto, então a sincronização automática não foi feita. Feche o jogo e clique em Sincronizar."
        _set(message="", error=text if auto else str(exc))
    except boiler.SyncError as exc:
        _set(message="", error=str(exc))
    except Exception as exc:
        log.exception("Falha na sincronização")
        _set(message="", error=f"Erro inesperado: {exc}")
    finally:
        _set(running=False)


def auto_sync() -> bool:
    return db.get_setting("auto_sync") != "0"


def start_sync(auto: bool = False) -> bool:
    if auto:
        recent = _last_sync is not None and time.monotonic() - _last_sync < AUTO_SYNC_SECONDS
        if recent or not auto_sync():
            return False
    with _lock:
        if _sync["running"]:
            return False
        _sync.update(running=True, message="Na fila…", error=None)
    _worker.submit(_sync_job, auto)
    return True


def _refresh_job() -> None:
    try:
        import_folders()
        analyze_pending()
    except Exception:
        log.exception("Falha ao importar")


def start_import(retry_errors: bool = False) -> None:
    """Procura demos nas pastas e reprocessa o que ficou desatualizado ou interrompido."""
    with db.connect() as con:
        con.execute(  # demos já apagadas voltam a "done" em analyze_pending
            "UPDATE matches SET status='queued', error=NULL WHERE (status='done' AND version<>?)"
            " OR (status='error' AND (? OR version IS NOT ?))",
            (VERSION, retry_errors, VERSION),
        )
    _worker.submit(_refresh_job)


def startup() -> None:
    db.init()
    with db.connect() as con:
        con.execute("UPDATE matches SET status='queued' WHERE status='processing'")
    start_import()


def shutdown() -> None:
    _worker.shutdown(wait=False, cancel_futures=True)


def busy() -> bool:
    """Há sincronização ou análise em andamento ou na fila?"""
    if sync_state()["running"] or service.busy():
        return True
    with db.connect() as con:
        return bool(
            con.execute(
                "SELECT 1 FROM matches WHERE status IN ('queued', 'processing') LIMIT 1"
            ).fetchone()
        )
