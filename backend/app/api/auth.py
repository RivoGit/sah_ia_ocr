from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.api.deps import Ctx, get_ctx
from app.core.config import settings
from app.core.database import get_db
from app.core.ratelimit import (
    LOGIN_FAILS_PER_EMAIL,
    LOGIN_PER_IP,
    REFRESH_PER_IP,
    REGISTER_PER_IP,
    client_ip,
    enforce,
    limiter,
    too_many,
)
from app.core.security import create_access_token, hash_password, verify_password
from app.i18n import tr
from app.models import User, UserSession, Workspace, now_utc
from app.services import accounts, audit, credits, mailer, sessions, tokens

router = APIRouter(prefix="/auth", tags=["auth"])
REFRESH_COOKIE = "sahia_refresh"

FORGOT_PER_IP = (5, 15 * 60)
FORGOT_PER_EMAIL = (3, 60 * 60)
RESEND_PER_USER = (3, 60 * 60)
TOKEN_PER_IP = (20, 15 * 60)  # liens de vérification / réinitialisation essayés


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=160)
    company: str = Field(default="", max_length=160)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class EmailIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ResetIn(TokenIn):
    password: str = Field(min_length=8, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# ---------------------------------------------------------------- cookies et jetons

def _set_refresh(response: Response, raw: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE, raw, httponly=True, samesite="lax", secure=not settings.is_dev,
        max_age=settings.refresh_token_days * 86400, path="/api/auth",
    )


def _clear_refresh(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth")


def _issue(response: Response, user: User, session: UserSession, raw: str) -> dict:
    _set_refresh(response, raw)
    return {"access_token": create_access_token(user.id, session.id), "token_type": "bearer"}


def _link(path: str, token: str) -> str:
    return f"{settings.frontend_url.rstrip('/')}{path}?token={token}"


def _send_verification(background: BackgroundTasks, db: Session, user: User) -> None:
    if not settings.mail_enabled:
        return
    url = _link("/verify-email", tokens.issue(db, user, "verify_email"))
    background.add_task(mailer.send, user.email, *mailer.verification_email(user.full_name, url))


# ---------------------------------------------------------------- inscription, connexion, sessions

@router.post("/register")
def register(body: RegisterIn, request: Request, response: Response, background: BackgroundTasks,
             db: Session = Depends(get_db)) -> dict:
    enforce(f"register:{client_ip(request)}", REGISTER_PER_IP)
    try:
        user, ws_id = accounts.create_account(db, body.email, body.password, body.full_name, body.company)
    except accounts.AccountExists as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet e-mail") from exc
    session, raw = sessions.create(db, user)
    _send_verification(background, db, user)
    db.commit()
    audit.record("auth.register", actor=user, workspace_id=ws_id, target_type="user", target_id=user.id)
    return _issue(response, user, session, raw)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    email = body.email.lower().strip()
    enforce(f"login:{client_ip(request)}", LOGIN_PER_IP)
    fail_key = f"login-fail:{email}"
    # compte bloqué temporairement après plusieurs échecs (même avec le bon mot de passe)
    if settings.rate_limit_enabled and (wait := limiter.retry_after(fail_key, *LOGIN_FAILS_PER_EMAIL)):
        audit.record("auth.login_locked", actor_email=email, target_type="user")
        raise too_many(wait)
    user = accounts.find_user(db, email)
    if user is None or not verify_password(body.password, user.password_hash):
        limiter.record(fail_key)
        audit.record("auth.login_failed", actor_id=user.id if user else None, actor_email=email, target_type="user",
                     details={"reason": "bad_password" if user else "unknown_email"})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou mot de passe incorrect")
    if not user.is_active:
        audit.record("auth.login_failed", actor=user, target_type="user", details={"reason": "disabled"})
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Compte désactivé")
    limiter.reset(fail_key)
    session, raw = sessions.create(db, user)
    db.commit()
    audit.record("auth.login", actor=user, target_type="session", target_id=session.id)
    return _issue(response, user, session, raw)


@router.post("/refresh")
def refresh(request: Request, response: Response, sahia_refresh: str | None = Cookie(default=None),
            db: Session = Depends(get_db)) -> dict:
    enforce(f"refresh:{client_ip(request)}", REFRESH_PER_IP)
    if not sahia_refresh:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expirée")
    try:
        session, raw = sessions.rotate(db, sahia_refresh)
    except sessions.SessionReuse as exc:
        db.commit()  # conserve la révocation
        audit.record("auth.session_reuse", actor_id=exc.session.user_id, target_type="session", target_id=exc.session.id)
        _clear_refresh(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expirée") from exc
    except sessions.InvalidSession as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expirée") from exc
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        db.rollback()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expirée")
    db.commit()
    return _issue(response, user, session, raw)


@router.post("/logout")
def logout(response: Response, sahia_refresh: str | None = Cookie(default=None), db: Session = Depends(get_db)) -> dict:
    s = sessions.find_by_token(db, sahia_refresh) if sahia_refresh else None
    if s is not None and s.revoked_at is None:
        sessions.revoke(db, s, "logout")
        db.commit()
        audit.record("auth.logout", actor_id=s.user_id, target_type="session", target_id=s.id)
    _clear_refresh(response)
    return {"ok": True}


@router.get("/sessions")
def list_sessions(ctx: Ctx = Depends(get_ctx)) -> list[dict]:
    return [{"id": str(s.id), "current": s.id == ctx.session_id, "ip": s.ip, "user_agent": s.user_agent,
             "created_at": s.created_at.isoformat(), "last_used_at": s.last_used_at.isoformat()}
            for s in sessions.active_sessions(ctx.db, ctx.user.id)]


@router.delete("/sessions/{session_id}")
def revoke_session(session_id: str, ctx: Ctx = Depends(get_ctx)) -> dict:
    s = next((s for s in sessions.active_sessions(ctx.db, ctx.user.id) if str(s.id) == session_id), None)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session introuvable")
    sessions.revoke(ctx.db, s, "user")
    ctx.db.commit()
    audit.record("auth.session_revoked", actor=ctx.user, target_type="session", target_id=s.id)
    return {"ok": True}


@router.post("/logout-all")
def logout_all(scope: Literal["others", "all"] = "others", ctx: Ctx = Depends(get_ctx)) -> dict:
    """Ferme les autres sessions (par défaut) ou toutes, y compris celle-ci."""
    n = sessions.revoke_all(ctx.db, ctx.user.id, "logout_all", except_id=ctx.session_id if scope == "others" else None)
    ctx.db.commit()
    audit.record("auth.logout_all", actor=ctx.user, target_type="user", target_id=ctx.user.id,
                 details={"scope": scope, "sessions": n})
    return {"revoked": n}


# ---------------------------------------------------------------- mot de passe

@router.post("/change-password")
def change_password(body: ChangePasswordIn, background: BackgroundTasks, ctx: Ctx = Depends(get_ctx)) -> dict:
    enforce(f"change-password:{ctx.user.id}", LOGIN_FAILS_PER_EMAIL)
    if not verify_password(body.current_password, ctx.user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe actuel incorrect")
    ctx.user.password_hash = hash_password(body.new_password)
    n = sessions.revoke_all(ctx.db, ctx.user.id, "password_changed", except_id=ctx.session_id)
    ctx.db.commit()
    background.add_task(mailer.send, ctx.user.email, *mailer.password_changed_email())
    audit.record("auth.password_changed", actor=ctx.user, target_type="user", target_id=ctx.user.id,
                 details={"other_sessions_closed": n})
    return {"ok": True, "other_sessions_closed": n}


@router.post("/forgot-password")
def forgot_password(body: EmailIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)) -> dict:
    """Réponse identique que le compte existe ou non (on ne révèle pas quels e-mails sont inscrits)."""
    email = body.email.lower().strip()
    enforce(f"forgot:{client_ip(request)}", FORGOT_PER_IP)
    if settings.rate_limit_enabled and limiter.hit(f"forgot:{email}", *FORGOT_PER_EMAIL):
        return {"ok": True}  # silencieux : évite d'inonder la boîte d'un tiers
    user = accounts.find_user(db, email)
    if user is not None and user.is_active and settings.mail_enabled:
        url = _link("/reset-password", tokens.issue(db, user, "reset_password"))
        db.commit()
        background.add_task(mailer.send, user.email, *mailer.reset_email(url))
        audit.record("auth.password_reset_requested", actor=user, target_type="user", target_id=user.id)
    return {"ok": True}


@router.post("/reset-password")
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)) -> dict:
    enforce(f"token:{client_ip(request)}", TOKEN_PER_IP)
    user = tokens.consume(db, body.token, "reset_password")
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Lien invalide ou expiré : refaites une demande")
    user.password_hash = hash_password(body.password)
    if user.email_verified_at is None:
        user.email_verified_at = now_utc()  # le lien reçu par e-mail prouve l'adresse
    n = sessions.revoke_all(db, user.id, "password_reset")
    db.commit()
    limiter.reset(f"login-fail:{user.email.lower()}")
    audit.record("auth.password_reset", actor=user, target_type="user", target_id=user.id, details={"sessions_closed": n})
    return {"ok": True}


# ---------------------------------------------------------------- vérification de l'adresse e-mail

@router.post("/verify-email")
def verify_email(body: TokenIn, request: Request, db: Session = Depends(get_db)) -> dict:
    enforce(f"token:{client_ip(request)}", TOKEN_PER_IP)
    user = tokens.consume(db, body.token, "verify_email")
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Lien invalide ou expiré : demandez un nouvel e-mail")
    if user.email_verified_at is None:
        user.email_verified_at = now_utc()
    db.commit()
    audit.record("auth.email_verified", actor=user, target_type="user", target_id=user.id)
    return {"ok": True}


@router.post("/resend-verification")
def resend_verification(background: BackgroundTasks, ctx: Ctx = Depends(get_ctx)) -> dict:
    if ctx.user.email_verified_at is not None:
        return {"ok": True, "already_verified": True}
    enforce(f"resend:{ctx.user.id}", RESEND_PER_USER)
    _send_verification(background, ctx.db, ctx.user)
    ctx.db.commit()
    return {"ok": True}


@router.get("/me")
def me(ctx: Ctx = Depends(get_ctx)) -> dict:
    ws = ctx.db.get(Workspace, ctx.workspace_id)
    plan = ctx.plan()
    return {
        "user": {"id": str(ctx.user.id), "email": ctx.user.email, "full_name": ctx.user.full_name,
                 "is_superadmin": ctx.user.is_superadmin, "email_verified": ctx.user.email_verified_at is not None},
        "workspace": {"id": str(ws.id), "name": ws.name, "role": ctx.role},
        "plan": {"code": plan.code, "name": tr(plan.name), "features": plan.features},
        "credits": credits.balances(ctx.db, ctx.workspace_id),
        "require_email_verification": settings.email_verification_enforced,
    }


@router.get("/config")
def auth_config() -> dict:
    """Options publiques des écrans de connexion (e-mails disponibles ou non)."""
    return {"mail_enabled": settings.mail_enabled}
