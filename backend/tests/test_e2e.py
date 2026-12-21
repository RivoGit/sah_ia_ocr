"""Test de bout en bout sur une vraie base PostgreSQL (vide, migrée et seedée).

Exécution : $env:TEST_DATABASE_URL="postgresql+psycopg://...";  python -m pytest tests/test_e2e.py -q
OpenAI est simulé : on vérifie le circuit complet (crédits, isolation, révision, exports, facturation).
"""
import os
import uuid
from pathlib import Path

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_DB, reason="TEST_DATABASE_URL non défini")
if TEST_DB:
    os.environ["DATABASE_URL"] = TEST_DB
    os.environ["STRIPE_SECRET_KEY"] = ""
    os.environ["OPENAI_API_KEY"] = ""
    os.environ["APP_ENV"] = "development"
    os.environ["RATE_LIMIT_ENABLED"] = "false"
    os.environ["REQUIRE_EMAIL_VERIFICATION"] = "false"  # les tests existants importent sans confirmer l'adresse

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "[Grand livre] GrandLivre_2026-2027.pdf"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from app.core.config import settings

    settings.storage_dir = tmp_path_factory.mktemp("storage")
    settings.require_email_verification = False  # ce parcours importe sans confirmer l'adresse
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)


def register(client, name):
    email = f"{name}-{uuid.uuid4().hex[:6]}@sahia-test.com"
    r = client.post("/api/auth/register", json={"email": email, "password": "motdepasse123", "full_name": name})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def templates_by_code(client, h):
    return {t["code"]: t for t in client.get("/api/templates", headers=h).json()}


def run_next_job():
    from app.worker import claim_job, run_job

    job = claim_job()
    assert job is not None
    run_job(job)


