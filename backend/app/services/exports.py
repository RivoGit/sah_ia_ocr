"""Exports CSV, Excel (.xlsx) et JSON des données extraites."""
import csv
import io
import json
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.i18n import get_lang, tr
from app.services.ocr.normalize import normalize

BRAND = "9A1D21"


def _cell(value, type_: str):
    """Valeur typée pour Excel/JSON (nombre, date ISO) avec repli sur le texte d'origine."""
    norm = normalize(value, type_)
    return norm if norm is not None else value


def _column_cell(value, col: dict):
    """Colonne de date avec « format » : vraie date (affichée JJ/MM/AAAA) au lieu du texte ISO."""
    out = _cell(value, col.get("type", "text"))
    if col.get("type") == "date" and col.get("format") == "dd/mm/yyyy":
        iso = normalize(value, "date")
        return date.fromisoformat(iso) if iso else out
    return out


def build_rows(template: dict, items: list[dict]) -> tuple[list[dict], dict[str, list[dict]]]:
    """items : [{document, data}] → (lignes principales, {table_key: lignes de détail})."""
    scalars = [f for f in template["fields"] if f.get("type") != "table"]
    tables = [f for f in template["fields"] if f.get("type") == "table"]
    main: list[dict] = []
    details: dict[str, list[dict]] = {t["key"]: [] for t in tables}
    for item in items:
        doc, data = item["document"], item["data"]
        row = {tr("Document"): doc["filename"], tr("Statut"): doc["status_label"]}
        for f in scalars:
            row[f["label"]] = _cell((data.get(f["key"]) or {}).get("value"), f.get("type", "text"))
        main.append(row)
        for t in tables:
            for i, r in enumerate((data.get(t["key"]) or {}).get("value") or []):
                line = {tr("Document"): doc["filename"], tr("N°"): i + 1}
                for col in t.get("columns") or []:
                    line[col.get("label", col["key"])] = _column_cell(r.get(col["key"]), col)
                details[t["key"]].append(line)
    return main, details


def to_csv(template: dict, items: list[dict]) -> bytes:
    main, details = build_rows(template, items)
    tables = [f for f in template["fields"] if f.get("type") == "table"]
    rows = main
    if len(tables) == 1:
        # CSV « à plat » : une ligne par ligne de tableau, en-tête du document répété
        lines_by_doc: dict[str, list[dict]] = {}
        doc_col = tr("Document")
        for line in details[tables[0]["key"]]:
            lines_by_doc.setdefault(line[doc_col], []).append(line)
        rows = []
        for head in main:
            lines = lines_by_doc.get(head[doc_col]) or [{}]
            for line in lines:
                rows.append({**head, **{k: v for k, v in line.items() if k != doc_col}})
        # colonnes homogènes
        keys: list[str] = []
        for r in rows:
            keys += [k for k in r if k not in keys]
        rows = [{k: r.get(k) for k in keys} for r in rows]
    buf = io.StringIO()
    if rows:
        # français : « ; » et virgule décimale (Excel FR) ; anglais : « , » et point décimal
        en = get_lang() == "en"
        writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), delimiter="," if en else ";")
        writer.writeheader()
        def text(v):
            if isinstance(v, float):
                return str(v) if en else str(v).replace(".", ",")
            return v.strftime("%d/%m/%Y") if isinstance(v, date) else v

        for r in rows:
            writer.writerow({k: text(v) for k, v in r.items()})
    return ("﻿" + buf.getvalue()).encode("utf-8")  # BOM : ouverture correcte dans Excel


def _write_sheet(ws, rows: list[dict]) -> None:
    if not rows:
        ws.append([tr("Aucune donnée")])
        return
    headers = list(rows[0].keys())
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=BRAND)
        cell.alignment = Alignment(vertical="center")
    for r in rows:
        ws.append([r.get(h) for h in headers])
    for i, h in enumerate(headers, start=1):
        width = max([len(str(h))] + [len(str(r.get(h) or "")) for r in rows[:200]])
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 60)
        for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
            for cell in row:
                if isinstance(cell.value, float):
                    cell.number_format = "#,##0.00"
                elif isinstance(cell.value, date):
                    cell.number_format = "dd/mm/yyyy"
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def to_xlsx(template: dict, items: list[dict]) -> bytes:
    main, details = build_rows(template, items)
    wb = Workbook()
    ws = wb.active
    ws.title = template["name"][:31]
    _write_sheet(ws, main)
    for t in [f for f in template["fields"] if f.get("type") == "table"]:
        sheet = wb.create_sheet(title=t.get("label", t["key"])[:31])
        _write_sheet(sheet, details[t["key"]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_json(template: dict, items: list[dict]) -> bytes:
    out = []
    for item in items:
        doc, data = item["document"], item["data"]
        record = {"document": doc["filename"], "document_id": doc["id"], "statut": doc["status_label"], "donnees": {}}
        for f in template["fields"]:
            entry = data.get(f["key"]) or {}
            if f.get("type") == "table":
                record["donnees"][f["key"]] = [
                    {c["key"]: _cell(r.get(c["key"]), c.get("type", "text")) for c in f.get("columns") or []}
                    for r in entry.get("value") or []
                ]
            else:
                record["donnees"][f["key"]] = _cell(entry.get("value"), f.get("type", "text"))
        out.append(record)
    return json.dumps({"modele": template["name"], "documents": out}, ensure_ascii=False, indent=2, default=str).encode()
