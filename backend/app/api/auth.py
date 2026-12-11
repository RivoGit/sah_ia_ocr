import uuid

from app.i18n import tr
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Ctx, get_ctx
from app.core.config import settings
from app.core.database import get_db
from app.core.ratelimit import (LOGIN_FAILS_PER_EMAIL, LOGIN_PER_IP, REFRESH_PER_IP, REGISTER_PER_IP, client_ip,
                                 enforce, limiter, too_many)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    verify_password,
)
from app.models import User, Workspace
from app.services import accounts, credits

router = APIRouter(prefix="/auth", tags=["auth"])
REFRESH_COOKIE = "sahia_refresh"


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=160)
    company: str = Field(default="", max_length=160)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


def _set_refresh(response: Response, user_id: uuid.UUID) -> None:
    response.set_cookie(
        REFRESH_COOKIE, create_refresh_token(user_id), httponly=True, samesite="lax",
        secure=not settings.is_dev, max_age=settings.refresh_token_days * 86400, path="/api/auth",
    )


def _token_response(response: Response, user: User) -> dict:
    _set_refresh(response, user.id)
    return {"access_token": create_access_token(user.id), "token_type": "bearer"}


@router.post("/register")
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    enforce(f"register:{client_ip(request)}", REGISTER_PER_IP)
    try:
        user, _ = accounts.create_account(db, body.email, body.password, body.full_name, body.company)
    except accounts.AccountExists as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet e-mail") from exc
    db.commit()
    return _token_response(response, user)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    email = body.email.lower().strip()
    enforce(f"login:{client_ip(request)}", LOGIN_PER_IP)
    fail_key = f"login-fail:{email}"
    # compte bloqué temporairement après plusieurs échecs (même avec le bon mot de passe)
    if settings.rate_limit_enabled and (wait := limiter.retry_after(fail_key, *LOGIN_FAILS_PER_EMAIL)):
        raise too_many(wait)
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None or not verify_password(body.password, user.password_hash):
        limiter.record(fail_key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou mot de passe incorrect")
    limiter.reset(fail_key)
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Compte désactivé")
    return _token_response(response, user)


@router.post("/refresh")
def refresh(request: Request, response: Response, sahia_refresh: str | None = Cookie(default=None), db: Session = Depends(get_db)) -> dict:
    enforce(f"refresh:{client_ip(request)}", REFRESH_PER_IP)
    user_id = decode_token(sahia_refresh, "refresh") if sahia_refresh else None
    user = db.get(User, user_id) if user_id else None
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expirée")
    return _token_response(response, user)


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth")
    return {"ok": True}


@router.get("/me")
def me(ctx: Ctx = Depends(get_ctx)) -> dict:
    ws = ctx.db.get(Workspace, ctx.workspace_id)
    plan = ctx.plan()
    return {
        "user": {"id": str(ctx.user.id), "email": ctx.user.email, "full_name": ctx.user.full_name,
                 "is_superadmin": ctx.user.is_superadmin},
        "workspace": {"id": str(ws.id), "name": ws.name, "role": ctx.role},
        "plan": {"code": plan.code, "name": tr(plan.name), "features": plan.features},
        "credits": credits.balances(ctx.db, ctx.workspace_id),
    }
