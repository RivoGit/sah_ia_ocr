"""Client OpenAI : appels en Structured Outputs (schéma JSON strict) + suivi des tokens et du coût."""
import base64
import json
import re
from dataclasses import dataclass, field

import openai
import pymupdf
from openai import OpenAI

from app.core.config import settings
from app.services import ai_models

MAX_TOKENS = 16000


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


# modèles proposés dans l'administration : ceux qui lisent du texte et des images (ni voix, ni création d'image, ni versions datées)
_CHAT = re.compile(r"(gpt-\d|o\d|chatgpt-)")
_OTHER = re.compile(r"audio|realtime|transcribe|tts|search|codex|image|live|instruct|healthcare|-pro|\d{4}-\d{2}-\d{2}$")


def available_models() -> list[str]:
    """Modèles accessibles avec la clé OpenAI de l'application."""
    ids = (m.id for m in client().with_options(timeout=20, max_retries=1).models.list())
    return sorted(i for i in ids if _CHAT.match(i) and not _OTHER.search(i))


def _test_image(code: str) -> str:
    with pymupdf.open() as doc:
        page = doc.new_page(width=300, height=90)
        page.insert_text((30, 58), f"TOTAL {code}", fontsize=36)
        png = page.get_pixmap(dpi=110).tobytes("png")
    return "data:image/png;base64," + base64.b64encode(png).decode()


def probe(model: str) -> bool:
    """Essai réel d'un modèle dans les conditions de l'application : lire une image et répondre selon un schéma strict.

    Renvoie True si le modèle accepte temperature=0, False s'il impose la sienne. LlmError si le modèle ne convient pas.
    """
    code = "4827"
    schema = {"type": "object", "properties": {"total": {"type": "string"}}, "required": ["total"], "additionalProperties": False}
    content = [{"type": "text", "text": "Recopie le nombre écrit sur l'image, en chiffres uniquement."},
               {"type": "image_url", "image_url": {"url": _test_image(code), "detail": "high"}}]
    api = client().with_options(timeout=45, max_retries=1)
    for fixed in (True, False):
        try:
            resp = api.chat.completions.create(
                model=model, max_completion_tokens=MAX_TOKENS, store=False, messages=[{"role": "user", "content": content}],
                response_format={"type": "json_schema", "json_schema": {"name": "test", "strict": True, "schema": schema}},
                **({"temperature": 0} if fixed else {}))
        except openai.BadRequestError as exc:
            if fixed and exc.param == "temperature":
                continue
            raise LlmError(f"Le modèle « {model} » ne convient pas : il ne sait pas lire un document et rendre un résultat structuré") from exc
        except openai.NotFoundError as exc:
            raise LlmError(f"Le modèle « {model} » n'existe pas ou n'est pas utilisable avec votre clé OpenAI") from exc
        except (openai.AuthenticationError, openai.PermissionDeniedError) as exc:
            raise LlmError(f"Votre clé OpenAI ne donne pas accès au modèle « {model} »") from exc
        except openai.OpenAIError as exc:  # quota atteint, panne, délai dépassé
            raise LlmError(f"OpenAI n'a pas répondu au test du modèle « {model} » : réessayez dans un instant") from exc
        if code in re.sub(r"\D", "", resp.choices[0].message.content or ""):
            return fixed
        raise LlmError(f"Le modèle « {model} » n'a pas su lire l'image de test")
    raise AssertionError("inaccessible")


def call_json(
    *,
    mode: str,
    purpose: str,
    system: str,
    user_content: list[dict],
    schema: dict,
    schema_name: str,
    tracker: UsageTracker,
    max_tokens: int = MAX_TOKENS,
    history: list[dict] | None = None,
    timeout: float | None = None,
) -> dict:
    chosen = ai_models.choice(mode)
    api = client()
    if timeout:  # échange en direct (OCR Assistant) : réponse rapide ou échec, pas de longues relances
        api = api.with_options(timeout=timeout, max_retries=1)
    resp = api.chat.completions.create(
        model=chosen.model,
        **({"temperature": 0} if chosen.temperature else {}),
        max_completion_tokens=max_tokens,
        store=False,  # RGPD : pas de conservation de la requête dans le tableau de bord OpenAI (stored completions)
        messages=[{"role": "system", "content": system}, *(history or []), {"role": "user", "content": user_content}],
        response_format={"type": "json_schema", "json_schema": {"name": schema_name, "strict": True, "schema": schema}},
    )
    usage = resp.usage
    pt = usage.prompt_tokens if usage else 0
    ct = usage.completion_tokens if usage else 0
    tracker.items.append(
        Usage(model=chosen.model, purpose=purpose, prompt_tokens=pt, completion_tokens=ct,
              cost_usd=(pt * chosen.price_in + ct * chosen.price_out) / 1_000_000)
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
