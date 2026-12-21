"""Crée (ou promeut) un compte super-administrateur.

Usage :
    python -m app.create_admin EMAIL [--name "Nom"] [--plan business] [--credits 10000]

- Le mot de passe est demandé dans le terminal (jamais passé en argument ni écrit dans un fichier).
- Si le compte existe déjà, il est promu super-admin ; --reset-password permet de changer son mot de passe.
- Le compte reçoit le plan choisi et des crédits de développement (pack, valables 12 mois).
"""
import argparse
import getpass
import sys

from dateutil.relativedelta import relativedelta
from email_validator import EmailNotValidError, validate_email

from app.core.database import scope_session, system_session
from app.core.security import hash_password
from app.models import Plan, now_utc
from app.services import accounts, billing, credits, sessions


def ask_password() -> str:
    while True:
        pwd = getpass.getpass("Mot de passe (8 caractères minimum) : ")
        if len(pwd) < 8:
            print("Trop court.")
            continue
        if getpass.getpass("Confirmer le mot de passe : ") != pwd:
            print("Les mots de passe ne correspondent pas.")
            continue
        return pwd


def main() -> int:
    parser = argparse.ArgumentParser(description="Créer ou promouvoir un super-administrateur SAH-IA OCR")
    parser.add_argument("email")
    parser.add_argument("--name", default="")
    parser.add_argument("--company", default="Sahaza Group")
    parser.add_argument("--plan", default="business", help="free | starter | pro | business")
    parser.add_argument("--credits", type=int, default=10000, help="crédits de développement ajoutés (0 = aucun)")
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args()

    try:
        email = validate_email(args.email, check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        print(f"E-mail invalide : {exc}")
        return 1

    db = system_session()
    try:
        if db.get(Plan, args.plan) is None:
            print(f"Plan inconnu : {args.plan}. Lancez d'abord : python -m app.seed")
            return 1
        user = accounts.find_user(db, email)
        if user is None:
            print(f"Création du compte {email}")
            user, account_id = accounts.create_account(db, email, ask_password(), args.name, args.company, is_superadmin=True)
        else:
            print(f"Compte existant {email} : promotion en super-admin")
            user.is_superadmin, user.is_active = True, True
            if args.reset_password:
                user.password_hash = hash_password(ask_password())
                sessions.revoke_all(db, user.id, "password_reset")
            account_id = accounts.user_account_id(db, user.id)
        user.email_verified_at = user.email_verified_at or now_utc()  # compte créé par l'exploitant
        scope_session(db, None, account_id, bypass=True)
        if args.plan != "free":
            billing.apply_plan(db, account_id, args.plan, "month", "admin")
        if args.credits > 0:
            credits.grant(db, account_id, args.credits, "pack", "bonus", "Crédits de développement (administrateur)",
                          expires_at=now_utc() + relativedelta(months=12))
        db.commit()
        bal = credits.balances(db, account_id)
        print(f"OK — super-admin : {email} · plan {args.plan} · {bal['available']} crédits disponibles")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
