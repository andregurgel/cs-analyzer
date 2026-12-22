"""Claude pela conta do próprio usuário, usando o Claude Code instalado neste PC.

Só para uso pessoal a partir do código-fonte: a Anthropic não permite que apps distribuídos usem o
login ou os limites do plano de outras pessoas. Por isso este módulo fica fora do instalador.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

from .. import config
from .providers import AIError, Answer

MODELS = ["claude-opus-5-6", "claude-sonnet-5-6"]
TIMEOUT_SECONDS = 600


def _executable() -> str:
    local = Path.home() / ".local" / "bin" / "claude.exe"
    found = shutil.which("claude") or (str(local) if local.exists() else None)
    if not found:
        raise AIError("O Claude Code não está instalado neste PC.")
    return found


def _run(args: list[str], text: str = "", timeout: int = 30) -> subprocess.CompletedProcess:
    # Uma chave no ambiente teria prioridade sobre a conta e seria cobrada por uso.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}
    folder = config.DATA_DIR / "ia"  # vazia: nada do projeto entra na conversa
    folder.mkdir(parents=True, exist_ok=True)
    try:
        return subprocess.run(
            [_executable(), *args], input=text, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, cwd=folder, env=env,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )  # fmt: skip
    except subprocess.TimeoutExpired as exc:
        raise AIError("O Claude demorou demais para responder. Tente de novo.") from exc


def status() -> dict:
    """Conta conectada: {"connected": bool, "plan": str | None, "message": str}."""
    try:
        info = json.loads(_run(["auth", "status"]).stdout)
    except AIError as exc:
        return {"connected": False, "plan": None, "message": str(exc)}
    except ValueError:
        info = {}
    if not info.get("loggedIn") or info.get("authMethod") != "claude.ai":
        message = "Abra o Claude Code, digite /login e entre com a sua conta do Claude."
        return {"connected": False, "plan": None, "message": message}
    return {"connected": True, "plan": info.get("subscriptionType"), "message": ""}


class ClaudeCodeClient:
    def models(self) -> list[str]:
        return MODELS

    def complete(self, model: str, system: str, user: str, schema: dict) -> Answer:
        if not (account := status())["connected"]:
            raise AIError(account["message"])
        run = _run(
            [
                "-p", "--model", model, "--effort", "medium", "--output-format", "json",
                "--json-schema", json.dumps(schema), "--system-prompt", system,
                # Só texto: sem ferramentas, sem personalizações e sem guardar a conversa.
                "--tools", "", "--safe-mode", "--strict-mcp-config", "--no-session-persistence",
            ],
            user, TIMEOUT_SECONDS,
        )  # fmt: skip
        try:
            reply = json.loads(run.stdout)
        except ValueError as exc:
            detail = (run.stderr or run.stdout).strip()[:300]
            raise AIError(f"O Claude Code falhou: {detail or 'sem resposta'}") from exc
        if reply.get("is_error") or not isinstance(reply.get("structured_output"), dict):
            text = str(reply.get("result") or "sem resposta")
            if "limit" in text.lower():
                raise AIError(f"O limite do seu plano do Claude foi atingido. {text[:200]}")
            raise AIError(f"O Claude não concluiu a análise: {text[:300]}")
        usage = reply.get("usage", {})
        read = sum(usage.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))  # fmt: skip
        return Answer(reply["structured_output"], model, read, usage.get("output_tokens") or 0, 0.0)
