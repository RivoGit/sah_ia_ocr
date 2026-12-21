"""Normalisation des valeurs extraites (montants, nombres, dates)."""
import re
from datetime import date

from dateutil import parser as dateparser

_SPACES = re.compile(r"[\s  ']")
_CURRENCY = re.compile(r"[€$£]|EUR|USD|MGA|Ar\b|Fmg|CHF|XOF|XAF", re.IGNORECASE)
_PERCENT = re.compile(r"\s*%\s*$")


def parse_amount(raw) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip()
    if not s:
        return None
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1]
    s = _CURRENCY.sub("", s)
    s = _SPACES.sub("", s)
    if s.endswith("-"):
        negative, s = True, s[:-1]
    if s.startswith("-"):
        negative, s = True, s[1:]
    s = s.lstrip("+")
    if not s:
        return None
    if "," in s and "." in s:
        # le dernier séparateur est le décimal
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = s.replace(",", "") if len(tail) == 3 and head.replace(",", "").isdigit() and s.count(",") > 1 \
            else s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        value = float(s)
    except ValueError:
        return None
    return -value if negative else value


def parse_date(raw) -> str | None:
    """Retourne une date ISO (AAAA-MM-JJ) ou None."""
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        try:
            date.fromisoformat(s)
            return s
        except ValueError:
            return None
    try:
        return dateparser.parse(s, dayfirst=True, fuzzy=False).date().isoformat()
    except (ValueError, OverflowError, TypeError):
        return None


def normalize(value, type_: str):
    if value in (None, ""):
        return None
    if type_ == "number" and isinstance(value, str):
        value = _PERCENT.sub("", value)  # taux : « 20 % » vaut 20 ; un montant suivi de % reste signalé
    if type_ in ("amount", "number"):
        return parse_amount(value)
    if type_ == "date":
        return parse_date(value)
    if type_ == "boolean":
        return str(value).strip().lower() in ("true", "oui", "yes", "1", "vrai", "x")
    return value
