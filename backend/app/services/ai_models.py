"""Modèles OpenAI choisis dans l'administration, avec leurs prix (USD par million de tokens).

Trois usages : fast (mode Rapide et détection du modèle de document), accurate (mode Précis), assistant (OCR Assistant).
Tant qu'un administrateur n'a rien enregistré, les valeurs du fichier .env s'appliquent. Le choix est relu en base à chaque
appel (négligeable devant la durée d'un appel à l'IA) : l'API et le worker le suivent sans redémarrage.
Par défaut, les prix sont ceux publiés par OpenAI, suivis chaque jour (cf. ai_prices.py) ; l'administrateur peut les fixer lui-même.
"""
import logging
from dataclasses import asdict, dataclass, replace

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import system_session
from app.models import AppSetting, now_utc
from app.services import ai_prices, audit

log = logging.getLogger(__name__)

KEY = "ai_models"
ROLES = ("fast", "accurate", "assistant")


@dataclass(frozen=True)
class AiModel:
    model: str
    price_in: float
    price_out: float
    temperature: bool = True  # False : le modèle n'accepte que sa température par défaut


def auto_prices(db: Session) -> bool:
    row = db.get(AppSetting, KEY)
    return row is None or row.value.get("auto_prices", True)


def current(db: Session) -> dict[str, AiModel]:
    fast = AiModel(settings.openai_model_fast, settings.openai_price_fast_in, settings.openai_price_fast_out)
    accurate = AiModel(settings.openai_model_accurate, settings.openai_price_accurate_in, settings.openai_price_accurate_out)
    out = {"fast": fast, "accurate": accurate, "assistant": accurate}
    row = db.get(AppSetting, KEY)
    if row:
        out |= {role: AiModel(**row.value[role]) for role in ROLES if role in row.value}
    if auto_prices(db):
        prices = ai_prices.known(db)
        out = {role: replace(m, price_in=prices[m.model][0], price_out=prices[m.model][1]) if m.model in prices else m
               for role, m in out.items()}
    return out


def choice(role: str) -> AiModel:
    db = system_session()
    try:
        return current(db)[role]
    finally:
        db.close()


def save(db: Session, models: dict[str, AiModel], auto: bool = True) -> None:
    row = db.get(AppSetting, KEY)
    if row is None:
        row = AppSetting(key=KEY)
        db.add(row)
    row.value, row.updated_at = {"auto_prices": auto} | {role: asdict(m) for role, m in models.items()}, now_utc()
    db.commit()


def label(m: AiModel) -> str:
    return f"{m.model} ({m.price_in:g} $ / {m.price_out:g} $)"


def price_changes(db: Session) -> list[dict]:
    """Changements de prix pas encore vus, pour les modèles en service."""
    used = current(db)
    return [{"model": model, "roles": roles, "at": c["at"], **{k: {"price_in": c[k][0], "price_out": c[k][1]} for k in ("before", "after")}}
            for model, c in sorted(ai_prices.changes(db).items()) if (roles := [r for r, m in used.items() if m.model == model])]


def refresh_prices(db: Session) -> bool:
    """Relit les prix d'OpenAI. Un changement qui touche un modèle en service est signalé aux administrateurs (bandeau) et
    noté dans le journal d'audit, même si les prix sont saisis à la main."""
    known = ai_prices.known(db)
    before = {m.model: known.get(m.model, (m.price_in, m.price_out)) for m in current(db).values()}
    db.commit()  # pas de transaction ouverte pendant la lecture de la page
    try:
        prices = ai_prices.fetch()
    except ai_prices.PriceError as exc:
        log.warning("Prix OpenAI non mis à jour : %s", exc)
        ai_prices.store(db, None, str(exc))
        return False
    moved = {m: (old, prices[m]) for m, old in before.items() if m in prices and prices[m] != old}
    ai_prices.store(db, prices, moved=moved)
    if moved:
        audit.record("system.ai_prices_update", target_type="settings", target_id=ai_prices.KEY,
                     details={m: f"{old[0]:g} $ / {old[1]:g} $ → {new[0]:g} $ / {new[1]:g} $" for m, (old, new) in moved.items()})
    log.info("Prix OpenAI à jour (%d modèles, %d changement(s) pour les modèles en service)", len(prices), len(moved))
    return True
