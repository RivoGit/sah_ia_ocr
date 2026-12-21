"""Organisations et utilisateurs du compte client (plan Pro et plus). Réservé au propriétaire."""
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from app.api.deps import AccountCtx, get_owner_ctx
from app.core.config import settings
from app.core.database import scope_session
from app.core.ratelimit import enforce
from app.models import AccountMember, Document, User, Workspace, WorkspaceMember
from app.services import audit, gdpr, mailer, organizations, tokens
from app.services.organizations import OrganizationError

router = APIRouter(prefix="/organizations", tags=["organizations"])

UPGRADE_MSG = "Les organisations et les utilisateurs sont disponibles à partir du plan Pro"
CREATE_PER_ACCOUNT = (30, 60 * 60)  # organisations créées
INVITE_PER_ACCOUNT = (20, 60 * 60)  # invitations créées ou renvoyées


def _refuse(exc: OrganizationError) -> HTTPException:
    return HTTPException(exc.status, str(exc))


def _organization(ctx: AccountCtx, organization_id: uuid.UUID) -> Workspace:
    ws = ctx.db.get(Workspace, organization_id)
    if ws is None or ws.account_id != ctx.account_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation introuvable")
    return ws


def _member(ctx: AccountCtx, user_id: uuid.UUID) -> tuple[AccountMember, User]:
    member = ctx.db.get(AccountMember, user_id)
    if member is None or member.account_id != ctx.account_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utilisateur introuvable")
    if member.role == "owner":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Le propriétaire a toujours accès à toutes les organisations")
    return member, ctx.db.get(User, user_id)


def _status(m: AccountMember, over: set[uuid.UUID]) -> str:
    if m.suspended_at is not None:
        return "suspended"
    if m.user_id in over:
        return "over_limit"
    return "active" if m.joined_at else "invited"


def _overview(ctx: AccountCtx) -> dict:
    db, plan = ctx.db, ctx.plan()
    rows = organizations.members(db, ctx.account_id)
    over = organizations.over_quota([m for m, _ in rows], plan)
    orgs = organizations.all_of(db, ctx.account_id)
    access: dict[uuid.UUID, list[str]] = {}
    for user_id, ws_id in db.execute(select(WorkspaceMember.user_id, WorkspaceMember.workspace_id)
                                     .where(WorkspaceMember.workspace_id.in_([w.id for w in orgs]))):
        access.setdefault(user_id, []).append(str(ws_id))
    documents = {}
    for w in orgs:  # la base ne montre qu'une organisation à la fois
        scope_session(db, w.id, ctx.account_id)
        documents[w.id] = db.scalar(select(func.count()).select_from(Document).where(Document.workspace_id == w.id))
    scope_session(db, None, ctx.account_id)
    enabled = organizations.enabled(plan)
    return {
        "enabled": enabled,
        "seats": plan.seats,
        "seats_used": sum(m.suspended_at is None for m, _ in rows),
        "organizations": [{
            "id": str(w.id), "name": w.name, "created_at": w.created_at.isoformat(), "documents": documents[w.id],
            "members": sum(str(w.id) in ids for ids in access.values()), "read_only": not enabled and i > 0,
        } for i, w in enumerate(orgs)],
        "members": [{
            "id": str(u.id), "email": u.email, "full_name": u.full_name, "role": m.role, "status": _status(m, over),
            "organization_ids": [str(w.id) for w in orgs] if m.role == "owner" else access.get(u.id, []),
            "created_at": m.created_at.isoformat(),
        } for m, u in rows],
    }


@router.get("")
def overview(ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    return _overview(ctx)


# ---------------------------------------------------------------- organisations

class OrganizationIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)


