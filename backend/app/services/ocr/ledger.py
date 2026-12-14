"""Lecture déterministe des écritures d'un grand livre (PDF natif), contrôlée par les totaux imprimés.

Un grand livre contient des centaines d'écritures : les faire recopier par l'IA est lent, coûteux, et le compte
d'une écriture n'est pas répété quand il se poursuit sur la page suivante. On lit donc les écritures d'après la
position des mots sous les en-têtes de colonnes (Date, Libellé, Débit, Crédit) :

    40100000              Fournisseur Collectif            <- compte (collectif)
                 F000516  DURANVAL Camille                  <- compte auxiliaire
    29/07/2026  FAC  747  DURANVAL Camille Honoraires TJ                973,00     <- écriture
                          Référé appel en cause                                   <- suite du libellé
                          Totaux auxiliaire : F000516     1 153,00   1 153,00     <- contrôle

Le résultat n'est retenu que si les sommes recalculées sont égales aux totaux imprimés (par compte et pour
l'édition). Sinon (scan, autre présentation), read_entries() renvoie None et l'IA prend le relais.
"""
import logging
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from app.services.ocr.document_reader import Source, Word, read_words

log = logging.getLogger("sahia.ledger")

ENTRY_COLUMNS = {"compte", "date", "libelle", "debit", "credit"}

_DATE = re.compile(r"^\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}$")
_CODE = re.compile(r"^(?=[\w.-]*\d)[A-Za-z0-9][\w.-]{2,}$")
_AMOUNT = re.compile(r"^-?(?:\d{1,3}(?: \d{3})+|\d+),\d{2}-?$")
_NUMERIC = re.compile(r"^-?\d[\d,]*-?$")
_TOTAL = re.compile(r"^tota(?:l|ux)s? (?:(?P<kind>auxiliaires?|comptes?) ?: ?(?P<code>\S+)"
                    r"|(?P<all>edition|generaux|general|du grand livre)\b|a reporter\b|reportes?\b)")
_LINE_TOL = 3.0    # écart vertical entre les mots d'une même ligne (points)
_WRAP_GAP = 14.0   # écart maximal entre deux lignes d'un même libellé


@dataclass
class _Account:
    code: str
    label: str = ""


@dataclass
class _Columns:
    date_right: float
    text_left: float    # début de la zone « Libellé »
    text_right: float
    label_head_right: float
    amounts: dict[str, float]  # colonne -> bord droit de son en-tête


@dataclass
class Ledger:
    rows: list[dict] = field(default_factory=list)
    total_debit: str | None = None   # total de l'édition, tel qu'imprimé
    total_credit: str | None = None
    header: dict[str, str] = field(default_factory=dict)  # societe, adresse, code_postal, ville


def entries_field(fields: list[dict]) -> dict | None:
    """Tableau d'écritures du modèle (colonnes compte, date, libelle, debit, credit), s'il y en a un."""
    return next((f for f in fields if f.get("type") == "table"
                 and ENTRY_COLUMNS <= {c["key"] for c in f.get("columns") or []}), None)


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return re.sub(r"\s+", " ", "".join(ch for ch in s if not unicodedata.combining(ch))).strip().lower()


def _text(words: list[Word]) -> str:
    return re.sub(r"\s+", " ", " ".join(w.text for w in words)).strip()


def _dec(raw: str | None) -> Decimal:
    if not raw:
        return Decimal(0)
    s = raw.replace(" ", "").replace(",", ".")
    return Decimal("-" + s.strip("-")) if "-" in s else Decimal(s)


def _lines(words: list[Word]) -> list[list[Word]]:
    out: list[list[Word]] = []
    start = None
    for w in sorted(words, key=lambda w: (w.top, w.x0)):
        if start is None or w.top - start > _LINE_TOL:
            out.append([])
            start = w.top
        out[-1].append(w)
    return [sorted(line, key=lambda w: w.x0) for line in out]


