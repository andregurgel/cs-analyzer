"""Configuração, execução em segundo plano e conferência das análises por IA."""

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import keyring
import keyring.errors

from .. import config, db
from ..analysis.mistakes import KINDS
from . import facts, prompt, providers
from .providers import AIError, Answer

log = logging.getLogger(__name__)

# "account": a versão do projeto, com a conta do Claude. "key": a instalada, só com chave de API.
EDITION = config.AI_EDITION
KEYRING = "CS Analyzer"
ACCOUNT = "claude_account"
MAX_MISTAKES, MAX_STRENGTHS, MAX_EVENTS = 5, 3, 6
EVOLUTION_MATCHES = 20
MIN_EVOLUTION = 3
OUTPUT_GUESS = 6000  # tokens de resposta e raciocínio, para estimar o custo

_worker = ThreadPoolExecutor(max_workers=1)
_lock = threading.Lock()
_state: dict[str, dict] = {}  # partida, ou "evolution" -> {"running", "error"}


# --- Configuração -----------------------------------------------------------------------------


def _load() -> dict:
    return json.loads(db.get_setting(f"ai_{EDITION}") or "{}")


def _save(settings: dict) -> None:
    db.set_setting(f"ai_{EDITION}", json.dumps(settings))


def _key(provider_id: str) -> str | None:
    """A chave fica no Gerenciador de Credenciais do Windows, nunca no banco."""
    try:
        return keyring.get_password(KEYRING, provider_id)
    except keyring.errors.KeyringError as exc:
        raise AIError("O Windows não liberou o acesso à chave salva.") from exc


def _ready(provider_id: str | None, model: str | None) -> bool:
    if EDITION == "account":
        return True  # o login é conferido ao analisar
    if provider_id not in providers.PROVIDERS or not model:
        return False
    return not providers.PROVIDERS[provider_id].needs_key or bool(_key(provider_id))


def used_this_month() -> dict:
    now = time.localtime()
    since = int(time.mktime((now.tm_year, now.tm_mon, 1, 0, 0, 0, 0, 0, -1)))
    kinds = "= 'claude_account'" if EDITION == "account" else "<> 'claude_account'"
    with db.connect() as con:
        row = con.execute(
            f"SELECT COUNT(*) n, SUM(cost) cost, SUM(cost IS NULL) unknown FROM ai_usage"
            f" WHERE at >= ? AND provider {kinds}",
            (since,),
        ).fetchone()
    return {"count": row["n"], "cost": row["cost"] or 0, "unknown": bool(row["unknown"])}


def current() -> tuple[str | None, str | None]:
    """(provedor, modelo) em uso."""
    saved = _load()
    if EDITION == "account":
        from .claude_code import MODELS

        return ACCOUNT, saved.get("model") or MODELS[0]
    provider_id = saved.get("provider")
    return provider_id, saved.get("models", {}).get(provider_id)


def ready() -> bool:
    return _ready(*current())


def public_config() -> dict:
    """O que a tela pode ver. A chave nunca volta: só os últimos 4 caracteres."""
    saved = _load()
    provider_id, model = current()
    out = {
        "edition": EDITION, "provider": provider_id, "model": model, "limit": saved.get("limit"),
        "used": used_this_month(), "ready": _ready(provider_id, model),
    }  # fmt: skip
    if EDITION == "account":
        from .claude_code import MODELS, status

        return {**out, "account": status(), "models": MODELS}
    out["providers"] = [
        {
            "id": p.id, "label": p.label, "default_model": p.default_model, "key_url": p.key_url,
            "needs_key": p.needs_key, "note": p.note,
            "key_hint": key[-4:] if (key := _key(p.id)) else None,
            "model": saved.get("models", {}).get(p.id),
            "base_url": (saved.get("local_url") or p.base_url) if p.id == "local" else None,
        }
        for p in providers.PROVIDERS.values()
    ]  # fmt: skip
    return out


