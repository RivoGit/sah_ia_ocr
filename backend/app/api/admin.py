"""Back-office super-administrateur : pilotage complet de l'application (toutes les organisations)."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import Date, cast, func, or_, select
from sqlalchemy.orm import Session

from app.api.common import doc_out, template_out
from app.api.deps import authenticate, bearer
from app.api.templates import TemplateIn, _clean_fields, slugify
from app.core.database import get_db, scope_session
from app.core.security import hash_password
from app.models import (
    AccountMember,
    AuditLog,
    CreditLedger,
    Document,
    LlmUsage,
    Payment,
    Plan,
    Subscription,
    Template,
    User,
    now_utc,
)
from app.core.config import settings
from app.services import ai_models, ai_prices, audit, billing, credits, organizations, sessions, tokens
from app.services.ocr import llm
from app.i18n import tr
from app.services.audit import ACTIONS

router = APIRouter(prefix="/admin", tags=["admin"])


class Admin:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user


def get_admin(creds=Depends(bearer), db: Session = Depends(get_db)) -> Admin:
    user, _ = authenticate(creds, db)
    if not user.is_superadmin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé aux administrateurs")
    db.commit()
    scope_session(db, None, bypass=True)  # vue transverse sur toutes les organisations
    return Admin(db, user)


def _account_of(db: Session, user_id: uuid.UUID) -> AccountMember:
    member = db.get(AccountMember, user_id)
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utilisateur sans espace de travail")
    return member


def _billed_account(db: Session, user_id: uuid.UUID) -> uuid.UUID:
    """Compte dont on ajuste le plan ou les crédits : sur la fiche du propriétaire seulement."""
    member = _account_of(db, _get_user(db, user_id).id)
    if member.role != "owner":
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Cet utilisateur dépend du compte de {organizations.owner_of(db, member.account_id).email} : "
                            "faites ce changement sur la fiche du propriétaire")
    return member.account_id


def _get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utilisateur introuvable")
    return user


# ---------------------------------------------------------------- vue d'ensemble

@router.get("/overview")
def overview(a: Admin = Depends(get_admin)) -> dict:
    db = a.db
    since = now_utc() - timedelta(days=30)
    today = now_utc().date()

    usage_rows = db.execute(
        select(cast(CreditLedger.created_at, Date), func.sum(-CreditLedger.amount))
        .where(CreditLedger.kind == "usage", CreditLedger.created_at >= since)
        .group_by(cast(CreditLedger.created_at, Date))).all()
    cost_rows = db.execute(
        select(cast(LlmUsage.created_at, Date), func.sum(LlmUsage.cost_usd))
        .where(LlmUsage.created_at >= since).group_by(cast(LlmUsage.created_at, Date))).all()
    signup_rows = db.execute(
        select(cast(User.created_at, Date), func.count()).where(User.created_at >= since)
        .group_by(cast(User.created_at, Date))).all()
    um = {d.isoformat(): int(v) for d, v in usage_rows}
    cm = {d.isoformat(): float(v) for d, v in cost_rows}
    sm = {d.isoformat(): int(v) for d, v in signup_rows}
    daily = []
    for i in range(29, -1, -1):
        day = (today - timedelta(days=i)).isoformat()
        daily.append({"date": day, "credits": um.get(day, 0), "cost_usd": round(cm.get(day, 0.0), 4), "signups": sm.get(day, 0)})

    plans = dict(db.execute(select(Subscription.plan_code, func.count()).where(Subscription.status == "active")
                            .group_by(Subscription.plan_code)).all())
    by_status = dict(db.execute(select(Document.status, func.count()).group_by(Document.status)).all())
    revenue_30d = db.scalar(select(func.coalesce(func.sum(Payment.amount_cents), 0))
                            .where(Payment.created_at >= since, Payment.provider != "simulated"))
    simulated_30d = db.scalar(select(func.coalesce(func.sum(Payment.amount_cents), 0))
                              .where(Payment.created_at >= since, Payment.provider == "simulated"))
    by_model = [{"model": m, "calls": int(n), "tokens": int(t or 0), "cost_usd": round(float(c or 0), 4)} for m, n, t, c in db.execute(
        select(LlmUsage.model, func.count(), func.sum(LlmUsage.prompt_tokens + LlmUsage.completion_tokens),
               func.sum(LlmUsage.cost_usd)).where(LlmUsage.created_at >= since).group_by(LlmUsage.model)).all()]
    failures = db.execute(
        select(Document, User.email).join(User, User.id == Document.uploaded_by, isouter=True)
        .where(Document.status == "failed").order_by(Document.updated_at.desc()).limit(8)).all()

    return {
        "users_total": db.scalar(select(func.count()).select_from(User)),
        "users_30d": sum(sm.values()),
        "active_subscriptions": plans,
        "documents_total": sum(by_status.values()),
        "documents_by_status": by_status,
        "pages_30d": int(db.scalar(select(func.coalesce(func.sum(Document.page_count), 0)).where(Document.created_at >= since))),
        "credits_used_30d": sum(um.values()),
        "openai_cost_30d_usd": round(sum(cm.values()), 4),
        "revenue_30d_cents": int(revenue_30d),
        "simulated_30d_cents": int(simulated_30d),
        "by_model": by_model,
        "daily": daily,
        "recent_failures": [{**doc_out(d), "user_email": e} for d, e in failures],
    }


# ---------------------------------------------------------------- utilisateurs

def _user_row(db: Session, u: User) -> dict:
    member = db.get(AccountMember, u.id)
    account_id = member.account_id if member else None
    sub = db.scalar(select(Subscription).where(Subscription.account_id == account_id)) if member else None
    orgs = organizations.visible_to(db, member) if member else []
    return {
        "id": str(u.id), "email": u.email, "full_name": u.full_name, "is_active": u.is_active,
        "is_superadmin": u.is_superadmin, "created_at": u.created_at.isoformat(),
        "email_verified": u.email_verified_at is not None,
        "role": member.role if member else None,
        "owner_email": organizations.owner_of(db, account_id).email if member and member.role != "owner" else None,
        "organizations": [{"id": str(w.id), "name": w.name} for w in orgs],
        "plan_code": sub.plan_code if sub else None, "subscription_status": sub.status if sub else None,
        "provider": sub.provider if sub else None,
        "credits": credits.balances(db, account_id) if member else None,
        "documents": db.scalar(select(func.count()).select_from(Document)
                               .where(Document.workspace_id.in_([w.id for w in orgs]))) if orgs else 0,
    }


@router.get("/users")
def list_users(q: str | None = None, limit: int = 100, offset: int = 0, a: Admin = Depends(get_admin)) -> dict:
    stmt = select(User)
    if q:
        stmt = stmt.where(or_(User.email.ilike(f"%{q}%"), User.full_name.ilike(f"%{q}%")))
    total = a.db.scalar(select(func.count()).select_from(stmt.subquery()))
    users = a.db.scalars(stmt.order_by(User.created_at.desc()).limit(min(limit, 200)).offset(offset)).all()
    return {"total": total, "items": [_user_row(a.db, u) for u in users]}


@router.get("/users/{user_id}")
def user_detail(user_id: uuid.UUID, a: Admin = Depends(get_admin)) -> dict:
    db = a.db
    u = _get_user(db, user_id)
    member = _account_of(db, u.id)
    account_id, ws_ids = member.account_id, [w.id for w in organizations.visible_to(db, member)]
    ledger = db.scalars(select(CreditLedger).where(CreditLedger.account_id == account_id)
                        .order_by(CreditLedger.created_at.desc()).limit(60)).all()
    docs = db.execute(select(Document, Template).outerjoin(Template, Template.id == Document.template_id)
                      .where(Document.workspace_id.in_(ws_ids)).order_by(Document.created_at.desc()).limit(30)).all()
    payments = db.scalars(select(Payment).where(Payment.account_id == account_id).order_by(Payment.created_at.desc()).limit(30)).all()
    cost = db.scalar(select(func.coalesce(func.sum(LlmUsage.cost_usd), 0)).where(LlmUsage.workspace_id.in_(ws_ids)))
    sub = billing.ensure_subscription(db, account_id)
    return {
        **_user_row(db, u),
        "subscription": {"plan_code": sub.plan_code, "interval": sub.interval, "status": sub.status, "provider": sub.provider,
                         "credits_renew_at": sub.credits_renew_at.isoformat() if sub.credits_renew_at else None},
        "openai_cost_usd": round(float(cost), 4),
        "seats": db.get(Plan, sub.plan_code).seats,
        "members": [{"id": str(x.id), "email": x.email, "full_name": x.full_name, "role": m.role,
                     "suspended": m.suspended_at is not None, "joined": m.joined_at is not None}
                    for m, x in organizations.members(db, account_id)],
        "ledger": [{"id": e.id, "amount": e.amount, "bucket": e.bucket, "kind": e.kind, "description": e.description,
                    "created_at": e.created_at.isoformat()} for e in ledger],
        "recent_documents": [doc_out(d, t) for d, t in docs],
        "payments": [{"id": str(p.id), "provider": p.provider, "description": p.description, "amount_cents": p.amount_cents,
                      "currency": p.currency, "created_at": p.created_at.isoformat()} for p in payments],
    }


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, max_length=160)
    is_active: bool | None = None
    is_superadmin: bool | None = None
    new_password: str | None = Field(default=None, min_length=8, max_length=128)
    email_verified: bool | None = None


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: UserPatch, a: Admin = Depends(get_admin)) -> dict:
    u = _get_user(a.db, user_id)
    if u.id == a.user.id and (body.is_active is False or body.is_superadmin is False):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Vous ne pouvez pas retirer vos propres droits ni vous désactiver")
    if body.full_name is not None:
        u.full_name = body.full_name.strip()
    if body.is_active is not None:
        u.is_active = body.is_active
    if body.is_superadmin is not None:
        u.is_superadmin = body.is_superadmin
    if body.email_verified is not None:
        u.email_verified_at = (u.email_verified_at or now_utc()) if body.email_verified else None
    if body.new_password:
        u.password_hash = hash_password(body.new_password)
    closed = 0
    if body.new_password or body.is_active is False:
        # mot de passe changé ou compte désactivé : toutes les sessions de l'utilisateur sont fermées
        closed = sessions.revoke_all(a.db, u.id, "admin")
    a.db.commit()
    changes = body.model_dump(exclude_none=True)
    if "new_password" in changes:
        changes["new_password"] = "***"
    audit.record("admin.user_update", actor=a.user, target_type="user", target_id=u.id,
                 details={"email": u.email, "changes": changes, "sessions_closed": closed})
    return _user_row(a.db, u)


@router.post("/users/{user_id}/reset-link")
def reset_link(user_id: uuid.UUID, a: Admin = Depends(get_admin)) -> dict:
    """Lien de réinitialisation du mot de passe (valable 1 h, usage unique), à transmettre soi-même à l'utilisateur
    quand aucun service d'e-mails n'est configuré."""
    u = _get_user(a.db, user_id)
    raw = tokens.issue(a.db, u, "reset_password")
    a.db.commit()
    audit.record("admin.reset_link", actor=a.user, target_type="user", target_id=u.id, details={"email": u.email})
    return {"url": f"{settings.frontend_url.rstrip('/')}/reset-password?token={raw}", "expires_in_minutes": 60}


class CreditAdjust(BaseModel):
    amount: int = Field(ge=-1_000_000, le=1_000_000)
    bucket: Literal["monthly", "pack"] = "pack"
    description: str = Field(default="", max_length=200)


@router.post("/users/{user_id}/credits")
def adjust_credits(user_id: uuid.UUID, body: CreditAdjust, a: Admin = Depends(get_admin)) -> dict:
    if body.amount == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Montant nul")
    account_id = _billed_account(a.db, user_id)
    bal = credits.balances(a.db, account_id)
    if body.amount < 0 and bal[body.bucket] + body.amount < 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Solde {body.bucket} insuffisant ({bal[body.bucket]})")
    label = body.description.strip() or ("Bonus" if body.amount > 0 else "Retrait")
    credits.grant(a.db, account_id, body.amount, body.bucket, "adjustment", f"{label} — ajustement par {a.user.email}")
    a.db.commit()
    audit.record("admin.credits_adjust", actor=a.user, target_type="user", target_id=user_id,
                 details={"amount": body.amount, "bucket": body.bucket, "label": label})
    return credits.balances(a.db, account_id)


class PlanSet(BaseModel):
    plan_code: str
    interval: Literal["month", "year"] = "month"


@router.post("/users/{user_id}/plan")
def set_plan(user_id: uuid.UUID, body: PlanSet, a: Admin = Depends(get_admin)) -> dict:
    account_id = _billed_account(a.db, user_id)
    try:
        billing.apply_plan(a.db, account_id, body.plan_code, body.interval, "none" if body.plan_code == "free" else "admin")
    except billing.BillingError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    a.db.commit()
    audit.record("admin.plan_set", actor=a.user, target_type="user", target_id=user_id,
                 details={"plan": body.plan_code, "interval": body.interval})
    return _user_row(a.db, _get_user(a.db, user_id))


# ---------------------------------------------------------------- documents (tous workspaces)

@router.get("/documents")
def all_documents(status_filter: str | None = None, q: str | None = None, limit: int = 100,
                  a: Admin = Depends(get_admin)) -> dict:
    stmt = (select(Document, Template, User.email)
            .outerjoin(Template, Template.id == Document.template_id)
            .outerjoin(User, User.id == Document.uploaded_by))
    if status_filter:
        stmt = stmt.where(Document.status.in_(status_filter.split(",")))
    if q:
        stmt = stmt.where(or_(Document.filename.ilike(f"%{q}%"), User.email.ilike(f"%{q}%")))
    rows = a.db.execute(stmt.order_by(Document.created_at.desc()).limit(min(limit, 300))).all()
    costs = dict(a.db.execute(select(LlmUsage.document_id, func.sum(LlmUsage.cost_usd))
                              .where(LlmUsage.document_id.in_([d.id for d, _, _ in rows])).group_by(LlmUsage.document_id)).all()) if rows else {}
    return {"items": [{**doc_out(d, t), "user_email": e, "cost_usd": round(float(costs.get(d.id) or 0), 4)} for d, t, e in rows]}


# ---------------------------------------------------------------- plans

class PlanIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    description: str = Field(default="", max_length=300)
    price_monthly_cents: int = Field(ge=0)
    price_yearly_cents: int = Field(ge=0)
    monthly_credits: int = Field(ge=0)
    seats: int = Field(ge=1, default=1)
    is_public: bool = True
    custom_templates: bool = False
    accurate_mode: bool = False
    api: bool = False
    chatbot: bool = False
    organizations: bool = False
    highlights: list[str] = Field(default_factory=list, max_length=8)


def _plan_admin_out(p: Plan) -> dict:
    return {"code": p.code, "name": p.name, "description": p.description, "price_monthly_cents": p.price_monthly_cents,
            "price_yearly_cents": p.price_yearly_cents, "monthly_credits": p.monthly_credits, "seats": p.seats,
            "is_public": p.is_public, "features": p.features, "sort_order": p.sort_order}


@router.get("/plans")
def admin_plans(a: Admin = Depends(get_admin)) -> list[dict]:
    return [_plan_admin_out(p) for p in a.db.scalars(select(Plan).order_by(Plan.sort_order)).all()]


@router.put("/plans/{code}")
def update_plan(code: str, body: PlanIn, a: Admin = Depends(get_admin)) -> dict:
    p = a.db.get(Plan, code)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan introuvable")
    p.name, p.description = body.name.strip(), body.description.strip()
    p.price_monthly_cents, p.price_yearly_cents = body.price_monthly_cents, body.price_yearly_cents
    p.monthly_credits, p.seats, p.is_public = body.monthly_credits, body.seats, body.is_public
    p.features = {**(p.features or {}), "custom_templates": body.custom_templates, "accurate_mode": body.accurate_mode,
                  "api": body.api, "chatbot": body.chatbot,
                  "organizations": body.organizations, "highlights": [h.strip() for h in body.highlights if h.strip()]}
    a.db.commit()
    audit.record("admin.plan_update", actor=a.user, target_type="plan", target_id=code,
                 details={"price_monthly_cents": p.price_monthly_cents, "monthly_credits": p.monthly_credits,
                          "seats": p.seats, "organizations": body.organizations})
    return _plan_admin_out(p)


# ---------------------------------------------------------------- modèles OpenAI

class AiModelIn(BaseModel):
    model: str = Field(min_length=2, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:\-]*$")
    price_in: float = Field(gt=0, le=1000)  # USD par million de tokens
    price_out: float = Field(gt=0, le=1000)


class AiModelsIn(BaseModel):
    fast: AiModelIn
    accurate: AiModelIn
    assistant: AiModelIn
    auto_prices: bool = True  # suivre les prix publiés par OpenAI ; sinon, les prix saisis s'appliquent


def _ai_models_out(db: Session) -> dict:
    return {**{role: asdict(m) for role, m in ai_models.current(db).items()}, "auto_prices": ai_models.auto_prices(db),
            "prices": {m: {"price_in": i, "price_out": o} for m, (i, o) in ai_prices.known(db).items()}, **ai_prices.status(db),
            "price_changes": ai_models.price_changes(db)}


@router.get("/ai-models")
def get_ai_models(a: Admin = Depends(get_admin)) -> dict:
    return _ai_models_out(a.db)


@router.post("/ai-models/prices/refresh")
def refresh_ai_prices(a: Admin = Depends(get_admin)) -> dict:
    """Relit tout de suite les prix d'OpenAI, sans attendre la lecture quotidienne du worker."""
    if not ai_models.refresh_prices(a.db):
        raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                            "Les prix d'OpenAI n'ont pas pu être lus : les derniers prix connus restent utilisés")
    return _ai_models_out(a.db)


