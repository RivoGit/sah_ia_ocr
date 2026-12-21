"""Organisations et utilisateurs : limites du plan, isolation, crédits communs, invitations, retour à un plan inférieur.

Exécution : $env:TEST_DATABASE_URL="postgresql+psycopg://...";  python -m pytest tests/test_organizations.py -q
"""
import io
import json
import os
import threading
import uuid
import zipfile

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_DB, reason="TEST_DATABASE_URL non défini")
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
def no_verification(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "require_email_verification", False)


def _email(prefix="org") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}@sahia-test.com"


def _bearer(r) -> dict:
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _owner(client, plan: str | None = "pro") -> dict:
    h = _bearer(client.post("/api/auth/register", json={"email": _email("owner"), "password": PASSWORD, "full_name": "Olive Test",
                                                        "company": "Alpha"}))
    if plan:
        _plan(client, h, plan)
    return h


def _plan(client, h, code):
    assert client.post("/api/billing/checkout", headers=h, json={"kind": "plan", "code": code}).status_code == 200


def _to_free(h, client):
    """Fin de l'abonnement : retour au plan Gratuit."""
    from app.core.database import system_session
    from app.services import accounts, billing

    db = system_session()
    billing.apply_plan(db, accounts.user_account_id(db, uuid.UUID(_me(client, h)["user"]["id"])), "free", "month", "none")
    db.commit()
    db.close()


def _me(client, h, org=None):
    r = client.get("/api/auth/me", headers=_in(h, org) if org else h)
    assert r.status_code == 200, r.text
    return r.json()


def _in(h, org) -> dict:
    return {**h, "X-Organization-Id": org}


def _org(client, h, name) -> str:
    r = client.post("/api/organizations", headers=h, json={"name": name})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _invite(client, h, orgs, email=None):
    return client.post("/api/organizations/members", headers=h,
                       json={"email": email or _email("member"), "full_name": "Mia Test", "organization_ids": orgs})


def _join(client, invitation) -> dict:
    token = invitation.json()["url"].split("token=")[1]
    return _bearer(client.post("/api/auth/accept-invite", json={"token": token, "password": PASSWORD}))


def _pdf(text="Bonjour") -> bytes:
    import fitz

    doc = fitz.open()
    doc.new_page().insert_text((72, 72), text)
    return doc.tobytes()


def _upload(client, h, org):
    return client.post("/api/documents", headers=_in(h, org), files=[("files", ("a.pdf", _pdf(), "application/pdf"))])


def _members(client, h) -> dict:
    return {m["id"]: m for m in client.get("/api/organizations", headers=h).json()["members"]}


@pytest.mark.parametrize("plan", [None, "starter"])
def test_not_available_below_pro(client, plan):
    h = _owner(client, plan)
    org = _me(client, h)["workspace"]["id"]
    assert client.get("/api/organizations", headers=h).json()["enabled"] is False
    assert client.post("/api/organizations", headers=h, json={"name": "Beta"}).status_code == 402
    assert client.patch(f"/api/organizations/{org}", headers=h, json={"name": "Beta"}).status_code == 402
    assert _invite(client, h, [org]).status_code == 402
    assert len(_me(client, h)["organizations"]) == 1


