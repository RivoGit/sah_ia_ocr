"""Sécurité de bout en bout sur une vraie base PostgreSQL : sessions révocables, e-mails, fichiers, audit, en-têtes.

Exécution : $env:TEST_DATABASE_URL="postgresql+psycopg://...";  python -m pytest tests/test_security_e2e.py -q
"""
import email
import os
import re
import uuid
from datetime import timedelta
from email import policy

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_DB, reason="TEST_DATABASE_URL non défini")
if TEST_DB:
    os.environ["DATABASE_URL"] = TEST_DB
    os.environ["STRIPE_SECRET_KEY"] = ""
    os.environ["OPENAI_API_KEY"] = ""
    os.environ["APP_ENV"] = "development"
    os.environ["RATE_LIMIT_ENABLED"] = "false"
    os.environ["SMTP_HOST"] = ""

PASSWORD = "motdepasse123"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from fastapi.testclient import TestClient

    from app.core.config import settings
    from app.main import app
    from app.services import mailer

    settings.storage_dir = tmp_path_factory.mktemp("storage")
    mailer.OUTBOX = tmp_path_factory.mktemp("outbox")
    return TestClient(app)


@pytest.fixture(autouse=True)
def verification_on(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "require_email_verification", True)


def _email() -> str:
    return f"sec-{uuid.uuid4().hex[:8]}@sahia-test.com"


def _mails_to(address: str) -> list[email.message.EmailMessage]:
    from app.services import mailer

    out = []
    for p in sorted(mailer.OUTBOX.glob("*.eml")):
        msg = email.message_from_bytes(p.read_bytes(), policy=policy.default)
        if msg["To"] == address:
            out.append(msg)
    return out


def _token_from_last_mail(address: str, path: str) -> str:
    body = _mails_to(address)[-1].get_body(("plain",)).get_content()
    return re.search(rf"{path}\?token=([\w-]+)", body).group(1)