@router.post("")
def create_organization(body: OrganizationIn, ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    ctx.require_feature(organizations.FEATURE, UPGRADE_MSG)
    enforce(f"organization:{ctx.account_id}", CREATE_PER_ACCOUNT)
    try:
        ws = organizations.create(ctx.db, ctx.account_id, body.name)
    except OrganizationError as exc:
        raise _refuse(exc) from exc
    ctx.db.commit()
    audit.record("organization.create", actor=ctx.user, workspace_id=ws.id, target_type="organization", target_id=ws.id,
                 details={"name": ws.name})
    return {"id": str(ws.id), "name": ws.name}


@router.patch("/{organization_id}")
def rename_organization(organization_id: uuid.UUID, body: OrganizationIn, ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    ctx.require_feature(organizations.FEATURE, UPGRADE_MSG)
    ws = _organization(ctx, organization_id)
    before = ws.name
    try:
        organizations.rename(ctx.db, ws, body.name)
    except OrganizationError as exc:
        raise _refuse(exc) from exc
    ctx.db.commit()
    audit.record("organization.rename", actor=ctx.user, workspace_id=ws.id, target_type="organization", target_id=ws.id,
                 details={"before": before, "after": ws.name})
    return {"id": str(ws.id), "name": ws.name}


class DeleteOrganizationIn(BaseModel):
    confirm: str = Field(max_length=160)  # nom de l'organisation, retapé


@router.post("/{organization_id}/delete")
def delete_organization(organization_id: uuid.UUID, body: DeleteOrganizationIn, ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    ws = _organization(ctx, organization_id)
    name = ws.name
    if " ".join(body.confirm.split()).lower() != name.lower():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tapez le nom exact de l'organisation pour confirmer")
    try:
        paths = organizations.delete(ctx.db, ws)
    except OrganizationError as exc:
        raise _refuse(exc) from exc
    ctx.db.commit()
    gdpr.delete_files(paths)
    audit.record("organization.delete", actor=ctx.user, workspace_id=organization_id, target_type="organization",
                 target_id=organization_id, details={"name": name, "documents": len(paths)})
    return {"ok": True, "documents_deleted": len(paths)}


# ---------------------------------------------------------------- utilisateurs

class MemberIn(BaseModel):
    email: EmailStr
    full_name: str = Field(default="", max_length=160)
    organization_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class MemberPatch(BaseModel):
    full_name: str | None = Field(default=None, max_length=160)
    organization_ids: list[uuid.UUID] | None = Field(default=None, max_length=500)
    suspended: bool | None = None


def _send_invitation(ctx: AccountCtx, background: BackgroundTasks, user: User) -> dict:
    """Lien valable 7 jours, à usage unique. Envoyé par e-mail ; sans serveur d'e-mails, rendu au propriétaire, qui le transmet."""
    url = f"{settings.frontend_url.rstrip('/')}/invitation?token={tokens.issue(ctx.db, user, 'invite')}"
    if settings.mail_enabled:
        background.add_task(mailer.send, user.email,
                            *mailer.invitation_email(user.full_name, ctx.user.full_name or ctx.user.email, url))
    return {"email_sent": bool(settings.smtp_host), "url": None if settings.smtp_host else url}


@router.post("/members")
def invite_member(body: MemberIn, background: BackgroundTasks, ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    ctx.require_feature(organizations.FEATURE, UPGRADE_MSG)
    ctx.require_verified_email()
    enforce(f"invite:{ctx.account_id}", INVITE_PER_ACCOUNT)
    try:
        _, user = organizations.invite(ctx.db, ctx.account_id, ctx.plan(), body.email, body.full_name, body.organization_ids)
    except OrganizationError as exc:
        ctx.db.rollback()
        raise _refuse(exc) from exc
    result = _send_invitation(ctx, background, user)
    ctx.db.commit()
    audit.record("member.invite", actor=ctx.user, target_type="user", target_id=user.id,
                 details={"email": user.email, "organizations": len(set(body.organization_ids))})
    return {"id": str(user.id), "email": user.email, **result}


@router.post("/members/{user_id}/invite")
def resend_invitation(user_id: uuid.UUID, background: BackgroundTasks, ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    ctx.require_feature(organizations.FEATURE, UPGRADE_MSG)
    member, user = _member(ctx, user_id)
    if member.joined_at is not None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cet utilisateur a déjà activé son compte")
    enforce(f"invite:{ctx.account_id}", INVITE_PER_ACCOUNT)
    result = _send_invitation(ctx, background, user)
    ctx.db.commit()
    audit.record("member.invite", actor=ctx.user, target_type="user", target_id=user.id, details={"email": user.email, "again": True})
    return {"id": str(user.id), "email": user.email, **result}


@router.patch("/members/{user_id}")
def update_member(user_id: uuid.UUID, body: MemberPatch, ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    """Retirer un accès ou suspendre reste possible après un passage à un plan inférieur."""
    member, user = _member(ctx, user_id)
    try:
        if body.full_name is not None:
            user.full_name = body.full_name.strip()
        if body.organization_ids is not None:
            organizations.set_access(ctx.db, member, body.organization_ids)
        if body.suspended is not None:
            organizations.set_suspended(ctx.db, member, body.suspended, ctx.plan())
    except OrganizationError as exc:
        ctx.db.rollback()
        raise _refuse(exc) from exc
    ctx.db.commit()
    audit.record("member.update", actor=ctx.user, target_type="user", target_id=user.id, details={
        "email": user.email, "suspended": body.suspended,
        "organizations": None if body.organization_ids is None else [str(i) for i in body.organization_ids]})
    return {"ok": True}


@router.delete("/members/{user_id}")
def remove_member(user_id: uuid.UUID, ctx: AccountCtx = Depends(get_owner_ctx)) -> dict:
    """Supprime le compte de l'utilisateur ; ses documents restent dans les organisations."""
    _, user = _member(ctx, user_id)
    if user.is_superadmin:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cet utilisateur est super-administrateur : retirez d'abord ce droit")
    email = user.email
    gdpr.delete_user(ctx.db, user)
    ctx.db.commit()
    audit.record("member.remove", actor=ctx.user, target_type="user", target_id=user_id, details={"user": gdpr.pseudonym(email)})
    return {"ok": True}