def test_full_flow(client, monkeypatch):
    a = register(client, "alice")
    b = register(client, "bruno")

    me = client.get("/api/auth/me", headers=a).json()
    assert me["credits"]["available"] == 50 and me["plan"]["code"] == "free"

    tpls = templates_by_code(client, a)
    assert {"facture", "grand_livre", "generique"} <= set(tpls)
    gl = tpls["grand_livre"]

    # ---------------- import : 9 pages natives + tableau = 18 crédits réservés
    with open(SAMPLE, "rb") as fh:
        r = client.post("/api/documents", headers=a, data={"template_id": gl["id"], "mode": "fast"},
                        files=[("files", (SAMPLE.name, fh, "application/pdf"))])
    assert r.status_code == 200, r.text
    doc = r.json()["documents"][0]
    assert doc["status"] == "queued" and doc["page_count"] == 9 and doc["credits_estimated"] == 18
    assert client.get("/api/auth/me", headers=a).json()["credits"]["available"] == 32

    # mode Précis refusé au plan Gratuit
    with open(SAMPLE, "rb") as fh:
        r = client.post("/api/documents", headers=a, data={"mode": "accurate"},
                        files=[("files", ("x.pdf", fh, "application/pdf"))])
    assert r.status_code == 402

    # ---------------- isolation : Bruno ne voit rien d'Alice (API + RLS PostgreSQL)
    assert client.get("/api/documents", headers=b).json()["total"] == 0
    assert client.get(f"/api/documents/{doc['id']}", headers=b).status_code == 404
    assert client.get(f"/api/documents/{doc['id']}/file", headers=b).status_code == 404
    from sqlalchemy import text

    from app.core.database import SessionLocal, scope_session

    db = SessionLocal()
    bruno_ws = client.get("/api/auth/me", headers=b).json()["workspace"]["id"]
    scope_session(db, uuid.UUID(bruno_ws))
    assert db.execute(text("SELECT count(*) FROM documents")).scalar() == 0  # RLS
    db.rollback()
    scope_session(db, None)
    assert db.execute(text("SELECT count(*) FROM documents")).scalar() == 0  # sans portée : rien
    db.close()

    # ---------------- échec (pas de clé OpenAI) : réservation libérée, rien débité
    run_next_job()
    d = client.get(f"/api/documents/{doc['id']}", headers=a).json()["document"]
    assert d["status"] == "failed" and "OPENAI_API_KEY" in d["error"]
    assert client.get("/api/auth/me", headers=a).json()["credits"]["available"] == 50

    # ---------------- succès simulé : extraction + contrôles + débit au coût réel
    from app.services.ocr import pipeline

    def fake_extract(path, pages, template, mode, tracker):
        assert len(pages) == 9 and "Totaux" in pages[0].text
        return {
            "societe": {"value": "EXEMPLIA", "confidence": 0.98},
            "periode_debut": {"value": "2026-06-01", "confidence": 0.95},
            "periode_fin": {"value": "2026-12-03", "confidence": 0.95},
            "date_edition": {"value": "2026-12-03", "confidence": 0.4},
            "comptes": {"value": [
                {"code": "F000516", "libelle": "DURANVAL Camille", "total_debit": "1 153,00", "total_credit": "1 153,00", "_confidence": 0.95},
                {"code": "70200007", "libelle": "Provision Appel en cause", "total_debit": None, "total_credit": "1 000,00", "_confidence": 0.5},
            ], "confidence": 0.7},
        }

    monkeypatch.setattr(pipeline, "extract", fake_extract)
    r = client.post(f"/api/documents/{doc['id']}/reprocess", headers=a, json={})
    assert r.status_code == 200 and r.json()["status"] == "queued"
    run_next_job()
    full = client.get(f"/api/documents/{doc['id']}", headers=a).json()
    assert full["document"]["status"] == "review" and full["document"]["credits_charged"] == 18
    msgs = [i["message"] for i in full["extraction"]["issues"]]
    assert any("lecture incertaine" in m for m in msgs)
    assert client.get("/api/auth/me", headers=a).json()["credits"]["available"] == 32

    # ---------------- révision : correction + validation
    r = client.put(f"/api/documents/{doc['id']}/extraction", headers=a,
                   json={"data": {"date_edition": {"value": "03/12/2026"}}})
    assert r.status_code == 200 and r.json()["data"]["date_edition"]["corrected"] is True
    assert client.post(f"/api/documents/{doc['id']}/validate", headers=a).json()["status"] == "validated"

    # ---------------- données + exports
    data = client.get(f"/api/data?template_id={gl['id']}", headers=a).json()
    assert len(data["items"]) == 1
    assert client.get("/api/data/templates", headers=a).json()[0]["count"] == 1
    for fmt, marker in (("csv", b"F000516"), ("json", b"EXEMPLIA"), ("xlsx", b"PK")):
        r = client.get(f"/api/exports?template_id={gl['id']}&format={fmt}", headers=a)
        assert r.status_code == 200 and marker in r.content, fmt
    assert client.get(f"/api/exports?template_id={gl['id']}&format=csv", headers=b).content.count(b"\n") <= 1

    # ---------------- visionneuse et localisation
    assert client.get(f"/api/documents/{doc['id']}/pages/0", headers=a).content[:4] == b"\x89PNG"
    assert client.get(f"/api/documents/{doc['id']}/locate?q=1 153,00", headers=a).json()["hits"]

    # ---------------- modèles personnalisés : réservés aux plans payants
    new_tpl = {"name": "Note de frais", "fields": [{"label": "Montant", "type": "amount"},
                                                   {"label": "Dépenses", "type": "table", "columns": [{"label": "Libellé"}]}]}
    assert client.post("/api/templates", headers=a, json=new_tpl).status_code == 402

    # ---------------- facturation simulée : abonnement Pro puis pack
    r = client.post("/api/billing/checkout", headers=a, json={"kind": "plan", "code": "pro", "interval": "month"})
    assert r.json() == {"simulated": True}
    credits = client.get("/api/auth/me", headers=a).json()["credits"]
    assert credits["monthly"] == 2000 and credits["pack"] == 0
    client.post("/api/billing/checkout", headers=a, json={"kind": "pack", "code": "pack_500"})
    summary = client.get("/api/billing/summary", headers=a).json()
    assert summary["credits"]["pack"] == 500 and summary["subscription"]["plan_code"] == "pro"
    assert len(summary["payments"]) == 2

    r = client.post("/api/templates", headers=a, json=new_tpl)
    assert r.status_code == 200 and r.json()["fields"][0]["key"] == "montant"
    custom_id = r.json()["id"]
    assert custom_id not in {t["id"] for t in client.get("/api/templates", headers=b).json()}

    # ---------------- renouvellement mensuel (worker)
    from app.models import AccountMember, Subscription
    from app.worker import renew_credits

    db = SessionLocal()
    db.info["bypass_rls"] = True
    alice = uuid.UUID(client.get("/api/auth/me", headers=a).json()["user"]["id"])
    sub = db.query(Subscription).filter_by(account_id=db.get(AccountMember, alice).account_id).one()
    sub.credits_renew_at = sub.created_at
    db.commit()
    db.close()
    client.post("/api/billing/cancel", headers=a)  # résiliation → retour au plan Gratuit au renouvellement
    renew_credits()
    me = client.get("/api/auth/me", headers=a).json()
    assert me["plan"]["code"] == "free" and me["credits"]["monthly"] == 50 and me["credits"]["pack"] == 500

    # ---------------- tableau de bord + suppression
    dash = client.get("/api/dashboard", headers=a).json()
    assert dash["documents_total"] == 1 and dash["credits_used_30d"] == 18
    assert client.delete(f"/api/documents/{doc['id']}", headers=a).json() == {"ok": True}


