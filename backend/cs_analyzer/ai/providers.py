"""Conexões com as IAs por chave de API. Todas recebem as mesmas instruções e o mesmo formato."""

import json
import re
from dataclasses import dataclass

MAX_OUTPUT_TOKENS = 32000  # inclui o raciocínio do modelo
TIMEOUT_SECONDS = 600


class AIError(Exception):
    """Falha com mensagem pronta para o usuário."""


@dataclass(frozen=True)
class Answer:
    data: dict
    model: str
    input_tokens: int
    output_tokens: int
    cost: float | None = None  # quando o próprio provedor informa


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    default_model: str
    key_url: str = ""
    base_url: str | None = None
    needs_key: bool = True
    note: str = ""


PROVIDERS = {
    p.id: p
    for p in (
        Provider("anthropic", "Anthropic (Claude)", "claude-opus-5-6", "https://platform.claude.com/keys/api-keys",
                 note="O Claude Opus 5.6 exige que a Anthropic retenha os dados por 30 dias."),
        Provider("openai", "OpenAI (GPT)", "gpt-6.2-sol", "https://platform.openai.com/api-keys"),
        Provider("gemini", "Google (Gemini)", "gemini-3.8-flash", "https://aistudio.google.com/apikey",
                 "https://generativelanguage.googleapis.com/v1beta/openai/",
                 note="No nível gratuito, o Google pode usar os dados enviados para melhorar os produtos dele."),
        Provider("openrouter", "OpenRouter", "anthropic/claude-sonnet-5.6", "https://openrouter.ai/settings/keys",
                 "https://openrouter.ai/api/v1", note="Uma chave só dá acesso a modelos de várias empresas."),
        Provider("local", "IA local (Ollama, LM Studio)", "", "", "http://127.0.0.1:11434/v1", needs_key=False,
                 note="Grátis e sem enviar dados para fora. A qualidade depende do modelo que o seu PC aguenta."),
    )
}  # fmt: skip

# US$ por milhão de tokens (entrada, saída), em dezembro de 2026. Só para estimar.
PRICES = {
    "claude-opus-5-6": (4, 20), "claude-opus-5-5": (4, 20), "claude-sonnet-5-6": (2, 10),
    "claude-sonnet-5-5": (2, 10), "claude-haiku-5-5": (0.1, 0.5), "claude-fable-5-2": (8, 40),
    "gpt-6.3-astra": (8, 40), "gpt-6.2-sol": (2, 10), "gpt-6.1-terra": (1, 5), "gpt-6-luna": (0.1, 0.5),
    "gemini-3.8-flash": (1.5, 7.5), "gemini-3.1-pro-preview": (2, 12),
}  # fmt: skip
# Os modelos da Anthropic que aceitam os parâmetros usados aqui.
ANTHROPIC_MODELS = (
    "claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5", "claude-fable-5-2",
    "claude-opus-5-5", "claude-sonnet-5-5",
)  # fmt: skip
NOT_CHAT = ("embed", "image", "audio", "tts", "whisper", "realtime", "moderation", "veo", "imagen",
            "transcribe", "search", "live", "dall-e", "sora", "aqa", "robotics", "lyria", "batch")  # fmt: skip


def price(model: str) -> tuple[float, float] | None:
    return PRICES.get(model.split("/")[-1].removesuffix(":free").replace("claude-opus-5.", "claude-opus-5-")
                      .replace("claude-sonnet-5.", "claude-sonnet-5-").replace("claude-haiku-5.", "claude-haiku-5-"))  # fmt: skip


def estimate(model: str, input_tokens: int, output_tokens: int) -> float | None:
    if (p := price(model)) is None:
        return None
    return (input_tokens * p[0] + output_tokens * p[1]) / 1e6


def _raw(exc: Exception) -> str:
    """Mensagem do provedor. O Gemini a envia dentro de uma lista, que a biblioteca não entende."""
    body = getattr(getattr(exc, "response", None), "text", "") or ""
    found = re.search(r'"message"\s*:\s*"((?:[^"\\]|\\.)*)"', body)
    return found[1] if found else str(getattr(exc, "message", exc))


def _explain(exc: Exception, sdk, label: str) -> AIError:
    """Erros das bibliotecas da Anthropic e da OpenAI, que têm as mesmas classes."""
    text = _raw(exc)
    low = text.lower()
    if isinstance(exc, sdk.AuthenticationError) or "api key" in low or "api_key" in low:
        return AIError(f"{label} recusou a chave. Confira se ela foi copiada inteira e continua ativa.")
    if getattr(exc, "status_code", None) == 402 or "credit" in low or "quota" in low or "billing" in low:
        return AIError(f"Sua conta em {label} está sem créditos ou sem cota. Confira o faturamento lá.")
    if isinstance(exc, sdk.PermissionDeniedError):
        return AIError(f"Sua chave em {label} não tem acesso a este modelo.")
    if isinstance(exc, sdk.NotFoundError):
        return AIError("Modelo não encontrado. Escolha outro em Configurações.")
    if isinstance(exc, sdk.RateLimitError):
        return AIError(f"{label} está limitando os pedidos. Espere um pouco e tente de novo.")
    if isinstance(exc, sdk.APITimeoutError):
        return AIError(f"{label} demorou demais para responder. Tente de novo.")
    if isinstance(exc, sdk.APIConnectionError):
        return AIError(f"Não foi possível conectar a {label}.")
    if isinstance(exc, sdk.InternalServerError):
        return AIError(f"{label} está com problemas no momento. Tente mais tarde.")
    return AIError(f"{label} respondeu com erro: {text[:300]}")


