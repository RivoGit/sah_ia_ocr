"""OCR Assistant : lecture sûre des liens, fichiers joints, accès Pro et crédits (OpenAI simulé)."""
import http.server
import io
import json
import os
import threading
import uuid
import zipfile
from types import SimpleNamespace

import pytest

from app.services.assistant import links, sources

TEST_DB = os.environ.get("TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not TEST_DB, reason="TEST_DATABASE_URL non défini")


# ---------------------------------------------------------------- liens

@pytest.mark.parametrize("url", [
    "http://localhost/", "http://127.0.0.1/", "http://[::1]/", "http://10.0.0.1/", "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data", "http://[::ffff:127.0.0.1]/", "http://[64:ff9b::7f00:1]/",
    "https://user:secret@example.com/", "https://example.com:5432/", "file:///etc/passwd"])
def test_internal_links_refused(url):
    with pytest.raises(links.LinkError):
        links.fetch(url)


def test_find_urls_and_google_export():
    assert links.find_urls("voir (https://a.com/x), https://b.com/y_(z) et https://a.com/x.") == ["https://a.com/x", "https://b.com/y_(z)"]
    sheet = "https://docs.google.com/spreadsheets/d/1AbcDefGhiJkl/edit?gid=42#gid=42"
    assert links.export_url(sheet) == "https://docs.google.com/spreadsheets/d/1AbcDefGhiJkl/export?format=csv&gid=42"
    assert links.export_url("https://drive.google.com/file/d/1AbcDefGhiJkl/view") == "https://drive.google.com/uc?export=download&id=1AbcDefGhiJkl"
    assert links.export_url("https://example.com/a") == "https://example.com/a"


@pytest.fixture
def web(monkeypatch):
    """Petit site local, seule adresse non publique autorisée pendant le test."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "http://10.0.0.1/secret")
                self.end_headers()
                return
            body = (b"x" * (links.MAX_BYTES + 10) if self.path == "/big" else
                    "<html><head><title>Bon de livraison</title><script>secret()</script></head><body><table><tr><td>Article</td>"
                    "<td>Quantité</td></tr></table><p>Exemple de bon de livraison à remplir</p></body></html>".encode())
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass

        def log_message(self, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    real = links.is_public_ip
    monkeypatch.setattr(links, "is_public_ip", lambda ip: ip == "127.0.0.1" or real(ip))
    monkeypatch.setattr(links, "PORTS", (None, srv.server_port))
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_web_page_redirect_and_size(web):
    src = sources.read_link(f"{web}/page")
    assert src.kind == "web" and src.name == "Bon de livraison"
    assert "Article | Quantité" in src.text and "secret" not in src.text
    with pytest.raises(sources.SourceError, match="non publique"):
        sources.read_link(f"{web}/redirect")
    with pytest.raises(sources.SourceError, match="trop volumineux"):
        sources.read_link(f"{web}/big")


# ---------------------------------------------------------------- fichiers

def test_files():
    from openpyxl import Workbook

    wb = Workbook()
    wb.active.append(["Compte", "Date", "Débit"])
    buf = io.BytesIO()
    wb.save(buf)
    assert "Compte | Date | Débit" in sources.read("a.xlsx", buf.getvalue()).text
    csv = sources.read("a.csv", "Compte;Débit\n".encode() + b"401;1\n" * 500)
    assert csv.kind == "sheet" and "501 lignes au total" in csv.text and csv.text.count("401;1") < 50
    docx = io.BytesIO()
    with zipfile.ZipFile(docx, "w") as zf:
        zf.writestr("word/document.xml", "<w:p><w:r><w:t>Devis n&#176; 12</w:t></w:r></w:p>")
    assert sources.read("a.docx", docx.getvalue()).text == "Devis n° 12"
    for name, content in (("a.exe", b"MZ\x00\x01"), ("a.pdf", b"%PDF-1.4 xx"), ("vide.txt", b""), ("a.zip", b"PK\x03\x04xx")):
        with pytest.raises(sources.SourceError):
            sources.read(name, content)


def test_clean_draft():
    from app.api.assistant import clean_draft

    d = clean_draft({"name": "Frais", "description": "x" * 900, "instructions": "", "fields": [
        {"key": "total", "label": "Total", "type": "amount", "description": "y" * 900, "required": True, "columns": None},
        {"key": "total", "label": "Total bis", "type": "amount", "description": "", "required": False, "columns": None},
        {"key": "vide", "label": "Tableau vide", "type": "table", "description": "", "required": True, "columns": []},
        {"key": "lignes", "label": "Lignes", "type": "table", "description": "", "required": True,
         "columns": [{"key": "date", "label": "Date", "type": "date", "description": ""}]}]})
    assert [f["key"] for f in d["fields"]] == ["total", "total_2", "lignes"]
    assert len(d["description"]) == 500 and len(d["fields"][0]["description"]) == 300 and d["fields"][2]["required"] is False
    assert clean_draft(None) is None and clean_draft({"name": "Vide", "fields": []}) is None


def test_draft_sent_in_answer_shape_and_retry(monkeypatch):
    """Le modèle en cours a la même forme que la réponse attendue ; une réponse tronquée est retentée une fois."""
    from app.services.assistant import chat
    from app.services.ocr.llm import LlmTruncated, UsageTracker

    calls = []

    def fake(**kw):
        calls.append(kw)
        if kw["mode"] == "assistant":
            raise LlmTruncated("Réponse tronquée")
        return {"ok": True}

    monkeypatch.setattr(chat, "call_json", fake)
    monkeypatch.setattr(chat.ai_models, "choice", lambda role: SimpleNamespace(model=chosen[role]))
    chosen = {"assistant": "grand", "fast": "petit"}
    draft = {"name": "N", "description": "", "instructions": "", "fields": [
        {"key": "a", "label": "A", "type": "text", "description": "", "required": False, "columns": None},
        {"key": "t", "label": "T", "type": "table", "description": "", "required": False,
         "columns": [{"key": "c", "label": "C", "type": "date", "description": ""}]}]}
    assert chat.ask("Ajoute B", [], [], draft, "fr", UsageTracker()) == {"ok": True}
    assert [c["mode"] for c in calls] == ["assistant", "fast"]
    chosen["fast"] = "grand"  # même modèle pour les deux usages : le mode Précis prend le relais
    chat.ask("Ajoute B", [], [], draft, "fr", UsageTracker())
    assert [c["mode"] for c in calls[2:]] == ["assistant", "accurate"]
    sent = json.loads(calls[0]["user_content"][1]["text"].split("\n", 1)[1])
    simple, table = calls[0]["schema"]["properties"]["template"]["anyOf"][0]["properties"]["fields"]["items"]["anyOf"]
    assert list(sent["fields"][0]) == simple["required"] and list(sent["fields"][1]) == table["required"]


# ---------------------------------------------------------------- API : accès, crédits, création

ANSWER = {"notes": "colonnes", "action": "new", "reply": "Voici un modèle.", "suggestions": ["Ajoute la TVA"],
          "template": {"name": "Note de frais", "description": "", "instructions": "", "fields": [
              {"key": "total", "label": "Total", "type": "amount", "description": "", "required": False, "columns": None}]}}


@needs_db
def test_assistant_api(monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.core.config import settings
    from app.core.database import system_session
    from app.main import app
    from app.models import CreditHold, User, now_utc
    from app.services import accounts, credits
    from app.services.assistant import chat

    monkeypatch.setattr(settings, "require_email_verification", False)
    client = TestClient(app)
    email = f"assist-{uuid.uuid4().hex[:6]}@sahia-test.com"
    r = client.post("/api/auth/register", json={"email": email, "password": "motdepasse123", "full_name": "A"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    def chat_post(message="Crée un modèle", files=None, **extra):
        return client.post("/api/assistant/chat", headers=h, data={"payload": json.dumps({"message": message, **extra})}, files=files)

    def available():
        return client.get("/api/auth/me", headers=h).json()["credits"]

    seen = {}
    monkeypatch.setattr(chat, "call_json", lambda **kw: seen.update(kw) or json.loads(json.dumps(ANSWER)))

    # plans Gratuit et Starter : refusé
    assert client.get("/api/assistant", headers=h).json()["enabled"] is False
    assert chat_post().status_code == 402
    client.post("/api/billing/checkout", headers=h, json={"kind": "plan", "code": "starter", "interval": "month"})
    assert chat_post().status_code == 402
    assert client.post("/api/assistant/chat", data={"payload": "{}"}).status_code == 401

    # plan Pro : 2 crédits le message, +1 par fichier
    client.post("/api/billing/checkout", headers=h, json={"kind": "plan", "code": "pro", "interval": "month"})
    assert client.get("/api/assistant", headers=h).json()["enabled"] is True
    start = available()["available"]
    body = chat_post().json()
    assert body["credits_charged"] == 2 and body["action"] == "new" and body["draft"]["fields"][0]["key"] == "total"
    r = chat_post("", files=[("files", ("a.csv", b"Compte;Debit\n401;1\n", "text/csv"))], draft=body["draft"],
                  history=[{"role": "user", "text": "Bonjour"}, {"role": "assistant", "text": "Voici", "notes": "entetes"}])
    assert r.json()["credits_charged"] == 3, r.text
    assert "entetes" in seen["history"][1]["content"] and "401;1" in seen["user_content"][-1]["text"]
    assert available()["available"] == start - 5 and available()["held"] == 0
    ledger = client.get("/api/billing/summary", headers=h).json()["ledger"]
    assert ledger[0]["description"] == "OCR Assistant" and ledger[0]["amount"] == -3

    # échecs : rien n'est débité ni laissé en réserve
    assert chat_post("lis http://127.0.0.1/secret").status_code == 422
    assert chat_post("").status_code == 422 and chat_post("x" * 5000).status_code == 422
    monkeypatch.setattr(chat, "call_json", lambda **kw: 1 / 0)
    r = chat_post()
    assert r.status_code == 502 and "Aucun crédit" in r.json()["detail"]
    assert available()["available"] == start - 5 and available()["held"] == 0

    # le brouillon s'enregistre par la route habituelle des modèles
    r = client.post("/api/templates", headers=h, json=body["draft"])
    assert r.status_code == 200 and r.json()["fields"][0]["key"] == "total"

    # crédits insuffisants, et réservation abandonnée libérée par le worker
    db = system_session()
    try:
        account = accounts.user_account_id(db, uuid.UUID(client.get("/api/auth/me", headers=h).json()["user"]["id"]))
        rest = credits.balances(db, account)["available"]
        orphan = uuid.uuid4()
        assert credits.reserve(db, account, orphan, rest)
        db.commit()
        assert chat_post().status_code == 402
        assert credits.release_orphans(db, now_utc()) >= 1
        db.commit()
        assert db.scalar(select(CreditHold.status).where(CreditHold.document_id == orphan)) == "released"
        assert credits.balances(db, account)["available"] == rest

        # compte d'un super-administrateur : illimité même sans crédit disponible, consommation suivie hors soldes
        assert credits.reserve(db, account, orphan, rest)
        db.commit()
        monkeypatch.setattr(chat, "call_json", lambda **kw: json.loads(json.dumps(ANSWER)))
        user = db.get(User, uuid.UUID(client.get("/api/auth/me", headers=h).json()["user"]["id"]))
        assert chat_post().status_code == 402 and available()["unlimited"] is False
        user.is_superadmin = True
        db.commit()
        r = chat_post()
        assert r.status_code == 200 and r.json()["credits_charged"] == 2 and r.json()["credits"]["unlimited"] is True
        assert available()["total"] == rest and available()["held"] == rest
        line = client.get("/api/billing/summary", headers=h).json()["ledger"][0]
        assert (line["bucket"], line["amount"]) == ("unlimited", -2)
        user.is_superadmin = False  # redevenu ordinaire : ses propres crédits, intacts, s'appliquent de nouveau
        db.commit()
        assert chat_post().status_code == 402 and available()["total"] == rest
    finally:
        db.close()
