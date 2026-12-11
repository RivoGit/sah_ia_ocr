import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import or_, select

from app.api.common import doc_out, issues_out, template_name, template_out
from app.i18n import localize_fields
from app.api.deps import Ctx, get_ctx
from app.models import Document, Extraction, Template
from app.services import audit, exports
from app.services.templates_util import slug_filename

router = APIRouter(tags=["data"])


def _template(ctx: Ctx, template_id: uuid.UUID) -> Template:
    tpl = ctx.db.scalar(select(Template).where(
        Template.id == template_id, or_(Template.workspace_id.is_(None), Template.workspace_id == ctx.workspace_id)))
    if tpl is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Modèle introuvable")
    return tpl


def _items(ctx: Ctx, tpl: Template, statuses: str | None, document_ids: str | None) -> list[dict]:
    stmt = (select(Document, Extraction).join(Extraction, Extraction.document_id == Document.id)
            .where(Document.workspace_id == ctx.workspace_id, Extraction.template_id == tpl.id))
    if statuses:
        stmt = stmt.where(Document.status.in_(statuses.split(",")))
    if document_ids:
        try:
            ids = [uuid.UUID(x) for x in document_ids.split(",") if x]
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Identifiants invalides") from exc
        stmt = stmt.where(Document.id.in_(ids))
    rows = ctx.db.execute(stmt.order_by(Document.created_at.desc())).all()
    return [{"document": doc_out(d, issues=len(e.issues or [])), "data": e.data, "issues": issues_out(e, tpl)} for d, e in rows]


@router.get("/data")
def get_data(template_id: uuid.UUID, statuses: str | None = None, ctx: Ctx = Depends(get_ctx)) -> dict:
    tpl = _template(ctx, template_id)
    return {"template": template_out(tpl), "items": _items(ctx, tpl, statuses, None)}


@router.get("/data/templates")
def templates_with_data(ctx: Ctx = Depends(get_ctx)) -> list[dict]:
    """Modèles ayant au moins une extraction, avec leur nombre de documents."""
    from sqlalchemy import func

    rows = ctx.db.execute(
        select(Template, func.count(Extraction.id))
        .join(Extraction, Extraction.template_id == Template.id)
        .where(Extraction.workspace_id == ctx.workspace_id)
        .group_by(Template.id).order_by(func.count(Extraction.id).desc())
    ).all()
    return [{"id": str(t.id), "name": template_name(t), "icon": t.icon, "count": n} for t, n in rows]


@router.get("/exports")
def export(
    template_id: uuid.UUID,
    format: Literal["csv", "xlsx", "json"] = "xlsx",
    statuses: str | None = Query(default=None),
    document_ids: str | None = Query(default=None),
    ctx: Ctx = Depends(get_ctx),
) -> Response:
    tpl = _template(ctx, template_id)
    items = _items(ctx, tpl, statuses, document_ids)
    # en-têtes dans la langue de la requête (modèles système traduits)
    tdict = {"name": template_name(tpl), "fields": localize_fields(tpl.fields) if tpl.workspace_id is None else tpl.fields}
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    name = f"sahia-ocr_{slug_filename(tdict['name'])}_{stamp}.{format}"
    if format == "csv":
        body, mime = exports.to_csv(tdict, items), "text/csv; charset=utf-8"
    elif format == "json":
        body, mime = exports.to_json(tdict, items), "application/json"
    else:
        body = exports.to_xlsx(tdict, items)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    audit.record("data.export", actor=ctx.user, workspace_id=ctx.workspace_id, target_type="template", target_id=tpl.id,
                 details={"template": tpl.name, "format": format, "documents": len(items)})
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})