def _address_block(words: list[Word]) -> dict[str, str]:
    """Bloc d'adresse de la page 1, au-dessus du tableau : société, lignes d'adresse, « code postal ville ».

        EXEMPLIA
        3 Avenue des Tilleuls
        2 BIS Avenue des Tilleuls
        75000 EXEMPLEVILLE
    """
    head: list[list[Word]] = []
    for line in _lines(words):
        if _columns(line):
            break
        head.append(line)
    else:
        return {}
    for n, line in enumerate(head):
        for i, w in enumerate(line[:-1]):
            city = _text(line[i + 1:])
            if not re.fullmatch(r"\d{5}", w.text) or not re.match(r"[^\W\d_]", city):
                continue
            # lignes précédentes alignées à gauche sur le code postal
            above = [[x for x in prev if x.x0 >= w.x0 - 2] for prev in head[:n]]
            block = [_text(part) for part in above if part and abs(part[0].x0 - w.x0) <= 2]
            if len(block) >= 2 and not block[0][0].isdigit():
                return {"societe": block[0], "adresse": ", ".join(block[1:]), "code_postal": w.text, "ville": city}
    return {}


def _columns(line: list[Word]) -> _Columns | None:
    """Colonnes d'après la ligne d'en-tête, ou None si ce n'en est pas une."""
    names = [_plain(w.text).rstrip(".:") for w in line]
    if not {"date", "libelle", "debit", "credit"} <= set(names):
        return None
    i_date, i_lib = names.index("date"), names.index("libelle")
    amounts: dict[str, float] = {}
    for i, (n, w) in enumerate(zip(names, line)):
        if n in ("debit", "credit", "solde", "cumul"):
            balance = n in ("debit", "credit") and i > 0 and names[i - 1] in ("solde", "cumul")
            if balance:
                amounts.pop(f"_{i - 1}", None)
            amounts[n if n in ("debit", "credit") and not balance and n not in amounts else f"_{i}"] = w.x1
    if i_lib == 0 or i_lib + 1 >= len(line) or not {"debit", "credit"} <= set(amounts):
        return None
    return _Columns(date_right=line[i_date].x1, text_left=line[i_lib - 1].x1, text_right=line[i_lib + 1].x0,
                    label_head_right=line[i_lib].x1, amounts=amounts)


def _split_amounts(line: list[Word], cols: _Columns) -> tuple[dict[str, str], list[Word]]:
    """Montants de la ligne par colonne (bord droit le plus proche), et mots restants."""
    limit = min(cols.amounts["debit"], cols.amounts["credit"]) - 40
    found: dict[str, str] = {}
    used: set[int] = set()
    group: list[int] = []

    def close() -> None:
        # « 1 153,00 » est lu en deux mots : on garde le plus long assemblage qui forme un montant
        for k in range(len(group)):
            part = group[k:]
            raw = " ".join(line[i].text for i in part)
            if _AMOUNT.match(raw) and line[part[-1]].x1 >= limit:
                right = line[part[-1]].x1
                col = min(cols.amounts, key=lambda c: abs(cols.amounts[c] - right))
                found.setdefault(col, raw)
                used.update(part)
                break
        group.clear()

    for i, w in enumerate(line):
        if not _NUMERIC.match(w.text) or w.x0 < cols.label_head_right:
            close()
            continue
        if group and w.x0 - line[group[-1]].x1 > 5:
            close()
        group.append(i)
        if "," in w.text:
            close()
    close()
    return found, [w for i, w in enumerate(line) if i not in used]