@pytest.mark.parametrize("plan,seats", [("pro", 3), ("business", 5)])
def test_seat_limit_includes_owner(client, plan, seats):
    h = _owner(client, plan)
    org = _me(client, h)["workspace"]["id"]
    for _ in range(seats - 2):
        assert _invite(client, h, [org]).status_code == 200
    # deux invitations en même temps pour la dernière place : une seule passe
    codes = []
    threads = [threading.Thread(target=lambda: codes.append(_invite(client, h, [org]).status_code)) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(codes) == [200, 402]
    r = _invite(client, h, [org])
    assert r.status_code == 402 and f"{seats} utilisateur(s), propriétaire compris" in r.json()["detail"]
    view = client.get("/api/organizations", headers=h).json()
    assert view["seats"] == view["seats_used"] == seats == len(view["members"])

    # suspendre libère une place ; elle n'est plus reprise si elle est occupée ; retirer aussi
    first, second = [i for i, m in _members(client, h).items() if m["role"] != "owner"][:2]
    assert client.patch(f"/api/organizations/members/{first}", headers=h, json={"suspended": True}).status_code == 200
    assert _invite(client, h, [org]).status_code == 200
    assert client.patch(f"/api/organizations/members/{first}", headers=h, json={"suspended": False}).status_code == 402
    assert client.delete(f"/api/organizations/members/{second}", headers=h).status_code == 200
    assert client.patch(f"/api/organizations/members/{first}", headers=h, json={"suspended": False}).status_code == 200


def test_invitation(client):
    from app.services import mailer

    h = _owner(client)
    org = _me(client, h)["workspace"]["id"]
    email = _email("member")
    r = _invite(client, h, [org], email)
    assert r.status_code == 200 and r.json()["email_sent"] is False  # pas de serveur d'e-mails : lien rendu au propriétaire
    assert any(email.encode() in p.read_bytes() for p in mailer.OUTBOX.glob("*.eml"))
    token = r.json()["url"].split("token=")[1]
    info = client.post("/api/auth/invitation", json={"token": token}).json()
    assert info == {"email": email, "full_name": "Mia Test", "invited_by": "Olive Test"}
    assert client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401  # pas encore activé
    assert next(m for m in _members(client, h).values() if m["email"] == email)["status"] == "invited"

    # un nouveau lien annule l'ancien
    r2 = client.post(f"/api/organizations/members/{r.json()['id']}/invite", headers=h)
    assert client.post("/api/auth/accept-invite", json={"token": token, "password": PASSWORD}).status_code == 400
    _join(client, r2)
    assert client.post("/api/auth/accept-invite", json={"token": r2.json()["url"].split("token=")[1], "password": PASSWORD}).status_code == 400
    assert client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    assert next(m for m in _members(client, h).values() if m["email"] == email)["status"] == "active"
    assert client.post(f"/api/organizations/members/{r.json()['id']}/invite", headers=h).status_code == 400

    # une adresse = un compte
    assert _invite(client, h, [org], email.upper()).status_code == 409
    # organisation d'un autre client : refusée, et l'utilisateur n'est pas créé
    other = _owner(client)
    foreign = _me(client, other)["workspace"]["id"]
    email2 = _email("member")
    assert _invite(client, h, [foreign], email2).status_code == 404
    assert all(m["email"] != email2 for m in _members(client, h).values())


def test_isolation_and_rights(client):
    h = _owner(client)
    alpha = _me(client, h)["workspace"]["id"]
    beta, gamma = _org(client, h, "Beta"), _org(client, h, "Gamma")
    assert client.post("/api/organizations", headers=h, json={"name": " beta "}).status_code == 409
    inv = _invite(client, h, [beta])
    m = _join(client, inv)

    assert _me(client, m)["account"]["role"] == "member"
    assert [o["id"] for o in _me(client, m)["organizations"]] == [beta]
    assert _me(client, m, alpha)["workspace"]["id"] == beta  # une organisation retirée n'est jamais rendue
    assert {o["id"] for o in _me(client, h)["organizations"]} == {alpha, beta, gamma}

    doc_a = _upload(client, h, alpha).json()["documents"][0]["id"]
    doc_b = _upload(client, m, beta).json()["documents"][0]["id"]
    # l'utilisateur ne voit que Beta, quelle que soit la façon de demander
    assert client.get("/api/documents", headers=m).json()["total"] == 1
    for org in (alpha, gamma, str(uuid.uuid4()), "pas-un-uuid"):
        assert client.get("/api/documents", headers=_in(m, org)).status_code == 404
        assert _upload(client, m, org).status_code == 404
    for path in (f"/api/documents/{doc_a}", f"/api/documents/{doc_a}/file", f"/api/documents/{doc_a}/pages/0"):
        assert client.get(path, headers=_in(m, beta)).status_code == 404
    # le propriétaire voit tout, une organisation à la fois
    assert client.get(f"/api/documents/{doc_b}", headers=_in(h, beta)).status_code == 200
    assert client.get(f"/api/documents/{doc_b}", headers=_in(h, alpha)).status_code == 404

    # réservé au propriétaire
    mid = inv.json()["id"]
    for call in (lambda: client.get("/api/organizations", headers=m), lambda: client.post("/api/organizations", headers=m, json={"name": "X"}),
                 lambda: _invite(client, m, [beta]), lambda: client.post(f"/api/organizations/{beta}/delete", headers=m, json={"confirm": "Beta"}),
                 lambda: client.patch(f"/api/organizations/members/{mid}", headers=m, json={"organization_ids": [alpha]}),
                 lambda: client.get("/api/billing/summary", headers=m), lambda: client.post("/api/billing/cancel", headers=m),
                 lambda: client.post("/api/billing/checkout", headers=m, json={"kind": "pack", "code": "pack_500"})):
        assert call().status_code == 403

    # autre client : rien n'est atteignable
    other = _owner(client)
    assert client.get("/api/documents", headers=_in(other, alpha)).status_code == 404
    assert client.patch(f"/api/organizations/{alpha}", headers=other, json={"name": "Pris"}).status_code == 404
    assert client.post(f"/api/organizations/{beta}/delete", headers=other, json={"confirm": "Beta"}).status_code == 404
    assert client.patch(f"/api/organizations/members/{mid}", headers=other, json={"suspended": True}).status_code == 404
    assert client.delete(f"/api/organizations/members/{mid}", headers=other).status_code == 404

    # accès retiré, puis suspension : effet immédiat, sans reconnexion
    client.patch(f"/api/organizations/members/{mid}", headers=h, json={"organization_ids": [gamma]})
    assert client.get("/api/documents", headers=_in(m, beta)).status_code == 404
    assert client.get("/api/documents", headers=_in(m, gamma)).json()["total"] == 0
    client.patch(f"/api/organizations/members/{mid}", headers=h, json={"organization_ids": []})
    assert client.get("/api/documents", headers=m).status_code == 403 and _me(client, m)["workspace"] is None
    client.patch(f"/api/organizations/members/{mid}", headers=h, json={"organization_ids": [beta], "suspended": True})
    assert client.get("/api/documents", headers=_in(m, beta)).status_code == 403
    assert "suspendu" in _me(client, m)["account"]["blocked"]

    # retrait : le compte disparaît, le document reste
    owner_id = _me(client, h)["user"]["id"]
    assert client.delete(f"/api/organizations/members/{owner_id}", headers=h).status_code == 400
    assert client.delete(f"/api/organizations/members/{mid}", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=m).status_code == 401
    assert client.get(f"/api/documents/{doc_b}", headers=_in(h, beta)).status_code == 200


def test_row_level_security(client):
    """Même sans filtre dans le code, PostgreSQL ne montre que l'organisation et le compte en cours."""
    from sqlalchemy import text

    from app.core.database import SessionLocal, scope_session, system_session
    from app.services import accounts

    h, other = _owner(client), _owner(client)
    alpha = _me(client, h)["workspace"]["id"]
    beta = _org(client, h, "Beta")
    _upload(client, h, alpha)
    db = system_session()
    account, stranger = (accounts.user_account_id(db, uuid.UUID(_me(client, x)["user"]["id"])) for x in (h, other))
    db.close()
    db = SessionLocal()
    try:
        def count(table):
            return db.execute(text(f"SELECT count(*) FROM {table}")).scalar()

        scope_session(db, uuid.UUID(alpha), account)
        assert count("documents") == 1 and count("subscriptions") == 1 and count("credit_ledger") >= 1
        db.rollback()
        scope_session(db, uuid.UUID(beta), account)
        assert count("documents") == 0 and count("subscriptions") == 1
        db.rollback()
        scope_session(db, uuid.UUID(alpha), stranger)
        assert db.execute(text("SELECT DISTINCT account_id FROM subscriptions")).scalars().all() == [stranger]
        db.rollback()
        scope_session(db, uuid.UUID(alpha))
        assert [count(t) for t in ("subscriptions", "credit_ledger", "credit_holds", "payments")] == [0, 0, 0, 0]
    finally:
        db.close()


def test_shared_credits_and_detail(client, monkeypatch):
    from app.services.ocr import pipeline
    from app.worker import claim_job, run_job

    while claim_job():  # tâches laissées par les autres tests
        pass
    h = _owner(client)
    alpha = _me(client, h)["workspace"]["id"]
    beta = _org(client, h, "Beta")
    m = _join(client, _invite(client, h, [beta]))
    start = _me(client, h)["credits"]["available"]

    generic = next(t for t in client.get("/api/templates", headers=h).json() if t["code"] == "generique")
    r = client.post("/api/documents", headers=_in(m, beta), data={"template_id": generic["id"]},
                    files=[("files", ("a.pdf", _pdf(), "application/pdf"))])
    held = r.json()["documents"][0]["credits_estimated"]
    assert _me(client, h, alpha)["credits"]["available"] == start - held == _me(client, m)["credits"]["available"]  # une seule réserve
    monkeypatch.setattr(pipeline, "extract", lambda *a, **k: {f["key"]: {"value": None, "confidence": 1} for f in generic["fields"]})
    run_job(claim_job())
    assert client.get("/api/documents", headers=_in(h, beta)).json()["items"][0]["status"] == "review"

    entry = client.get("/api/billing/summary", headers=h).json()["ledger"][0]
    assert (entry["amount"], entry["organization"], entry["user"]) == (-held, "Beta", "Mia Test")
    assert client.get("/api/dashboard", headers=_in(h, beta)).json()["credits_used_30d"] == held
    assert client.get("/api/dashboard", headers=_in(h, alpha)).json()["credits_used_30d"] == 0

    # créer une organisation ne donne pas de crédits
    before = _me(client, h)["credits"]
    _org(client, h, "Gamma")
    assert _me(client, h)["credits"] == before


def test_delete_organization(client):
    from app.services import storage

    h = _owner(client)
    alpha = _me(client, h)["workspace"]["id"]
    assert client.post(f"/api/organizations/{alpha}/delete", headers=h, json={"confirm": "Alpha"}).status_code == 400  # la dernière
    beta = _org(client, h, "Beta")
    start = _me(client, h)["credits"]["available"]
    keep = _upload(client, h, alpha).json()["documents"][0]["credits_estimated"]
    _upload(client, h, beta)
    folder = storage.full_path(beta)
    assert len(list(folder.iterdir())) == 1
    assert client.post(f"/api/organizations/{beta}/delete", headers=h, json={"confirm": "Bêta"}).status_code == 400
    r = client.post(f"/api/organizations/{beta}/delete", headers=h, json={"confirm": "beta"})
    assert r.json() == {"ok": True, "documents_deleted": 1}
    assert not list(folder.iterdir())
    assert _me(client, h)["credits"]["available"] == start - keep  # réservation de Beta rendue, celle d'Alpha gardée
    assert client.get("/api/documents", headers=_in(h, beta)).status_code == 404
    assert client.get("/api/documents", headers=h).json()["total"] == 1


def test_copy_template(client):
    h = _owner(client)
    alpha = _me(client, h)["workspace"]["id"]
    beta = _org(client, h, "Beta")
    m = _join(client, _invite(client, h, [alpha]))
    tpl = client.post("/api/templates", headers=h, json={"name": "Colis", "fields": [{"label": "Poids", "type": "number"}]}).json()
    assert client.post(f"/api/templates/{tpl['id']}/copy", headers=_in(m, alpha), json={"organization_id": beta}).status_code == 404
    assert client.post(f"/api/templates/{tpl['id']}/copy", headers=h, json={"organization_id": beta}).json()["organization"] == "Beta"
    copies = [t for t in client.get("/api/templates", headers=_in(h, beta)).json() if not t["is_system"]]
    assert len(copies) == 1 and copies[0]["name"] == "Colis" and copies[0]["id"] != tpl["id"]
    assert len([t for t in client.get("/api/templates", headers=h).json() if not t["is_system"]]) == 1


def test_downgrade(client):
    h = _owner(client, "business")
    alpha = _me(client, h)["workspace"]["id"]
    beta = _org(client, h, "Beta")
    doc = _upload(client, h, beta).json()["documents"][0]["id"]
    users = [_join(client, _invite(client, h, [beta])) for _ in range(3)]
    assert all(client.get("/api/documents", headers=u).status_code == 200 for u in users)

    _plan(client, h, "pro")  # 5 -> 3 : le plus récent est bloqué, le propriétaire peut choisir qui garde l'accès
    assert [client.get("/api/documents", headers=u).status_code for u in users] == [200, 200, 403]
    rows = list(_members(client, h).values())
    assert [r["status"] for r in rows] == ["active", "active", "active", "over_limit"]
    client.patch(f"/api/organizations/members/{rows[1]['id']}", headers=h, json={"suspended": True})
    assert [client.get("/api/documents", headers=u).status_code for u in users] == [403, 200, 200]

    _to_free(h, client)
    assert [client.get("/api/documents", headers=u).status_code for u in users] == [403] * 3
    assert [o["read_only"] for o in _me(client, h)["organizations"]] == [False, True]
    assert client.get(f"/api/documents/{doc}", headers=_in(h, beta)).status_code == 200  # consultation
    assert _upload(client, h, beta).status_code == 402
    assert client.post(f"/api/documents/{doc}/reprocess", headers=_in(h, beta), json={}).status_code == 402
    assert _upload(client, h, alpha).status_code == 200
    assert client.post(f"/api/organizations/{beta}/delete", headers=h, json={"confirm": "Beta"}).status_code == 200

    _plan(client, h, "pro")  # retour au plan Pro : rien n'a été perdu
    assert _me(client, users[1])["account"]["blocked"] is None


def test_account_export_and_deletion(client):
    h = _owner(client)
    alpha = _me(client, h)["workspace"]["id"]
    beta = _org(client, h, "Beta")
    m1, m2 = _join(client, _invite(client, h, [beta])), _join(client, _invite(client, h, [beta]))
    _upload(client, h, alpha)
    _upload(client, m1, beta)

    def archive(who):
        return zipfile.ZipFile(io.BytesIO(client.get("/api/account/export", headers=who).content))

    zf = archive(h)
    assert {d["organisation"] for d in json.loads(zf.read("documents.json"))} == {"Alpha", "Beta"}
    assert sum(n.startswith("fichiers/") for n in zf.namelist()) == 2 and len(json.loads(zf.read("compte.json"))["utilisateurs"]) == 3
    assert set(archive(m1).namelist()) == {"LISEZ-MOI.txt", "compte.json", "securite.json"}  # rien des documents du client

    # un utilisateur ne supprime que son compte
    body = {"password": PASSWORD, "confirm": "SUPPRIMER"}
    assert client.post("/api/account/delete", headers=m1, json=body).json()["documents_deleted"] == 0
    assert client.get("/api/documents", headers=_in(h, beta)).json()["total"] == 1
    # le propriétaire supprime tout
    assert client.post("/api/account/delete", headers=h, json=body).json()["documents_deleted"] == 2
    assert client.get("/api/auth/me", headers=h).status_code == client.get("/api/auth/me", headers=m2).status_code == 401


def test_purge_follows_the_account_plan(client):
    """L'historique de 30 jours ne concerne que le plan Gratuit, pour toutes les organisations du compte."""
    from datetime import timedelta

    from sqlalchemy import update

    from app.core.database import system_session
    from app.models import Document, now_utc
    from app.services import gdpr

    h = _owner(client)
    beta = _org(client, h, "Beta")
    doc = _upload(client, h, beta).json()["documents"][0]["id"]
    db = system_session()
    try:
        db.execute(update(Document).where(Document.id == uuid.UUID(doc)).values(created_at=now_utc() - timedelta(days=40), status="review"))
        db.commit()
        gdpr.purge(db)
        assert client.get(f"/api/documents/{doc}", headers=_in(h, beta)).status_code == 200
        _to_free(h, client)
        gdpr.purge(db)
        assert client.get(f"/api/documents/{doc}", headers=_in(h, beta)).status_code == 404
    finally:
        db.close()


def test_admin_view(client):
    from app.core.database import system_session
    from app.services import accounts

    h = _owner(client)
    org = _me(client, h)["workspace"]["id"]
    inv = _invite(client, h, [org])
    owner = _me(client, h)["user"]
    db = system_session()
    email = _email("admin")
    accounts.create_account(db, email, PASSWORD, "Admin", is_superadmin=True)
    db.commit()
    db.close()
    adm = _bearer(client.post("/api/auth/login", json={"email": email, "password": PASSWORD}))
    row = client.get(f"/api/admin/users/{inv.json()['id']}", headers=adm).json()
    assert row["role"] == "member" and row["owner_email"] == owner["email"] and row["plan_code"] == "pro"
    assert client.post(f"/api/admin/users/{inv.json()['id']}/plan", headers=adm, json={"plan_code": "free"}).status_code == 400
    assert client.post(f"/api/admin/users/{inv.json()['id']}/credits", headers=adm, json={"amount": 5}).status_code == 400
    assert len(client.get(f"/api/admin/users/{owner['id']}", headers=adm).json()["members"]) == 2
    assert client.get("/api/admin/payments", headers=adm).json()[0]["customer"]
    # client désactivé : ses utilisateurs n'ont plus accès non plus
    m = _join(client, inv)
    client.patch(f"/api/admin/users/{owner['id']}", headers=adm, json={"is_active": False})
    assert client.get("/api/documents", headers=m).status_code == 403