def test_admin(client):
    from app.core.database import system_session
    from app.services import accounts

    user = register(client, "claire")
    claire_id = client.get("/api/auth/me", headers=user).json()["user"]["id"]
    assert client.get("/api/admin/overview", headers=user).status_code == 403

    # super-admin créé comme le fait la commande create_admin
    db = system_session()
    email = f"admin-{uuid.uuid4().hex[:6]}@sahia-test.com"
    accounts.create_account(db, email, "adminpass123", "Admin", is_superadmin=True)
    db.commit()
    db.close()
    r = client.post("/api/auth/login", json={"email": email, "password": "adminpass123"})
    adm = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = client.get("/api/auth/me", headers=adm).json()
    assert me["user"]["is_superadmin"] is True

    ov = client.get("/api/admin/overview", headers=adm).json()
    assert ov["users_total"] >= 2 and len(ov["daily"]) == 30
    users = client.get(f"/api/admin/users?q=claire", headers=adm).json()
    assert users["total"] >= 1

    # crédits : bonus puis retrait impossible au-delà du solde
    bal = client.post(f"/api/admin/users/{claire_id}/credits", headers=adm, json={"amount": 300, "bucket": "pack"}).json()
    assert bal["pack"] == 300
    assert client.post(f"/api/admin/users/{claire_id}/credits", headers=adm, json={"amount": -999, "bucket": "pack"}).status_code == 400
    # plan attribué sans paiement
    assert client.post(f"/api/admin/users/{claire_id}/plan", headers=adm, json={"plan_code": "starter"}).json()["plan_code"] == "starter"
    assert client.get("/api/auth/me", headers=user).json()["credits"]["monthly"] == 500
    detail = client.get(f"/api/admin/users/{claire_id}", headers=adm).json()
    assert any("ajustement" in e["description"] for e in detail["ledger"])
    # désactivation : l'utilisateur ne peut plus appeler l'API
    client.patch(f"/api/admin/users/{claire_id}", headers=adm, json={"is_active": False})
    assert client.get("/api/auth/me", headers=user).status_code == 401
    admin_id = me["user"]["id"]
    assert client.patch(f"/api/admin/users/{admin_id}", headers=adm, json={"is_superadmin": False}).status_code == 400

    # plans éditables
    plans = client.get("/api/admin/plans", headers=adm).json()
    starter = next(p for p in plans if p["code"] == "starter")
    body = {**{k: starter[k] for k in ("name", "description", "price_monthly_cents", "price_yearly_cents", "monthly_credits", "seats", "is_public")},
            **{k: starter["features"].get(k, False) for k in ("custom_templates", "accurate_mode", "api", "chatbot")},
            "highlights": starter["features"]["highlights"], "monthly_credits": 600}
    assert client.put("/api/admin/plans/starter", headers=adm, json=body).json()["monthly_credits"] == 600
    body["monthly_credits"] = 500
    client.put("/api/admin/plans/starter", headers=adm, json=body)

    # modèles système : création, modification, suppression
    t = client.post("/api/admin/templates", headers=adm, json={"name": "Attestation test", "fields": [{"label": "Nom"}]}).json()
    assert t["is_system"] is True
    assert t["id"] in {x["id"] for x in client.get("/api/templates", headers=adm).json()}
    t2 = client.put(f"/api/admin/templates/{t['id']}", headers=adm,
                    json={"name": "Attestation test", "fields": [{"label": "Nom"}, {"label": "Date", "type": "date"}]}).json()
    assert len(t2["fields"]) == 2
    assert client.delete(f"/api/admin/templates/{t['id']}", headers=adm).json() == {"ok": True}
    assert client.get("/api/admin/documents", headers=adm).status_code == 200
    assert client.get("/api/admin/payments", headers=adm).status_code == 200
