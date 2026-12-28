"""Worker de traitements : file d'attente PostgreSQL, sans Redis ni Docker.

Lancement : python -m app.worker   (plusieurs process possibles en parallèle)
"""
import logging
import signal
import threading
import time
from datetime import timedelta

from dateutil.relativedelta import relativedelta
from sqlalchemy import select, text

from app.core.config import settings
from app.core.database import system_session
from app.models import Document, Job, Plan, Subscription, Workspace, now_utc
from app.services import ai_models, ai_prices, credits, gdpr
from app.services.ocr.pipeline import process_document

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s : %(message)s")
log = logging.getLogger("sahia.worker")

POLL_SECONDS = 2
STALE_AFTER = timedelta(minutes=20)
MAX_ATTEMPTS = 2
_stop = threading.Event()


def claim_job() -> Job | None:
    db = system_session()
    try:
        row = db.execute(
            text("SELECT id FROM jobs WHERE status = 'queued' ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1")
        ).first()
        if not row:
            db.rollback()
            return None
        job = db.get(Job, row[0])
        job.status, job.attempts, job.locked_at = "running", job.attempts + 1, now_utc()
        db.commit()
        return job
    finally:
        db.close()


def run_job(job: Job) -> None:
    db = system_session()
    try:
        process_document(db, job.document_id, job.workspace_id)
        status, error = "done", None
    except Exception as exc:
        status, error = "failed", str(exc)[:1000]
    finally:
        db.close()
    db = system_session()
    try:
        j = db.get(Job, job.id)
        j.status, j.error, j.finished_at = status, error, now_utc()
        db.commit()
        log.info("Job %s → %s", job.id, status)
    finally:
        db.close()


def recover_stale_jobs() -> None:
    db = system_session()
    try:
        stale = db.scalars(
            select(Job).where(Job.status == "running", Job.locked_at < now_utc() - STALE_AFTER).with_for_update()
        ).all()
        for job in stale:
            if job.attempts < MAX_ATTEMPTS:
                job.status = "queued"
            else:
                job.status, job.error, job.finished_at = "failed", "Délai dépassé", now_utc()
                doc = db.get(Document, job.document_id)
                if doc:
                    doc.status, doc.error = "failed", "Délai de traitement dépassé"
                    credits.release(db, db.get(Workspace, job.workspace_id).account_id, job.document_id)
        db.commit()
    finally:
        db.close()


def renew_credits() -> None:
    """Renouvellement mensuel des crédits (tous plans, y compris annuels et gratuit)."""
    db = system_session()
    try:
        due = db.scalars(
            select(Subscription).where(Subscription.credits_renew_at <= now_utc()).with_for_update(skip_locked=True)
        ).all()
        for sub in due:
            if sub.plan_code != "free" and sub.status == "canceled":
                sub.plan_code, sub.provider, sub.provider_subscription_id = "free", "none", None
                sub.status, sub.interval = "active", "month"
            if sub.status != "active":
                sub.credits_renew_at = now_utc() + timedelta(days=1)  # paiement en attente : on réessaie demain
                continue
            plan = db.get(Plan, sub.plan_code)
            credits.reset_monthly(db, sub.account_id, plan.monthly_credits, plan.name)
            while sub.credits_renew_at <= now_utc():
                sub.credits_renew_at = sub.credits_renew_at + relativedelta(months=1)
            log.info("Crédits renouvelés : compte %s (%s)", sub.account_id, plan.code)
        db.commit()
    finally:
        db.close()


def release_orphan_holds() -> None:
    db = system_session()
    try:
        credits.release_orphans(db, now_utc() - STALE_AFTER)
        db.commit()
    finally:
        db.close()


def loop(worker_name: str) -> None:
    log.info("%s prêt", worker_name)
    while not _stop.is_set():
        job = claim_job()
        if job is None:
            _stop.wait(POLL_SECONDS)
            continue
        log.info("%s traite le job %s (document %s)", worker_name, job.id, job.document_id)
        run_job(job)


def purge() -> None:
    """Durées de conservation RGPD (documents selon le plan, sessions, jetons, journal d'audit)."""
    db = system_session()
    try:
        gdpr.purge(db)
    finally:
        db.close()


def follow_ai_prices() -> None:
    """Prix publics d'OpenAI, relus une fois par jour."""
    db = system_session()
    try:
        if ai_prices.due(db):
            ai_models.refresh_prices(db)
    finally:
        db.close()


def maintenance_loop() -> None:
    last_purge = 0.0
    while not _stop.is_set():
        try:
            recover_stale_jobs()
            renew_credits()
            release_orphan_holds()
            if time.monotonic() - last_purge > 3600:  # purge horaire
                purge()
                last_purge = time.monotonic()
            follow_ai_prices()
        except Exception:
            log.exception("Erreur de maintenance")
        _stop.wait(60)


def main() -> None:
    concurrency = max(1, settings.worker_concurrency)
    signal.signal(signal.SIGINT, lambda *_: _stop.set())
    signal.signal(signal.SIGTERM, lambda *_: _stop.set())
    threads = [threading.Thread(target=maintenance_loop, daemon=True)]
    threads += [threading.Thread(target=loop, args=(f"worker-{i + 1}",), daemon=True) for i in range(concurrency)]
    for t in threads:
        t.start()
    log.info("SAH-IA OCR worker démarré (%d traitements en parallèle). Ctrl+C pour arrêter.", concurrency)
    while not _stop.is_set():
        time.sleep(0.5)


if __name__ == "__main__":
    main()
