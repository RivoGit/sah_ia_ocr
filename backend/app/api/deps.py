import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db, scope_session
from app.core.security import decode_token
from app.models import Plan, Subscription, User, WorkspaceMember

bearer = HTTPBearer(auto_error=False)


@dataclass
class Ctx:
    db: Session
    user: User
    workspace_id: uuid.UUID
    role: str

    def plan(self) -> Plan:
        sub = self.db.scalar(select(Subscription).where(Subscription.workspace_id == self.workspace_id))
        return self.db.get(Plan, sub.plan_code if sub else "free")

    def require_feature(self, feature: str, message: str) -> None:
        if not (self.plan().features or {}).get(feature):
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, message)


def get_ctx(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> Ctx:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentification requise")
    user_id = decode_token(creds.credentials, "access")
    user = db.get(User, user_id) if user_id else None
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session invalide ou expirée")
    member = db.scalar(
        select(WorkspaceMember).where(WorkspaceMember.user_id == user.id).order_by(WorkspaceMember.created_at)
    )
    if member is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Aucun espace de travail")
    db.commit()  # termine la transaction de lecture avant d'appliquer la portée
    scope_session(db, member.workspace_id)
    return Ctx(db=db, user=user, workspace_id=member.workspace_id, role=member.role)