def _client(provider_id: str, key: str | None = None, base_url: str | None = None):
    if EDITION == "account":
        from .claude_code import ClaudeCodeClient

        return ClaudeCodeClient()
    if provider_id not in providers.PROVIDERS:
        raise AIError("Escolha um provedor de IA em Configurações.")
    if provider_id == "local":
        base_url = base_url or _load().get("local_url")
    key = key or _key(provider_id)
    if providers.PROVIDERS[provider_id].needs_key and not key:
        raise AIError("Cadastre uma chave de API em Configurações.")
    return providers.connect(provider_id, key or "", base_url)


def models(provider_id: str) -> list[str]:
    return _client(provider_id).models()


def connect(provider_id: str, key: str | None, base_url: str | None) -> list[str]:
    """Testa a conexão e só então salva. Devolve os modelos disponíveis."""
    if EDITION == "account":
        raise AIError("Esta versão usa a sua conta do Claude.")
    key = (key or "").strip() or None
    base_url = base_url if provider_id == "local" else None  # a chave só vai ao dono dela
    if base_url and not base_url.startswith(("http://", "https://")):
        raise AIError("O endereço precisa começar com http:// ou https://.")
    found = _client(provider_id, key, base_url).models()
    if not found:
        raise AIError("A conexão funcionou, mas nenhum modelo compatível está disponível.")
    if key:
        try:
            keyring.set_password(KEYRING, provider_id, key)
        except keyring.errors.KeyringError as exc:
            raise AIError("O Windows não conseguiu guardar a chave.") from exc
    saved = _load()
    chosen = saved.setdefault("models", {})
    if chosen.get(provider_id) not in found:
        default = providers.PROVIDERS[provider_id].default_model
        chosen[provider_id] = default if default in found or not default else None
        if provider_id == "local":
            chosen[provider_id] = found[0]
    if provider_id == "local" and base_url:
        saved["local_url"] = base_url
    saved["provider"] = provider_id
    _save(saved)
    return found


def update(changes: dict) -> None:
    """Troca provedor, modelo ou limite mensal, sem mexer nas chaves."""
    saved = _load()
    if "limit" in changes:
        saved["limit"] = changes["limit"]
    if provider_id := changes.get("provider"):
        if EDITION == "key" and provider_id in providers.PROVIDERS:
            saved["provider"] = provider_id
    if model := changes.get("model"):
        if EDITION == "account":
            from .claude_code import MODELS

            if model in MODELS:
                saved["model"] = model
        elif saved.get("provider"):
            saved.setdefault("models", {})[saved["provider"]] = model
    _save(saved)


def remove_key(provider_id: str) -> None:
    try:
        keyring.delete_password(KEYRING, provider_id)
    except keyring.errors.PasswordDeleteError:
        pass  # já não existia


# --- Conferência ------------------------------------------------------------------------------


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _focus(value) -> dict | None:
    if not isinstance(value, dict) or not _text(value.get("title")):
        return None
    goal, most = value.get("goal"), value.get("goal_max")
    valid = goal in KINDS and isinstance(most, int) and 0 <= most <= 20
    return {
        "title": _text(value["title"]), "how": _text(value.get("how")), "theme": _theme(value),
        "goal": {"kind": goal, "label": KINDS[goal].label, "max": most} if valid else None,
    }  # fmt: skip


def _theme(item: dict) -> str | None:
    return item.get("theme") if item.get("theme") in prompt.THEMES else None


