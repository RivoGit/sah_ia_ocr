"""Traitement complet d'un document : lecture → classification → extraction → contrôles → règlement des crédits."""
import logging
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import scope_session
from app.models import Document, Extraction, LlmUsage, Template, Workspace, now_utc
from app.services import credits, storage
from app.services.ocr import document_reader as reader
from app.services.ocr import ledger
from app.services.ocr.extractor import classify, extract
from app.services.ocr.labels import fill_account_labels
from app.services.ocr.rowpages import assign_row_pages
from app.services.ocr.llm import UsageTracker
from app.services.ocr.validator import validate

log = logging.getLogger("sahia.pipeline")


def template_dict(t: Template) -> dict:
    return {"id": t.id, "code": t.code, "name": t.name, "description": t.description,
            "instructions": t.instructions, "fields": t.fields, "checks": t.checks}


def has_table(fields: list[dict]) -> bool:
    return any(f.get("type") == "table" for f in fields)


# Même document que « Grand livre comptable » mais détail différent : à choisir à l'import, jamais détecté automatiquement.
MANUAL_ONLY = {"grand_livre_ecritures"}


def extract_data(path: reader.Source, pages: list[reader.PageContent], template: dict, mode: str,
                 tracker: UsageTracker) -> dict:
    """Extraction par l'IA, sauf les écritures d'un grand livre natif : lues directement et contrôlées par les totaux."""
    table = ledger.entries_field(template["fields"])
    if table is None:
        return extract(path, pages, template, mode, tracker)
    result = ledger.read_entries(path) if all(p.is_native for p in pages) else None
    if result is None:
        data = extract(path, pages, template, mode, tracker)
        ledger.fill_missing_accounts(data[table["key"]]["value"])
        return data

    known = {table["key"]: {"value": result.rows, "confidence": 1.0}}
    keys = {f["key"] for f in template["fields"]}
    for key, value in {**result.header, "total_debit": result.total_debit, "total_credit": result.total_credit}.items():
        if value and key in keys:
            known[key] = {"value": value, "confidence": 1.0}
    log.info("Grand livre : %d écriture(s) lue(s) et contrôlée(s) par les totaux imprimés", len(result.rows))
    rest = [f for f in template["fields"] if f["key"] not in known]
    # en-tête (société, période…) : les deux premières pages suffisent
    data = extract(path, pages[:2], {**template, "fields": rest}, mode, tracker) if rest else {}
    return {**data, **known}


def _save_usage(db: Session, doc: Document, tracker: UsageTracker) -> None:
    for u in tracker.items:
        db.add(LlmUsage(workspace_id=doc.workspace_id, document_id=doc.id, model=u.model, purpose=u.purpose,
                        prompt_tokens=u.prompt_tokens, completion_tokens=u.completion_tokens, cost_usd=u.cost_usd))


def process_document(db: Session, document_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        return  # organisation supprimée entre-temps
    account_id = ws.account_id
    scope_session(db, workspace_id, account_id)
    doc = db.get(Document, document_id)
    if doc is None:
        return
    doc.status, doc.error = "processing", None
    db.commit()

    tracker = UsageTracker()
    try:
        path = storage.load(doc.storage_path)  # déchiffré en mémoire
        pages = reader.read_pages(path)

        templates = db.scalars(
            select(Template).where(or_(Template.workspace_id.is_(None), Template.workspace_id == workspace_id))
        ).all()
        tpl = db.get(Template, doc.template_id) if doc.template_id else None
        if tpl is None or doc.auto_template:
            code = classify(path, pages, [template_dict(t) for t in templates if t.code not in MANUAL_ONLY], tracker)
            # un modèle du workspace l'emporte sur un modèle système de même code
            candidates = sorted((t for t in templates if t.code == code), key=lambda t: t.workspace_id is None)
            tpl = candidates[0] if candidates else next(t for t in templates if t.code == "generique")
            doc.template_id = tpl.id

        tdict = template_dict(tpl)
        data = extract_data(path, pages, tdict, doc.mode, tracker)
        fixed = fill_account_labels(data, tdict["fields"], pages)
        if fixed:
            log.info("Document %s : %d libellé(s) de compte repris des lignes d'en-tête", doc.id, fixed)
        assign_row_pages(data, tdict["fields"], pages)
        issues = validate(data, tdict["fields"], tdict["checks"])

        extraction = db.scalar(select(Extraction).where(Extraction.document_id == doc.id))
        if extraction is None:
            extraction = Extraction(workspace_id=workspace_id, document_id=doc.id)
            db.add(extraction)
        extraction.template_id = tpl.id
        extraction.data = data
        extraction.issues = issues
        extraction.status = "review"
        extraction.reviewed_at = None
        extraction.reviewed_by = None

        actual = credits.estimate_credits(doc.page_count, doc.native_pages, has_table(tdict["fields"]), doc.mode)
        charged = credits.settle(db, account_id, doc.id, actual, f"Extraction « {doc.filename} » ({tpl.name})",
                                 workspace_id=workspace_id, user_id=doc.uploaded_by)
        doc.credits_charged = (doc.credits_charged or 0) + charged
        doc.status = "review"
        doc.processed_at = now_utc()
        _save_usage(db, doc, tracker)
        db.commit()
    except Exception as exc:  # échec : aucun crédit débité
        log.exception("Échec du traitement du document %s", document_id)
        db.rollback()
        scope_session(db, workspace_id, account_id)
        doc = db.get(Document, document_id)
        credits.release(db, account_id, document_id)
        if doc is None:  # supprimé pendant le traitement
            db.commit()
            return
        doc.status = "failed"
        doc.error = str(exc)[:1000]
        _save_usage(db, doc, tracker)
        db.commit()
        raise
