from typing import Literal

from app.i18n import localize_plan_dict, tr
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import AccountCtx, get_owner_ctx
from app.core.config import settings
from app.core.database import system_session
from app.models import CreditLedger, Payment, Plan, User, Workspace
from app.seed import PACKS
from app.services import audit, billing, credits

router = APIRouter(prefix="/billing", tags=["billing"])


def plan_out(p: Plan) -> dict:
    return localize_plan_dict({"code": p.code, "name": p.name, "description": p.description,
            "price_monthly_cents": p.price_monthly_cents, "price_yearly_cents": p.price_yearly_cents,
            "monthly_credits": p.monthly_credits, "seats": p.seats, "features": p.features})


@router.get("/plans")
def plans() -> dict:
    db = system_session()
    try:
        rows = db.scalars(select(Plan).where(Plan.is_public).order_by(Plan.sort_order)).all()
        return {"currency": settings.currency, "plans": [plan_out(p) for p in rows], "packs": PACKS,
                "simulated": settings.billing_simulated,
                "credit_rules": {"native_page": credits.CREDITS_NATIVE_PAGE, "scanned_page": credits.CREDITS_SCANNED_PAGE,
                                 "table_per_page": credits.CREDITS_TABLE_PER_PAGE,
                                 "accurate_multiplier": credits.ACCURATE_MULTIPLIER,
                                 "assistant_message": credits.CREDITS_ASSISTANT_MESSAGE,
                                 "assistant_source": credits.CREDITS_ASSISTANT_SOURCE}}
    finally:
        db.close()


@router.get("/summary")
def summary(ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    sub = billing.ensure_subscription(ctx.db, ctx.account_id)
    ctx.db.commit()
    plan = ctx.db.get(Plan, sub.plan_code)
    ledger = ctx.db.execute(
        select(CreditLedger, Workspace.name, User.full_name, User.email)
        .outerjoin(Workspace, Workspace.id == CreditLedger.workspace_id).outerjoin(User, User.id == CreditLedger.user_id)
        .where(CreditLedger.account_id == ctx.account_id).order_by(CreditLedger.created_at.desc()).limit(100)).all()
    payments = ctx.db.scalars(select(Payment).where(Payment.account_id == ctx.account_id)
                              .order_by(Payment.created_at.desc()).limit(50)).all()
    return {
        "subscription": {"plan_code": sub.plan_code, "interval": sub.interval, "status": sub.status,
                         "provider": sub.provider, "cancel_at_period_end": sub.cancel_at_period_end,
                         "credits_renew_at": sub.credits_renew_at.isoformat() if sub.credits_renew_at else None,
                         "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None},
        "plan": plan_out(plan),
        "credits": credits.balances(ctx.db, ctx.account_id),
        "ledger": [{"id": e.id, "amount": e.amount, "bucket": e.bucket, "kind": e.kind, "description": tr(e.description),
                    "organization": org, "user": name or email, "created_at": e.created_at.isoformat()}
                   for e, org, name, email in ledger],
        "payments": [{"id": str(p.id), "provider": p.provider, "kind": p.kind, "description": tr(p.description),
                      "amount_cents": p.amount_cents, "currency": p.currency, "credits": p.credits,
                      "status": p.status, "created_at": p.created_at.isoformat()} for p in payments],
        "simulated": settings.billing_simulated,
    }


class CheckoutIn(BaseModel):
    kind: Literal["plan", "pack"]
    code: str
    interval: Literal["month", "year"] = "month"


@router.post("/checkout")
def checkout(body: CheckoutIn, ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    try:
        result = billing.checkout(ctx.db, ctx.account_id, ctx.user, body.kind, body.code, body.interval)
        audit.record("billing.checkout", actor=ctx.user, target_type=body.kind,
                     target_id=body.code, details={"interval": body.interval, "simulated": bool(result.get("simulated"))})
        return result
    except billing.BillingError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.post("/portal")
def portal(ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    try:
        return billing.portal(ctx.db, ctx.account_id)
    except billing.BillingError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.post("/cancel")
def cancel(ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    try:
        billing.cancel_simulated(ctx.db, ctx.account_id)
        ctx.db.commit()
        return {"ok": True}
    except billing.BillingError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.post("/webhook/stripe", include_in_schema=False)
async def stripe_webhook(request: Request, stripe_signature: str = Header(default="")) -> dict:
    payload = await request.body()
    db = system_session()
    try:
        event = billing.handle_stripe_event(db, payload, stripe_signature)
        return {"received": event}
    except Exception as exc:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Webhook refusé : {exc}") from exc
    finally:
        db.close()
