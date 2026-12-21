"""Modèles OpenAI choisis dans l'administration, avec leurs prix (USD par million de tokens).

Trois usages : fast (mode Rapide et détection du modèle de document), accurate (mode Précis), assistant (OCR Assistant).
Tant qu'un administrateur n'a rien enregistré, les valeurs du fichier .env s'appliquent. Le choix est relu en base à chaque
appel (négligeable devant la durée d'un appel à l'IA) : l'API et le worker le suivent sans redémarrage.
"""
from dataclasses import asdict, dataclass

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import system_session
from app.models import AppSetting, now_utc

KEY = "ai_models"
ROLES = ("fast", "accurate", "assistant")

# Prix publics d'OpenAI (entrée, sortie), en USD par million de tokens, niveau Standard. OpenAI ne les donne pas par son API :
# relevés le 21/12/2026 sur https://developers.openai.com/api/docs/pricing — mettre aussi à jour PRICES_DATE.
# Ils préremplissent l'administration, où ils restent modifiables ; seuls les prix enregistrés servent au calcul du coût.
PRICES_DATE = "2026-12-21"
PRICES: dict[str, tuple[float, float]] = {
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


@dataclass(frozen=True)
class AiModel:
    model: str
    price_in: float
    price_out: float
    temperature: bool = True  # False : le modèle n'accepte que sa température par défaut


def current(db: Session) -> dict[str, AiModel]:
    fast = AiModel(settings.openai_model_fast, settings.openai_price_fast_in, settings.openai_price_fast_out)
    accurate = AiModel(settings.openai_model_accurate, settings.openai_price_accurate_in, settings.openai_price_accurate_out)
    out = {"fast": fast, "accurate": accurate, "assistant": accurate}
    row = db.get(AppSetting, KEY)
    if row:
        out |= {role: AiModel(**row.value[role]) for role in ROLES if role in row.value}
    return out


def choice(role: str) -> AiModel:
    db = system_session()
    try:
        return current(db)[role]
    finally:
        db.close()


def save(db: Session, models: dict[str, AiModel]) -> None:
    row = db.get(AppSetting, KEY)
    if row is None:
        row = AppSetting(key=KEY)
        db.add(row)
    row.value, row.updated_at = {role: asdict(m) for role, m in models.items()}, now_utc()
    db.commit()
