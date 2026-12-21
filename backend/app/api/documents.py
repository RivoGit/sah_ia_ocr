import urllib.parse
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from app.api.common import doc_out, issues_out, template_out
from app.core.ratelimit import UPLOAD_PER_USER, enforce
from app.i18n import tr
from app.api.deps import Ctx, get_ctx, writable
from app.core.config import settings
from app.models import CreditHold, Document, Extraction, Job, Template, now_utc
from app.services import audit, credits, storage
from app.services.ocr import document_reader as reader
from app.services.ocr.pipeline import has_table
from app.services.ocr.validator import validate

router = APIRouter(prefix="/documents", tags=["documents"], dependencies=[Depends(writable)])


def _get_doc(ctx: Ctx, doc_id: uuid.UUID) -> Document:
    doc = ctx.db.scalar(select(Document).where(Document.id == doc_id, Document.workspace_id == ctx.workspace_id))
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
    return doc


def _get_template(ctx: Ctx, template_id: uuid.UUID | None) -> Template | None:
    if template_id is None:
        return None
    tpl = ctx.db.scalar(
        select(Template).where(
            Template.id == template_id,
            or_(Template.workspace_id.is_(None), Template.workspace_id == ctx.workspace_id),
        )
    )
    if tpl is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Modèle introuvable")
    return tpl


def _enqueue(ctx: Ctx, doc: Document, tpl: Template | None) -> None:
    """Estime, réserve les crédits et met en file d'attente (ou marque crédits insuffisants)."""
    table = has_table(tpl.fields) if tpl else True  # mode auto : estimation prudente
    doc.credits_estimated = credits.estimate_credits(doc.page_count, doc.native_pages, table, doc.mode)
    if credits.reserve(ctx.db, ctx.account_id, doc.id, doc.credits_estimated):
        doc.status, doc.error = "queued", None
        ctx.db.add(Job(workspace_id=ctx.workspace_id, document_id=doc.id))
    else:
        doc.status = "insufficient_credits"
        doc.error = f"{doc.credits_estimated} crédits nécessaires"


def _parse_template_id(value: str | None) -> uuid.UUID | None:
    if not value or value == "auto":
        return None
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Modèle invalide") from exc


@router.post("")
def upload(
    files: list[UploadFile] = File(...),
    template_id: str | None = Form(default="auto"),
    mode: Literal["fast", "accurate"] = Form(default="fast"),
    ctx: Ctx = Depends(get_ctx),
) -> dict:
    enforce(f"upload:{ctx.user.id}", UPLOAD_PER_USER)
    ctx.require_verified_email()
    if mode == "accurate":
        ctx.require_feature("accurate_mode", "Le mode Précis est disponible à partir du plan Pro")
    tpl = _get_template(ctx, _parse_template_id(template_id))
    if len(files) > 50:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "50 fichiers maximum par envoi")
    batch_id = uuid.uuid4() if len(files) > 1 else None
    created, rejected = [], []
    for up in files:
        limit = settings.max_upload_mb * 1024 * 1024
        content = up.file.read(limit + 1)  # jamais plus que la taille autorisée en mémoire
        mime = storage.guess_mime(up.filename or "", up.content_type, content)
        if mime is None:
            rejected.append({"filename": up.filename, "reason": tr("Format non pris en charge (PDF, JPG, PNG, TIFF, WEBP)")})
            continue
        if len(content) > limit:
            rejected.append({"filename": up.filename, "reason": tr(f"Fichier trop volumineux (> {settings.max_upload_mb} Mo)")})
            continue
        rel = storage.save_file(ctx.workspace_id, content, mime)
        try:
            analysis = reader.analyze(storage.Blob(content, storage.Path(rel).suffix.lower()))
        except Exception:
            storage.delete_file(rel)
            rejected.append({"filename": up.filename, "reason": tr("Fichier illisible ou corrompu")})
            continue
        doc = Document(
            workspace_id=ctx.workspace_id, uploaded_by=ctx.user.id, batch_id=batch_id,
            filename=storage.safe_name(up.filename or "document"), mime_type=mime, size_bytes=len(content),
            storage_path=rel, page_count=analysis.page_count, native_pages=analysis.native_pages,
            template_id=tpl.id if tpl else None, auto_template=tpl is None, mode=mode,
        )
        ctx.db.add(doc)
        ctx.db.flush()
        _enqueue(ctx, doc, tpl)
        ctx.db.commit()
        created.append(doc_out(doc, tpl))
    return {"documents": created, "rejected": rejected, "credits": credits.balances(ctx.db, ctx.account_id)}


