"""RGPD : export des données d'un compte, suppression du compte, purge automatique (durées de conservation).

- Export (droit d'accès / portabilité) : archive ZIP produite à la volée, sans fichier temporaire en clair.
- Suppression (droit à l'effacement) : organisations et utilisateurs du compte, documents, fichiers, données extraites, crédits,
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

from sqlalchemy import cast, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import scope_session
from app.models import (
    Account,
    AccountMember,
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
    now_utc,
)
from app.services import organizations, storage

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


def _personal_files(db: Session, user: User) -> dict[str, bytes]:
    """Données propres à la personne : profil, sessions et historique de sécurité."""
    return {
        "securite.json": _dump({
            "sessions": [{"ouverte_le": _iso(s.created_at), "derniere_activite": _iso(s.last_used_at), "ip": s.ip,
                          "navigateur": s.user_agent, "fermee_le": _iso(s.revoked_at)}
                         for s in db.scalars(select(UserSession).where(UserSession.user_id == user.id))],
            "evenements": [{"date": _iso(a.created_at), "action": a.action, "ip": a.ip, "details": a.details}
                           for a in db.scalars(select(AuditLog).where(AuditLog.actor_id == user.id).order_by(AuditLog.id))],
        }),
    }


def _dump(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str).encode()


def export_archive(db: Session, user: User, member: AccountMember) -> Iterator[bytes]:
    """Archive ZIP. Propriétaire : toutes ses organisations, JSON lisibles + fichiers d'origine déchiffrés.
    Utilisateur invité : ses données personnelles ; les documents appartiennent au compte du propriétaire."""
    account_id = member.account_id
    profile = {"id": user.id, "email": user.email, "nom": user.full_name, "cree_le": _iso(user.created_at),
               "email_confirme_le": _iso(user.email_verified_at)}
    paths: list[tuple[str, str]] = []
    if member.role != "owner":
        files = {
            "LISEZ-MOI.txt": (
                "Export de vos données SAH-IA OCR (article 15 et 20 du RGPD).\n\n"
                "compte.json        : votre profil et les organisations auxquelles vous avez accès\n"
                "securite.json      : vos sessions et l'historique de sécurité de votre compte\n\n"
                "Les documents des organisations appartiennent au propriétaire du compte : adressez-lui votre demande.\n"
            ).encode(),
            "compte.json": _dump({"utilisateur": profile,
                                  "organisations": [{"id": w.id, "nom": w.name} for w in organizations.visible_to(db, member)]}),
            **_personal_files(db, user),
        }
        yield from _zip(files, paths)
        return

    sub = db.scalar(select(Subscription).where(Subscription.account_id == account_id))
    orgs = organizations.all_of(db, account_id)
    names = {w.id: w.name for w in orgs}
    documents, templates_out = [], []
    for ws in orgs:  # la base ne montre qu'une organisation à la fois
        scope_session(db, ws.id, account_id)
        docs = db.scalars(select(Document).where(Document.workspace_id == ws.id).order_by(Document.created_at)).all()
        extractions = {e.document_id: e for e in db.scalars(select(Extraction).where(Extraction.workspace_id == ws.id))}
        templates = {t.id: t for t in db.scalars(select(Template))}
        documents += [{
            "organisation": ws.name, "id": d.id, "fichier": d.filename, "type": d.mime_type, "taille_octets": d.size_bytes,
            "pages": d.page_count, "importe_le": _iso(d.created_at), "traite_le": _iso(d.processed_at), "statut": d.status,
            "mode": d.mode, "modele": templates[d.template_id].name if d.template_id in templates else None,
            "credits_debites": d.credits_charged,
            "donnees_extraites": extractions[d.id].data if d.id in extractions else None,
            "signalements": extractions[d.id].issues if d.id in extractions else None,
        } for d in docs]
        templates_out += [{"organisation": ws.name, "id": t.id, "nom": t.name, "description": t.description,
                           "consignes": t.instructions, "champs": t.fields, "controles": t.checks}
                          for t in templates.values() if t.workspace_id == ws.id]
        paths += [(f"fichiers/{str(d.id)[:8]}_{_safe(d.filename)}", d.storage_path) for d in docs]
    scope_session(db, None, account_id)

    files = {
        "LISEZ-MOI.txt": (
            "Export de vos données SAH-IA OCR (article 15 et 20 du RGPD).\n\n"
            "compte.json        : votre profil, vos organisations, vos utilisateurs et votre abonnement\n"
            "documents.json     : vos documents et les données extraites (corrections comprises)\n"
            "modeles.json       : vos modèles personnalisés\n"
            "credits.json       : l'historique de vos crédits\n"
            "paiements.json     : vos paiements\n"
            "securite.json      : vos sessions et l'historique de sécurité de votre compte\n"
            "fichiers/          : les fichiers que vous avez importés, tels quels\n"
        ).encode(),
        "compte.json": _dump({
            "utilisateur": profile,
            "organisations": [{"id": w.id, "nom": w.name, "cree_le": _iso(w.created_at)} for w in orgs],
            "utilisateurs": [{"email": u.email, "nom": u.full_name, "role": m.role, "ajoute_le": _iso(m.created_at),
                              "suspendu_le": _iso(m.suspended_at),
                              "organisations": [w.name for w in organizations.visible_to(db, m)]}
                             for m, u in organizations.members(db, account_id)],
            "abonnement": {"plan": sub.plan_code, "periodicite": sub.interval, "statut": sub.status,
                           "prestataire": sub.provider, "fin_de_periode": _iso(sub.current_period_end)} if sub else None,
        }),
        "documents.json": _dump(documents),
        "modeles.json": _dump(templates_out),
        "credits.json": _dump([{"date": _iso(e.created_at), "montant": e.amount, "type": e.kind, "reserve": e.bucket,
                                "description": e.description, "organisation": names.get(e.workspace_id)}
                               for e in db.scalars(select(CreditLedger).where(CreditLedger.account_id == account_id)
                                                   .order_by(CreditLedger.id))]),
        "paiements.json": _dump([{"date": _iso(p.created_at), "description": p.description, "montant_centimes": p.amount_cents,
                                  "devise": p.currency, "statut": p.status, "prestataire": p.provider}
                                 for p in db.scalars(select(Payment).where(Payment.account_id == account_id))]),
        **_personal_files(db, user),
    }
    yield from _zip(files, paths)


def _zip(files: dict[str, bytes], paths: list[tuple[str, str]]) -> Iterator[bytes]:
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


def delete_user(db: Session, user: User) -> None:
    """Supprime un utilisateur ; ses documents restent à l'organisation, sans son nom. Ne valide pas."""
    # traces de sécurité conservées (12 mois) mais sans l'adresse e-mail
    db.execute(update(AuditLog).where(or_(AuditLog.actor_id == user.id, func.lower(AuditLog.actor_email) == user.email.lower()))
               .values(actor_email=pseudonym(user.email)))
    db.execute(update(AuditLog).where(AuditLog.target_type == "user", AuditLog.target_id == str(user.id),
                                      AuditLog.details.has_key("email"))
               .values(details=AuditLog.details.op("||")(cast({"email": pseudonym(user.email)}, JSONB))))
    db.flush()
    db.delete(user)  # sessions, jetons et accès supprimés en cascade ; documents et crédits : auteur effacé
    db.flush()


def delete_account(db: Session, account_id: uuid.UUID) -> dict:
    """Supprime le compte client : toutes ses organisations, leurs fichiers et tous ses utilisateurs. Ne valide pas."""
    paths: list[str] = []
    for ws in organizations.all_of(db, account_id):
        scope_session(db, ws.id, account_id)
        paths += db.scalars(select(Document.storage_path).where(Document.workspace_id == ws.id))
    scope_session(db, None, account_id)
    users = [u for _, u in organizations.members(db, account_id)]
    db.execute(delete(Account).where(Account.id == account_id))  # organisations, documents, crédits, abonnement… en cascade
    for user in users:
        delete_user(db, user)
    return {"documents": len(paths), "users": len(users), "paths": paths}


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
        ws_ids = (select(Workspace.id).join(Subscription, Subscription.account_id == Workspace.account_id)
                  .where(Subscription.plan_code == code))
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
