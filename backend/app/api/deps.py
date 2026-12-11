import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db, scope_session
from app.core.security import decode_access_token
from app.models import Plan, Subscription, User, WorkspaceMember
from app.services import sessions

bearer = HTTPBearer(auto_error=False)


@dataclass
class Ctx:
    db: Session
    user: User
    workspace_id: uuid.UUID
    role: str
    session_id: uuid.UUID

    def plan(self) -> Plan:
        sub = self.db.scalar(select(Subscription).where(Subscription.workspace_id == self.workspace_id))
        return self.db.get(Plan, sub.plan_code if sub else "free")

    def require_feature(self, feature: str, message: str) -> None:
        if not (self.plan().features or {}).get(feature):
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, message)

    def require_verified_email(self) -> None:
        if settings.email_verification_enforced and self.user.email_verified_at is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "Confirmez votre adresse e-mail pour lancer des traitements (lien envoyé par e-mail)")


def authenticate(creds: HTTPAuthorizationCredentials | None, db: Session) -> tuple[User, uuid.UUID]:
    """Utilisateur actif et session non révoquée correspondant au jeton d'accès."""
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentification requise")
    decoded = decode_access_token(creds.credentials)
    user = db.get(User, decoded[0]) if decoded else None
    if user is None or not user.is_active or not sessions.is_active(db, decoded[1], user.id):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session invalide ou expirée")
    return user, decoded[1]


def get_ctx(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> Ctx:
    user, session_id = authenticate(creds, db)
    member = db.scalar(
        select(WorkspaceMember).where(WorkspaceMember.user_id == user.id).order_by(WorkspaceMember.created_at)
    )
    if member is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Aucun espace de travail")
    db.commit()  # termine la transaction de lecture avant d'appliquer la portée
    scope_session(db, member.workspace_id)
    return Ctx(db=db, user=user, workspace_id=member.workspace_id, role=member.role, session_id=session_id)
