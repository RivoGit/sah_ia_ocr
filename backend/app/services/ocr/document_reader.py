"""Lecture locale des documents (gratuite) : pages, couche texte, rendu d'images, localisation.

- PDF natif : texte extrait avec mise en page conservée (pdfplumber layout) → mode texte, peu coûteux.
- PDF scanné / image : rendu PNG des pages (PyMuPDF, sans poppler) → mode vision.
"""
import base64
import io
from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF
import pdfplumber

from app.services.storage import Blob

Source = Path | Blob  # fichier sur disque, ou contenu déchiffré en mémoire (stockage chiffré)

MIN_TEXT_CHARS = 80  # en dessous, la page est considérée comme scannée


@dataclass
class PageContent:
    index: int  # 0-based
    text: str
    is_native: bool


@dataclass
class Word:
    text: str
    x0: float
    x1: float
    top: float


@dataclass
class Analysis:
    page_count: int
    native_pages: int


def _is_pdf(path: Source) -> bool:
    return path.suffix.lower() == ".pdf"


def _fitz(src: Source) -> fitz.Document:
    if isinstance(src, Blob):
        return fitz.open(stream=src.data, filetype=src.suffix.lstrip(".") or "pdf")
    return fitz.open(src)


def _plumber(src: Source):
    return pdfplumber.open(io.BytesIO(src.data) if isinstance(src, Blob) else src)


def analyze(path: Source) -> Analysis:
    if not _is_pdf(path):
        return Analysis(page_count=1, native_pages=0)
    with _fitz(path) as doc:
        native = sum(1 for page in doc if len(page.get_text("text").strip()) >= MIN_TEXT_CHARS)
        return Analysis(page_count=doc.page_count, native_pages=native)


def read_pages(path: Source) -> list[PageContent]:
    if not _is_pdf(path):
        return [PageContent(index=0, text="", is_native=False)]
    pages: list[PageContent] = []
    with _plumber(path) as pdf:
        for i, page in enumerate(pdf.pages):
            try:
                # x_density fin : les montants restent alignés sous leur en-tête de colonne (Débit / Crédit…)
                txt = page.extract_text(layout=True, x_density=3.5) or ""
            except Exception:
                txt = page.extract_text() or ""
            # compacter les lignes vides en conservant l'alignement horizontal
            lines = [ln.rstrip() for ln in txt.splitlines()]
            compact = "\n".join(ln for ln in lines if ln.strip())
            pages.append(PageContent(index=i, text=compact, is_native=len(compact.strip()) >= MIN_TEXT_CHARS))
    return pages


def read_words(path: Source) -> list[list[Word]]:
    """Mots de chaque page avec leur position (PDF natif uniquement)."""
    with _plumber(path) as pdf:
        return [[Word(w["text"], w["x0"], w["x1"], w["top"]) for w in page.extract_words()] for page in pdf.pages]


def render_page_png(path: Source, index: int, zoom: float = 2.0) -> bytes:
    """Image PNG d'une page (PDF ou image) pour la vision et la visionneuse."""
    if _is_pdf(path):
        with _fitz(path) as doc:
            page = doc.load_page(index)
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            return pix.tobytes("png")
    with _fitz(path) as doc:  # PyMuPDF ouvre aussi JPG/PNG/TIFF/WEBP
        page = doc.load_page(0)
        rect = page.rect
        # limiter la taille des grosses photos
        scale = min(1.0, 2000 / max(rect.width, rect.height, 1))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        return pix.tobytes("png")


def page_png_data_url(path: Source, index: int) -> str:
    png = render_page_png(path, index, zoom=2.0)
    return "data:image/png;base64," + base64.b64encode(png).decode()


def locate(path: Source, query: str, max_hits: int = 12) -> list[dict]:
    """Retrouve une valeur dans la couche texte (coordonnées normalisées 0..1) pour la surligner."""
    query = (query or "").strip()
    if not query or len(query) < 2 or not _is_pdf(path):
        return []
    hits: list[dict] = []
    with _fitz(path) as doc:
        for page in doc:
            w, h = page.rect.width, page.rect.height
            for r in page.search_for(query, quads=False):
                hits.append({"page": page.number, "x": r.x0 / w, "y": r.y0 / h,
                             "w": (r.x1 - r.x0) / w, "h": (r.y1 - r.y0) / h})
                if len(hits) >= max_hits:
                    return hits
    return hits
