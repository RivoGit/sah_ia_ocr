"""Facturation : abonnements et packs de crédits.

Architecture « PaymentProvider » : Stripe (cartes Visa, Mastercard, Amex…) aujourd'hui,
PayPal et mobile money (MVola, Orange Money, Airtel Money) en adaptateurs ultérieurs.
Sans clé Stripe en développement, un fournisseur « simulé » applique directement les achats pour tester.
"""
import uuid
from datetime import UTC, datetime

from dateutil.relativedelta import relativedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Payment, Plan, Subscription, User, now_utc
from app.seed import PACKS
from app.services import credits

PACK_VALIDITY_MONTHS = 12


class BillingError(Exception):
    pass


def get_pack(code: str) -> dict:
    for p in PACKS:
        if p["code"] == code:
            return p
    raise BillingError("Pack inconnu")


def ensure_subscription(db: Session, account_id: uuid.UUID) -> Subscription:
    sub = db.scalar(select(Subscription).where(Subscription.account_id == account_id))
    if sub is None:
        sub = Subscription(account_id=account_id, plan_code="free", credits_renew_at=now_utc() + relativedelta(months=1))
        db.add(sub)
        db.flush()
    return sub


# ---------------------------------------------------------------- effets métier (communs à tous les fournisseurs)

def apply_plan(db: Session, account_id: uuid.UUID, plan_code: str, interval: str, provider: str,
               customer_id: str | None = None, subscription_id: str | None = None,
               period_end: datetime | None = None) -> None:
    """Active un plan : crédits du nouveau plan immédiatement, cycle de renouvellement réinitialisé."""
    plan = db.get(Plan, plan_code)
    if plan is None:
        raise BillingError("Plan inconnu")
    sub = ensure_subscription(db, account_id)
    changed = sub.plan_code != plan_code or sub.status != "active"
    sub.plan_code, sub.interval, sub.provider, sub.status = plan_code, interval, provider, "active"
    sub.cancel_at_period_end = False
    sub.provider_customer_id = customer_id or sub.provider_customer_id
    sub.provider_subscription_id = subscription_id or sub.provider_subscription_id
    sub.current_period_end = period_end
    if changed:
        credits.reset_monthly(db, account_id, plan.monthly_credits, plan.name)
        sub.credits_renew_at = now_utc() + relativedelta(months=1)


def record_payment(db: Session, account_id: uuid.UUID, provider: str, ref: str, kind: str, description: str,
                   amount_cents: int, credits_amount: int = 0, meta: dict | None = None) -> Payment | None:
    """Enregistre un paiement (idempotent sur la référence fournisseur)."""
    if db.scalar(select(Payment).where(Payment.provider_ref == ref)):
        return None
    payment = Payment(account_id=account_id, provider=provider, provider_ref=ref, kind=kind,
                      description=description, amount_cents=amount_cents, currency=settings.currency,
                      credits=credits_amount, meta=meta or {})
    db.add(payment)
    db.flush()
    return payment


def apply_pack(db: Session, account_id: uuid.UUID, pack_code: str, provider: str, ref: str, amount_cents: int) -> None:
    pack = get_pack(pack_code)
    payment = record_payment(db, account_id, provider, ref, "pack", pack["name"], amount_cents, pack["credits"])
    if payment is None:
        return  # déjà traité
    credits.grant(db, account_id, pack["credits"], "pack", "purchase", f"Achat {pack['name']}",
                  payment_id=payment.id, expires_at=now_utc() + relativedelta(months=PACK_VALIDITY_MONTHS))


def plan_price_cents(plan: Plan, interval: str) -> int:
    return plan.price_yearly_cents if interval == "year" else plan.price_monthly_cents


# ---------------------------------------------------------------- Stripe

def _stripe():
    import stripe

    stripe.api_key = settings.stripe_secret_key
    return stripe