@router.get("")
def list_documents(
    status_filter: str | None = None,
    q: str | None = None,
    template_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
    ctx: Ctx = Depends(get_ctx),
) -> dict:
    stmt = select(Document, Template).outerjoin(Template, Template.id == Document.template_id).where(
        Document.workspace_id == ctx.workspace_id)
    if status_filter:
        stmt = stmt.where(Document.status.in_(status_filter.split(",")))
    if q:
        stmt = stmt.where(Document.filename.ilike(f"%{q}%"))
    if template_id:
        stmt = stmt.where(Document.template_id == template_id)
    total = ctx.db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = ctx.db.execute(stmt.order_by(Document.created_at.desc()).limit(min(limit, 200)).offset(offset)).all()
    issues = dict(ctx.db.execute(
        select(Extraction.document_id, func.jsonb_array_length(Extraction.issues))
        .where(Extraction.document_id.in_([d.id for d, _ in rows]))
    ).all()) if rows else {}
    return {"total": total, "items": [doc_out(d, t, issues.get(d.id)) for d, t in rows]}


@router.get("/{doc_id}")
def get_document(doc_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)) -> dict:
    doc = _get_doc(ctx, doc_id)
    tpl = ctx.db.get(Template, doc.template_id) if doc.template_id else None
    ext = ctx.db.scalar(select(Extraction).where(Extraction.document_id == doc.id))
    return {
        "document": doc_out(doc, tpl, len(ext.issues) if ext else None),
        "template": template_out(tpl) if tpl else None,
        "extraction": {
            "id": str(ext.id), "data": ext.data, "issues": issues_out(ext, tpl), "status": ext.status,
            "reviewed_at": ext.reviewed_at.isoformat() if ext.reviewed_at else None,
        } if ext else None,
    }


@router.get("/{doc_id}/file")
def get_file(doc_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)) -> Response:
    doc = _get_doc(ctx, doc_id)
    quoted = urllib.parse.quote(doc.filename)
    return Response(storage.read_bytes(doc.storage_path), media_type=doc.mime_type,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quoted}"})


@router.get("/{doc_id}/pages/{index}")
def get_page(doc_id: uuid.UUID, index: int, ctx: Ctx = Depends(get_ctx)) -> Response:
    doc = _get_doc(ctx, doc_id)
    if index < 0 or index >= max(doc.page_count, 1):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Page introuvable")
    png = reader.render_page_png(storage.load(doc.storage_path), index, zoom=1.6)
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{doc_id}/locate")
def locate(doc_id: uuid.UUID, q: str, ctx: Ctx = Depends(get_ctx)) -> dict:
    doc = _get_doc(ctx, doc_id)
    return {"hits": reader.locate(storage.load(doc.storage_path), q)}


class ReprocessIn(BaseModel):
    template_id: str | None = None
    mode: Literal["fast", "accurate"] | None = None


@router.post("/{doc_id}/reprocess")
def reprocess(doc_id: uuid.UUID, body: ReprocessIn, ctx: Ctx = Depends(get_ctx)) -> dict:
    ctx.require_verified_email()
    doc = _get_doc(ctx, doc_id)
    if doc.status in ("queued", "processing"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce document est déjà en cours de traitement")
    if body.mode:
        if body.mode == "accurate":
            ctx.require_feature("accurate_mode", "Le mode Précis est disponible à partir du plan Pro")
        doc.mode = body.mode
    tpl: Template | None
    if body.template_id is not None:
        tpl = _get_template(ctx, _parse_template_id(body.template_id))
        doc.template_id, doc.auto_template = (tpl.id if tpl else None), tpl is None
    else:
        tpl = None if doc.auto_template else _get_template(ctx, doc.template_id)
    _enqueue(ctx, doc, tpl)
    ctx.db.commit()
    return doc_out(doc, tpl)


@router.delete("/{doc_id}")
def delete_document(doc_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)) -> dict:
    doc = _get_doc(ctx, doc_id)
    if doc.status == "processing":
        raise HTTPException(status.HTTP_409_CONFLICT, "Impossible de supprimer un document en cours de traitement")
    active_hold = ctx.db.scalar(select(CreditHold).where(CreditHold.document_id == doc.id, CreditHold.status == "active"))
    if active_hold:
        credits.release(ctx.db, ctx.account_id, doc.id)
    path, name = doc.storage_path, doc.filename
    ctx.db.delete(doc)
    ctx.db.commit()
    storage.delete_file(path)
    audit.record("document.delete", actor=ctx.user, workspace_id=ctx.workspace_id, target_type="document",
                 target_id=doc_id, details={"filename": name})
    return {"ok": True}


