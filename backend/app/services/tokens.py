"""Jetons à usage unique envoyés par e-mail (vérification d'adresse, mot de passe oublié, invitation)."""
import secrets
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import User, UserToken, now_utc
from app.services.sessions import token_hash

TTL = {"verify_email": timedelta(days=3), "reset_password": timedelta(hours=1), "invite": timedelta(days=7)}


def issue(db: Session, user: User, kind: str) -> str:
    """Crée un jeton (les précédents du même type deviennent inutilisables) et renvoie sa valeur en clair."""
    db.execute(update(UserToken).where(UserToken.user_id == user.id, UserToken.kind == kind, UserToken.used_at.is_(None))
               .values(used_at=now_utc()))
    raw = secrets.token_urlsafe(32)
    db.add(UserToken(user_id=user.id, kind=kind, token_hash=token_hash(raw), expires_at=now_utc() + TTL[kind]))
    db.flush()
    return raw


def consume(db: Session, raw: str, kind: str) -> User | None:
    """Utilise le jeton s'il est valide ; renvoie l'utilisateur concerné, sinon None."""
    tok = db.scalar(select(UserToken).where(UserToken.token_hash == token_hash(raw or ""), UserToken.kind == kind)
                    .with_for_update())
    if tok is None or tok.used_at is not None or tok.expires_at <= now_utc():
        return None
    tok.used_at = now_utc()
    user = db.get(User, tok.user_id)
    return user if user and user.is_active else None


def peek(db: Session, raw: str, kind: str) -> User | None:
    """Utilisateur d'un jeton encore valable, sans l'utiliser."""
    tok = db.scalar(select(UserToken).where(UserToken.token_hash == token_hash(raw or ""), UserToken.kind == kind))
    if tok is None or tok.used_at is not None or tok.expires_at <= now_utc():
        return None
    user = db.get(User, tok.user_id)
    return user if user and user.is_active else None
