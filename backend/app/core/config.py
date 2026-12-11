from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SAH-IA OCR"
    app_env: str = "development"
    frontend_url: str = "http://localhost:5173"

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/sahia_ocr"

    jwt_secret: str = "change-me"
    access_token_minutes: int = 30
    refresh_token_days: int = 14

    storage_dir: Path = PROJECT_DIR / "storage"
    max_upload_mb: int = 40
    worker_concurrency: int = 2

    # OpenAI
    openai_api_key: str = ""
    openai_model_fast: str = "gpt-4.1-mini"
    openai_model_accurate: str = "gpt-4.1"
    # Prix USD par million de tokens (pour suivre la marge réelle)
    openai_price_fast_in: float = 0.40
    openai_price_fast_out: float = 1.60
    openai_price_accurate_in: float = 2.00
    openai_price_accurate_out: float = 8.00
    openai_timeout_s: int = 180

    # Stripe
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    currency: str = "eur"

    # Crédits
    signup_credits: int = 50

    # Sécurité
    rate_limit_enabled: bool = True

    @model_validator(mode="after")
    def _check_production_secrets(self) -> "Settings":
        """Hors développement, refuse de démarrer avec une clé JWT par défaut ou trop courte."""
        if self.app_env != "development":
            weak = {"change-me", "changeme", "secret", "dev", "development"}
            if self.jwt_secret.strip().lower() in weak or len(self.jwt_secret) < 32:
                raise ValueError(
                    "JWT_SECRET absent, par défaut ou trop court (32 caractères minimum) : "
                    "générez-en un avec  python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
        return self

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"

    @property
    def billing_simulated(self) -> bool:
        """Sans clé Stripe en développement : paiements simulés pour pouvoir tester."""
        return self.is_dev and not self.stripe_secret_key


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
