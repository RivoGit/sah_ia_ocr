"""Choix des modèles OpenAI dans l'administration : essai avant enregistrement, coût, accès, journal d'audit."""
import os
import uuid
from types import SimpleNamespace as NS

import httpx
import openai
import pytest

from app.services import ai_models
from app.services.ocr import llm

PASSWORD = "motdepasse123"


def _reply(text: str):
    return NS(choices=[NS(message=NS(content=text, refusal=None), finish_reason="stop")],
              usage=NS(prompt_tokens=1_000_000, completion_tokens=100_000))


def _error(cls, status: int, param: str | None = None):
    resp = httpx.Response(status, request=httpx.Request("POST", "https://api.openai.com"))
    return cls("refus", response=resp, body={"param": param})


@pytest.fixture
def fake_api(monkeypatch):
    """Faux client OpenAI : answer(kwargs) rend une réponse ou lève une erreur ; les appels sont gardés."""
    calls, state = [], NS(answer=lambda kw: _reply('{"total": "4 827"}'))

    def create(**kw):
        calls.append(kw)
        return state.answer(kw)

    api = NS(chat=NS(completions=NS(create=create)))
    api.with_options = lambda **kw: api
    monkeypatch.setattr(llm, "client", lambda: api)
    state.calls = calls
    return state


def test_probe(fake_api):
    assert llm.probe("m") is True
    sent = fake_api.calls[0]
    assert sent["max_completion_tokens"] == llm.MAX_TOKENS and sent["temperature"] == 0 and sent["store"] is False
    assert sent["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")

    def refuses_temperature(kw):
        if "temperature" in kw:
            raise _error(openai.BadRequestError, 400, "temperature")
        return _reply('{"total": "4827"}')

    fake_api.answer = refuses_temperature
    assert llm.probe("m") is False

    def raising(exc):
        def answer(kw):
            raise exc
        return answer

    for answer, message in [
        (lambda kw: _reply('{"total": "12"}'), "n'a pas su lire"),
        (raising(_error(openai.BadRequestError, 400, "response_format")), "ne convient pas"),
        (raising(_error(openai.NotFoundError, 404)), "n'existe pas"),
        (raising(_error(openai.AuthenticationError, 401)), "ne donne pas accès"),
        (raising(_error(openai.RateLimitError, 429)), "n'a pas répondu"),
    ]:
        fake_api.answer = answer
        with pytest.raises(llm.LlmError, match=message):
            llm.probe("m")


def test_call_uses_chosen_model_and_prices(fake_api, monkeypatch):
    monkeypatch.setattr(ai_models, "choice", lambda role: ai_models.AiModel(f"m-{role}", 2, 10, temperature=role == "fast"))
    for role in ai_models.ROLES:
        tracker = llm.UsageTracker()
        llm.call_json(mode=role, purpose="extract", system="s", user_content=[], schema={}, schema_name="x", tracker=tracker)
        assert fake_api.calls[-1]["model"] == f"m-{role}" and ("temperature" in fake_api.calls[-1]) == (role == "fast")
        assert tracker.items[0].model == f"m-{role}" and tracker.items[0].cost_usd == pytest.approx(3.0)


