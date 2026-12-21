"""Classification et extraction structurée d'un document selon un modèle (template)."""
import re
from dataclasses import dataclass
from app.services.ocr.document_reader import Source as Path  # chemin ou contenu en mémoire

from app.services.ocr import document_reader as reader
from app.services.ocr.llm import LlmTruncated, UsageTracker, call_json

TEXT_CHUNK_PAGES = 6
TEXT_CHUNK_CHARS = 30_000
VISION_CHUNK_PAGES = 3

SYSTEM_EXTRACT = """Tu es SAH-IA OCR, un extracteur de données documentaires strict et fiable.
Règles impératives :
- Recopie les valeurs exactement comme elles apparaissent dans le document. N'invente jamais rien.
- Si une information est absente ou illisible : value = null et confidence = 0.
- confidence (0 à 1) = ta certitude d'avoir lu la bonne valeur au bon endroit.
- Montants et nombres : garde le format du document (ex : 1 234,56), sans symbole monétaire.
- Dates : format AAAA-MM-JJ quand la date est complète et non ambiguë, sinon telle qu'écrite.
- Tableaux : une entrée par ligne, dans l'ordre du document. Ne fusionne pas et ne déplace jamais une valeur
  d'une colonne à l'autre ; repère chaque colonne par sa position sous son en-tête.
- Réponds uniquement avec le JSON demandé."""

SYSTEM_CLASSIFY = """Tu identifies le type d'un document à partir de sa première page.
Choisis le modèle le plus adapté dans la liste fournie, ou "generique" si aucun ne correspond vraiment."""


@dataclass
class Chunk:
    pages: list[reader.PageContent]

    @property
    def first(self) -> int:
        return self.pages[0].index

    @property
    def last(self) -> int:
        return self.pages[-1].index


# ---------------------------------------------------------------- schéma JSON strict

def _nullable_string() -> dict:
    return {"type": ["string", "null"]}


def build_schema(fields: list[dict]) -> dict:
    props: dict = {}
    for fdef in fields:
        key = fdef["key"]
        if fdef.get("type") == "table":
            cols = fdef.get("columns") or []
            row_props = {c["key"]: _nullable_string() for c in cols}
            row_props["_confidence"] = {"type": "number"}
            row_props["_page"] = {"type": "integer"}
            props[key] = {
                "type": "array",
                "items": {"type": "object", "properties": row_props,
                          "required": list(row_props.keys()), "additionalProperties": False},
            }
        else:
            props[key] = {
                "type": "object",
                "properties": {"value": _nullable_string(), "confidence": {"type": "number"}},
                "required": ["value", "confidence"],
                "additionalProperties": False,
            }
    return {"type": "object", "properties": props, "required": list(props.keys()), "additionalProperties": False}


def describe_fields(fields: list[dict]) -> str:
    lines = []
    for fdef in fields:
        desc = f" — {fdef['description']}" if fdef.get("description") else ""
        req = " (obligatoire)" if fdef.get("required") else ""
        if fdef.get("type") == "table":
            cols = ", ".join(
                f"{c['key']} [{c.get('label', c['key'])}, {c.get('type', 'text')}]" for c in fdef.get("columns", [])
            )
            lines.append(f"- {fdef['key']} : tableau « {fdef.get('label', fdef['key'])} »{desc}. Colonnes : {cols}")
        else:
            lines.append(f"- {fdef['key']} : {fdef.get('label', fdef['key'])} ({fdef.get('type', 'text')}){req}{desc}")
    return "\n".join(lines)


# ---------------------------------------------------------------- découpage

def make_chunks(pages: list[reader.PageContent], vision: bool) -> list[Chunk]:
    chunks: list[Chunk] = []
    current: list[reader.PageContent] = []
    chars = 0
    limit_pages = VISION_CHUNK_PAGES if vision else TEXT_CHUNK_PAGES
    for p in pages:
        if current and (len(current) >= limit_pages or (not vision and chars + len(p.text) > TEXT_CHUNK_CHARS)):
            chunks.append(Chunk(current))
            current, chars = [], 0
        current.append(p)
        chars += len(p.text)
    if current:
        chunks.append(Chunk(current))
    return chunks