def _stripe_price(plan: Plan, interval: str) -> str:
    """Retrouve (ou crée) le prix Stripe du plan via un lookup_key stable."""
    stripe = _stripe()
    key = f"sahia_{plan.code}_{interval}_{plan_price_cents(plan, interval)}"
    found = stripe.Price.list(lookup_keys=[key], limit=1)
    if found.data:
        return found.data[0].id
    products = stripe.Product.search(query=f"metadata['sahia_plan']:'{plan.code}'")
    product = products.data[0] if products.data else stripe.Product.create(
        name=f"SAH-IA OCR — {plan.name}", metadata={"sahia_plan": plan.code})
    price = stripe.Price.create(product=product.id, currency=settings.currency, lookup_key=key,
                                unit_amount=plan_price_cents(plan, interval),
                                recurring={"interval": interval}, metadata={"sahia_plan": plan.code})
    return price.id


def _stripe_customer(db: Session, sub: Subscription, user: User) -> str:
    if (sub.provider_customer_id or "").startswith("cus_"):
        return sub.provider_customer_id
    customer = _stripe().Customer.create(email=user.email, name=user.full_name or None,
                                         metadata={"account_id": str(sub.account_id)})
    sub.provider_customer_id = customer.id
    db.flush()
    return customer.id


def checkout(db: Session, account_id: uuid.UUID, user: User, kind: str, code: str, interval: str = "month") -> dict:
    """Retourne {"url": ...} vers la page de paiement, ou {"simulated": True} en mode test local."""
    if kind == "plan":
        plan = db.get(Plan, code)
        if plan is None or code == "free":
            raise BillingError("Plan invalide")
        if interval not in ("month", "year"):
            raise BillingError("Périodicité invalide")
    else:
        get_pack(code)

    if settings.billing_simulated:
        ref = f"sim_{uuid.uuid4().hex}"
        if kind == "plan":
            plan = db.get(Plan, code)
            record_payment(db, account_id, "simulated", ref, "subscription",
                           f"Abonnement {plan.name} ({'annuel' if interval == 'year' else 'mensuel'})",
                           plan_price_cents(plan, interval))
            apply_plan(db, account_id, code, interval, "simulated", subscription_id=ref)
        else:
            apply_pack(db, account_id, code, "simulated", ref, get_pack(code)["price_cents"])
        db.commit()
        return {"simulated": True}

    if not settings.stripe_secret_key:
        raise BillingError("Paiement indisponible : Stripe n'est pas configuré")

    stripe = _stripe()
    sub = ensure_subscription(db, account_id)
    customer = _stripe_customer(db, sub, user)
    db.commit()
    meta = {"account_id": str(account_id), "kind": kind, "code": code, "interval": interval}
    success = f"{settings.frontend_url}/app/billing?checkout=success"
    cancel = f"{settings.frontend_url}/app/billing?checkout=cancel"

    if kind == "plan":
        plan = db.get(Plan, code)
        # déjà abonné via Stripe : changement de plan sur l'abonnement existant (avec prorata)
        if sub.provider == "stripe" and sub.provider_subscription_id and sub.status == "active":
            current = stripe.Subscription.retrieve(sub.provider_subscription_id)
            stripe.Subscription.modify(
                sub.provider_subscription_id,
                items=[{"id": current["items"]["data"][0]["id"], "price": _stripe_price(plan, interval)}],
                proration_behavior="create_prorations",
                metadata=meta,
            )
            return {"updated": True}
        session = stripe.checkout.Session.create(
            mode="subscription", customer=customer,
            line_items=[{"price": _stripe_price(plan, interval), "quantity": 1}],
            subscription_data={"metadata": meta}, metadata=meta,
            success_url=success, cancel_url=cancel, allow_promotion_codes=True,
        )
    else:
        pack = get_pack(code)
        session = stripe.checkout.Session.create(
            mode="payment", customer=customer,
            line_items=[{"quantity": 1, "price_data": {
                "currency": settings.currency, "unit_amount": pack["price_cents"],
                "product_data": {"name": f"SAH-IA OCR — {pack['name']} ({pack['credits']} crédits)"}}}],
            metadata=meta, success_url=success, cancel_url=cancel,
        )
    return {"url": session.url}


