"""Envoi des e-mails (vérification d'adresse, mot de passe oublié, alertes de sécurité).

Avec SMTP_HOST : envoi réel. Sans (développement) : chaque e-mail est écrit dans backend/outbox/ (fichier .eml,
lisible avec un client mail ou un éditeur de texte) — rien ne part sur Internet.
"""
import logging
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from email.utils import make_msgid
from html import escape

from app.core.config import BACKEND_DIR, settings
from app.i18n import get_lang

log = logging.getLogger("mailer")
OUTBOX = BACKEND_DIR / "outbox"
BRAND = "#9a1d21"


def _html(title: str, paragraphs: list[str], button: tuple[str, str] | None, footer: str) -> str:
    body = "".join(f'<p style="margin:0 0 14px;line-height:1.55">{escape(p)}</p>' for p in paragraphs)
    if button:
        label, url = button
        body += (f'<p style="margin:24px 0"><a href="{escape(url)}" style="background:{BRAND};color:#fff;'
                 f'text-decoration:none;padding:11px 20px;border-radius:8px;display:inline-block">{escape(label)}</a></p>'
                 f'<p style="margin:0 0 14px;font-size:12px;color:#7a6a68;word-break:break-all">{escape(url)}</p>')
    return (f'<div style="font-family:Segoe UI,Arial,sans-serif;color:#2a1d1e;max-width:560px;margin:0 auto;padding:24px">'
            f'<div style="font-size:18px;color:{BRAND};margin-bottom:18px">SAH-IA OCR</div>'
            f'<h1 style="font-size:22px;font-weight:400;margin:0 0 18px">{escape(title)}</h1>{body}'
            f'<p style="margin-top:28px;font-size:12px;color:#7a6a68">{escape(footer)}</p></div>')


def send(to: str, subject: str, text: str, html: str) -> None:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, settings.mail_from, to
    msg["Message-ID"] = make_msgid(domain="sahia-ocr")
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    try:
        if settings.smtp_host:
            if settings.smtp_ssl:
                server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=ssl.create_default_context(), timeout=20)
            else:
                server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
                if settings.smtp_starttls:
                    server.starttls(context=ssl.create_default_context())
            with server:
                if settings.smtp_user:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
            log.info("E-mail « %s » envoyé", subject)
        else:
            OUTBOX.mkdir(exist_ok=True)
            path = OUTBOX / f"{datetime.now():%Y%m%d-%H%M%S-%f}.eml"
            path.write_bytes(bytes(msg))
            log.info("E-mail « %s » écrit dans %s (pas de SMTP configuré)", subject, path)
    except Exception:  # noqa: BLE001 — un e-mail en échec ne doit pas faire échouer la requête
        log.exception("Envoi de l'e-mail « %s » impossible", subject)


# ---------------------------------------------------------------- messages (FR / EN selon la langue de la requête)

def _compose(fr: dict, en: dict) -> tuple[str, str, str]:
    m = en if get_lang() == "en" else fr
    text = "\n\n".join(m["paragraphs"] + ([f"{m['button'][0]} : {m['button'][1]}"] if m.get("button") else []) + [m["footer"]])
    return m["subject"], text, _html(m["title"], m["paragraphs"], m.get("button"), m["footer"])


def verification_email(name: str, url: str) -> tuple[str, str, str]:
    hello_fr, hello_en = (f"Bonjour {name}," if name else "Bonjour,"), (f"Hello {name}," if name else "Hello,")
    return _compose(
        {"subject": "Confirmez votre adresse e-mail", "title": "Confirmez votre adresse e-mail",
         "paragraphs": [hello_fr, "Bienvenue sur SAH-IA OCR. Confirmez votre adresse pour pouvoir lancer vos premiers traitements."],
         "button": ("Confirmer mon adresse", url),
         "footer": "Ce lien est valable 3 jours. Si vous n'avez pas créé de compte, ignorez ce message."},
        {"subject": "Confirm your email address", "title": "Confirm your email address",
         "paragraphs": [hello_en, "Welcome to SAH-IA OCR. Confirm your address to start processing your first documents."],
         "button": ("Confirm my address", url),
         "footer": "This link is valid for 3 days. If you did not create an account, ignore this message."},
    )


def reset_email(url: str) -> tuple[str, str, str]:
    return _compose(
        {"subject": "Réinitialisation de votre mot de passe", "title": "Réinitialiser votre mot de passe",
         "paragraphs": ["Une demande de réinitialisation du mot de passe a été faite pour votre compte SAH-IA OCR.",
                        "Choisissez un nouveau mot de passe avec le lien ci-dessous. Toutes vos sessions ouvertes seront fermées."],
         "button": ("Choisir un nouveau mot de passe", url),
         "footer": "Ce lien est valable 1 heure et ne sert qu'une fois. Si vous n'êtes pas à l'origine de la demande, "
                   "ignorez ce message : votre mot de passe reste inchangé."},
        {"subject": "Reset your password", "title": "Reset your password",
         "paragraphs": ["A password reset was requested for your SAH-IA OCR account.",
                        "Choose a new password with the link below. All your open sessions will be closed."],
         "button": ("Choose a new password", url),
         "footer": "This link is valid for 1 hour and can be used once. If you did not request it, "
                   "ignore this message: your password stays unchanged."},
    )


def invitation_email(name: str, owner: str, url: str) -> tuple[str, str, str]:
    hello_fr, hello_en = (f"Bonjour {name}," if name else "Bonjour,"), (f"Hello {name}," if name else "Hello,")
    return _compose(
        {"subject": f"{owner} vous invite sur SAH-IA OCR", "title": "Votre accès à SAH-IA OCR",
         "paragraphs": [hello_fr, f"{owner} vous a créé un accès à SAH-IA OCR pour travailler sur ses documents.",
                        "Choisissez votre mot de passe avec le lien ci-dessous pour activer votre compte."],
         "button": ("Activer mon compte", url),
         "footer": "Ce lien est valable 7 jours et ne sert qu'une fois. Si vous ne connaissez pas l'expéditeur, ignorez ce message."},
        {"subject": f"{owner} invited you to SAH-IA OCR", "title": "Your access to SAH-IA OCR",
         "paragraphs": [hello_en, f"{owner} created an access to SAH-IA OCR for you to work on their documents.",
                        "Choose your password with the link below to activate your account."],
         "button": ("Activate my account", url),
         "footer": "This link is valid for 7 days and can be used once. If you do not know the sender, ignore this message."},
    )


def password_changed_email() -> tuple[str, str, str]:
    return _compose(
        {"subject": "Votre mot de passe a été modifié", "title": "Mot de passe modifié",
         "paragraphs": ["Le mot de passe de votre compte SAH-IA OCR vient d'être modifié, et les autres sessions ont été fermées.",
                        "Si vous n'êtes pas à l'origine de ce changement, utilisez « Mot de passe oublié » sur la page de "
                        "connexion et prévenez votre administrateur."],
         "footer": "Message automatique de sécurité."},
        {"subject": "Your password was changed", "title": "Password changed",
         "paragraphs": ["The password of your SAH-IA OCR account was just changed, and your other sessions were closed.",
                        "If you did not make this change, use “Forgot password” on the sign-in page and alert your administrator."],
         "footer": "Automatic security message."},
    )
