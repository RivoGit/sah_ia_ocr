"""Reprise déterministe des libellés de compte (grand livre, balance…).

Dans un grand livre, chaque compte commence par une ligne d'en-tête « CODE  Libellé »,
par exemple « F000516     DURANVAL     Camille ». Le libellé est toujours le texte qui suit le code
sur cette ligne. Le modèle d'IA ne la reprend pas toujours, notamment quand le compte commence
sur une autre page que sa ligne de total. On relit donc le texte natif du PDF pour compléter
(ou corriger) le libellé de chaque code extrait.
"""
import re

from app.services.ocr.document_reader import PageContent

# Un code compte : lettres/chiffres (au moins un chiffre), sans « / » (exclut les dates).
_HEADER = re.compile(r"^(?P<code>(?=[\w.-]*\d)[A-Za-z0-9][\w.-]{2,})\s+(?P<label>\S.*)$")
_AMOUNT = re.compile(r"\d[\d  .]*,\d{2}\b")
_DATE = re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b")
# Lignes de totaux / reports (et non un libellé qui commence par « Total », ex. « TOTAL BUREAU »).
_NOT_LABEL = re.compile(
    r"^(totaux?\s+(compte|auxiliaire|g[ée]n[ée]ral|classe|journal|de la page|p[ée]riode)\b|totaux?\s*:"
    r"|report\b|[àa] reporter\b|solde\s+(au|[àa]|de fin|final)\b|cumul\b)", re.I)
_CODE_ONLY = re.compile(r"^(?=[\w.-]*\d)[A-Za-z0-9][\w.-]{2,}$")
# Libellé sur deux lignes : morceaux décalés de 12 à 30 caractères par rapport au code
# (la suite du libellé d'une écriture est plus décalée et n'est donc pas prise).
_WRAP_MIN, _WRAP_MAX = 12, 30

CODE_KEYS = ("code", "code_compte", "compte", "numero_compte", "num_compte")
LABEL_KEYS = ("libelle", "libelle_compte", "intitule", "intitule_compte")
PLACEHOLDERS = {"", "a verifier", "à vérifier", "a vérifier", "inconnu", "n/a", "-"}


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _is_label(text: str) -> bool:
    text = _clean(text)
    return (len(text) >= 2 and not _AMOUNT.search(text) and not _DATE.search(text)
            and not _NOT_LABEL.match(text) and not _CODE_ONLY.match(text))


def header_labels(pages: list[PageContent]) -> dict[str, str]:
    """Code compte -> libellé, lu sur les lignes d'en-tête du texte natif (première occurrence).

    Deux présentations sont reconnues :
      « F000516     DURANVAL     Camille »             (code et libellé sur la même ligne)
      « Honoraires CONSIG. COMPLEMENTAIRE ET »        (libellé coupé de part et d'autre
      « 62210004 »                                     d'un code seul sur sa ligne)
      « TVX REGARDS »
    """
    found: dict[str, str] = {}
    for page in pages:
        if not page.is_native:
            continue
        lines = page.text.splitlines()
        for i, line in enumerate(lines):
            s = line.strip()
            if _CODE_ONLY.match(s):
                c = _indent(line)
                parts = []
                for j in (i - 1, i + 1):
                    if 0 <= j < len(lines) and lines[j].strip() and _WRAP_MIN <= _indent(lines[j]) - c <= _WRAP_MAX \
                            and _is_label(lines[j]):
                        parts.append(_clean(lines[j]))
                if parts:
                    found.setdefault(s.upper(), " ".join(parts))
                continue
            m = _HEADER.match(s)
            if m and _is_label(m.group("label")):
                found.setdefault(m.group("code").upper(), _clean(m.group("label")))
    return found


def _norm_code(code) -> str:
    return re.sub(r"\s+", "", str(code or "")).upper()


def fill_account_labels(data: dict, fields: list[dict], pages: list[PageContent]) -> int:
    """Complète les libellés des tableaux qui ont une colonne code + une colonne libellé.

    Renvoie le nombre de libellés ajoutés ou corrigés.
    """
    targets = []
    for f in fields:
        if f.get("type") != "table":
            continue
        keys = [c["key"] for c in f.get("columns", [])]
        if "date" in keys:  # tableau d'écritures : « libelle » est celui de l'écriture, pas du compte
            continue
        code_key = next((k for k in CODE_KEYS if k in keys), None)
        label_key = next((k for k in LABEL_KEYS if k in keys), None)
        if code_key and label_key:
            targets.append((f["key"], code_key, label_key))
    if not targets:
        return 0
    headers = header_labels(pages)
    if not headers:
        return 0
    changed = 0
    for table_key, code_key, label_key in targets:
        for row in (data.get(table_key) or {}).get("value") or []:
            label = headers.get(_norm_code(row.get(code_key)))
            current = row.get(label_key)
            if label and current != label:
                row[label_key] = label
                changed += 1
            elif isinstance(current, str) and current != _clean(current):
                row[label_key] = _clean(current)  # espaces multiples hérités de la mise en page PDF
    return changed