class PricesSeenIn(BaseModel):
    until: AwareDatetime  # date du dernier changement affiché


@router.post("/ai-models/prices/seen")
def ai_prices_seen(body: PricesSeenIn, a: Admin = Depends(get_admin)) -> dict:
    """Retire du bandeau les changements de prix que l'administrateur vient de voir."""
    ai_prices.mark_seen(a.db, body.until)
    return _ai_models_out(a.db)


@router.get("/ai-models/available")
def available_ai_models(a: Admin = Depends(get_admin)) -> dict:
    """Modèles du compte OpenAI ; une panne d'OpenAI donne une liste vide."""
    try:
        return {"models": llm.available_models()}
    except (llm.LlmError, llm.openai.OpenAIError):
        return {"models": []}


@router.put("/ai-models")
def update_ai_models(body: AiModelsIn, a: Admin = Depends(get_admin)) -> dict:
    """Chaque modèle qui n'est pas déjà en service est essayé pour de vrai ; rien n'est enregistré si l'un d'eux échoue."""
    before, before_auto = ai_models.current(a.db), ai_models.auto_prices(a.db)
    a.db.commit()  # pas de transaction ouverte pendant les appels à OpenAI
    known = {m.model: m.temperature for m in before.values()}
    asked = {role: getattr(body, role) for role in ai_models.ROLES}
    new = sorted({m.model for m in asked.values()} - set(known))
    try:
        with ThreadPoolExecutor(len(ai_models.ROLES)) as pool:
            known |= dict(zip(new, pool.map(llm.probe, new), strict=True))
    except llm.LlmError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    ai_models.save(a.db, {role: ai_models.AiModel(m.model, m.price_in, m.price_out, known[m.model]) for role, m in asked.items()},
                   body.auto_prices)
    details = {role: f"{before[role].model} → {ai_models.label(m)}" for role, m in ai_models.current(a.db).items() if m != before[role]}
    if body.auto_prices != before_auto:
        details["prices"] = "suivi automatique" if body.auto_prices else "saisis à la main"
    audit.record("admin.ai_models_update", actor=a.user, target_type="settings", target_id=ai_models.KEY,
                 details=details)
    return _ai_models_out(a.db)


