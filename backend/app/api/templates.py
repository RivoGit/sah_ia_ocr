import re
import unicodedata
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from app.api.common import template_name, template_out
from app.i18n import get_lang, localize_checks, localize_fields, tr
from app.api.deps import Ctx, get_ctx, organization_of, writable
from app.core.database import scope_session
from app.services import audit, organizations
from app.models import Template

router = APIRouter(prefix="/templates", tags=["templates"], dependencies=[Depends(writable)])

FIELD_TYPES = {"text", "number", "amount", "date", "boolean", "table"}
COLUMN_TYPES = FIELD_TYPES - {"table"}
UPGRADE_MSG = "Les modèles personnalisés sont disponibles à partir du plan Starter"


def slugify(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    value = re.sub(r"[^a-zA-Z0-9]+", "_", value).strip("_").lower()
    return value[:50] or "champ"


class ColumnIn(BaseModel):
    key: str | None = None
    label: str = Field(min_length=1, max_length=80)
    type: str = "text"
    description: str = ""


class FieldIn(BaseModel):
    key: str | None = None
    label: str = Field(min_length=1, max_length=80)
    type: str = "text"
    description: str = Field(default="", max_length=300)
    required: bool = False
    columns: list[ColumnIn] | None = None


class TemplateIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    instructions: str = Field(default="", max_length=4000)
    icon: str = "file-text"
    fields: list[FieldIn] = Field(min_length=1, max_length=80)


def _clean_fields(fields: list[FieldIn]) -> list[dict]:
    out, seen = [], set()
    for f in fields:
        if f.type not in FIELD_TYPES:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Type de champ invalide : {f.type}")
        key = slugify(f.key or f.label)
        base, i = key, 2
        while key in seen:
            key, i = f"{base}_{i}", i + 1
        seen.add(key)
        item = {"key": key, "label": f.label.strip(), "type": f.type, "description": f.description.strip(),
                "required": f.required}
        if f.type == "table":
            if not f.columns:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Le tableau « {f.label} » doit avoir des colonnes")
            cols, cseen = [], set()
            for c in f.columns:
                if c.type not in COLUMN_TYPES:
                    raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Type de colonne invalide : {c.type}")
                ck = slugify(c.key or c.label)
                if ck == "_confidence" or ck in cseen:
                    ck = f"{ck}_{len(cseen) + 1}"
                cseen.add(ck)
                cols.append({"key": ck, "label": c.label.strip(), "type": c.type, "description": c.description.strip()})
            item["columns"] = cols
        out.append(item)
    return out


def _get(ctx: Ctx, template_id: uuid.UUID, editable: bool = False) -> Template:
    tpl = ctx.db.scalar(select(Template).where(
        Template.id == template_id, or_(Template.workspace_id.is_(None), Template.workspace_id == ctx.workspace_id)))
    if tpl is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Modèle introuvable")
    if editable and tpl.workspace_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Les modèles système ne sont pas modifiables : dupliquez-le")
    return tpl


def _unique_code(ctx: Ctx, name: str, exclude: uuid.UUID | None = None) -> str:
    base = slugify(name)
    code, i = base, 2
    while ctx.db.scalar(select(Template.id).where(
            Template.workspace_id == ctx.workspace_id, Template.code == code, Template.id != (exclude or uuid.uuid4()))):
        code, i = f"{base}_{i}", i + 1
    return code


@router.get("")
def list_templates(ctx: Ctx = Depends(get_ctx)) -> list[dict]:
    rows = ctx.db.scalars(
        select(Template).where(or_(Template.workspace_id.is_(None), Template.workspace_id == ctx.workspace_id))
        .order_by(Template.workspace_id.is_(None), Template.name)
    ).all()
    return [template_out(t) for t in rows]


@router.get("/{template_id}")
def get_template(template_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)) -> dict:
    return template_out(_get(ctx, template_id))


@router.post("")
def create_template(body: TemplateIn, ctx: Ctx = Depends(get_ctx)) -> dict:
    ctx.require_feature("custom_templates", UPGRADE_MSG)
    tpl = Template(workspace_id=ctx.workspace_id, code=_unique_code(ctx, body.name), name=body.name.strip(),
                   description=body.description, instructions=body.instructions, icon=body.icon,
                   fields=_clean_fields(body.fields), checks=[])
    ctx.db.add(tpl)
    ctx.db.commit()
    return template_out(tpl)


@router.put("/{template_id}")
def update_template(template_id: uuid.UUID, body: TemplateIn, ctx: Ctx = Depends(get_ctx)) -> dict:
    ctx.require_feature("custom_templates", UPGRADE_MSG)
    tpl = _get(ctx, template_id, editable=True)
    fields = _clean_fields(body.fields)
    keys = {f["key"] for f in fields}
    tpl.name, tpl.description, tpl.instructions, tpl.icon = body.name.strip(), body.description, body.instructions, body.icon
    tpl.fields = fields
    # on ne garde que les contrôles dont les champs existent encore
    tpl.checks = [c for c in tpl.checks or [] if {c.get("target"), c.get("table"), c.get("end")} - {None} <= keys]
    ctx.db.commit()
    return template_out(tpl)


@router.post("/{template_id}/duplicate")
def duplicate_template(template_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)) -> dict:
    ctx.require_feature("custom_templates", UPGRADE_MSG)
    src = _get(ctx, template_id)
    # la copie d'un modèle système reprend les libellés dans la langue de l'utilisateur
    system = src.workspace_id is None
    name = f"{template_name(src)} ({'copy' if get_lang() == 'en' else 'copie'})"
    tpl = Template(workspace_id=ctx.workspace_id, code=_unique_code(ctx, name), name=name,
                   description=tr(src.description) if system else src.description, instructions=src.instructions,
                   icon=src.icon, fields=localize_fields(src.fields) if system else src.fields,
                   checks=localize_checks(src.checks) if system else src.checks)
    ctx.db.add(tpl)
    ctx.db.commit()
    return template_out(tpl)


class CopyIn(BaseModel):
    organization_id: uuid.UUID


@router.post("/{template_id}/copy")
def copy_template(template_id: uuid.UUID, body: CopyIn, ctx: Ctx = Depends(get_ctx)) -> dict:
    """Copie un modèle personnalisé dans une autre organisation à laquelle l'utilisateur a accès."""
    ctx.require_feature(organizations.FEATURE, "Les organisations et les utilisateurs sont disponibles à partir du plan Pro")
    src = _get(ctx, template_id, editable=True)
    target = organization_of(ctx, body.organization_id)
    if target is None or target.id == ctx.workspace_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation introuvable")
    scope_session(ctx.db, target.id, ctx.account_id)
    ctx.workspace_id = target.id
    ctx.db.add(Template(workspace_id=target.id, code=_unique_code(ctx, src.name), name=src.name, description=src.description,
                        instructions=src.instructions, icon=src.icon, fields=src.fields, checks=src.checks))
    ctx.db.commit()
    return {"ok": True, "organization": target.name}


@router.delete("/{template_id}")
def delete_template(template_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)) -> dict:
    tpl = _get(ctx, template_id, editable=True)
    name = tpl.name
    ctx.db.delete(tpl)
    ctx.db.commit()
    audit.record("template.delete", actor=ctx.user, workspace_id=ctx.workspace_id, target_type="template",
                 target_id=template_id, details={"name": name})
    return {"ok": True}
