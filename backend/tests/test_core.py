"""Tests unitaires sans base de données ni OpenAI."""
from pathlib import Path

from app.seed import TEMPLATES
from app.services import credits
from app.services.exports import to_csv, to_json, to_xlsx
from app.services.ocr import document_reader as reader
from app.services.ocr.extractor import build_schema, make_chunks, merge
from app.services.ocr.normalize import parse_amount, parse_date
from app.services.ocr.validator import validate

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "[Grand livre] GrandLivre_2026-2027.pdf"


def tpl(code: str) -> dict:
    return next(t for t in TEMPLATES if t["code"] == code)


def test_parse_amount():
    assert parse_amount("1 234,56") == 1234.56
    assert parse_amount("1 234,56 €") == 1234.56
    assert parse_amount("1,234.56") == 1234.56
    assert parse_amount("1.234,56") == 1234.56
    assert parse_amount("(12,00)") == -12.0
    assert parse_amount("12,00-") == -12.0
    assert parse_amount("150 000 Ar") == 150000.0
    assert parse_amount("") is None
    assert parse_amount("abc") is None


def test_parse_date():
    assert parse_date("29/07/2026") == "2026-07-29"
    assert parse_date("2026-07-29") == "2026-07-29"
    assert parse_date("pas une date") is None


def test_estimate_credits():
    assert credits.estimate_credits(9, 9, True, "fast") == 18  # Grand Livre : 9 × (1 + 1)
    assert credits.estimate_credits(1, 0, False, "fast") == 2  # photo
    assert credits.estimate_credits(2, 2, False, "accurate") == 4


def test_schema_is_strict():
    schema = build_schema(tpl("facture")["fields"])
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    rows = schema["properties"]["lignes"]["items"]
    assert "_confidence" in rows["required"] and rows["additionalProperties"] is False


def test_merge_and_validate():
    fields = tpl("facture")["fields"]
    empty = {f["key"]: ([] if f["type"] == "table" else {"value": None, "confidence": 0}) for f in fields}
    part1 = {**empty, "numero_facture": {"value": "F-1", "confidence": 0.95},
             "total_ht": {"value": "100,00", "confidence": 0.9}, "total_tva": {"value": "20,00", "confidence": 0.9},
             "total_ttc": {"value": "125,00", "confidence": 0.9},
             "lignes": [{"description": "A", "quantite": "1", "prix_unitaire": "60,00", "taux_tva": "20",
                         "montant_ht": "60,00", "_confidence": 0.9}]}
    part2 = {**empty, "lignes": [{"description": "B", "quantite": "1", "prix_unitaire": "40,00", "taux_tva": "20",
                                  "montant_ht": "40,00", "_confidence": 0.4}]}
    data = merge([part1, part2], fields)
    assert len(data["lignes"]["value"]) == 2
    issues = validate(data, fields, tpl("facture")["checks"])
    messages = " | ".join(i["message"] for i in issues)
    assert "HT + TVA = TTC" in messages  # 120 ≠ 125
    assert "Somme des lignes" not in messages  # 60 + 40 = 100
    assert "ligne 2 : lecture incertaine" in messages
    assert "Fournisseur : champ obligatoire manquant" in messages


def test_exports():
    t = tpl("grand_livre")
    item = {"document": {"id": "x", "filename": "gl.pdf", "status_label": "Validé"},
            "data": {"societe": {"value": "SERVIMMO", "confidence": 1},
                     "comptes": {"value": [{"code": "40100000", "libelle": "Fournisseur", "total_debit": "1 153,00",
                                            "total_credit": "1 153,00", "_confidence": 1}], "confidence": 1}}}
    csv_text = to_csv(t, [item]).decode("utf-8-sig")
    assert "40100000" in csv_text and "1153,0" in csv_text
    assert to_xlsx(t, [item])[:2] == b"PK"
    assert b"SERVIMMO" in to_json(t, [item])


def test_read_sample_pdf():
    if not SAMPLE.exists():
        return
    analysis = reader.analyze(SAMPLE)
    assert analysis.page_count == 9 and analysis.native_pages == 9
    pages = reader.read_pages(SAMPLE)
    assert "Totaux" in pages[0].text
    chunks = make_chunks(pages, vision=False)
    assert sum(len(c.pages) for c in chunks) == 9


