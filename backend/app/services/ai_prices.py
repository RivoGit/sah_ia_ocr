"""Prix publics d'OpenAI (entrée, sortie), en USD par million de tokens, niveau Standard, suivis automatiquement.

OpenAI ne les donne pas par son API, mais publie sa page officielle des prix en version texte : le worker la relit chaque jour
(PRICES_URL) et garde le résultat en base. Si la page est injoignable ou change de forme, les derniers prix connus restent
utilisés, l'administration affiche un avertissement et la lecture est retentée une heure plus tard.
"""
import re
from datetime import datetime, timedelta

import httpx
from sqlalchemy.orm import Session

from app.models import AppSetting, now_utc

KEY = "ai_prices"
PRICES_URL = "https://developers.openai.com/api/docs/pricing.md"
CHECK_EVERY, RETRY_AFTER = timedelta(days=1), timedelta(hours=1)

Prices = dict[str, tuple[float, float]]

# Valeurs de départ, avant la première lecture de la page
START_DATE = "2026-12-21"
START_PRICES: Prices = {
    "gpt-4.1": (2, 8), "gpt-4.1-mini": (0.4, 1.6),
    "gpt-4o": (2.5, 10), "gpt-4o-mini": (0.15, 0.6),
    "gpt-5.1": (1.25, 10), "gpt-5.2": (1.75, 14),
    "gpt-5.4": (2.5, 15), "gpt-5.4-mini": (0.75, 4.5), "gpt-5.4-nano": (0.2, 1.25),
    "gpt-5.5": (5, 30),
    "gpt-5.6-luna": (0.2, 1.2), "gpt-5.6-terra": (2, 12), "gpt-5.6-sol": (5, 30),
    "gpt-6-luna": (0.1, 0.5), "gpt-6-sol": (2, 10), "gpt-6-astra": (10, 50),
    "gpt-6.1-terra": (1, 5), "gpt-6.1-sol": (2, 10),
    "gpt-6.2-sol": (2, 10), "gpt-6.2-astra": (8, 40),
    "gpt-6.3-astra": (8, 40),
}


class PriceError(Exception):
    pass


def parse(page: str) -> Prices:
    """Prix Standard de la page. Les colonnes sont trouvées par leur titre ; tout ce qui est douteux est refusé."""
    section = re.search(r"^### Standard pricing data\s*$(.*?)(?=^### |\Z)", page, re.M | re.S)
    if section is None or "per 1M tokens" not in page[:section.start()]:
        raise PriceError("la page des prix a changé de forme")
    prices: Prices = {}
    cols: tuple[int, int] | None = None
    for line in section[1].splitlines():
        if not line.startswith("|"):
            cols = None  # fin d'un tableau
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        titles = [c.lower().removeprefix("short context ") for c in cells]
        if titles[0] == "model":
            cols = (titles.index("input"), titles.index("output")) if {"input", "output"} <= set(titles) else None
            continue
        if cols is None or len(cells) <= max(cols):
            continue
        name = re.match(r"[a-z0-9][a-z0-9._\-]*(?= \(|$)", cells[0])  # « gpt-5.5 (<272K context length) »
        found = [re.fullmatch(r"\$(\d+(?:\.\d+)?)", cells[i]) for i in cols]
        if name and all(found):
            price_in, price_out = (float(f[1]) for f in found)
            if 0 < price_in <= 1000 and 0 < price_out <= 1000:
                prices.setdefault(name[0], (price_in, price_out))
    if len(prices) < 5:
        raise PriceError("trop peu de prix lus sur la page")
    return prices


def fetch() -> Prices:
    try:
        resp = httpx.get(PRICES_URL, timeout=20, follow_redirects=True)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise PriceError(f"page des prix injoignable ({type(exc).__name__})") from exc
    return parse(resp.text)


def known(db: Session) -> Prices:
    """Derniers prix connus ; un modèle retiré de la page garde son dernier prix."""
    row = db.get(AppSetting, KEY)
    return START_PRICES | ({m: (i, o) for m, (i, o) in row.value["prices"].items()} if row else {})


def status(db: Session) -> dict:
    row = db.get(AppSetting, KEY)
    return {"prices_checked_at": (row and row.value["checked_at"]) or START_DATE, "prices_error": bool(row and row.value["error"])}


def due(db: Session) -> bool:
    row = db.get(AppSetting, KEY)
    if row is None:
        return True
    wait = RETRY_AFTER if row.value["error"] else CHECK_EVERY
    return now_utc() - datetime.fromisoformat(row.value["attempted_at"]) >= wait


def store(db: Session, prices: Prices | None, error: str = "", moved: dict[str, tuple] | None = None) -> None:
    """Garde les prix lus, ou l'échec de la lecture (prices=None) sans toucher aux prix déjà connus.

    moved : {modèle: (ancien prix, nouveau prix)}, à signaler aux administrateurs jusqu'à ce que l'un d'eux l'ait vu.
    """
    row = db.get(AppSetting, KEY)
    if row is None:
        row = AppSetting(key=KEY, value={"prices": {}, "checked_at": None})
        db.add(row)
    now = now_utc()
    value = {**row.value, "attempted_at": now.isoformat(), "error": error}
    if prices is not None:
        value |= {"prices": {**row.value["prices"], **{m: list(p) for m, p in prices.items()}}, "checked_at": now.isoformat()}
    changes = dict(value.get("changes", {}))
    for model, (before, after) in (moved or {}).items():
        first = changes[model]["before"] if model in changes else list(before)  # plusieurs changements non vus : un seul écart
        changes[model] = {"before": first, "after": list(after), "at": now.isoformat()}
        if first == list(after):
            del changes[model]  # revenu au prix de départ
    value["changes"] = changes
    row.value, row.updated_at = value, now
    db.commit()


def changes(db: Session) -> dict[str, dict]:
    row = db.get(AppSetting, KEY)
    return row.value.get("changes", {}) if row else {}


def mark_seen(db: Session, until: datetime) -> None:
    row = db.get(AppSetting, KEY)
    if row:
        row.value = {**row.value, "changes": {m: c for m, c in changes(db).items() if datetime.fromisoformat(c["at"]) > until}}
        db.commit()