def _items(value) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def check_match(data: dict, events: dict[str, dict]) -> dict:
    """Mantém só o que cita lances reais e troca cada código pelo lance dos nossos dados."""

    def cited(item: dict) -> list[dict]:
        codes = item.get("events") if isinstance(item.get("events"), list) else []
        codes = [str(c).strip("[] ") for c in codes]
        return [events[c] for c in dict.fromkeys(codes) if c in events][:MAX_EVENTS]

    mistakes = [
        {
            "title": _text(m.get("title")), "theme": _theme(m), "why": _text(m.get("why")),
            "instead": _text(m.get("instead")), "events": cited(m),
        }
        for m in _items(data.get("mistakes"))
    ]  # fmt: skip
    strengths = [
        {"title": _text(s.get("title")), "detail": _text(s.get("detail")), "events": cited(s)}
        for s in _items(data.get("strengths"))
    ]
    kept = [m for m in mistakes if m["title"] and m["events"]]
    out = {
        "summary": _text(data.get("summary")),
        "mistakes": kept[:MAX_MISTAKES],
        "strengths": [s for s in strengths if s["title"] and s["events"]][:MAX_STRENGTHS],
        "focus": _focus(data.get("focus")),
        "discarded": len(mistakes) - len(kept),
    }
    if not out["summary"] or not (out["mistakes"] or out["strengths"]):
        raise AIError("A IA não apontou lances reais da partida. Tente de novo ou troque de modelo.")
    return out


def check_evolution(data: dict) -> dict:
    trends = [
        {"theme": _theme(t), "direction": t.get("direction"), "text": _text(t.get("text"))}
        for t in _items(data.get("trends"))
    ]
    out = {
        "summary": _text(data.get("summary")),
        "trends": [t for t in trends if t["text"] and t["direction"] in ("better", "worse", "same")][:4],
        "focus": _focus(data.get("focus")),
    }
    if not out["summary"]:
        raise AIError("A IA respondeu em um formato inesperado. Tente de novo ou troque de modelo.")
    return out


# --- Execução ---------------------------------------------------------------------------------


def busy() -> bool:
    with _lock:
        return any(s["running"] for s in _state.values())


def state(job: str) -> dict:
    with _lock:
        return dict(_state.get(job, {"running": False, "error": None}))


def _ask(kind: str, system: str, user: str, schema: dict) -> tuple[Answer, str]:
    provider_id, model = current()
    if not provider_id or not model:
        raise AIError("Escolha o provedor e o modelo em Configurações.")
    limit = _load().get("limit")
    if limit is not None and used_this_month()["count"] >= limit:
        raise AIError(f"Você atingiu o limite de {limit} análises neste mês. Mude em Configurações.")
    answer = _client(provider_id).complete(model, system, user, schema)
    cost = answer.cost
    if cost is None:
        cost = 0.0 if provider_id == "local" else providers.estimate(model, answer.input_tokens, answer.output_tokens)
    with db.connect() as con:  # antes da conferência: já foi cobrado
        con.execute(
            "INSERT INTO ai_usage VALUES (?, ?, ?, ?, ?, ?, ?)",
            (int(time.time()), provider_id, model, kind, answer.input_tokens, answer.output_tokens, cost),
        )
    return answer, provider_id


def _start(job: str, work) -> bool:
    with _lock:
        if _state.get(job, {}).get("running"):
            return False
        _state[job] = {"running": True, "error": None}

    def run() -> None:
        error = None
        try:
            work()
        except AIError as exc:
            error = str(exc)
        except Exception as exc:
            log.exception("Falha na análise por IA")
            error = f"Erro inesperado: {type(exc).__name__}"
        with _lock:
            _state[job] = {"running": False, "error": error}

    _worker.submit(run)
    return True


def start_match(match_id: str, detail: dict) -> bool:
    def work() -> None:
        with db.connect() as con:
            replays = facts.load_replays(con, match_id)
        text, events = facts.build(detail, replays)
        answer, provider_id = _ask("match", prompt.MATCH, text, prompt.MATCH_SCHEMA)
        data = check_match(answer.data, events)
        with db.connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO ai_reviews VALUES (?, ?, ?, ?, ?, ?)",
                (match_id, int(time.time()), provider_id, answer.model, prompt.VERSION,
                 json.dumps(data, ensure_ascii=False)),
            )  # fmt: skip

    return _start(match_id, work)