def parse_json(text: str) -> dict:
    """Aceita também modelos que cercam o JSON com texto ou ```."""
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start : end + 1])
    except ValueError as exc:
        raise AIError("A IA respondeu em um formato inesperado. Tente de novo ou troque de modelo.") from exc
    if not isinstance(data, dict):
        raise AIError("A IA respondeu em um formato inesperado. Tente de novo ou troque de modelo.")
    return data


class AnthropicClient:
    def __init__(self, provider: Provider, key: str, base_url: str | None):
        import anthropic

        self.sdk, self.label = anthropic, provider.label
        # Endereço fixo: sem ele a biblioteca usaria ANTHROPIC_BASE_URL.
        url = base_url or "https://api.anthropic.com"
        self.client = anthropic.Anthropic(api_key=key, base_url=url, timeout=TIMEOUT_SECONDS)

    def models(self) -> list[str]:
        try:
            found = {m.id for m in self.client.models.list(limit=100)}
        except self.sdk.AnthropicError as exc:
            raise _explain(exc, self.sdk, self.label) from exc
        return [m for m in ANTHROPIC_MODELS if m in found]

    def complete(self, model: str, system: str, user: str, schema: dict) -> Answer:
        extra = {}
        if "haiku" not in model:  # se o modelo recusar por engano, a própria API tenta outro
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            with self.client.beta.messages.stream(
                model=model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                **extra,
            ) as stream:
                reply = stream.get_final_message()
        except self.sdk.AnthropicError as exc:
            raise _explain(exc, self.sdk, self.label) from exc
        if reply.stop_reason != "end_turn":
            reasons = {
                "max_tokens": "A resposta ficou longa demais e foi cortada. Tente de novo.",
                "refusal": "O modelo recusou a análise. Tente de novo ou troque de modelo.",
            }
            raise AIError(reasons.get(reply.stop_reason, "A IA não concluiu a resposta. Tente de novo."))
        text = next((b.text for b in reversed(reply.content) if b.type == "text"), "")
        return Answer(parse_json(text), reply.model, reply.usage.input_tokens, reply.usage.output_tokens)


class OpenAIClient:
    """OpenAI e todos que aceitam o mesmo formato: Gemini, OpenRouter, Ollama, LM Studio."""

    def __init__(self, provider: Provider, key: str, base_url: str | None):
        import openai

        self.sdk, self.provider, self.label = openai, provider, provider.label
        # Sem isto a biblioteca usaria OPENAI_BASE_URL, e a chave iria para outro endereço.
        url = base_url or provider.base_url or "https://api.openai.com/v1"
        self.client = openai.OpenAI(api_key=key or "local", base_url=url, timeout=TIMEOUT_SECONDS)

    def models(self) -> list[str]:
        try:
            if self.provider.id == "openrouter":  # a lista de modelos é pública: isto confere a chave
                self.client.get("/key", cast_to=object)
            found = [m.id.removeprefix("models/") for m in self.client.models.list()]
        except self.sdk.OpenAIError as exc:
            raise _explain(exc, self.sdk, self.label) from exc
        return sorted(m for m in found if not any(word in m.lower() for word in NOT_CHAT))

    def complete(self, model: str, system: str, user: str, schema: dict) -> Answer:
        limit = "max_completion_tokens" if self.provider.id == "openai" else "max_tokens"
        request = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            limit: MAX_OUTPUT_TOKENS,
        }
        strict = {"type": "json_schema", "json_schema": {"name": "analise", "strict": True, "schema": schema}}
        try:
            try:
                reply = self.client.chat.completions.create(**request, response_format=strict)
            except self.sdk.BadRequestError as exc:
                if not any(w in _raw(exc).lower() for w in ("response_format", "schema", "structured")):
                    raise
                # Modelo sem suporte a formato fixo: pede o mesmo formato por escrito.
                request["messages"][0]["content"] += (
                    "\n\nResponda só com um JSON que siga este esquema:\n" + json.dumps(schema, ensure_ascii=False)
                )
                reply = self.client.chat.completions.create(**request)
        except self.sdk.OpenAIError as exc:
            raise _explain(exc, self.sdk, self.label) from exc
        if not reply.choices:
            raise AIError("A IA não devolveu resposta. Tente de novo ou troque de modelo.")
        choice, usage = reply.choices[0], reply.usage
        if choice.finish_reason == "length":
            raise AIError("A resposta ficou longa demais e foi cortada. Tente de novo ou troque de modelo.")
        if not choice.message.content:
            raise AIError("O modelo recusou a análise. Tente de novo ou troque de modelo.")
        cost = getattr(usage, "cost", None)  # o OpenRouter informa o valor cobrado
        return Answer(
            parse_json(choice.message.content), reply.model or model,
            usage.prompt_tokens if usage else 0, usage.completion_tokens if usage else 0,
            float(cost) if isinstance(cost, (int, float)) else None,
        )  # fmt: skip


def connect(provider_id: str, key: str, base_url: str | None = None):
    provider = PROVIDERS[provider_id]
    kind = AnthropicClient if provider_id == "anthropic" else OpenAIClient
    return kind(provider, key, base_url)