def portal(db: Session, account_id: uuid.UUID) -> dict:
    sub = ensure_subscription(db, account_id)
    if settings.billing_simulated or sub.provider != "stripe" or not sub.provider_customer_id:
        raise BillingError("Aucun abonnement Stripe à gérer")
    session = _stripe().billing_portal.Session.create(
        customer=sub.provider_customer_id, return_url=f"{settings.frontend_url}/app/billing")
    return {"url": session.url}


def cancel_simulated(db: Session, account_id: uuid.UUID) -> None:
    sub = ensure_subscription(db, account_id)
    if sub.provider != "simulated":
        raise BillingError("Utilisez le portail de paiement pour gérer cet abonnement")
    sub.status = "canceled"
    sub.cancel_at_period_end = True


def _ts(value) -> datetime | None:
    return datetime.fromtimestamp(value, UTC) if value else None


def handle_stripe_event(db: Session, payload: bytes, signature: str) -> str:
    stripe = _stripe()
    event = stripe.Webhook.construct_event(payload, signature, settings.stripe_webhook_secret)
    obj = event["data"]["object"]
    etype = event["type"]
    meta = obj.get("metadata") or {}

    if etype == "checkout.session.completed" and obj.get("payment_status") in ("paid", "no_payment_required"):
        # abonnements créés avant les organisations : « workspace_id », de même valeur que le compte
        account = uuid.UUID(meta.get("account_id") or meta["workspace_id"])
        if meta.get("kind") == "pack":
            apply_pack(db, account, meta["code"], "stripe", obj["id"], obj.get("amount_total") or 0)
        elif meta.get("kind") == "plan":
            sub_obj = stripe.Subscription.retrieve(obj["subscription"])
            apply_plan(db, account, meta["code"], meta.get("interval", "month"), "stripe",
                       customer_id=obj.get("customer"), subscription_id=obj["subscription"],
                       period_end=_ts(sub_obj.get("current_period_end")))
            plan = db.get(Plan, meta["code"])
            record_payment(db, account, "stripe", obj["id"], "subscription", f"Abonnement {plan.name}",
                           obj.get("amount_total") or 0)

    elif etype == "invoice.paid" and obj.get("billing_reason") in ("subscription_cycle", "subscription_update"):
        sub = db.scalar(select(Subscription).where(Subscription.provider_subscription_id == obj.get("subscription")))
        if sub:
            plan = db.get(Plan, sub.plan_code)
            record_payment(db, sub.account_id, "stripe", obj["id"], "subscription",
                           f"Abonnement {plan.name}", obj.get("amount_paid") or 0)

    elif etype == "customer.subscription.updated":
        sub = db.scalar(select(Subscription).where(Subscription.provider_subscription_id == obj["id"]))
        if sub:
            status = obj.get("status")
            sub.status = "active" if status in ("active", "trialing") else ("past_due" if status in (
                "past_due", "unpaid", "incomplete") else "canceled")
            sub.cancel_at_period_end = bool(obj.get("cancel_at_period_end"))
            sub.current_period_end = _ts(obj.get("current_period_end"))
            new_code = meta.get("code")
            if new_code and new_code != sub.plan_code and sub.status == "active":
                apply_plan(db, sub.account_id, new_code, meta.get("interval", sub.interval), "stripe",
                           subscription_id=obj["id"], period_end=sub.current_period_end)

    elif etype == "customer.subscription.deleted":
        sub = db.scalar(select(Subscription).where(Subscription.provider_subscription_id == obj["id"]))
        if sub:
            sub.status = "canceled"
            sub.credits_renew_at = min(sub.credits_renew_at, now_utc())  # repasse au plan gratuit au prochain cycle

    db.commit()
    return etype
