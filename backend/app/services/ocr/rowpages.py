"""Rattache chaque ligne de tableau extraite aux pages du document où elle figure.

Résultat : `_pages` (indices de page, base 0) dans chaque ligne, utilisé par l'écran de vérification
pour n'afficher que les lignes de la page consultée.

1. Texte natif : on cherche les valeurs de la ligne dans le texte de chaque page. On retient la
   colonne la plus discriminante (celle qui apparaît sur le moins de pages), puis l'intervalle de
   sa première à sa dernière apparition. Ex. grand livre : le code compte figure sur la ligne
   d'en-tête (page 1) et sur « Totaux auxiliaire : CODE » (page 2) -> pages 1 et 2.
2. Sinon (scan, valeur introuvable) : le numéro de page `_page` donné par l'IA.

`_end_page` : page de la ligne « Totaux compte : CODE » d'un compte collectif (ex. 40100000 Fournisseur
Collectif), c'est-à-dire un compte qui regroupe des comptes auxiliaires : ses « Totaux auxiliaire » figurent
entre son en-tête et son « Totaux compte ». Sert de repère visuel à l'écran ; ni les comptes auxiliaires
ni les comptes simples (charges, produits…) ne sont signalés.
"""
import re

from app.services.ocr.document_reader import PageContent
from app.services.ocr.ledger import ENTRY_COLUMNS

_AMOUNT_COL = {"amount", "number"}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _pages_with(value: str, texts: list[tuple[int, str]]) -> list[int]:
    needle = _norm(value)
    if len(needle) < 3:
        return []
    if re.fullmatch(r"[\d\s.,-]+", needle):  # nombre : bornes pour éviter « 12,00 » dans « 112,00 »
        pat = re.compile(r"(?<![\d,.])" + re.escape(needle) + r"(?![\d])")
        return [i for i, t in texts if pat.search(t)]
    return [i for i, t in texts if needle in t]


def _collective_end_page(code: str, texts: list[tuple[int, str]]) -> int | None:
    """Page du « Totaux compte : CODE » si le compte regroupe des auxiliaires, sinon None."""
    code = _norm(code)
    if len(code) < 3 or not texts:
        return None
    # texte continu de tout le document, avec la page de début de chaque morceau
    starts, full, pos = [], [], 0
    for i, t in texts:
        starts.append((pos, i)); full.append(t); pos += len(t) + 1
    doc = " ".join(full)
    total = None
    for m in re.finditer(r"\btota(?:l|ux)s?\s+(?:du\s+|de\s+)?compte\s*:?\s*" + re.escape(code) + r"(?![\w])", doc):
        total = m
    if total is None:
        return None
    head = re.search(r"(?<![\w:])" + re.escape(code) + r"(?![\w])", doc)
    if head is None or head.start() >= total.start():
        return None
    if not re.search(r"\btota(?:l|ux)s?\s+auxiliaires?\b", doc[head.start():total.start()]):
        return None
    return next(i for p, i in reversed(starts) if p <= total.start())


def assign_row_pages(data: dict, fields: list[dict], pages: list[PageContent]) -> int:
    """Ajoute `_pages` aux lignes de tableau. Renvoie le nombre de lignes rattachées."""
    texts = [(p.index, _norm(p.text)) for p in pages if p.is_native and p.text]
    n_pages = len(pages)
    placed = 0
    for f in fields:
        if f.get("type") != "table":
            continue
        cols = f.get("columns") or []
        # colonnes texte d'abord (code, libellé…), montants ensuite
        ordered = [c for c in cols if c.get("type", "text") not in _AMOUNT_COL] + [c for c in cols if c.get("type") in _AMOUNT_COL]
        limit = max(3, n_pages // 2)
        # écritures comptables : compte, date et libellé se répètent d'une page à l'autre, seul _page est sûr
        search = [] if ENTRY_COLUMNS <= {c["key"] for c in cols} else texts
        for row in (data.get(f["key"]) or {}).get("value") or []:
            # 1re colonne identifiante trouvée sur peu de pages (code compte, référence…) :
            # on garde toute son étendue, de l'en-tête jusqu'à la ligne de total.
            best: list[int] = []
            for c in ordered:
                v = row.get(c["key"])
                if v in (None, ""):
                    continue
                hits = _pages_with(str(v), search) if search else []
                if hits and len(hits) <= limit:
                    best = hits
                    break
            if best:
                pages_ = list(range(min(best), max(best) + 1))
            else:
                llm = row.get("_page")
                pages_ = [int(llm) - 1] if isinstance(llm, (int, float)) and 1 <= int(llm) <= n_pages else []
            row.pop("_page", None)
            row.pop("_end_page", None)
            first_val = next((row.get(c["key"]) for c in ordered if row.get(c["key"]) not in (None, "")), None)
            end = _collective_end_page(str(first_val), search) if first_val is not None and search else None
            if end is not None:
                row["_end_page"] = end
            if pages_:
                row["_pages"] = pages_
                placed += 1
            else:
                row.pop("_pages", None)
    return placed
