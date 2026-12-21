import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware

from app.api import account, admin, assistant, auth, billing, dashboard, data, documents, organizations, templates
from app.core.config import settings
from app.core.request_ctx import RequestMetaMiddleware
from app.i18n import LanguageMiddleware, tr

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s : %(message)s")

app = FastAPI(title="SAH-IA OCR API", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(LanguageMiddleware)  # langue de la requête (Accept-Language), cf. app/i18n.py
app.add_middleware(RequestMetaMiddleware)  # IP et navigateur, pour le journal d'audit et les sessions

# En-têtes de sécurité des réponses de l'API (JSON, fichiers) ; la documentation /api/docs garde sa propre page.
API_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"cache-control", b"no-store"),
]
API_CSP = (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'")
HSTS = (b"strict-transport-security", b"max-age=31536000; includeSubDomains")


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        docs = scope.get("path", "").startswith(("/api/docs", "/api/openapi.json"))

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                present = {k.lower() for k, _ in headers}
                extra = [] if docs else [API_CSP]
                if not settings.is_dev:
                    extra.append(HSTS)
                for k, v in API_HEADERS + extra:
                    if k not in present:  # une route peut fixer son propre en-tête (ex. Cache-Control des pages)
                        headers.append((k, v))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


app.add_middleware(SecurityHeadersMiddleware)


@app.exception_handler(HTTPException)
async def translated_http_exception(request: Request, exc: HTTPException):
    """Messages d'erreur traduits dans la langue de la requête."""
    if isinstance(exc.detail, str):
        exc = HTTPException(exc.status_code, tr(exc.detail), headers=exc.headers)
    return await http_exception_handler(request, exc)


for r in (auth.router, account.router, documents.router, templates.router, data.router, assistant.router, billing.router, dashboard.router,
          organizations.router, admin.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "app": settings.app_name, "env": settings.app_env,
            "openai": bool(settings.openai_api_key), "billing": "simulated" if settings.billing_simulated else "stripe"}
