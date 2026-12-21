"""Crée le compte super-administrateur au premier démarrage (Docker), s'il n'en existe encore aucun.

Identifiants lus, dans l'ordre :
1. variables ADMIN_EMAIL et ADMIN_PASSWORD ;
2. fichier ADMIN_CREDENTIALS_FILE (par défaut /run/secrets/admin_credentials, monté depuis dev-admin.txt),
   lignes « E-mail : … » et « Mot de passe : … » (ou « Email: » / « Password: »).

Sans effet si un super-administrateur existe déjà : les démarrages suivants ne changent rien,
et le mot de passe modifié ensuite dans l'application n'est jamais écrasé. Le mot de passe n'est jamais affiché.
"""
import os
import re
import sys
from pathlib import Path

from dateutil.relativedelta import relativedelta
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select

from app.core.database import scope_session, system_session
from app.models import Plan, User, now_utc
from app.services import accounts, billing, credits

DEFAULT_FILE = "/run/secrets/admin_credentials"
EMAIL_RE = re.compile(r"^\s*(?:e-?mail|courriel)\s*:\s*(\S+)\s*$", re.I | re.M)
PASSWORD_RE = re.compile(r"^\s*(?:mot de passe|password)\s*:\s*(.+?)\s*$", re.I | re.M)


def parse_credentials(text: str) -> tuple[str, str] | None:
    email, password = EMAIL_RE.search(text), PASSWORD_RE.search(text)
    if not email or not password:
        return None
    return email.group(1), password.group(1)


def read_credentials() -> tuple[str, str] | None:
    if os.environ.get("ADMIN_EMAIL") and os.environ.get("ADMIN_PASSWORD"):
        return os.environ["ADMIN_EMAIL"], os.environ["ADMIN_PASSWORD"]
    path = Path(os.environ.get("ADMIN_CREDENTIALS_FILE", DEFAULT_FILE))
    if not path.is_file():
        return None
    return parse_credentials(path.read_text(encoding="utf-8-sig", errors="replace"))


def main() -> int:
    db = system_session()
    try:
        if db.scalar(select(func.count()).select_from(User).where(User.is_superadmin)):
            print("Compte administrateur : déjà présent, rien à faire.")
            return 0
        creds = read_credentials()
        if creds is None:
            print("Compte administrateur : aucun identifiant fourni (ADMIN_EMAIL/ADMIN_PASSWORD ou fichier "
                  "d'identifiants). Créez-le avec : python -m app.create_admin EMAIL", file=sys.stderr)
            return 0
        raw_email, password = creds
        try:
            email = validate_email(raw_email, check_deliverability=False).normalized.lower()
        except EmailNotValidError:
            print("Compte administrateur : adresse e-mail invalide dans les identifiants.", file=sys.stderr)
            return 1
        if len(password) < 8:
            print("Compte administrateur : mot de passe trop court (8 caractères minimum).", file=sys.stderr)
            return 1
        plan = os.environ.get("ADMIN_PLAN", "business")
        if db.get(Plan, plan) is None:
            print(f"Compte administrateur : plan inconnu ({plan}).", file=sys.stderr)
            return 1

        user = accounts.find_user(db, email)
        if user is None:
            user, account_id = accounts.create_account(db, email, password, "Administrateur", "Sahaza Group",
                                                  is_superadmin=True)
        else:  # compte client existant avec cette adresse : promu, mot de passe inchangé
            user.is_superadmin, user.is_active = True, True
            account_id = accounts.user_account_id(db, user.id)
        user.email_verified_at = user.email_verified_at or now_utc()
        scope_session(db, None, account_id, bypass=True)
        if plan != "free":
            billing.apply_plan(db, account_id, plan, "month", "admin")
        amount = int(os.environ.get("ADMIN_CREDITS", "10000"))
        if amount > 0:
            credits.grant(db, account_id, amount, "pack", "bonus", "Crédits de développement (administrateur)",
                          expires_at=now_utc() + relativedelta(months=12))
        db.commit()
        print(f"Compte administrateur créé : {email} (plan {plan}, {amount} crédits).")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
