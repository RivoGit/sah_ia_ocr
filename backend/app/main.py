import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, auth, billing, dashboard, data, documents, templates
from app.core.config import settings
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


@app.exception_handler(HTTPException)
async def translated_http_exception(request: Request, exc: HTTPException):
    """Messages d'erreur traduits dans la langue de la requête."""
    if isinstance(exc.detail, str):
        exc = HTTPException(exc.status_code, tr(exc.detail), headers=exc.headers)
    return await http_exception_handler(request, exc)


for r in (auth.router, documents.router, templates.router, data.router, billing.router, dashboard.router, admin.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "app": settings.app_name, "env": settings.app_env,
            "openai": bool(settings.openai_api_key), "billing": "simulated" if settings.billing_simulated else "stripe"}