def parse(pages: list[list[Word]]) -> Ledger | None:
    """Écritures du grand livre, ou None si la présentation n'est pas reconnue ou si un total ne tombe pas juste."""
    ledger = Ledger(header=_address_block(pages[0]) if pages else {})
    main: _Account | None = None
    aux: _Account | None = None
    sums: dict[tuple, list[Decimal]] = defaultdict(lambda: [Decimal(0), Decimal(0)])
    pending: tuple[str, float] | None = None       # 1re partie d'un libellé de compte, avant son code
    wrapped: tuple[_Account, float] | None = None  # compte dont le libellé continue ligne suivante
    checked: set[tuple] = set()
    grand_total_ok = False

    for number, words in enumerate(pages, start=1):
        cols: _Columns | None = None
        entry: dict | None = None
        last_top = 0.0
        pending = wrapped = None
        for line in _lines(words):
            if cols is None:
                cols = _columns(line)
                continue
            top = line[0].top
            amounts, rest = _split_amounts(line, cols)
            if not rest:
                continue
            first = rest[0]

            m = _TOTAL.match(_plain(_text(rest)))
            if m:
                entry = None
                totals = [_dec(amounts.get("debit")), _dec(amounts.get("credit"))]
                if m.group("all"):
                    if sums[("all",)] != totals:
                        log.info("Grand livre : total de l'édition différent (%s / %s)", sums[("all",)], totals)
                        return None
                    grand_total_ok = True
                    ledger.total_debit, ledger.total_credit = amounts.get("debit"), amounts.get("credit")
                elif m.group("kind"):
                    is_aux = m.group("kind").startswith("aux")
                    code = m.group("code")
                    key = ("aux", main.code.lower() if main else "", code) if is_aux else ("main", code)
                    if sums[key] != totals:
                        log.info("Grand livre : total du compte %s différent (%s / %s)", code, sums[key], totals)
                        return None
                    checked.add(key)
                    aux = None
                    if not is_aux:
                        main = None
                continue

            if _DATE.match(first.text) and first.x0 <= cols.date_right:
                debit, credit = amounts.get("debit"), amounts.get("credit")
                if main is None or not (debit or credit):
                    log.info("Grand livre : écriture sans compte ou sans montant, page %d", number)
                    return None
                label = [w for w in rest[1:] if cols.text_left < w.x0 < cols.text_right]
                compte = f"{main.code} {aux.code} {aux.label}" if aux else f"{main.code} {main.label}"
                entry = {"compte": compte.strip(), "date": first.text, "libelle": _text(label),
                         "debit": debit, "credit": credit, "_confidence": 1.0, "_page": number}
                ledger.rows.append(entry)
                keys = [("all",), ("main", main.code.lower())]
                if aux:
                    keys.append(("aux", main.code.lower(), aux.code.lower()))
                for key in keys:
                    sums[key][0] += _dec(debit)
                    sums[key][1] += _dec(credit)
                last_top, pending, wrapped = top, None, None
                continue

            if first.x0 > cols.text_left:  # suite du libellé de l'écriture
                if entry is not None and top - last_top <= _WRAP_GAP:
                    more = _text([w for w in rest if w.x0 < cols.text_right])
                    entry["libelle"] = f"{entry['libelle']} {more}".strip()
                    last_top = top
                continue

            # ligne de compte : « CODE Libellé », ou libellé réparti au-dessus et au-dessous du code
            entry = None
            if wrapped and first.x0 > cols.date_right and top - wrapped[1] <= _WRAP_GAP:
                wrapped[0].label = f"{wrapped[0].label} {_text(rest)}".strip()
                wrapped = None
                continue
            if _CODE.match(first.text):
                account = _Account(first.text, _text(rest[1:]))
                if not account.label:
                    if pending and top - pending[1] <= _WRAP_GAP:
                        account.label = pending[0]
                    wrapped = (account, top)
                pending = None
                if first.x0 <= cols.date_right:
                    main, aux = account, None
                else:
                    aux = account
            else:
                pending = (_text(rest), top)

    if not ledger.rows:
        return None
    # chaque compte mouvementé doit avoir été contrôlé, sauf si le total général l'a déjà été
    moved = {k for k in sums if k[0] == "main"}
    if not grand_total_ok and not moved <= checked:
        log.info("Grand livre : comptes sans ligne de total, contrôle impossible")
        return None
    return ledger


def read_entries(path: Source) -> Ledger | None:
    try:
        return parse(read_words(path))
    except Exception:  # la lecture par l'IA reste possible
        log.exception("Lecture des écritures impossible")
        return None


def fill_missing_accounts(rows: list[dict]) -> int:
    """Lecture par l'IA : un compte qui se poursuit sur la page suivante n'y est pas répété ; on reprend le précédent."""
    previous, filled = None, 0
    for row in rows:
        if row.get("compte") not in (None, ""):
            previous = row["compte"]
        elif previous:
            row["compte"] = previous
            filled += 1
    return filled