def _content_for_chunk(path: Path, chunk: Chunk, total: int, use_images: bool, template: dict) -> list[dict]:
    header = (
        f"Modèle : {template['name']}\n"
        + (f"Consignes du modèle :\n{template['instructions']}\n" if template.get("instructions") else "")
        + f"\nChamps à extraire :\n{describe_fields(template['fields'])}\n\n"
        + f"Pages traitées : {chunk.first + 1} à {chunk.last + 1} sur {total}. "
        + "Pour les tableaux, extrais uniquement les lignes présentes dans ces pages. "
        + "Pour chaque ligne de tableau, _page est le numéro de la page (===== PAGE N) où elle figure ; "
        + "si elle s'étend sur plusieurs pages, celle où elle se termine. "
        + "Pour les champs simples absents de ces pages, renvoie null."
    )
    content: list[dict] = [{"type": "text", "text": header}]
    for p in chunk.pages:
        if p.is_native and p.text:
            content.append({"type": "text", "text": f"\n===== PAGE {p.index + 1} (texte, mise en page conservée) =====\n{p.text}"})
        if use_images or not p.is_native:
            content.append({"type": "text", "text": f"\n===== PAGE {p.index + 1} (image) ====="})
            content.append({"type": "image_url",
                            "image_url": {"url": reader.page_png_data_url(path, p.index), "detail": "high"}})
    return content


# ---------------------------------------------------------------- appels

def classify(path: Path, pages: list[reader.PageContent], templates: list[dict], tracker: UsageTracker) -> str:
    codes = [t["code"] for t in templates]
    catalogue = "\n".join(f"- {t['code']} : {t['name']} — {t.get('description', '')}" for t in templates)
    first = pages[0]
    content: list[dict] = [{"type": "text", "text": f"Modèles disponibles :\n{catalogue}\n\nPremière page :"}]
    if first.is_native and first.text:
        content.append({"type": "text", "text": first.text[:4000]})
    else:
        content.append({"type": "image_url",
                        "image_url": {"url": reader.page_png_data_url(path, first.index), "detail": "low"}})
    schema = {
        "type": "object",
        "properties": {"template_code": {"type": "string", "enum": codes}, "confidence": {"type": "number"}},
        "required": ["template_code", "confidence"],
        "additionalProperties": False,
    }
    data = call_json(mode="fast", purpose="classify", system=SYSTEM_CLASSIFY, user_content=content,
                     schema=schema, schema_name="classification", tracker=tracker, max_tokens=200)
    return data.get("template_code") or "generique"


def _extract_chunk(path: Path, chunk: Chunk, total: int, template: dict, mode: str, schema: dict,
                   tracker: UsageTracker) -> list[dict]:
    use_images = mode == "accurate"
    try:
        content = _content_for_chunk(path, chunk, total, use_images, template)
        return [call_json(mode=mode, purpose="extract", system=SYSTEM_EXTRACT, user_content=content,
                          schema=schema, schema_name="extraction", tracker=tracker)]
    except LlmTruncated:
        if len(chunk.pages) == 1:
            raise
        mid = len(chunk.pages) // 2
        return (_extract_chunk(path, Chunk(chunk.pages[:mid]), total, template, mode, schema, tracker)
                + _extract_chunk(path, Chunk(chunk.pages[mid:]), total, template, mode, schema, tracker))


_GAPS = re.compile(r"[^\S\n]{2,}")


def clean_text(value):
    """Retire les espaces d'alignement de la mise en page (« à 30   jours » → « à 30 jours »), garde les retours à la ligne."""
    if not isinstance(value, str):
        return value
    return "\n".join(_GAPS.sub(" ", line).strip() for line in value.splitlines()).strip()


def merge(results: list[dict], fields: list[dict]) -> dict:
    data: dict = {}
    for fdef in fields:
        key = fdef["key"]
        if fdef.get("type") == "table":
            rows = []
            for r in results:
                for row in r.get(key) or []:
                    row = {k: clean_text(v) for k, v in row.items()}
                    if any(v not in (None, "") for k, v in row.items() if not k.startswith("_")):
                        rows.append(row)
            confs = [float(r.get("_confidence") or 0) for r in rows]
            data[key] = {"value": rows, "confidence": round(sum(confs) / len(confs), 3) if confs else 0.0}
        else:
            best = {"value": None, "confidence": 0.0}
            for r in results:
                cand = r.get(key) or {}
                value = clean_text(cand.get("value"))
                if value not in (None, "") and float(cand.get("confidence") or 0) >= best["confidence"]:
                    best = {"value": value, "confidence": float(cand.get("confidence") or 0)}
            data[key] = best
    return data


def extract(path: Path, pages: list[reader.PageContent], template: dict, mode: str, tracker: UsageTracker) -> dict:
    schema = build_schema(template["fields"])
    vision = mode == "accurate" or any(not p.is_native for p in pages)
    results: list[dict] = []
    for chunk in make_chunks(pages, vision):
        results.extend(_extract_chunk(path, chunk, len(pages), template, mode, schema, tracker))
    return merge(results, template["fields"])
