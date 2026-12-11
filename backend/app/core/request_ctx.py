"""Métadonnées de la requête en cours (adresse IP, navigateur), pour le journal d'audit et les sessions."""
import contextvars
from dataclasses import dataclass


@dataclass(frozen=True)
class RequestMeta:
    ip: str = ""
    user_agent: str = ""


_meta: contextvars.ContextVar[RequestMeta] = contextvars.ContextVar("request_meta", default=RequestMeta())


def current() -> RequestMeta:
    return _meta.get()


class RequestMetaMiddleware:
    """Middleware ASGI : mémorise l'IP du client et son navigateur pour la durée de la requête.
    Derrière un proxy, lancer uvicorn avec --proxy-headers pour que l'IP soit celle du client."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        client = scope.get("client")
        token = _meta.set(RequestMeta(
            ip=(client[0] if client else "")[:64],
            user_agent=headers.get(b"user-agent", b"").decode("latin-1")[:300],
        ))
        try:
            await self.app(scope, receive, send)
        finally:
            _meta.reset(token)
