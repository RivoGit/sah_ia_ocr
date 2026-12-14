"""Limitation du nombre de tentatives (connexion, inscription, import…).

Compteurs en mémoire du processus, par fenêtre glissante : suffisant pour un serveur API unique. Avec plusieurs
processus ou conteneurs API, il faudra un stockage partagé (Redis ou PostgreSQL) — à prévoir avec Docker.
Derrière un proxy (Nginx, Traefik), lancer uvicorn avec --proxy-headers pour obtenir la vraie IP du client.
"""
import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.core.config import settings


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, window: float, now: float) -> deque[float]:
        q = self._hits[key]
        while q and q[0] <= now - window:
            q.popleft()
        return q

    def retry_after(self, key: str, limit: int, window: float) -> int | None:
        """Secondes d'attente si la limite est atteinte, sinon None (n'enregistre rien)."""
        now = time.monotonic()
        with self._lock:
            q = self._prune(key, window, now)
            if len(q) >= limit:
                return max(1, math.ceil(q[0] + window - now))
            if not q:
                self._hits.pop(key, None)
        return None

    def record(self, key: str) -> None:
        with self._lock:
            self._hits[key].append(time.monotonic())

    def hit(self, key: str, limit: int, window: float) -> int | None:
        """Enregistre une tentative ; renvoie l'attente si la limite était déjà atteinte (tentative refusée)."""
        now = time.monotonic()
        with self._lock:
            q = self._prune(key, window, now)
            if len(q) >= limit:
                return max(1, math.ceil(q[0] + window - now))
            q.append(now)
        return None

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()

# (nombre, fenêtre en secondes)
LOGIN_PER_IP = (20, 5 * 60)          # tentatives de connexion par adresse IP
LOGIN_FAILS_PER_EMAIL = (5, 15 * 60)  # échecs par compte avant blocage temporaire
REGISTER_PER_IP = (5, 60 * 60)        # créations de compte par adresse IP
REFRESH_PER_IP = (60, 60)             # renouvellements de session par adresse IP
UPLOAD_PER_USER = (20, 60)            # envois de fichiers par utilisateur
ASSISTANT_PER_USER = (12, 60)         # messages à OCR Assistant par utilisateur


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def too_many(retry_after: int) -> HTTPException:
    minutes = max(1, math.ceil(retry_after / 60))
    return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, f"Trop de tentatives : réessayez dans {minutes} min",
                         headers={"Retry-After": str(retry_after)})


def enforce(key: str, rule: tuple[int, int]) -> None:
    """Compte la tentative et lève une erreur 429 si la limite est dépassée."""
    if not settings.rate_limit_enabled:
        return
    wait = limiter.hit(key, *rule)
    if wait:
        raise too_many(wait)
