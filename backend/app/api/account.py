"""Données personnelles du compte (RGPD) : durée de conservation, export, suppression."""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import AccountCtx, get_account_ctx
from app.core.ratelimit import enforce
from app.core.security import verify_password
from app.models import Subscription, User
from app.services import audit, gdpr, organizations

router = APIRouter(prefix="/account", tags=["account"])
EXPORT_PER_USER = (3, 60 * 60)
DELETE_PER_USER = (5, 15 * 60)


@router.get("/retention")
def retention(ctx: AccountCtx = Depends(get_account_ctx)) -> dict:
    plan = ctx.plan()
    return {"plan": plan.code, "history_days": (plan.features or {}).get("history_days")}


@router.get("/export")
def export_data(ctx: AccountCtx = Depends(get_account_ctx)) -> StreamingResponse:
    enforce(f"export-account:{ctx.user.id}", EXPORT_PER_USER)
    audit.record("account.export", actor=ctx.user, target_type="user", target_id=ctx.user.id)
    name = f"sahia-ocr_mes-donnees_{datetime.now(UTC):%Y%m%d-%H%M}.zip"
    return StreamingResponse(gdpr.export_archive(ctx.db, ctx.user, ctx.member), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


class DeleteIn(BaseModel):
    password: str = Field(max_length=128)
    confirm: str = Field(max_length=40)


@router.post("/delete")
def delete_account(body: DeleteIn, response: Response, ctx: AccountCtx = Depends(get_account_ctx)) -> dict:
    enforce(f"delete-account:{ctx.user.id}", DELETE_PER_USER)
    if body.confirm.strip().upper() not in ("SUPPRIMER", "DELETE"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tapez SUPPRIMER pour confirmer")
    if not verify_password(body.password, ctx.user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe actuel incorrect")
    if ctx.user.is_superadmin:
        admins = ctx.db.scalar(select(func.count()).select_from(User).where(User.is_superadmin, User.is_active))
        if admins <= 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Dernier super-administrateur : nommez-en un autre avant de supprimer ce compte")
    email = ctx.user.email
    if ctx.is_owner:
        sub = ctx.db.scalar(select(Subscription).where(Subscription.account_id == ctx.account_id))
        if sub and sub.provider == "stripe" and sub.status == "active" and not sub.cancel_at_period_end:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Résiliez d'abord votre abonnement payant")
        if any(u.is_superadmin for m, u in organizations.members(ctx.db, ctx.account_id) if m.role != "owner"):
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Un utilisateur de votre compte est super-administrateur : retirez d'abord ce droit")
        result = gdpr.delete_account(ctx.db, ctx.account_id)
    else:  # utilisateur invité : son compte seulement, ses documents restent dans les organisations
        gdpr.delete_user(ctx.db, ctx.user)
        result = {"documents": 0, "users": 1, "paths": []}
    ctx.db.commit()
    gdpr.delete_files(result["paths"])
    audit.record("account.delete", actor_email=gdpr.pseudonym(email), target_type="user",
                 details={"documents": result["documents"], "users": result["users"]})
    response.delete_cookie("sahia_refresh", path="/api/auth")
    return {"ok": True, "documents_deleted": result["documents"]}
