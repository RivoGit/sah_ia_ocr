"""Création de comptes : utilisateur + compte client + première organisation + abonnement Gratuit + crédits de bienvenue."""
import uuid

from dateutil.relativedelta import relativedelta
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import scope_session
from app.core.security import hash_password
from app.models import Account, AccountMember, Subscription, User, Workspace, now_utc
from app.services import credits


class AccountExists(Exception):
    pass


def find_user(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower().strip()))


def user_account_id(db: Session, user_id: uuid.UUID) -> uuid.UUID | None:
    return db.scalar(select(AccountMember.account_id).where(AccountMember.user_id == user_id))


def create_account(db: Session, email: str, password: str, full_name: str = "", company: str = "",
                   is_superadmin: bool = False) -> tuple[User, uuid.UUID]:
    """Nouveau client, propriétaire de son compte. Renvoie l'utilisateur et l'identifiant du compte client."""
    email = email.lower().strip()
    if find_user(db, email):
        raise AccountExists(email)
    user = User(email=email, password_hash=hash_password(password), full_name=full_name.strip(),
                is_superadmin=is_superadmin)
    db.add(user)
    db.flush()
    account_id = uuid.uuid4()
    db.add(Account(id=account_id))
    db.flush()
    db.add(AccountMember(user_id=user.id, account_id=account_id, role="owner", joined_at=now_utc()))
    db.add(Workspace(account_id=account_id, name=company.strip() or full_name.strip() or email))
    db.flush()
    scope_session(db, None, account_id, bypass=db.info.get("bypass_rls", False))
    db.add(Subscription(account_id=account_id, plan_code="free", credits_renew_at=now_utc() + relativedelta(months=1)))
    db.flush()  # visible pour apply_plan / ensure_subscription dans la même transaction
    credits.grant(db, account_id, settings.signup_credits, "monthly", "grant_signup", "Crédits de bienvenue — plan Gratuit")
    return user, account_id
