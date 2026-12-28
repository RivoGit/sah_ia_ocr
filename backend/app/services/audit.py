"""Journal d'audit : qui a fait quoi, quand, depuis où.

Chaque entrée est écrite dans sa propre transaction : elle est conservée même si la requête échoue ensuite
(ex. tentative de connexion refusée). Une erreur d'écriture du journal ne bloque jamais l'action elle-même.
"""
import logging
import uuid

from app.core import request_ctx
from app.core.database import system_session
from app.models import AuditLog, User

log = logging.getLogger("audit")

# Libellés affichés dans l'administration (traduits côté interface)
ACTIONS = {
    "auth.register": "Création de compte",
    "auth.login": "Connexion",
    "auth.login_failed": "Échec de connexion",
    "auth.login_locked": "Connexion bloquée (trop de tentatives)",
    "auth.logout": "Déconnexion",
    "auth.logout_all": "Déconnexion de tous les appareils",
    "auth.session_revoked": "Session révoquée",
    "auth.session_reuse": "Réutilisation suspecte d'une session",
    "auth.email_verified": "Adresse e-mail confirmée",
    "auth.password_changed": "Mot de passe modifié",
    "auth.password_reset_requested": "Demande de réinitialisation du mot de passe",
    "auth.password_reset": "Mot de passe réinitialisé",
    "auth.invite_accepted": "Invitation acceptée",
    "organization.create": "Création d'une organisation",
    "organization.rename": "Organisation renommée",
    "organization.delete": "Suppression d'une organisation",
    "member.invite": "Invitation d'un utilisateur",
    "member.update": "Modification des accès d'un utilisateur",
    "member.remove": "Retrait d'un utilisateur",
    "account.export": "Export des données personnelles",
    "account.delete": "Suppression du compte",
    "document.delete": "Suppression d'un document",
    "template.delete": "Suppression d'un modèle",
    "data.export": "Export de données",
    "billing.checkout": "Achat ou changement d'abonnement",
    "admin.user_update": "Admin : modification d'un utilisateur",
    "admin.reset_link": "Admin : lien de réinitialisation du mot de passe",
    "admin.credits_adjust": "Admin : ajustement de crédits",
    "admin.plan_set": "Admin : changement de plan",
    "admin.plan_update": "Admin : modification d'un plan",
    "admin.ai_models_update": "Admin : choix des modèles OpenAI",
    "system.ai_prices_update": "Automatique : nouveaux prix OpenAI",
    "admin.template_create": "Admin : création d'un modèle système",
    "admin.template_update": "Admin : modification d'un modèle système",
    "admin.template_delete": "Admin : suppression d'un modèle système",
}


def record(action: str, *, actor: User | None = None, actor_id: uuid.UUID | None = None, actor_email: str = "",
           workspace_id: uuid.UUID | None = None, target_type: str = "", target_id: object = "",
           details: dict | None = None) -> None:
    meta = request_ctx.current()
    db = system_session()
    try:
        if not actor and actor_id and not actor_email:
            found = db.get(User, actor_id)
            actor_email = found.email if found else ""
        db.add(AuditLog(
            action=action,
            actor_id=actor.id if actor else actor_id,
            actor_email=(actor.email if actor else actor_email)[:255],
            workspace_id=workspace_id,
            target_type=target_type,
            target_id=str(target_id or "")[:80],
            ip=meta.ip, user_agent=meta.user_agent,
            details=details or {},
        ))
        db.commit()
    except Exception:  # noqa: BLE001 — le journal ne doit jamais faire échouer l'action
        log.exception("Écriture du journal d'audit impossible (%s)", action)
        db.rollback()
    finally:
        db.close()