def test_grand_livre_account_labels():
    from app.services.ocr.document_reader import PageContent
    from app.services.ocr.labels import fill_account_labels, header_labels

    text = "\n".join([
        "         Date          Jnl        Folio                     Libellé                   Let.      Débit            Crédit",
        "         40100000              Fournisseur   Collectif",
        "                             F000516     ALENGRIN     Benoit",
        "         29/07/2026    FAC         747         ALENGRIN     Benoit Honoraires  TJ                                        973,00",
        "                                               Référé  appel en cause",
        "                                                         Totaux  auxiliaire : F000516                 1 153,00         1 153,00",
        "                             F000480     TOTAL   ENERGIE",
        "         01/06/2026    ANV         768         ANV   Annulation : TOTAL  ENERGIE                         34,19",
        "                                                          Totaux  compte   : 62111000                 1 200,00           700,00",
        "                               Honoraires   CONSIG.   COMPLEMENTAIRE        ET",
        "         62210004",
        "                               TVX  REGARDS",
        "         01/06/2026    REP         766         TGGV    Commissaires   de justice                         57,93",
        "                                               Assignation",
    ])
    pages = [PageContent(index=0, is_native=True, text=text)]
    h = header_labels(pages)
    assert h["F000516"] == "ALENGRIN Benoit"
    assert h["40100000"] == "Fournisseur Collectif"
    assert h["F000480"] == "TOTAL ENERGIE"          # un libellé peut commencer par « Total »
    assert h["62210004"] == "Honoraires CONSIG. COMPLEMENTAIRE ET TVX REGARDS"  # libellé sur deux lignes
    assert "29/07/2026" not in h and "0262" not in h

    fields = [{"key": "comptes", "type": "table", "columns": [{"key": "code"}, {"key": "libelle"}, {"key": "total_debit"}]}]
    data = {"comptes": {"value": [
        {"code": "F000516", "libelle": "A vérifier", "total_debit": "1 153,00"},
        {"code": "62210004", "libelle": "", "total_debit": "57,93"},
        {"code": "99999999", "libelle": "LHAB   REALISATIONS", "total_debit": "1,00"},
    ]}}
    assert fill_account_labels(data, fields, pages) == 2
    rows = data["comptes"]["value"]
    assert [r["libelle"] for r in rows] == ["ALENGRIN Benoit", "Honoraires CONSIG. COMPLEMENTAIRE ET TVX REGARDS", "LHAB REALISATIONS"]


def test_row_pages_and_collective_end():
    from app.services.ocr.document_reader import PageContent
    from app.services.ocr.rowpages import assign_row_pages

    p1 = "40100000 Fournisseur Collectif\nF000516 ALENGRIN Benoit\n29/07/2026 FAC 747 Honoraires 973,00\nTotaux auxiliaire : F000516 1 153,00 1 153,00\nF000002 SERVIMMO\n01/06/2026 ANV 70,00"
    p2 = "01/06/2026 ANV Paiement SERVIMMO 705,58\nTotaux auxiliaire : F000002 5 699,16 5 979,16\nTotaux compte : 40100000 6 852,16 7 132,16\n62111000 Honoraires de Gestion\nTotaux compte : 62111000 1 200,00 700,00"
    pages = [PageContent(index=0, text=p1, is_native=True), PageContent(index=1, text=p2, is_native=True)]
    fields = [{"key": "comptes", "type": "table", "columns": [{"key": "code"}, {"key": "libelle"}, {"key": "total_debit", "type": "amount"}]}]
    rows = [{"code": "F000516", "libelle": "ALENGRIN Benoit"}, {"code": "F000002", "libelle": "SERVIMMO"},
            {"code": "40100000", "libelle": "Fournisseur Collectif"}, {"code": "62111000", "libelle": "Honoraires de Gestion"},
            {"code": "ZZZ999", "libelle": "introuvable", "_page": 2}]
    data = {"comptes": {"value": rows}}
    assert assign_row_pages(data, fields, pages) == 5
    by = {r["code"]: r for r in rows}
    assert by["F000516"]["_pages"] == [0]
    assert by["F000002"]["_pages"] == [0, 1]          # compte sur deux pages
    assert by["40100000"]["_pages"] == [0, 1]
    assert by["ZZZ999"]["_pages"] == [1]              # repli sur la page donnée par l'IA
    assert by["40100000"]["_end_page"] == 1           # collectif : fin signalée
    assert "_end_page" not in by["F000002"]           # auxiliaire : pas de marquage
    assert "_end_page" not in by["62111000"]          # compte simple : pas de marquage


