"""Client OpenAI : appels en Structured Outputs (schéma JSON strict) + suivi des tokens et du coût."""
import json
from dataclasses import dataclass, field

from openai import OpenAI

from app.core.config import settings


class LlmError(Exception):
    pass


class LlmTruncated(LlmError):
    """La réponse a atteint la limite de tokens : il faut découper davantage."""


@dataclass
class Usage:
    model: str
    purpose: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0


@dataclass
class UsageTracker:
    items: list[Usage] = field(default_factory=list)


_client: OpenAI | None = None


def client() -> OpenAI:
    global _client
    if not settings.openai_api_key:
        raise LlmError("Clé OpenAI manquante : renseignez OPENAI_API_KEY dans backend/.env")
    if _client is None:
        _client = OpenAI(api_key=settings.openai_api_key, timeout=settings.openai_timeout_s, max_retries=3)
    return _client


def model_for(mode: str) -> tuple[str, float, float]:
    if mode == "accurate":
        return settings.openai_model_accurate, settings.openai_price_accurate_in, settings.openai_price_accurate_out
    return settings.openai_model_fast, settings.openai_price_fast_in, settings.openai_price_fast_out


def call_json(
    *,
    mode: str,
    purpose: str,
    system: str,
    user_content: list[dict],
    schema: dict,
    schema_name: str,
    tracker: UsageTracker,
    max_tokens: int = 16000,
    history: list[dict] | None = None,
    timeout: float | None = None,
) -> dict:
    model, price_in, price_out = model_for(mode)
    api = client()
    if timeout:  # échange en direct (OCR Assistant) : réponse rapide ou échec, pas de longues relances
        api = api.with_options(timeout=timeout, max_retries=1)
    resp = api.chat.completions.create(
        model=model,
        temperature=0,
        max_completion_tokens=max_tokens,
        store=False,  # RGPD : pas de conservation de la requête dans le tableau de bord OpenAI (stored completions)
        messages=[{"role": "system", "content": system}, *(history or []), {"role": "user", "content": user_content}],
        response_format={"type": "json_schema", "json_schema": {"name": schema_name, "strict": True, "schema": schema}},
    )
    usage = resp.usage
    pt = usage.prompt_tokens if usage else 0
    ct = usage.completion_tokens if usage else 0
    tracker.items.append(
        Usage(model=model, purpose=purpose, prompt_tokens=pt, completion_tokens=ct,
              cost_usd=(pt * price_in + ct * price_out) / 1_000_000)
    )
    choice = resp.choices[0]
    if choice.finish_reason == "length":
        raise LlmTruncated("Réponse tronquée")
    if getattr(choice.message, "refusal", None):
        raise LlmError(f"Le modèle a refusé : {choice.message.refusal}")
    try:
        return json.loads(choice.message.content or "{}")
    except json.JSONDecodeError as exc:
        raise LlmError(f"JSON invalide renvoyé par le modèle : {(choice.message.content or '')[:300]}") from exc
