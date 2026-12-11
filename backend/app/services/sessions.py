"""Sessions de connexion révocables, avec rotation du jeton de renouvellement.

- Le navigateur garde un jeton opaque (cookie httpOnly) ; la base n'en stocke que l'empreinte SHA-256.
- À chaque renouvellement, le jeton change. L'ancien reste accepté 30 s (plusieurs onglets qui renouvellent
  en même temps) ; au-delà, sa réutilisation signale un vol probable : la session est révoquée.
- Les jetons d'accès portent l'identifiant de session (sid) : révoquer la session les invalide aussitôt.
"""
import hashlib
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import request_ctx
from app.core.config import settings
from app.models import User, UserSession, now_utc

GRACE = timedelta(seconds=30)
HISTORY = 10  # jetons remplacés mémorisés par session


class InvalidSession(Exception):
    pass


class SessionReuse(InvalidSession):
    def __init__(self, session: UserSession):
        super().__init__("reuse")
        self.session = session


def token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _new_token() -> str:
    return secrets.token_urlsafe(48)


def create(db: Session, user: User) -> tuple[UserSession, str]:
    meta = request_ctx.current()
    raw = _new_token()
    s = UserSession(user_id=user.id, token_hash=token_hash(raw), ip=meta.ip, user_agent=meta.user_agent,
                    expires_at=now_utc() + timedelta(days=settings.refresh_token_days))
    db.add(s)
    db.flush()
    return s, raw


def _rotate(s: UserSession) -> str:
    raw = _new_token()
    meta = request_ctx.current()
    s.previous_hashes = ([s.token_hash] + [h for h in (s.previous_hashes or []) if h != s.token_hash])[:HISTORY]
    s.token_hash = token_hash(raw)
    s.rotated_at = s.last_used_at = now_utc()
    s.ip, s.user_agent = meta.ip or s.ip, meta.user_agent or s.user_agent
    return raw


def rotate(db: Session, raw: str) -> tuple[UserSession, str]:
    """Échange un jeton de renouvellement contre un nouveau. Lève InvalidSession / SessionReuse."""
    h = token_hash(raw)
    now = now_utc()
    s = db.scalar(select(UserSession).where(UserSession.token_hash == h).with_for_update())
    if s is not None:
        if s.revoked_at or s.expires_at <= now:
            raise InvalidSession("expired")
        return s, _rotate(s)
    old = db.scalar(select(UserSession).where(UserSession.previous_hashes.contains([h])).with_for_update())
    if old is None or old.revoked_at or old.expires_at <= now:
        raise InvalidSession("unknown")
    if old.rotated_at and now - old.rotated_at <= GRACE:
        # renouvellement simultané (plusieurs onglets) : nouveau jeton, l'actuel reste valable pendant la grâce
        return old, _rotate(old)
    revoke(db, old, "reuse")
    raise SessionReuse(old)


def is_active(db: Session, session_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    s = db.get(UserSession, session_id)
    return bool(s and s.user_id == user_id and s.revoked_at is None and s.expires_at > now_utc())


def find_by_token(db: Session, raw: str) -> UserSession | None:
    return db.scalar(select(UserSession).where(UserSession.token_hash == token_hash(raw)))


def revoke(db: Session, s: UserSession, reason: str) -> None:
    if s.revoked_at is None:
        s.revoked_at, s.revoked_reason = now_utc(), reason


def revoke_all(db: Session, user_id: uuid.UUID, reason: str, except_id: uuid.UUID | None = None) -> int:
    stmt = (update(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now_utc(), revoked_reason=reason))
    if except_id:
        stmt = stmt.where(UserSession.id != except_id)
    return db.execute(stmt).rowcount or 0


def active_sessions(db: Session, user_id: uuid.UUID) -> list[UserSession]:
    return list(db.scalars(select(UserSession).where(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None), UserSession.expires_at > now_utc())
        .order_by(UserSession.last_used_at.desc())).all())