# ---------------------------------------------------------------- modèles système

def _system_template(db: Session, template_id: uuid.UUID) -> Template:
    t = db.get(Template, template_id)
    if t is None or t.workspace_id is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Modèle système introuvable")
    return t


@router.get("/templates")
def system_templates(a: Admin = Depends(get_admin)) -> list[dict]:
    rows = a.db.execute(
        select(Template, func.count(Document.id)).outerjoin(Document, Document.template_id == Template.id)
        .where(Template.workspace_id.is_(None)).group_by(Template.id).order_by(Template.name)).all()
    return [{**template_out(t, localize=False), "usage": int(n)} for t, n in rows]


@router.post("/templates")
def create_system_template(body: TemplateIn, a: Admin = Depends(get_admin)) -> dict:
    base = slugify(body.name)
    code, i = base, 2
    while a.db.scalar(select(Template.id).where(Template.workspace_id.is_(None), Template.code == code)):
        code, i = f"{base}_{i}", i + 1
    t = Template(workspace_id=None, is_system=True, code=code, name=body.name.strip(), description=body.description,
                 instructions=body.instructions, icon=body.icon, fields=_clean_fields(body.fields), checks=[])
    a.db.add(t)
    a.db.commit()
    audit.record("admin.template_create", actor=a.user, target_type="template", target_id=t.id, details={"name": t.name})
    return template_out(t, localize=False)