def test_available_models_keeps_document_models(monkeypatch):
    ids = ["gpt-4.1", "gpt-4.1-2025-04-14", "gpt-realtime", "gpt-image-2", "gpt-5.4-pro", "gpt-6-luna", "whisper-1", "o3",
           "gpt-4o-mini-tts", "text-embedding-3-small"]
    api = NS(models=NS(list=lambda: [NS(id=i) for i in ids]))
    api.with_options = lambda **kw: api
    monkeypatch.setattr(llm, "client", lambda: api)
    assert llm.available_models() == ["gpt-4.1", "gpt-6-luna", "o3"]


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL non défini")
def test_admin_chooses_models(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import settings
    from app.core.database import system_session
    from app.main import app
    from app.models import AppSetting
    from app.services import accounts

    monkeypatch.setattr(settings, "require_email_verification", False)
    client, headers = TestClient(app), {}
    db = system_session()
    for admin in (True, False):
        email = f"ia-{uuid.uuid4().hex[:8]}@sahia-test.com"
        accounts.create_account(db, email, PASSWORD, "Test", is_superadmin=admin)
        db.commit()
        token = client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
        headers[admin] = {"Authorization": f"Bearer {token}"}
    adm = headers[True]
    try:
        start = client.get("/api/admin/ai-models", headers=adm).json()
        assert start["fast"]["model"] == settings.openai_model_fast and start["assistant"] == start["accurate"]
        assert client.get("/api/admin/ai-models/available", headers=adm).json()["models"] == []  # pas de clé OpenAI dans les tests
        with monkeypatch.context() as m:
            m.setattr(llm, "available_models", lambda: ["gpt-5.6-luna", "gpt-inconnu"])
            assert client.get("/api/admin/ai-models/available", headers=adm).json()["models"] == [
                {"model": "gpt-5.6-luna", "price_in": 0.2, "price_out": 1.2},
                {"model": "gpt-inconnu", "price_in": None, "price_out": None}]

        tried = []

        def probe(model):
            tried.append(model)
            if model == "gpt-mauvais":
                raise llm.LlmError("Le modèle « gpt-mauvais » n'a pas su lire l'image de test")
            return False

        monkeypatch.setattr(llm, "probe", probe)
        body = {r: {k: start[r][k] for k in ("model", "price_in", "price_out")} for r in ai_models.ROLES}

        for call in (client.get("/api/admin/ai-models", headers=headers[False]),
                     client.put("/api/admin/ai-models", headers=headers[False], json=body)):
            assert call.status_code == 403

        # un seul modèle refusé : rien n'est enregistré, message traduit
        bad = {**body, "fast": {"model": "gpt-neuf", "price_in": 1, "price_out": 2},
               "accurate": {"model": "gpt-mauvais", "price_in": 1, "price_out": 2}}
        r = client.put("/api/admin/ai-models", headers={**adm, "Accept-Language": "en"}, json=bad)
        assert r.status_code == 400 and r.json()["detail"] == "The model “gpt-mauvais” could not read the test image"
        assert client.get("/api/admin/ai-models", headers=adm).json() == start
        for wrong in ({"model": "gpt neuf"}, {"price_in": 0}, {"price_out": -1}):
            assert client.put("/api/admin/ai-models", headers=adm, json={**body, "fast": {**body["fast"], **wrong}}).status_code == 422

        # seul le nouveau modèle est essayé, et le choix s'applique tout de suite
        tried.clear()
        good = {**body, "fast": {"model": "gpt-neuf", "price_in": 0.5, "price_out": 2}, "assistant": {"model": "gpt-neuf", "price_in": 0.5, "price_out": 2}}
        assert client.put("/api/admin/ai-models", headers=adm, json=good).status_code == 200 and tried == ["gpt-neuf"]
        assert ai_models.choice("fast") == ai_models.choice("assistant") == ai_models.AiModel("gpt-neuf", 0.5, 2, temperature=False)
        assert ai_models.choice("accurate").model == settings.openai_model_accurate

        # changer seulement un prix ne relance pas d'essai et garde le réglage de température
        good["fast"]["price_in"] = 0.6
        assert client.put("/api/admin/ai-models", headers=adm, json=good).status_code == 200 and tried == ["gpt-neuf"]
        assert ai_models.choice("fast") == ai_models.AiModel("gpt-neuf", 0.6, 2, temperature=False)
        entry = client.get("/api/admin/audit?action=admin.ai_models", headers=adm).json()["items"][0]
        assert entry["details"] == {"fast": "gpt-neuf → gpt-neuf (0.6 $ / 2 $)"}
    finally:
        db.rollback()
        row = db.get(AppSetting, ai_models.KEY)
        if row:
            db.delete(row)
            db.commit()
        db.close()
