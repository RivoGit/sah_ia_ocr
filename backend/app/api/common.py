from app.i18n import get_lang, localize_checks, localize_fields, localize_template_dict, tr
from app.models import Document, Extraction, Template
from app.services.ocr.validator import validate

STATUS_LABELS = {
    "uploaded": "Importé",
    "queued": "En file d'attente",
    "processing": "En cours",
    "review": "À vérifier",
    "validated": "Validé",
    "failed": "Échec",
    "insufficient_credits": "Crédits insuffisants",
}


def doc_out(d: Document, template: Template | None = None, issues: int | None = None) -> dict:
    return {
        "id": str(d.id),
        "filename": d.filename,
        "mime_type": d.mime_type,
        "size_bytes": d.size_bytes,
        "page_count": d.page_count,
        "native_pages": d.native_pages,
        "mode": d.mode,
        "status": d.status,
        "status_label": tr(STATUS_LABELS.get(d.status, d.status)),
        "error": tr(d.error),
        "auto_template": d.auto_template,
        "template_id": str(d.template_id) if d.template_id else None,
        "template_name": template_name(template),
        "credits_estimated": d.credits_estimated,
        "credits_charged": d.credits_charged,
        "batch_id": str(d.batch_id) if d.batch_id else None,
        "issues_count": issues,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "processed_at": d.processed_at.isoformat() if d.processed_at else None,
    }


def template_name(t: Template | None) -> str | None:
    """Nom affiché : traduit pour un modèle système, tel quel pour un modèle personnalisé."""
    if t is None:
        return None
    return tr(t.name) if t.workspace_id is None else t.name


def issues_out(ext: Extraction, tpl: Template | None) -> list[dict]:
    """Signalements dans la langue de la requête (recalculés en anglais, stockés en français)."""
    if get_lang() == "fr" or tpl is None:
        return ext.issues or []
    system = tpl.workspace_id is None
    return validate(ext.data or {}, localize_fields(tpl.fields) if system else tpl.fields,
                    localize_checks(tpl.checks) if system else tpl.checks)


def template_out(t: Template, localize: bool = True) -> dict:
    """localize=False pour l'administration : textes sources (français) à éditer."""
    out = {
        "id": str(t.id),
        "code": t.code,
        "name": t.name,
        "description": t.description,
        "icon": t.icon,
        "instructions": t.instructions,
        "fields": t.fields,
        "checks": t.checks,
        "is_system": t.workspace_id is None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }
    return localize_template_dict(out) if localize else out
