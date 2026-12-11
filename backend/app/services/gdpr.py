"""RGPD : export des données d'un compte, suppression du compte, purge automatique (durées de conservation).

- Export (droit d'accès / portabilité) : archive ZIP produite à la volée, sans fichier temporaire en clair.
- Suppression (droit à l'effacement) : espace de travail, documents, fichiers, données extraites, crédits,
  sessions et compte. Le journal d'audit garde la trace de l'action avec une identité pseudonymisée.
- Purge : documents au-delà de l'historique du plan, jetons et sessions expirés, journal d'audit ancien.
"""
import hashlib
import json
import logging
import re
import uuid
import zipfile
from collections.abc import Iterator
from datetime import timedelta

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    AuditLog,
    CreditLedger,
    Document,
    Extraction,
    Job,
    Payment,
    Plan,
    Subscription,
    Template,
    User,
    UserSession,
    UserToken,
    Workspace,
    WorkspaceMember,
    now_utc,
)
from app.services import storage

log = logging.getLogger("sahia.gdpr")

AUDIT_RETENTION = timedelta(days=365)      # traces de sécurité : 12 mois
SESSION_RETENTION = timedelta(days=30)     # sessions fermées ou expirées
TOKEN_RETENTION = timedelta(days=7)        # liens e-mail utilisés ou expirés
JOB_RETENTION = timedelta(days=30)         # tâches de traitement terminées
OUTBOX_RETENTION = timedelta(days=7)       # e-mails écrits en local (développement)


def _iso(d):
    return d.isoformat() if d else None


# ---------------------------------------------------------------- export

class _Sink:
    """Flux en écriture seule (non positionnable) : zipfile écrit alors l'archive en continu."""

    def __init__(self) -> None:
        self.chunks: list[bytes] = []

    def write(self, b: bytes) -> int:
        self.chunks.append(bytes(b))
        return len(b)

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        out, self.chunks = b"".join(self.chunks), []
        return out


def _safe(name: str) -> str:
    return re.sub(r"[^\w.\- ()]", "_", name)[:120] or "document"


