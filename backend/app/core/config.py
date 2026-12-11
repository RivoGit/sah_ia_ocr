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
    # Clé AES-256 des fichiers stockés (base64, 32 octets) : python -c "from app.services.storage import generate_key; print(generate_key())"
    # À SAUVEGARDER À PART : sans elle, les fichiers sont illisibles.
    storage_encryption_key: str = ""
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
    require_email_verification: bool = True  # adresse confirmée avant de lancer des traitements

    # E-mails (SMTP). Sans SMTP_HOST en développement : les e-mails sont écrits dans backend/outbox/
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True
    smtp_ssl: bool = False
    mail_from: str = "SAH-IA OCR <no-reply@sahaza-group.com>"

    @model_validator(mode="after")
    def _check_production_secrets(self) -> "Settings":
        """Hors développement, refuse de démarrer avec une clé JWT par défaut ou trop courte."""
        if self.app_env != "development":
            weak = {"change-me", "changeme", "secret", "dev", "development"}
            if self.jwt_secret.strip().lower() in weak or len(self.jwt_secret) < 32:
                raise ValueError(
                    "JWT_SECRET absent, par défaut ou trop court (32 caractères minimum) : "
                    "générez-en un avec  python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
            if not self.storage_encryption_key:
                raise ValueError("STORAGE_ENCRYPTION_KEY manquante : les fichiers doivent être chiffrés en production")
        return self

    @property
    def mail_enabled(self) -> bool:
        """E-mails utilisables : SMTP configuré, ou développement (écrits dans backend/outbox/).
        Sans e-mails en production : pas de vérification d'adresse exigée, réinitialisation par l'administrateur."""
        return bool(self.smtp_host) or self.is_dev

    @property
    def email_verification_enforced(self) -> bool:
        return self.require_email_verification and self.mail_enabled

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