class ExtractionUpdate(BaseModel):
    data: dict


def _row_pages(row: dict, page_count: int) -> dict:
    """Conserve le rattachement aux pages (`_pages`) d'une ligne modifiée dans l'écran de vérification."""
    pages = row.get("_pages")
    if isinstance(pages, list):
        valid = sorted({int(p) for p in pages if isinstance(p, (int, float)) and 0 <= int(p) < max(page_count, 1)})
        if valid:
            out = {"_pages": valid}
            end = row.get("_end_page")
            if isinstance(end, (int, float)) and 0 <= int(end) < max(page_count, 1):
                out["_end_page"] = int(end)
            return out
    return {}


@router.put("/{doc_id}/extraction")
def update_extraction(doc_id: uuid.UUID, body: ExtractionUpdate, ctx: Ctx = Depends(get_ctx)) -> dict:
    doc = _get_doc(ctx, doc_id)
    ext = ctx.db.scalar(select(Extraction).where(Extraction.document_id == doc.id))
    tpl = ctx.db.get(Template, ext.template_id) if ext and ext.template_id else None
    if ext is None or tpl is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucune extraction pour ce document")
    new_data = dict(ext.data)
    for fdef in tpl.fields:
        key = fdef["key"]
        if key not in body.data:
            continue
        incoming = body.data[key]
        old = new_data.get(key) or {}
        if fdef.get("type") == "table":
            rows = incoming.get("value") if isinstance(incoming, dict) else incoming
            if not isinstance(rows, list):
                continue
            cols = [c["key"] for c in fdef.get("columns") or []]
            clean = [{**{c: (None if r.get(c) in ("", None) else str(r.get(c))) for c in cols},
                      "_confidence": float(r.get("_confidence") or 1),
                      **_row_pages(r, doc.page_count)} for r in rows if isinstance(r, dict)]
            if clean != old.get("value"):
                new_data[key] = {"value": clean, "confidence": 1.0, "corrected": True}
        else:
            value = incoming.get("value") if isinstance(incoming, dict) else incoming
            value = None if value in ("", None) else str(value)
            if value != old.get("value"):
                new_data[key] = {"value": value, "confidence": 1.0, "corrected": True}
    ext.data = new_data
    ext.issues = validate(new_data, tpl.fields, tpl.checks)
    if ext.status == "validated":
        ext.status, doc.status = "review", "review"
    ctx.db.commit()
    return {"data": ext.data, "issues": issues_out(ext, tpl), "status": ext.status}


@router.post("/{doc_id}/validate")
def validate_document(doc_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)) -> dict:
    doc = _get_doc(ctx, doc_id)
    ext = ctx.db.scalar(select(Extraction).where(Extraction.document_id == doc.id))
    if ext is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucune extraction pour ce document")
    ext.status, ext.reviewed_by, ext.reviewed_at = "validated", ctx.user.id, now_utc()
    doc.status = "validated"
    ctx.db.commit()
    return doc_out(doc)


@router.post("/{doc_id}/unvalidate")
def unvalidate_document(doc_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)) -> dict:
    doc = _get_doc(ctx, doc_id)
    ext = ctx.db.scalar(select(Extraction).where(Extraction.document_id == doc.id))
    if ext:
        ext.status = "review"
    doc.status = "review"
    ctx.db.commit()
    return doc_out(doc)