def _register(client, address: str) -> tuple[dict, str]:
    client.cookies.clear()
    r = client.post("/api/auth/register", json={"email": address, "password": PASSWORD, "full_name": "Test"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.cookies.get("sahia_refresh")


def _login(client, address: str, password: str = PASSWORD) -> tuple[dict, str]:
    client.cookies.clear()
    r = client.post("/api/auth/login", json={"email": address, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.cookies.get("sahia_refresh")


def _refresh(client, cookie: str):
    client.cookies.clear()
    return client.post("/api/auth/refresh", headers={"Cookie": f"sahia_refresh={cookie}"})


def _actions(address: str) -> list[str]:
    from sqlalchemy import select

    from app.core.database import system_session
    from app.models import AuditLog

    db = system_session()
    try:
        return list(db.scalars(select(AuditLog.action).where(AuditLog.actor_email == address).order_by(AuditLog.id)))
    finally:
        db.close()


def test_email_verification_and_file_signature(client):
    address = _email()
    h, _ = _register(client, address)
    me = client.get("/api/auth/me", headers=h).json()
    assert me["user"]["email_verified"] is False and me["require_email_verification"] is True

    fake = ("facture.pdf", b"MZ\x90\x00 programme Windows renomme", "application/pdf")
    r = client.post("/api/documents", headers=h, files=[("files", fake)])
    assert r.status_code == 403  # traitements bloqués tant que l'adresse n'est pas confirmée

    token = _token_from_last_mail(address, "/verify-email")
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 400  # usage unique
    assert client.get("/api/auth/me", headers=h).json()["user"]["email_verified"] is True

    r = client.post("/api/documents", headers=h, files=[("files", fake)])
    assert r.status_code == 200, r.text
    assert r.json()["rejected"][0]["reason"].startswith("Format non pris en charge")  # signature, pas l'extension
    assert "auth.email_verified" in _actions(address)


def test_refresh_rotation_grace_and_reuse(client, monkeypatch):
    from app.services import sessions

    address = _email()
    _register(client, address)
    h, c1 = _login(client, address)
    r = _refresh(client, c1)
    assert r.status_code == 200
    c2 = r.cookies.get("sahia_refresh")
    assert c2 and c2 != c1
    assert _refresh(client, c1).status_code == 200  # onglet concurrent : délai de grâce
    assert _refresh(client, c2).status_code == 200  # jeton remplacé entre-temps : toujours dans la grâce

    monkeypatch.setattr(sessions, "GRACE", timedelta(0))
    assert _refresh(client, c1).status_code == 401  # réutilisation hors délai : vol présumé
    assert client.get("/api/auth/me", headers=h).status_code == 401  # session révoquée, jeton d'accès inclus
    assert "auth.session_reuse" in _actions(address)


def test_sessions_logout_and_change_password(client):
    address = _email()
    _register(client, address)
    ha, ca = _login(client, address)
    hb, _ = _login(client, address)

    rows = client.get("/api/auth/sessions", headers=ha).json()
    assert len(rows) >= 3 and sum(r["current"] for r in rows) == 1  # inscription + 2 connexions

    r = client.post("/api/auth/change-password", headers=ha,
                    json={"current_password": "mauvais", "new_password": "nouveaumdp456"})
    assert r.status_code == 400
    r = client.post("/api/auth/change-password", headers=ha,
                    json={"current_password": PASSWORD, "new_password": "nouveaumdp456"})
    assert r.status_code == 200 and r.json()["other_sessions_closed"] >= 2
    assert client.get("/api/auth/me", headers=hb).status_code == 401  # autre appareil déconnecté
    assert client.get("/api/auth/me", headers=ha).status_code == 200  # session courante conservée
    assert _mails_to(address)[-1]["Subject"] == "Votre mot de passe a été modifié"

    client.cookies.clear()
    client.post("/api/auth/logout", headers={"Cookie": f"sahia_refresh={ca}"})
    assert client.get("/api/auth/me", headers=ha).status_code == 401
    assert {"auth.password_changed", "auth.logout"} <= set(_actions(address))


def test_forgot_and_reset_password(client):
    address = _email()
    h, _ = _register(client, address)
    before = len(_mails_to("inconnu@sahia-test.com"))
    assert client.post("/api/auth/forgot-password", json={"email": "inconnu@sahia-test.com"}).json() == {"ok": True}
    assert len(_mails_to("inconnu@sahia-test.com")) == before  # rien n'est révélé ni envoyé

    assert client.post("/api/auth/forgot-password", json={"email": address}).status_code == 200
    token = _token_from_last_mail(address, "/reset-password")
    r = client.post("/api/auth/reset-password", json={"token": token, "password": "autremdp789"})
    assert r.status_code == 200
    assert client.post("/api/auth/reset-password", json={"token": token, "password": "x" * 10}).status_code == 400
    assert client.get("/api/auth/me", headers=h).status_code == 401  # toutes les sessions fermées
    client.cookies.clear()
    assert client.post("/api/auth/login", json={"email": address, "password": PASSWORD}).status_code == 401
    h2, _ = _login(client, address, "autremdp789")
    assert client.get("/api/auth/me", headers=h2).json()["user"]["email_verified"] is True


def test_admin_audit_reset_link_and_headers(client):
    from app.core.database import system_session
    from app.models import now_utc
    from app.services import accounts

    admin = _email()
    db = system_session()
    try:
        user, _ = accounts.create_account(db, admin, PASSWORD, "Admin", is_superadmin=True)
        user.email_verified_at = now_utc()
        db.commit()
    finally:
        db.close()
    target = _email()
    _register(client, target)
    ha, _ = _login(client, admin)

    data = client.get("/api/admin/audit", headers=ha, params={"q": target}).json()
    assert data["total"] >= 1 and data["items"][0]["actor_email"] == target
    assert {i["label"] for i in data["items"]} >= {"Création de compte"}
    en = client.get("/api/admin/audit", headers={**ha, "Accept-Language": "en"}, params={"q": target}).json()
    assert "Account created" in {i["label"] for i in en["items"]}

    users = client.get("/api/admin/users", headers=ha, params={"q": target}).json()
    uid = next(u["id"] for u in (users["items"] if isinstance(users, dict) else users) if u["email"] == target)
    r = client.post(f"/api/admin/users/{uid}/reset-link", headers=ha)
    assert r.status_code == 200 and "/reset-password?token=" in r.json()["url"]
    assert "admin.reset_link" in _actions(admin)

    h = client.get("/api/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "default-src 'none'" in h["content-security-policy"]


# ---------------------------------------------------------------- RGPD

def _pdf(text: str) -> bytes:
    import fitz

    doc = fitz.open()
    doc.new_page().insert_text((72, 72), text)
    return doc.tobytes()


def _verified_account(client) -> tuple[str, dict]:
    address = _email()
    h, _ = _register(client, address)
    client.post("/api/auth/verify-email", json={"token": _token_from_last_mail(address, "/verify-email")})
    return address, h


def _documents_of(address: str):
    from sqlalchemy import select

    from app.core.database import system_session
    from app.models import AccountMember, Document, User, Workspace

    db = system_session()
    try:
        ws = (select(Workspace.id).join(AccountMember, AccountMember.account_id == Workspace.account_id)
              .join(User, User.id == AccountMember.user_id).where(User.email == address))
        return db.scalars(select(Document).where(Document.workspace_id.in_(ws))).all()
    finally:
        db.close()


def test_gdpr_export_purge_and_delete(client, monkeypatch):
    import io
    import zipfile

    from sqlalchemy import update

    from app.core.config import settings
    from app.core.database import system_session
    from app.models import Document, now_utc
    from app.services import gdpr, storage

    monkeypatch.setattr(settings, "storage_encryption_key", storage.generate_key())
    address, h = _verified_account(client)
    original = _pdf("Releve confidentiel RGPD")
    r = client.post("/api/documents", headers=h, files=[("files", ("releve.pdf", original, "application/pdf"))])
    assert r.status_code == 200 and not r.json()["rejected"], r.text
    (doc,) = _documents_of(address)
    assert storage.is_encrypted(storage.full_path(doc.storage_path).read_bytes())  # chiffré sur disque

    # export : archive complète, fichier d'origine déchiffré
    assert client.get("/api/account/retention", headers=h).json()["history_days"] == 30
    r = client.get("/api/account/export", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    assert {"compte.json", "documents.json", "credits.json", "securite.json"} <= set(names)
    assert address in zf.read("compte.json").decode()
    exported = [n for n in names if n.startswith("fichiers/") and n.endswith("releve.pdf")]
    assert exported and zf.read(exported[0]) == original
    assert "account.export" in _actions(address)

    # purge : plan Gratuit = 30 jours d'historique
    db = system_session()
    db.execute(update(Document).where(Document.id == doc.id)
               .values(created_at=now_utc() - timedelta(days=31), status="done"))
    db.commit()
    stats = gdpr.purge(db)
    db.close()
    assert stats["documents"] >= 1 and not _documents_of(address)
    assert not storage.full_path(doc.storage_path).exists()

    # suppression du compte
    client.post("/api/documents", headers=h, files=[("files", ("autre.pdf", _pdf("Autre"), "application/pdf"))])
    (doc2,) = _documents_of(address)
    client.cookies.clear()
    client.post("/api/auth/login", json={"email": address, "password": "erreur-de-frappe"})  # tentative journalisée
    bad = client.post("/api/account/delete", headers=h, json={"password": PASSWORD, "confirm": "non"})
    assert bad.status_code == 400
    bad = client.post("/api/account/delete", headers=h, json={"password": "mauvais-mdp", "confirm": "SUPPRIMER"})
    assert bad.status_code == 400
    r = client.post("/api/account/delete", headers=h, json={"password": PASSWORD, "confirm": "supprimer"})
    assert r.status_code == 200 and r.json()["documents_deleted"] == 1, r.text
    assert not storage.full_path(doc2.storage_path).exists()
    assert _actions(address) == []  # plus aucune trace de l'adresse en clair dans le journal
    assert client.get("/api/auth/me", headers=h).status_code == 401
    client.cookies.clear()
    assert client.post("/api/auth/login", json={"email": address, "password": PASSWORD}).status_code == 401
    assert "account.delete" in _actions(gdpr.pseudonym(address))
