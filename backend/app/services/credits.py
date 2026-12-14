"""Registre de crédits : estimation, réservation, règlement, libération, attribution.

Règles :
- crédits « monthly » (abonnement) consommés en premier, expirés au renouvellement ;
- crédits « pack » (recharges achetées) consommés ensuite ;
- un traitement réserve d'abord une estimation, puis paie le coût réel ; échec = libération totale.
"""
import uuid
from datetime import datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.models import CreditHold, CreditLedger, Document

# ---------------------------------------------------------------- grille

CREDITS_NATIVE_PAGE = 1
CREDITS_SCANNED_PAGE = 2
CREDITS_TABLE_PER_PAGE = 1
ACCURATE_MULTIPLIER = 2
CREDITS_ASSISTANT_MESSAGE = 1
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

def _lock(db: Session, workspace_id: uuid.UUID) -> None:
    """Sérialise les opérations de crédits d'un workspace."""
    db.execute(text("SELECT id FROM workspaces WHERE id = :id FOR UPDATE"), {"id": workspace_id})


def balances(db: Session, workspace_id: uuid.UUID) -> dict:
    rows = db.execute(
        select(CreditLedger.bucket, func.coalesce(func.sum(CreditLedger.amount), 0))
        .where(CreditLedger.workspace_id == workspace_id)
        .group_by(CreditLedger.bucket)
    ).all()
    by_bucket = {b: int(v) for b, v in rows}
    held = db.scalar(
        select(func.coalesce(func.sum(CreditHold.amount), 0)).where(
            CreditHold.workspace_id == workspace_id, CreditHold.status == "active"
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
    }


# ---------------------------------------------------------------- opérations

def grant(
    db: Session,
    workspace_id: uuid.UUID,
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
            workspace_id=workspace_id,
            amount=amount,
            bucket=bucket,
            kind=kind,
            description=description,
            payment_id=payment_id,
            expires_at=expires_at,
        )
    )


def reserve(db: Session, workspace_id: uuid.UUID, document_id: uuid.UUID, amount: int) -> bool:
    _lock(db, workspace_id)
    if balances(db, workspace_id)["available"] < amount:
        return False
    db.add(CreditHold(workspace_id=workspace_id, document_id=document_id, amount=amount))
    return True


def _close_holds(db: Session, workspace_id: uuid.UUID, document_id: uuid.UUID, status: str) -> None:
    holds = db.scalars(
        select(CreditHold).where(
            CreditHold.workspace_id == workspace_id,
            CreditHold.document_id == document_id,
            CreditHold.status == "active",
        )
    ).all()
    for h in holds:
        h.status = status


def release(db: Session, workspace_id: uuid.UUID, document_id: uuid.UUID) -> None:
    _lock(db, workspace_id)
    _close_holds(db, workspace_id, document_id, "released")


def settle(db: Session, workspace_id: uuid.UUID, document_id: uuid.UUID, actual: int, description: str) -> int:
    """Clôt la réservation et débite le coût réel (mensuels d'abord, puis packs). Retourne le montant débité."""
    _lock(db, workspace_id)
    _close_holds(db, workspace_id, document_id, "settled")
    db.flush()
    bal = balances(db, workspace_id)
    to_charge = max(0, min(actual, bal["total"]))
    from_monthly = min(to_charge, max(bal["monthly"], 0))
    from_pack = to_charge - from_monthly
    for bucket, amount in (("monthly", from_monthly), ("pack", from_pack)):
        if amount > 0:
            db.add(
                CreditLedger(
                    workspace_id=workspace_id,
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


def reset_monthly(db: Session, workspace_id: uuid.UUID, new_amount: int, plan_name: str) -> None:
    """Expire les crédits mensuels restants puis attribue ceux du nouveau cycle."""
    _lock(db, workspace_id)
    remaining = balances(db, workspace_id)["monthly"]
    if remaining > 0:
        grant(db, workspace_id, -remaining, "monthly", "expiration", "Expiration des crédits du cycle précédent")
    grant(db, workspace_id, new_amount, "monthly", "grant_monthly", f"Crédits mensuels — plan {plan_name}")
