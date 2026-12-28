"""Registre de crédits : estimation, réservation, règlement, libération, attribution.

Règles :
- une seule réserve par compte client, commune à toutes ses organisations ;
- crédits « monthly » (abonnement) consommés en premier, expirés au renouvellement ;
- crédits « pack » (recharges achetées) consommés ensuite ;
- un traitement réserve d'abord une estimation, puis paie le coût réel ; échec = libération totale ;
- compte dont le propriétaire est super-administrateur : illimité. Sa consommation est inscrite au registre dans la
  réserve « unlimited », hors soldes : ses crédits restent intacts s'il redevient un compte ordinaire.
"""
import uuid
from datetime import datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.models import AccountMember, CreditHold, CreditLedger, Document, User

# ---------------------------------------------------------------- grille

CREDITS_NATIVE_PAGE = 1
CREDITS_SCANNED_PAGE = 2
CREDITS_TABLE_PER_PAGE = 1
ACCURATE_MULTIPLIER = 2
CREDITS_ASSISTANT_MESSAGE = 2
CREDITS_ASSISTANT_SOURCE = 1  # par fichier ou lien lu


def estimate_credits(page_count: int, native_pages: int, has_table: bool, mode: str) -> int:
    pages = max(page_count, 1)
    native = min(native_pages, pages)
    total = native * CREDITS_NATIVE_PAGE + (pages - native) * CREDITS_SCANNED_PAGE
    if has_table:
        total += pages * CREDITS_TABLE_PER_PAGE
    if mode == "accurate":
        total *= ACCURATE_MULTIPLIER
    return max(total, 1)


def assistant_credits(sources: int) -> int:
    return CREDITS_ASSISTANT_MESSAGE + sources * CREDITS_ASSISTANT_SOURCE


# ---------------------------------------------------------------- soldes

def _lock(db: Session, account_id: uuid.UUID) -> None:
    """Sérialise les opérations de crédits d'un compte client."""
    db.execute(text("SELECT id FROM accounts WHERE id = :id FOR UPDATE"), {"id": account_id})


def is_unlimited(db: Session, account_id: uuid.UUID) -> bool:
    """Compte d'un super-administrateur (son propriétaire), organisations et utilisateurs compris."""
    return bool(db.scalar(
        select(User.is_superadmin).join(AccountMember, AccountMember.user_id == User.id)
        .where(AccountMember.account_id == account_id, AccountMember.role == "owner")
    ))


def balances(db: Session, account_id: uuid.UUID) -> dict:
    rows = db.execute(
        select(CreditLedger.bucket, func.coalesce(func.sum(CreditLedger.amount), 0))
        .where(CreditLedger.account_id == account_id)
        .group_by(CreditLedger.bucket)
    ).all()
    by_bucket = {b: int(v) for b, v in rows}
    held = db.scalar(
        select(func.coalesce(func.sum(CreditHold.amount), 0)).where(
            CreditHold.account_id == account_id, CreditHold.status == "active"
        )
    )
    monthly = by_bucket.get("monthly", 0)
    pack = by_bucket.get("pack", 0)
    return {
        "monthly": monthly,
        "pack": pack,
        "held": int(held or 0),
        "total": monthly + pack,
        "available": monthly + pack - int(held or 0),
        "unlimited": is_unlimited(db, account_id),
    }


# ---------------------------------------------------------------- opérations

def grant(
    db: Session,
    account_id: uuid.UUID,
    amount: int,
    bucket: str,
    kind: str,
    description: str,
    payment_id: uuid.UUID | None = None,
    expires_at: datetime | None = None,
) -> None:
    if amount == 0:
        return
    db.add(
        CreditLedger(
            account_id=account_id,
            amount=amount,
            bucket=bucket,
            kind=kind,
            description=description,
            payment_id=payment_id,
            expires_at=expires_at,
        )
    )


def reserve(db: Session, account_id: uuid.UUID, document_id: uuid.UUID, amount: int) -> bool:
    _lock(db, account_id)
    bal = balances(db, account_id)
    if bal["unlimited"]:
        return True
    if bal["available"] < amount:
        return False
    db.add(CreditHold(account_id=account_id, document_id=document_id, amount=amount))
    return True


def _close_holds(db: Session, account_id: uuid.UUID, document_id: uuid.UUID, status: str) -> None:
    holds = db.scalars(
        select(CreditHold).where(
            CreditHold.account_id == account_id,
            CreditHold.document_id == document_id,
            CreditHold.status == "active",
        )
    ).all()
    for h in holds:
        h.status = status


def release(db: Session, account_id: uuid.UUID, document_id: uuid.UUID) -> None:
    _lock(db, account_id)
    _close_holds(db, account_id, document_id, "released")


def settle(db: Session, account_id: uuid.UUID, document_id: uuid.UUID, actual: int, description: str,
           workspace_id: uuid.UUID | None = None, user_id: uuid.UUID | None = None) -> int:
    """Clôt la réservation et débite le coût réel (mensuels d'abord, puis packs). Retourne le montant débité,
    ou consommé sans débit pour un compte illimité."""
    _lock(db, account_id)
    _close_holds(db, account_id, document_id, "settled")
    db.flush()
    bal = balances(db, account_id)
    if bal["unlimited"]:
        to_charge = max(0, actual)
        parts = [("unlimited", to_charge)]
    else:
        to_charge = max(0, min(actual, bal["total"]))
        from_monthly = min(to_charge, max(bal["monthly"], 0))
        parts = [("monthly", from_monthly), ("pack", to_charge - from_monthly)]
    for bucket, amount in parts:
        if amount > 0:
            db.add(
                CreditLedger(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    user_id=user_id,
                    amount=-amount,
                    bucket=bucket,
                    kind="usage",
                    description=description,
                    document_id=document_id,
                )
            )
    return to_charge


def release_orphans(db: Session, older_than: datetime) -> int:
    """Libère les réservations abandonnées sans document (message d'OCR Assistant interrompu par un arrêt de l'API)."""
    return db.execute(
        update(CreditHold).where(
            CreditHold.status == "active", CreditHold.created_at < older_than,
            CreditHold.document_id.not_in(select(Document.id)),
        ).values(status="released").execution_options(synchronize_session=False)
    ).rowcount


def reset_monthly(db: Session, account_id: uuid.UUID, new_amount: int, plan_name: str) -> None:
    """Expire les crédits mensuels restants puis attribue ceux du nouveau cycle."""
    _lock(db, account_id)
    remaining = balances(db, account_id)["monthly"]
    if remaining > 0:
        grant(db, account_id, -remaining, "monthly", "expiration", "Expiration des crédits du cycle précédent")
    grant(db, account_id, new_amount, "monthly", "grant_monthly", f"Crédits mensuels — plan {plan_name}")
