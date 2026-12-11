"""Configuration de test chargée avant tout import de l'application."""
import os

if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
    os.environ["STRIPE_SECRET_KEY"] = ""
    os.environ["OPENAI_API_KEY"] = ""
    os.environ["APP_ENV"] = "development"
    os.environ["RATE_LIMIT_ENABLED"] = "false"  # les tests créent de nombreux comptes