def export_archive(db: Session, user: User, workspace_id: uuid.UUID) -> Iterator[bytes]:
    """Archive ZIP de toutes les données du compte : JSON lisibles + fichiers d'origine déchiffrés."""
    ws = db.get(Workspace, workspace_id)
    sub = db.scalar(select(Subscription).where(Subscription.workspace_id == workspace_id))
    docs = db.scalars(select(Document).where(Document.workspace_id == workspace_id).order_by(Document.created_at)).all()
    extractions = {e.document_id: e for e in db.scalars(select(Extraction).where(Extraction.workspace_id == workspace_id))}
    templates = {t.id: t for t in db.scalars(select(Template))}

    def dump(obj) -> bytes:
        return json.dumps(obj, ensure_ascii=False, indent=2, default=str).encode()

    files: dict[str, bytes | Iterator] = {
        "LISEZ-MOI.txt": (
            "Export de vos données SAH-IA OCR (article 15 et 20 du RGPD).\n\n"
            "compte.json        : votre profil, votre espace et votre abonnement\n"
            "documents.json     : vos documents et les données extraites (corrections comprises)\n"
            "modeles.json       : vos modèles personnalisés\n"
            "credits.json       : l'historique de vos crédits\n"
            "paiements.json     : vos paiements\n"
            "securite.json      : vos sessions et l'historique de sécurité de votre compte\n"
            "fichiers/          : les fichiers que vous avez importés, tels quels\n"
        ).encode(),
        "compte.json": dump({
            "utilisateur": {"id": user.id, "email": user.email, "nom": user.full_name, "cree_le": _iso(user.created_at),
                            "email_confirme_le": _iso(user.email_verified_at)},
            "espace": {"id": ws.id, "nom": ws.name, "cree_le": _iso(ws.created_at)} if ws else None,
            "abonnement": {"plan": sub.plan_code, "periodicite": sub.interval, "statut": sub.status,
                           "prestataire": sub.provider, "fin_de_periode": _iso(sub.current_period_end)} if sub else None,
        }),
        "documents.json": dump([{
            "id": d.id, "fichier": d.filename, "type": d.mime_type, "taille_octets": d.size_bytes, "pages": d.page_count,
            "importe_le": _iso(d.created_at), "traite_le": _iso(d.processed_at), "statut": d.status, "mode": d.mode,
            "modele": templates[d.template_id].name if d.template_id in templates else None,
            "credits_debites": d.credits_charged,
            "donnees_extraites": extractions[d.id].data if d.id in extractions else None,
            "signalements": extractions[d.id].issues if d.id in extractions else None,
        } for d in docs]),
        "modeles.json": dump([{"id": t.id, "nom": t.name, "description": t.description, "consignes": t.instructions,
                               "champs": t.fields, "controles": t.checks}
                              for t in templates.values() if t.workspace_id == workspace_id]),
        "credits.json": dump([{"date": _iso(e.created_at), "montant": e.amount, "type": e.kind, "reserve": e.bucket,
                               "description": e.description}
                              for e in db.scalars(select(CreditLedger).where(CreditLedger.workspace_id == workspace_id)
                                                  .order_by(CreditLedger.id))]),
        "paiements.json": dump([{"date": _iso(p.created_at), "description": p.description, "montant_centimes": p.amount_cents,
                                 "devise": p.currency, "statut": p.status, "prestataire": p.provider}
                                for p in db.scalars(select(Payment).where(Payment.workspace_id == workspace_id))]),
        "securite.json": dump({
            "sessions": [{"ouverte_le": _iso(s.created_at), "derniere_activite": _iso(s.last_used_at), "ip": s.ip,
                          "navigateur": s.user_agent, "fermee_le": _iso(s.revoked_at)}
                         for s in db.scalars(select(UserSession).where(UserSession.user_id == user.id))],
            "evenements": [{"date": _iso(a.created_at), "action": a.action, "ip": a.ip, "details": a.details}
                           for a in db.scalars(select(AuditLog).where(AuditLog.actor_id == user.id).order_by(AuditLog.id))],
        }),
    }
    paths = [(f"fichiers/{str(d.id)[:8]}_{_safe(d.filename)}", d.storage_path) for d in docs]

    sink = _Sink()
    with zipfile.ZipFile(sink, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
            yield sink.take()
        for name, rel in paths:
            try:
                zf.writestr(name, storage.read_bytes(rel), compress_type=zipfile.ZIP_STORED)
            except FileNotFoundError:
                zf.writestr(name + ".introuvable.txt", b"Fichier absent du stockage.")
            yield sink.take()
    yield sink.take()


# ---------------------------------------------------------------- suppression du compte

def pseudonym(email: str) -> str:
    return "supprime-" + hashlib.sha256(email.lower().encode()).hexdigest()[:10]


def delete_account(db: Session, user: User, workspace_id: uuid.UUID) -> dict:
    """Supprime l'espace de travail (s'il appartient à l'utilisateur), ses fichiers et le compte. Ne valide pas."""
    ws = db.get(Workspace, workspace_id)
    paths: list[str] = []
    if ws is not None and ws.owner_id == user.id:
        paths = list(db.scalars(select(Document.storage_path).where(Document.workspace_id == workspace_id)))
        db.delete(ws)  # documents, extractions, crédits, abonnement… supprimés en cascade
    else:
        db.execute(delete(WorkspaceMember).where(WorkspaceMember.user_id == user.id))
    db.execute(update(Document).where(Document.uploaded_by == user.id).values(uploaded_by=None))
    # traces de sécurité conservées (12 mois) mais sans l'adresse e-mail
    db.execute(update(AuditLog).where(or_(AuditLog.actor_id == user.id, func.lower(AuditLog.actor_email) == user.email.lower()))
               .values(actor_email=pseudonym(user.email)))
    db.flush()
    db.delete(user)  # sessions et jetons supprimés en cascade
    db.flush()
    return {"documents": len(paths), "paths": paths}


def delete_files(paths: list[str]) -> None:
    for rel in paths:
        storage.delete_file(rel)


# ---------------------------------------------------------------- purge automatique

def purge(db: Session) -> dict:
    """Applique les durées de conservation. À appeler avec une session système (toutes les données)."""
    now = now_utc()
    stats = {"documents": 0, "sessions": 0, "tokens": 0, "audit": 0, "jobs": 0}

    # documents plus anciens que l'historique du plan (history_days ; None = illimité)
    plans = {p.code: (p.features or {}).get("history_days") for p in db.scalars(select(Plan))}
    for code, days in plans.items():
        if not days:
            continue
        ws_ids = select(Subscription.workspace_id).where(Subscription.plan_code == code)
        old = db.scalars(select(Document).where(
            Document.workspace_id.in_(ws_ids), Document.created_at < now - timedelta(days=int(days)),
            Document.status.not_in(("queued", "processing")))).all()
        paths = [d.storage_path for d in old]
        for d in old:
            db.delete(d)
        db.flush()
        db.commit()
        delete_files(paths)
        stats["documents"] += len(old)

    stats["sessions"] = db.execute(delete(UserSession).where(
        (UserSession.revoked_at < now - SESSION_RETENTION) | (UserSession.expires_at < now - SESSION_RETENTION))).rowcount
    stats["tokens"] = db.execute(delete(UserToken).where(
        (UserToken.expires_at < now - TOKEN_RETENTION) | (UserToken.used_at < now - TOKEN_RETENTION))).rowcount
    stats["audit"] = db.execute(delete(AuditLog).where(AuditLog.created_at < now - AUDIT_RETENTION)).rowcount
    stats["jobs"] = db.execute(delete(Job).where(Job.status.in_(("done", "failed")),
                                                 Job.finished_at < now - JOB_RETENTION)).rowcount
    db.commit()

    if settings.is_dev:  # e-mails écrits en local
        from app.services.mailer import OUTBOX
        for f in OUTBOX.glob("*.eml") if OUTBOX.exists() else []:
            if f.stat().st_mtime < (now - OUTBOX_RETENTION).timestamp():
                f.unlink(missing_ok=True)

    if any(stats.values()):
        log.info("Purge RGPD : %s", stats)
    return stats
