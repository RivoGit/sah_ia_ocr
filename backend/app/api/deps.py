import uuid
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db, scope_session
from app.core.security import decode_access_token
from app.models import AccountMember, Plan, User, Workspace
from app.services import organizations, sessions

bearer = HTTPBearer(auto_error=False)

NO_ORGANIZATION = "Aucune organisation ne vous a été attribuée : contactez le propriétaire du compte"
READ_ONLY = "Cette organisation est en lecture seule : les organisations supplémentaires demandent le plan Pro"


@dataclass
class AccountCtx:
    """Utilisateur connecté et son compte client, sans organisation choisie (profil, facturation, gestion des accès)."""

    db: Session
    user: User
    session_id: uuid.UUID
    member: AccountMember

    @property
    def account_id(self) -> uuid.UUID:
        return self.member.account_id

    @property
    def is_owner(self) -> bool:
        return self.member.role == "owner"

    def plan(self) -> Plan:
        return organizations.plan_of(self.db, self.account_id)

    def require_feature(self, feature: str, message: str) -> None:
        if not (self.plan().features or {}).get(feature):
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, message)

    def require_verified_email(self) -> None:
        if settings.email_verification_enforced and self.user.email_verified_at is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "Confirmez votre adresse e-mail pour lancer des traitements (lien envoyé par e-mail)")


@dataclass
class Ctx(AccountCtx):
    """Contexte d'une organisation : la base ne laisse voir que ses documents, données et modèles."""

    workspace_id: uuid.UUID
    read_only: bool


def authenticate(creds: HTTPAuthorizationCredentials | None, db: Session) -> tuple[User, uuid.UUID]:
    """Utilisateur actif et session non révoquée correspondant au jeton d'accès."""
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentification requise")
    decoded = decode_access_token(creds.credentials)
    user = db.get(User, decoded[0]) if decoded else None
    if user is None or not user.is_active or not sessions.is_active(db, decoded[1], user.id):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session invalide ou expirée")
    return user, decoded[1]


def get_account_ctx(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> AccountCtx:
    user, session_id = authenticate(creds, db)
    member = db.get(AccountMember, user.id)
    if member is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Aucun espace de travail")
    db.commit()  # termine la transaction de lecture avant d'appliquer la portée
    scope_session(db, None, member.account_id)
    return AccountCtx(db=db, user=user, session_id=session_id, member=member)


def get_owner_ctx(ctx: AccountCtx = Depends(get_account_ctx)) -> AccountCtx:
    if not ctx.is_owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé au propriétaire du compte")
    return ctx


def parse_organization(value: str | None) -> uuid.UUID | None:
    try:
        return uuid.UUID(value) if value else None
    except ValueError:
        return None


def organization_of(ctx: AccountCtx, organization_id: uuid.UUID | None) -> Workspace | None:
    """Organisation demandée si l'utilisateur y a accès ; sans demande, sa première organisation."""
    visible = organizations.visible_to(ctx.db, ctx.member)
    if organization_id is None:
        return visible[0] if visible else None
    return next((w for w in visible if w.id == organization_id), None)


def get_ctx(ctx: AccountCtx = Depends(get_account_ctx), x_organization_id: str | None = Header(default=None)) -> Ctx:
    """Accès vérifié à chaque requête : un droit retiré, une suspension ou un changement de plan s'applique aussitôt."""
    plan = ctx.plan()
    if reason := organizations.blocked_reason(ctx.db, ctx.member, plan):
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
    wanted = parse_organization(x_organization_id)
    if x_organization_id and wanted is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation introuvable")
    ws = organization_of(ctx, wanted)
    if ws is None:  # jamais de repli silencieux sur une autre organisation : un document irait au mauvais endroit
        raise HTTPException(*((status.HTTP_404_NOT_FOUND, "Organisation introuvable") if wanted
                              else (status.HTTP_403_FORBIDDEN, NO_ORGANIZATION)))
    read_only = organizations.is_read_only(ctx.db, ws, plan)
    ctx.db.commit()
    scope_session(ctx.db, ws.id, ctx.account_id)
    return Ctx(db=ctx.db, user=ctx.user, session_id=ctx.session_id, member=ctx.member, workspace_id=ws.id, read_only=read_only)


def writable(request: Request, ctx: Ctx = Depends(get_ctx)) -> None:
    """Organisation en lecture seule : consultation, export et suppression restent possibles, pas les ajouts ni les modifications."""
    if ctx.read_only and request.method in ("POST", "PUT", "PATCH"):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, READ_ONLY)
