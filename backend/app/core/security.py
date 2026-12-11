from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import settings

_hasher = PasswordHasher()
ALGO = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def create_access_token(user_id: UUID, session_id: UUID) -> str:
    """Jeton d'accès court, lié à une session (sid) : révoquer la session l'invalide aussitôt."""
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "sid": str(session_id), "type": "access", "iat": now,
               "exp": now + timedelta(minutes=settings.access_token_minutes)}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGO)


def decode_access_token(token: str) -> tuple[UUID, UUID] | None:
    """(utilisateur, session) d'un jeton d'accès valide, sinon None."""
    try:
        data = jwt.decode(token, settings.jwt_secret, algorithms=[ALGO])
    except jwt.PyJWTError:
        return None
    if data.get("type") != "access":
        return None
    try:
        return UUID(data["sub"]), UUID(data["sid"])
    except (KeyError, ValueError, TypeError):
        return None
