"""Création de comptes : utilisateur + workspace + abonnement Gratuit + crédits de bienvenue."""
import uuid

from dateutil.relativedelta import relativedelta
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import scope_session
from app.core.security import hash_password
from app.models import Subscription, User, Workspace, WorkspaceMember, now_utc
from app.services import credits


class AccountExists(Exception):
    pass


def find_user(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower().strip()))


def user_workspace_id(db: Session, user_id: uuid.UUID) -> uuid.UUID | None:
    return db.scalar(select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user_id)
                     .order_by(WorkspaceMember.created_at))


def create_account(db: Session, email: str, password: str, full_name: str = "", company: str = "",
                   is_superadmin: bool = False) -> tuple[User, uuid.UUID]:
    email = email.lower().strip()
    if find_user(db, email):
        raise AccountExists(email)
    user = User(email=email, password_hash=hash_password(password), full_name=full_name.strip(),
                is_superadmin=is_superadmin)
    db.add(user)
    db.flush()
    ws_id = uuid.uuid4()
    db.add(Workspace(id=ws_id, name=company.strip() or full_name.strip() or email, owner_id=user.id))
    db.add(WorkspaceMember(workspace_id=ws_id, user_id=user.id, role="owner"))
    db.flush()
    bypass = db.info.get("bypass_rls", False)
    scope_session(db, ws_id, bypass=bypass)
    db.add(Subscription(workspace_id=ws_id, plan_code="free", credits_renew_at=now_utc() + relativedelta(months=1)))
    db.flush()  # visible pour apply_plan / ensure_subscription dans la même transaction
    credits.grant(db, ws_id, settings.signup_credits, "monthly", "grant_signup", "Crédits de bienvenue — plan Gratuit")
    return user, ws_id