@router.put("/templates/{template_id}")
def update_system_template(template_id: uuid.UUID, body: TemplateIn, a: Admin = Depends(get_admin)) -> dict:
    t = _system_template(a.db, template_id)
    fields = _clean_fields(body.fields)
    keys = {f["key"] for f in fields}
    t.name, t.description, t.instructions, t.icon = body.name.strip(), body.description, body.instructions, body.icon
    t.fields = fields
    t.checks = [c for c in t.checks or [] if {c.get("target"), c.get("table"), c.get("end"), c.get("start")} - {None} <= keys]
    a.db.commit()
    audit.record("admin.template_update", actor=a.user, target_type="template", target_id=t.id, details={"name": t.name})
    return template_out(t, localize=False)


@router.delete("/templates/{template_id}")
def delete_system_template(template_id: uuid.UUID, a: Admin = Depends(get_admin)) -> dict:
    t = _system_template(a.db, template_id)
    if t.code == "generique":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Le modèle générique sert de repli à la détection automatique")
    name = t.name
    a.db.delete(t)
    a.db.commit()
    audit.record("admin.template_delete", actor=a.user, target_type="template", target_id=template_id, details={"name": name})
    return {"ok": True}


# ---------------------------------------------------------------- paiements

@router.get("/payments")
def all_payments(a: Admin = Depends(get_admin)) -> list[dict]:
    rows = a.db.execute(
        select(Payment, func.coalesce(func.nullif(User.full_name, ""), User.email))
        .join(AccountMember, (AccountMember.account_id == Payment.account_id) & (AccountMember.role == "owner"))
        .join(User, User.id == AccountMember.user_id)
        .order_by(Payment.created_at.desc()).limit(200)).all()
    return [{"id": str(p.id), "customer": n, "provider": p.provider, "kind": p.kind, "description": p.description,
             "amount_cents": p.amount_cents, "currency": p.currency, "credits": p.credits, "status": p.status,
             "created_at": p.created_at.isoformat()} for p, n in rows]


# ---------------------------------------------------------------- journal d'audit

@router.get("/audit")
def audit_log(action: str | None = None, q: str | None = None, limit: int = 50, offset: int = 0,
              a: Admin = Depends(get_admin)) -> dict:
    """Journal d'audit, le plus récent d'abord. action : préfixe (ex. « auth. », « admin. ») ; q : e-mail ou IP."""
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.startswith(action))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(AuditLog.actor_email.ilike(like), AuditLog.ip.ilike(like), AuditLog.target_id.ilike(like)))
    total = a.db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = a.db.scalars(stmt.order_by(AuditLog.id.desc()).limit(min(max(limit, 1), 200)).offset(max(offset, 0))).all()
    return {"total": total, "items": [
        {"id": r.id, "created_at": r.created_at.isoformat(), "action": r.action, "label": tr(ACTIONS.get(r.action, r.action)),
         "actor_email": r.actor_email, "actor_id": str(r.actor_id) if r.actor_id else None,
         "workspace_id": str(r.workspace_id) if r.workspace_id else None, "target_type": r.target_type,
         "target_id": r.target_id, "ip": r.ip, "user_agent": r.user_agent, "details": r.details} for r in rows]}
