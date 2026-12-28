from datetime import timedelta

from app.i18n import tr
from fastapi import APIRouter, Depends
from sqlalchemy import cast, func, select
from sqlalchemy.types import Date

from app.api.common import doc_out
from app.api.deps import Ctx, get_ctx
from app.models import CreditLedger, Document, Extraction, Template, now_utc
from app.services import credits

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(ctx: Ctx = Depends(get_ctx)) -> dict:
    db, ws = ctx.db, ctx.workspace_id
    since = now_utc() - timedelta(days=30)

    by_status = dict(db.execute(select(Document.status, func.count()).where(Document.workspace_id == ws)
                                .group_by(Document.status)).all())
    month = db.execute(
        select(func.count(), func.coalesce(func.sum(Document.page_count), 0))
        .where(Document.workspace_id == ws, Document.created_at >= since)
    ).one()

    usage_rows = db.execute(
        select(cast(CreditLedger.created_at, Date), func.sum(-CreditLedger.amount))
        .where(CreditLedger.workspace_id == ws, CreditLedger.kind == "usage", CreditLedger.created_at >= since)
        .group_by(cast(CreditLedger.created_at, Date))
    ).all()
    usage_map = {d.isoformat(): int(v) for d, v in usage_rows}
    today = now_utc().date()
    usage = [{"date": (today - timedelta(days=i)).isoformat(),
              "credits": usage_map.get((today - timedelta(days=i)).isoformat(), 0)} for i in range(29, -1, -1)]

    by_template = [{"name": tr(n) if system else n, "count": c} for n, system, c in db.execute(
        select(Template.name, Template.workspace_id.is_(None), func.count(Document.id)).join(Template, Template.id == Document.template_id)
        .where(Document.workspace_id == ws).group_by(Template.name, Template.workspace_id).order_by(func.count(Document.id).desc()).limit(8)
    ).all()]

    ext = db.execute(
        select(func.count(), func.count().filter(func.jsonb_array_length(Extraction.issues) > 0))
        .where(Extraction.workspace_id == ws)
    ).one()

    avg_seconds = db.scalar(
        select(func.avg(func.extract("epoch", Document.processed_at - Document.created_at)))
        .where(Document.workspace_id == ws, Document.processed_at.is_not(None), Document.created_at >= since)
    )

    recent = db.execute(
        select(Document, Template).outerjoin(Template, Template.id == Document.template_id)
        .where(Document.workspace_id == ws).order_by(Document.created_at.desc()).limit(6)
    ).all()

    return {
        "credits": credits.balances(db, ctx.account_id),
        "plan": tr(ctx.plan().name),
        "monthly_credits": ctx.plan().monthly_credits,
        "documents_total": sum(by_status.values()),
        "documents_30d": month[0],
        "pages_30d": int(month[1]),
        "by_status": by_status,
        "to_review": by_status.get("review", 0),
        "credits_used_30d": sum(u["credits"] for u in usage),
        "usage": usage,
        "by_template": by_template,
        "extractions": ext[0],
        "with_issues": ext[1],
        "avg_processing_seconds": round(float(avg_seconds), 1) if avg_seconds else None,
        "recent": [doc_out(d, t) for d, t in recent],
    }
