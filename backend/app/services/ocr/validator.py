"""Contrôles automatiques : champs obligatoires, formats, confiance, règles de cohérence du modèle."""
from app.i18n import get_lang
from app.services.ocr.normalize import normalize, parse_amount

# Messages des signalements (stockés en français ; recalculés en anglais à l'affichage, cf. api/common.issues_out)
MESSAGES = {
    "row_low": ("{label} — ligne {n} : lecture incertaine", "{label} — row {n}: low-confidence reading"),
    "cell_format": ("{label} — ligne {n}, {col} : format non reconnu « {raw} »", "{label} — row {n}, {col}: unrecognised format “{raw}”"),
    "no_rows": ("{label} : aucune ligne trouvée", "{label}: no lines found"),
    "required": ("{label} : champ obligatoire manquant", "{label}: required field missing"),
    "format": ("{label} : format non reconnu « {raw} »", "{label}: unrecognised format “{raw}”"),
    "low": ("{label} : lecture incertaine", "{label}: low-confidence reading"),
    "check": ("{label} : {a} ≠ {b}", "{label}: {a} ≠ {b}"),
}


def _msg(code: str, **kw) -> str:
    fr, en = MESSAGES[code]
    return (en if get_lang() == "en" else fr).format(**kw)

LOW_CONFIDENCE = 0.6


def _tol(target: float) -> float:
    return max(0.05, abs(target) * 0.001)


def _fmt(v: float) -> str:
    if get_lang() == "en":
        return f"{v:,.2f}"
    return f"{v:,.2f}".replace(",", " ").replace(".", ",")


def _sum_column(data: dict, table: str, column: str) -> float | None:
    rows = (data.get(table) or {}).get("value") or []
    values = [parse_amount(r.get(column)) for r in rows]
    values = [v for v in values if v is not None]
    return sum(values) if values else None


def _scalar(data: dict, key: str) -> float | None:
    return parse_amount((data.get(key) or {}).get("value"))


def validate(data: dict, fields: list[dict], checks: list[dict]) -> list[dict]:
    issues: list[dict] = []
    for fdef in fields:
        key, label, type_ = fdef["key"], fdef.get("label", fdef["key"]), fdef.get("type", "text")
        entry = data.get(key) or {}
        value = entry.get("value")
        if type_ == "table":
            for i, row in enumerate(value or []):
                if float(row.get("_confidence") or 1) < LOW_CONFIDENCE:
                    issues.append({"field": key, "row": i, "level": "warning",
                                   "message": _msg("row_low", label=label, n=i + 1)})
                for col in fdef.get("columns") or []:
                    raw = row.get(col["key"])
                    if raw not in (None, "") and col.get("type") in ("amount", "number", "date") \
                            and normalize(raw, col["type"]) is None:
                        issues.append({"field": key, "row": i, "column": col["key"], "level": "warning",
                                       "message": _msg("cell_format", label=label, n=i + 1,
                                                       col=col.get("label", col["key"]), raw=raw)})
            if fdef.get("required") and not value:
                issues.append({"field": key, "level": "error", "message": _msg("no_rows", label=label)})
            continue
        if value in (None, ""):
            if fdef.get("required"):
                issues.append({"field": key, "level": "error", "message": _msg("required", label=label)})
            continue
        if type_ in ("amount", "number", "date") and normalize(value, type_) is None:
            issues.append({"field": key, "level": "warning", "message": _msg("format", label=label, raw=value)})
        if not entry.get("corrected") and float(entry.get("confidence") or 0) < LOW_CONFIDENCE:
            issues.append({"field": key, "level": "warning", "message": _msg("low", label=label)})

    for chk in checks or []:
        label = chk.get("label", chk.get("type"))
        kind = chk.get("type")
        if kind == "sum_equals":
            total = _sum_column(data, chk["table"], chk["column"])
            target = _scalar(data, chk["target"])
            if total is not None and target is not None and abs(total - target) > _tol(target):
                issues.append({"field": chk["target"], "level": "warning", "check": True,
                               "message": _msg("check", label=label, a=_fmt(total), b=_fmt(target))})
        elif kind == "add_equals":
            parts = [_scalar(data, k) for k in chk["fields"]]
            target = _scalar(data, chk["target"])
            if all(p is not None for p in parts) and target is not None:
                total = sum(parts)
                if abs(total - target) > _tol(target):
                    issues.append({"field": chk["target"], "level": "warning", "check": True,
                                   "message": _msg("check", label=label, a=_fmt(total), b=_fmt(target))})
        elif kind == "balance":
            start, end = _scalar(data, chk["start"]), _scalar(data, chk["end"])
            debit = _sum_column(data, chk["table"], chk["debit"]) or 0.0
            credit = _sum_column(data, chk["table"], chk["credit"]) or 0.0
            if start is not None and end is not None:
                computed = start - debit + credit
                if abs(computed - end) > _tol(end):
                    issues.append({"field": chk["end"], "level": "warning", "check": True,
                                   "message": _msg("check", label=label, a=_fmt(computed), b=_fmt(end))})
    return issues
