"""OCR Assistant : chat qui conçoit des modèles d'extraction (plans Pro et plus, débité en crédits).

La conversation n'est pas enregistrée : l'interface la garde dans l'onglet et renvoie les derniers échanges.
"""
import logging
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field, ValidationError

from app.api.deps import Ctx, get_ctx, writable
from app.api.templates import TemplateIn, _clean_fields
from app.core.ratelimit import ASSISTANT_PER_USER, enforce
from app.i18n import get_lang
from app.models import LlmUsage
from app.services import credits
from app.services.assistant import chat, links, sources
from app.services.ocr.llm import UsageTracker

router = APIRouter(prefix="/assistant", tags=["assistant"], dependencies=[Depends(writable)])
log = logging.getLogger("sahia.assistant")

FEATURE = "chatbot"
UPGRADE_MSG = "OCR Assistant est disponible à partir du plan Pro"
FAILED_MSG = "OCR Assistant n'a pas pu répondre. Aucun crédit n'a été débité, réessayez dans un instant"


class PastMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(default="", max_length=6000)
    notes: str = Field(default="", max_length=6000)


class ChatIn(BaseModel):
    message: str = Field(default="", max_length=4000)
    history: list[PastMessage] = Field(default_factory=list, max_length=chat.MAX_HISTORY)
    draft: TemplateIn | None = None


def clean_draft(raw: dict | None) -> dict | None:
    """Modèle proposé par l'IA, ramené aux limites acceptées à l'enregistrement. None s'il est inutilisable."""
    if not raw:
        return None
    fields = []
    for f in raw.get("fields") or []:
        label = (f.get("label") or "").strip()[:80]
        if not label:
            continue
        cols = [{"key": c.get("key") or None, "label": c["label"].strip()[:80], "type": c["type"],
                 "description": (c.get("description") or "").strip()[:300]}
                for c in f.get("columns") or [] if (c.get("label") or "").strip()]
        if f["type"] == "table" and not cols:
            continue
        fields.append({"key": f.get("key") or None, "label": label, "type": f["type"],
                       "description": (f.get("description") or "").strip()[:300],
                       "required": bool(f.get("required")) and f["type"] != "table",
                       "columns": cols if f["type"] == "table" else None})
    name = (raw.get("name") or "").strip()[:120]
    if not fields or len(name) < 2:
        return None
    body = TemplateIn(name=name, description=(raw.get("description") or "").strip()[:500],
                      instructions=(raw.get("instructions") or "").strip()[:4000], fields=fields[:80])
    return {"name": body.name, "description": body.description, "instructions": body.instructions,
            "fields": _clean_fields(body.fields)}


@router.get("")
def info(ctx: Ctx = Depends(get_ctx)) -> dict:
    return {"enabled": bool((ctx.plan().features or {}).get(FEATURE)),
            "credits_message": credits.CREDITS_ASSISTANT_MESSAGE, "credits_source": credits.CREDITS_ASSISTANT_SOURCE,
            "max_files": sources.MAX_FILES, "max_links": sources.MAX_LINKS, "max_file_mb": sources.MAX_FILE_MB}


def _read_files(files: list[UploadFile]) -> list[sources.Source]:
    limit = sources.MAX_FILE_MB * 1024 * 1024
    out = []
    for up in files:
        content = up.file.read(limit + 1)
        if len(content) > limit:
            raise sources.SourceError(f"Fichier trop volumineux (> {sources.MAX_FILE_MB} Mo)")
        out.append(sources.read(up.filename or "document", content, up.content_type or ""))
    return out


@router.post("/chat")
def send(payload: str = Form(max_length=200_000), files: list[UploadFile] = File(default=[]),
         ctx: Ctx = Depends(get_ctx)) -> dict:
    ctx.require_feature(FEATURE, UPGRADE_MSG)
    ctx.require_verified_email()
    try:
        body = ChatIn.model_validate_json(payload)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Message trop long ou invalide") from exc
    message = body.message.strip()
    if not message and not files:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Écrivez un message ou joignez un fichier")
    urls = links.find_urls(message)
    if len(files) > sources.MAX_FILES or len(urls) > sources.MAX_LINKS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"{sources.MAX_FILES} fichiers et {sources.MAX_LINKS} liens maximum par message")
    enforce(f"assistant:{ctx.user.id}", ASSISTANT_PER_USER)

    # crédits réservés avant tout traitement, débités seulement si une réponse est rendue
    cost, message_id = credits.assistant_credits(len(files) + len(urls)), uuid.uuid4()
    if not credits.reserve(ctx.db, ctx.account_id, message_id, cost):
        ctx.db.rollback()
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, f"Crédits insuffisants : {cost} crédits nécessaires")
    ctx.db.commit()  # rend la connexion pendant la lecture des liens et l'appel à l'IA

    tracker, charged = UsageTracker(), False
    try:
        read = _read_files(files) + [sources.read_link(u) for u in urls]
        answer = chat.ask(message, read, [m.model_dump() for m in body.history],
                          body.draft.model_dump(exclude={"icon"}) if body.draft else None, get_lang(), tracker)
        draft = clean_draft(answer.get("template")) if answer.get("action") != "none" else None
        if answer.get("action") != "none" and draft is None:
            raise ValueError("modèle proposé inutilisable")
        credits.settle(ctx.db, ctx.account_id, message_id, cost, "OCR Assistant",
                       workspace_id=ctx.workspace_id, user_id=ctx.user.id)
        charged = True
    except sources.SourceError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    except Exception as exc:
        log.exception("OCR Assistant : échec de la réponse")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, FAILED_MSG) from exc
    finally:
        if not charged:
            ctx.db.rollback()
            credits.release(ctx.db, ctx.account_id, message_id)
        for u in tracker.items:  # coût réel, même en cas d'échec
            ctx.db.add(LlmUsage(workspace_id=ctx.workspace_id, model=u.model, purpose=u.purpose,
                                prompt_tokens=u.prompt_tokens, completion_tokens=u.completion_tokens, cost_usd=u.cost_usd))
        ctx.db.commit()

    return {
        "reply": (answer.get("reply") or "").strip()[:6000],
        "action": "none" if draft is None else answer["action"] if body.draft else "new",
        "draft": draft,
        "suggestions": [s.strip()[:80] for s in answer.get("suggestions") or [] if s.strip()][:3],
        "notes": (answer.get("notes") or "")[:6000],
        "sources": [{"name": s.name, "kind": s.kind} for s in read],
        "credits_charged": cost,
        "credits": credits.balances(ctx.db, ctx.account_id),
    }
