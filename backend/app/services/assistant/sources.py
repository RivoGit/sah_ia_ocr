"""Fichiers et liens fournis à OCR Assistant : contenu réduit à ce qui sert à concevoir un modèle.

Rien n'est enregistré : tout est lu en mémoire, le temps de la réponse.
"""
import io
import re
import zipfile
from dataclasses import dataclass, field

import fitz

from app.services import storage
from app.services.assistant import links
from app.services.ocr import document_reader as reader

MAX_FILES = 4
MAX_LINKS = 3
MAX_FILE_MB = 10
MAX_PAGES = 3            # les premières pages suffisent pour connaître la structure
MAX_CHARS = 16_000       # texte transmis par fichier ou lien
MAX_ROWS = 40            # lignes transmises par feuille de tableur
MAX_PIXELS = 80_000_000
MAX_UNZIPPED = 60 * 1024 * 1024


class SourceError(Exception):
    """Message affichable à l'utilisateur."""


@dataclass
class Source:
    name: str
    kind: str  # pdf | image | sheet | text | web
    text: str = ""
    images: list[str] = field(default_factory=list)  # data URL


def _clip(text: str) -> str:
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS] + "\n[… suite non transmise]"


def _pdf(name: str, content: bytes) -> Source:
    with fitz.open(stream=content, filetype="pdf") as doc:
        if doc.needs_pass:
            raise SourceError(f"PDF protégé par un mot de passe : {name}")
        total = doc.page_count
        if total > MAX_PAGES:
            doc.select(list(range(MAX_PAGES)))
            content = doc.tobytes(garbage=3)
    blob = storage.Blob(content, ".pdf")
    pages = reader.read_pages(blob)
    src = Source(name, "pdf")
    src.text = _clip("\n\n".join(f"--- Page {p.index + 1} sur {total} ---\n{p.text}" for p in pages if p.is_native))
    # image de la page 1 (mise en page) et de toute page scannée
    src.images = [reader.page_png_data_url(blob, p.index) for p in pages if p.index == 0 or not p.is_native]
    return src


def _image(name: str, content: bytes, mime: str) -> Source:
    blob = storage.Blob(content, storage.ALLOWED[mime])
    with fitz.open(stream=content, filetype=blob.suffix.lstrip(".")) as doc:
        rect = doc[0].rect
        if rect.width * rect.height > MAX_PIXELS:
            raise SourceError(f"Image trop grande : {name}")
    return Source(name, "image", images=[reader.page_png_data_url(blob, 0)])


def _rows_text(rows: list[str], total: int) -> str:
    return _clip("\n".join(r[:600] for r in rows) + (f"\n[… {total} lignes au total]" if total > len(rows) else ""))


def _xlsx(name: str, content: bytes) -> Source:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    parts = []
    try:
        for ws in wb.worksheets[:5]:
            rows = []
            for row in ws.iter_rows(max_row=MAX_ROWS, max_col=40, values_only=True):
                cells = ["" if v is None else str(v) for v in row]
                if any(cells):
                    rows.append(" | ".join(cells).rstrip(" |"))
            if rows:
                parts.append(f"--- Feuille « {ws.title} » ---\n" + _rows_text(rows, ws.max_row or 0))
    finally:
        wb.close()
    return Source(name, "sheet", _clip("\n\n".join(parts)))


def _docx(name: str, zf: zipfile.ZipFile) -> Source:
    xml = zf.read("word/document.xml").decode("utf-8", "replace")
    paras = re.split(r"</w:p>", xml)
    from html import unescape

    lines = ("".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", p)) for p in paras)
    return Source(name, "text", _clip("\n".join(unescape(ln) for ln in lines if ln.strip())))


def _office(name: str, content: bytes) -> Source:
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        if sum(i.file_size for i in zf.infolist()) > MAX_UNZIPPED:
            raise SourceError(f"Fichier trop volumineux (> {MAX_FILE_MB} Mo)")
        names = set(zf.namelist())
        if "xl/workbook.xml" in names:
            return _xlsx(name, content)
        if "word/document.xml" in names:
            return _docx(name, zf)
    raise SourceError(f"Format non pris en charge : {name}")


def _decode(content: bytes, content_type: str) -> str | None:
    """Texte du fichier, ou None s'il est binaire."""
    if content[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return content.decode("utf-16", "replace")
    if b"\x00" in content[:8192]:
        return None
    m = re.search(r"charset=[\"']?([\w-]+)", content_type) or re.search(
        r"<meta[^>]+charset=[\"']?([\w-]+)", content[:2048].decode("latin-1"), re.I)
    for enc in ([m.group(1)] if m else []) + ["utf-8-sig", "cp1252"]:
        try:
            return content.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return content.decode("latin-1")


def read(name: str, content: bytes, content_type: str = "", from_link: bool = False) -> Source:
    name = storage.safe_name(name or "document")[:80]
    if not content:
        raise SourceError(f"Fichier vide : {name}")
    mime = storage.sniff_mime(content)
    try:
        if mime == "application/pdf":
            src = _pdf(name, content)
        elif mime:
            src = _image(name, content, mime)
        elif content.startswith(b"PK\x03\x04"):
            src = _office(name, content)
        else:
            text = _decode(content, content_type)
            if text is None:
                raise SourceError(f"Format non pris en charge : {name}")
            if from_link and ("html" in content_type or re.match(r"\s*<(!doctype html|html)", text, re.I)):
                title, body = links.html_to_text(text)
                if len(body) < 40:
                    raise SourceError(f"Page sans texte lisible : {name}. Envoyez plutôt une capture")
                src = Source(title or name, "web", _clip(body))
            else:
                lines = [ln for ln in text.splitlines() if ln.strip()]
                sheet = name.lower().endswith((".csv", ".tsv")) or "csv" in content_type
                src = (Source(name, "sheet", _rows_text(lines[:MAX_ROWS], len(lines))) if sheet
                       else Source(name, "text", _clip("\n".join(lines))))
    except SourceError:
        raise
    except Exception as exc:
        raise SourceError(f"Fichier illisible ou corrompu : {name}") from exc
    if not src.text and not src.images:
        raise SourceError(f"Fichier vide : {name}")
    return src


def read_link(url: str) -> Source:
    try:
        got = links.fetch(url)
    except links.LinkError as exc:
        raise SourceError(str(exc)) from exc
    return read(got.filename, got.content, got.content_type, from_link=True)