def test_i18n_api_translations():
    from app import seed
    from app.i18n import localize_plan_dict, localize_template_dict, parse_accept_language, set_lang, tr, _lang
    from app.services import exports
    from app.services.ocr.validator import validate

    assert parse_accept_language("en-GB,en;q=0.9,fr;q=0.8") == "en"
    assert parse_accept_language("fr-FR,fr;q=0.9") == "fr"
    assert parse_accept_language("de-DE") == "fr" and parse_accept_language(None) == "fr"

    token = set_lang("en")
    try:
        assert tr("Document introuvable") == "Document not found"
        assert tr("À vérifier") == "To review"
        assert tr("Extraction « Facture_mars.pdf » (Facture)") == "Extraction “Facture_mars.pdf” (Invoice)"  # nom de fichier intact
        assert tr("Crédits mensuels — plan Gratuit") == "Monthly credits — Free plan"
        assert tr("Abonnement Pro (annuel)") == "Pro subscription (yearly)"
        assert tr("Fichier trop volumineux (> 40 Mo)") == "File too large (> 40 MB)"
        assert tr("Texte inconnu du dictionnaire") == "Texte inconnu du dictionnaire"

        gl = next(t for t in seed.TEMPLATES if t["code"] == "grand_livre")
        loc = localize_template_dict({**gl, "is_system": True})
        assert loc["name"] == "General ledger"
        table = next(f for f in loc["fields"] if f["type"] == "table")
        assert [c["label"] for c in table["columns"]][:2] == ["Account code", "Label"]
        assert loc["fields"][0]["key"] == gl["fields"][0]["key"]  # clés inchangées
        custom = {"name": "Facture", "is_system": False, "fields": []}
        assert localize_template_dict(custom)["name"] == "Facture"  # modèle client : jamais traduit

        plan = next(p for p in seed.PLANS if p["code"] == "free")
        assert localize_plan_dict(plan)["name"] == "Free"
        assert localize_plan_dict(plan)["features"]["highlights"][0] == "50 credits / month"

        fields = [{"key": "total", "label": "Total TTC", "type": "amount", "required": True},
                  {"key": "lignes", "label": "Lignes", "type": "table", "required": True,
                   "columns": [{"key": "montant", "label": "Montant", "type": "amount"}]}]
        msgs = [i["message"] for i in validate({}, localize_template_dict({"is_system": True, "fields": fields})["fields"], [])]
        assert "Lines: no lines found" in msgs and "Total incl. tax: required field missing" in msgs

        items = [{"document": {"filename": "a.pdf", "status_label": "Validated", "id": "1"},
                  "data": {"total": {"value": "1234.5"}, "lignes": {"value": [{"montant": "10.5"}]}}}]
        csv_en = exports.to_csv({"name": "x", "fields": fields}, items).decode("utf-8-sig").splitlines()
        assert csv_en[0].startswith("Document,Status,") and "10.5" in csv_en[1]
    finally:
        _lang.reset(token)
    assert tr("Document introuvable") == "Document introuvable"  # retour au français


def test_rate_limiter_and_enforce(monkeypatch):
    import pytest
    from fastapi import HTTPException

    from app.core import ratelimit
    from app.core.ratelimit import RateLimiter

    lim = RateLimiter()
    assert [lim.hit("k", 3, 60) for _ in range(3)] == [None, None, None]
    wait = lim.hit("k", 3, 60)
    assert wait is not None and 1 <= wait <= 60  # 4e tentative refusée
    assert lim.retry_after("autre", 3, 60) is None  # clés indépendantes
    lim.reset("k")
    assert lim.hit("k", 3, 60) is None

    # fenêtre glissante : les tentatives anciennes ne comptent plus
    lim2 = RateLimiter()
    t = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: t[0])
    lim2.hit("x", 2, 10); lim2.hit("x", 2, 10)
    assert lim2.hit("x", 2, 10) == 10
    t[0] += 10.5
    assert lim2.hit("x", 2, 10) is None

    monkeypatch.setattr(ratelimit.settings, "rate_limit_enabled", True)
    monkeypatch.setattr(ratelimit, "limiter", RateLimiter())
    ratelimit.enforce("y", (1, 120))
    with pytest.raises(HTTPException) as exc:
        ratelimit.enforce("y", (1, 120))
    assert exc.value.status_code == 429 and exc.value.headers["Retry-After"] == "120"
    assert exc.value.detail == "Trop de tentatives : réessayez dans 2 min"


def test_production_requires_strong_jwt_secret():
    import pytest
    from pydantic import ValidationError

    from app.core.config import Settings

    for weak in ("change-me", "secret", "x" * 20):
        with pytest.raises(ValidationError):
            Settings(app_env="production", jwt_secret=weak, _env_file=None)
    assert Settings(app_env="production", jwt_secret="k" * 48, storage_encryption_key="x" * 43, _env_file=None).jwt_secret
    assert Settings(app_env="development", jwt_secret="change-me", _env_file=None)  # dev : toléré


def test_storage_encryption_roundtrip(tmp_path, monkeypatch):
    import pytest
    from cryptography.exceptions import InvalidTag

    from app.services import storage
    from app.services.ocr import document_reader as reader

    monkeypatch.setattr(storage.settings, "storage_dir", tmp_path)
    monkeypatch.setattr(storage.settings, "storage_encryption_key", storage.generate_key())
    import fitz
    pdf = fitz.open()
    pdf.new_page().insert_text((72, 72), "Grand livre test " * 10)
    content = pdf.tobytes()

    rel = storage.save_file(uuid_mod().uuid4(), content, "application/pdf")
    raw = storage.full_path(rel).read_bytes()
    assert storage.is_encrypted(raw) and b"Grand livre" not in raw  # illisible sur disque
    assert storage.read_bytes(rel) == content
    blob = storage.load(rel)
    assert reader.analyze(blob).page_count == 1 and "livre" in reader.read_pages(blob)[0].text
    assert reader.render_page_png(blob, 0).startswith(b"\x89PNG")

    with pytest.raises(InvalidTag):  # fichier déplacé ou échangé : refusé
        storage.decrypt(raw, "autre/chemin.pdf")
    monkeypatch.setattr(storage.settings, "storage_encryption_key", storage.generate_key())
    with pytest.raises(InvalidTag):  # mauvaise clé
        storage.read_bytes(rel)
    assert storage.decrypt(b"%PDF-1.7 en clair", "x.pdf") == b"%PDF-1.7 en clair"  # anciens fichiers lisibles


def uuid_mod():
    import uuid
    return uuid