def review(match_id: str, scoreboard: list[dict]) -> dict | None:
    """A análise salva, com os nomes reais de volta."""
    with db.connect() as con:
        row = con.execute("SELECT * FROM ai_reviews WHERE match_id = ?", (match_id,)).fetchone()
    if row is None:
        return None
    alias = facts.aliases(scoreboard)
    names = {alias[p["steamid"]]: p["name"] or alias[p["steamid"]] for p in scoreboard}
    data = facts.restore_names(json.loads(row["data"]), names)
    return {**data, "created_at": row["created_at"], "model": row["model"], "provider": row["provider"]}


def match_estimate(detail: dict) -> dict:
    with db.connect() as con:
        text, _ = facts.build(detail, facts.load_replays(con, detail["info"]["id"]))
    provider_id, model = current()
    tokens = round((len(text) + len(prompt.MATCH)) / 1.7)  # medido: cerca de 1,6 caractere por token
    paid = provider_id not in (ACCOUNT, "local") and model
    return {"tokens": tokens, "cost": providers.estimate(model, tokens, OUTPUT_GUESS) if paid else None}


def _reviews(matches: list[dict]) -> list[tuple[dict, dict]]:
    """(partida, análise), da mais recente para a mais antiga."""
    with db.connect() as con:
        rows = {r["match_id"]: json.loads(r["data"]) for r in con.execute("SELECT match_id, data FROM ai_reviews")}
    return [(m, rows[m["id"]]) for m in matches if m["id"] in rows][:EVOLUTION_MATCHES]


def evolution(matches: list[dict]) -> dict:
    """Temas que a IA mais apontou, com exemplos, e o último resumo geral."""
    found = _reviews(matches)
    themes: dict[str, dict] = {}
    for m, data in found:
        for mistake in data["mistakes"]:
            if not mistake["theme"]:
                continue
            t = themes.setdefault(mistake["theme"], {"matches": set(), "examples": []})
            t["matches"].add(m["id"])
            event = mistake["events"][-1]
            t["examples"].append(
                {"match_id": m["id"], "map": m["map"], "title": mistake["title"], "round": event["round"], "tick": event["tick"]}
            )
    saved = db.get_setting("ai_evolution")
    return {
        "reviewed": len(found), "total": len(matches), "needed": MIN_EVOLUTION,
        "themes": sorted(
            (
                {"theme": k, "label": prompt.THEMES[k], "matches": len(t["matches"]), "examples": t["examples"][:3]}
                for k, t in themes.items()
            ),
            key=lambda t: -t["matches"],
        ),
        "focus": next(({**d["focus"], "map": m["map"], "match_id": m["id"]} for m, d in found if d["focus"]), None),
        "summary": json.loads(saved) if saved else None,
    }  # fmt: skip


def start_evolution(matches: list[dict], metrics: list[dict]) -> bool:
    found = _reviews(matches)
    if len(found) < MIN_EVOLUTION:
        raise AIError(f"Analise pelo menos {MIN_EVOLUTION} partidas com IA antes de pedir o resumo.")

    def work() -> None:
        lines = ["# Métricas (jogador | outros 9 jogadores das mesmas partidas)"]
        for m in metrics:
            if m["value"] is not None and m["reference"] is not None:
                lines.append(f"{m['label']}: {m['value']:.2f} | {m['reference']:.2f} (amostra: {m['sample']} {m['sample_label']})")
        for n, (m, data) in enumerate(reversed(found), 1):
            lines.append(f"\n# Partida {n}: {m['map']}, {m['rounds_won']}-{m['rounds_lost']}\n{data['summary']}")
            lines += [f"- Erro ({x['theme']}): {x['title']}. {x['why']}" for x in data["mistakes"]]
            lines += [f"- Acerto: {x['title']}" for x in data["strengths"]]
            if data["focus"]:
                lines.append(f"- Foco sugerido: {data['focus']['title']}. {data['focus']['how']}")
        answer, _ = _ask("evolution", prompt.EVOLUTION, "\n".join(lines), prompt.EVOLUTION_SCHEMA)
        data = check_evolution(answer.data)
        db.set_setting(
            "ai_evolution",
            json.dumps({**data, "created_at": int(time.time()), "matches": len(found), "model": answer.model}, ensure_ascii=False),
        )

    return _start("evolution", work)
