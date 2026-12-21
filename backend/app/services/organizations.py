"""Compte client, organisations et utilisateurs : droits, limites du plan, création et retrait.

- Plan Pro et plus (fonctionnalité « organizations ») : organisations illimitées, nombre d'utilisateurs = Plan.seats,
  propriétaire compris.
- Les limites sont recalculées à chaque requête d'après le plan en cours : rien à synchroniser quand il change.
  Sans la fonctionnalité, le propriétaire garde l'accès à tout, ses utilisateurs sont bloqués et seule la première
  organisation reste modifiable. Rien n'est supprimé.
"""
import secrets
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.database import scope_session
from app.core.security import hash_password
from app.models import (
    AccountMember,
    CreditHold,
    Document,
    Plan,
    Subscription,
    User,
    Workspace,
    WorkspaceMember,
    now_utc,
)

FEATURE = "organizations"

BLOCKED_PLAN = "Le plan de votre organisation ne comprend plus d'utilisateurs supplémentaires : contactez le propriétaire du compte"
BLOCKED_SEATS = "Le nombre d'utilisateurs du plan est dépassé : contactez le propriétaire du compte"
BLOCKED_SUSPENDED = "Votre accès a été suspendu par le propriétaire du compte"
BLOCKED_OWNER = "Le compte de votre organisation est désactivé"


class OrganizationError(Exception):
    """Action refusée ; status : code HTTP à renvoyer."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- lecture

def lock(db: Session, account_id: uuid.UUID) -> None:
    """Sérialise les changements d'un compte (deux invitations simultanées ne dépassent pas la limite)."""
    db.execute(text("SELECT id FROM accounts WHERE id = :id FOR UPDATE"), {"id": account_id})


def plan_of(db: Session, account_id: uuid.UUID) -> Plan:
    """Plan en cours. La session doit déjà être limitée à ce compte (RLS)."""
    code = db.scalar(select(Subscription.plan_code).where(Subscription.account_id == account_id))
    return db.get(Plan, code or "free")


def enabled(plan: Plan) -> bool:
    return bool((plan.features or {}).get(FEATURE))


def owner_of(db: Session, account_id: uuid.UUID) -> User:
    return db.scalar(select(User).join(AccountMember, AccountMember.user_id == User.id)
                     .where(AccountMember.account_id == account_id, AccountMember.role == "owner"))


def members(db: Session, account_id: uuid.UUID) -> list[tuple[AccountMember, User]]:
    """Propriétaire d'abord, puis par ancienneté."""
    return [tuple(r) for r in db.execute(
        select(AccountMember, User).join(User, User.id == AccountMember.user_id)
        .where(AccountMember.account_id == account_id)
        .order_by(AccountMember.role != "owner", AccountMember.created_at, AccountMember.user_id))]


def over_quota(rows: list[AccountMember], plan: Plan) -> set[uuid.UUID]:
    """Utilisateurs au-delà du plan : les plus récents. Un utilisateur suspendu n'occupe pas de place."""
    active = [m.user_id for m in rows if m.suspended_at is None and m.role != "owner"]
    allowed = max(plan.seats, 1) - 1 if enabled(plan) else 0
    return set(active[allowed:])


def blocked_reason(db: Session, member: AccountMember, plan: Plan) -> str | None:
    """Pourquoi cet utilisateur n'a plus accès aux organisations (None : accès normal). Jamais bloquant pour le propriétaire."""
    if member.role == "owner":
        return None
    if member.suspended_at is not None:
        return BLOCKED_SUSPENDED
    if not owner_of(db, member.account_id).is_active:
        return BLOCKED_OWNER
    if not enabled(plan):
        return BLOCKED_PLAN
    rows = [m for m, _ in members(db, member.account_id)]
    return BLOCKED_SEATS if member.user_id in over_quota(rows, plan) else None


def all_of(db: Session, account_id: uuid.UUID) -> list[Workspace]:
    return list(db.scalars(select(Workspace).where(Workspace.account_id == account_id)
                           .order_by(Workspace.created_at, Workspace.id)))


def visible_to(db: Session, member: AccountMember) -> list[Workspace]:
    rows = all_of(db, member.account_id)
    if member.role == "owner":
        return rows
    allowed = set(db.scalars(select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == member.user_id)))
    return [w for w in rows if w.id in allowed]


def is_read_only(db: Session, ws: Workspace, plan: Plan) -> bool:
    """Plan sans organisations : seule la première organisation du compte reste modifiable."""
    return not enabled(plan) and all_of(db, ws.account_id)[0].id != ws.id


# ---------------------------------------------------------------- organisations

def _name(db: Session, account_id: uuid.UUID, name: str, exclude: uuid.UUID | None = None) -> str:
    name = " ".join(name.split())
    if not name:
        raise OrganizationError("Donnez un nom à l'organisation", 422)
    if any(w.name.lower() == name.lower() and w.id != exclude for w in all_of(db, account_id)):
        raise OrganizationError("Une organisation porte déjà ce nom", 409)
    return name


def create(db: Session, account_id: uuid.UUID, name: str) -> Workspace:
    lock(db, account_id)
    ws = Workspace(account_id=account_id, name=_name(db, account_id, name))
    db.add(ws)
    db.flush()
    return ws


def rename(db: Session, ws: Workspace, name: str) -> None:
    lock(db, ws.account_id)
    ws.name = _name(db, ws.account_id, name, exclude=ws.id)


def delete(db: Session, ws: Workspace) -> list[str]:
    """Supprime l'organisation et tout son contenu. Renvoie les fichiers à effacer après validation. Ne valide pas."""
    account_id = ws.account_id
    lock(db, account_id)
    if len(all_of(db, account_id)) <= 1:
        raise OrganizationError("Votre compte doit garder au moins une organisation")
    scope_session(db, ws.id, account_id)
    docs = db.execute(select(Document.id, Document.storage_path, Document.status)
                      .where(Document.workspace_id == ws.id)).all()
    if any(d.status == "processing" for d in docs):
        raise OrganizationError("Un document de cette organisation est en cours de traitement : réessayez dans un instant", 409)
    for hold in db.scalars(select(CreditHold).where(CreditHold.account_id == account_id, CreditHold.status == "active",
                                                    CreditHold.document_id.in_([d.id for d in docs]))):
        hold.status = "released"  # traitements en attente : crédits rendus au compte
    db.flush()
    db.delete(ws)  # documents, extractions, modèles, tâches et accès supprimés en cascade
    db.flush()
    return [d.storage_path for d in docs]


# ---------------------------------------------------------------- utilisateurs

def _check_seat(db: Session, account_id: uuid.UUID, plan: Plan) -> None:
    used = db.scalar(select(func.count()).select_from(AccountMember)
                     .where(AccountMember.account_id == account_id, AccountMember.suspended_at.is_(None)))
    if not enabled(plan) or used >= plan.seats:
        raise OrganizationError(f"Votre plan {plan.name} est limité à {plan.seats} utilisateur(s), propriétaire compris", 402)


def set_access(db: Session, member: AccountMember, workspace_ids: list[uuid.UUID]) -> None:
    """Remplace la liste des organisations visibles par l'utilisateur."""
    wanted = set(workspace_ids)
    if wanted - {w.id for w in all_of(db, member.account_id)}:
        raise OrganizationError("Organisation introuvable", 404)
    current = {m.workspace_id: m for m in db.scalars(select(WorkspaceMember).where(WorkspaceMember.user_id == member.user_id))}
    for ws_id, row in current.items():
        if ws_id not in wanted:
            db.delete(row)
    for ws_id in wanted - set(current):
        db.add(WorkspaceMember(workspace_id=ws_id, user_id=member.user_id))
    db.flush()


def invite(db: Session, account_id: uuid.UUID, plan: Plan, email: str, full_name: str,
           workspace_ids: list[uuid.UUID]) -> tuple[AccountMember, User]:
    """Crée l'utilisateur, sans mot de passe connu : il choisira le sien avec le lien d'invitation."""
    from app.services.accounts import find_user

    lock(db, account_id)
    _check_seat(db, account_id, plan)
    email = email.lower().strip()
    if find_user(db, email):
        raise OrganizationError("Cette adresse e-mail a déjà un compte SAH-IA OCR", 409)
    user = User(email=email, password_hash=hash_password(secrets.token_urlsafe(32)), full_name=full_name.strip())
    db.add(user)
    db.flush()
    member = AccountMember(user_id=user.id, account_id=account_id, role="member")
    db.add(member)
    db.flush()
    set_access(db, member, workspace_ids)
    return member, user


def set_suspended(db: Session, member: AccountMember, suspended: bool, plan: Plan) -> None:
    if suspended == (member.suspended_at is not None):
        return
    if not suspended:
        lock(db, member.account_id)
        _check_seat(db, member.account_id, plan)
    member.suspended_at = now_utc() if suspended else None


def mark_joined(db: Session, user_id: uuid.UUID) -> None:
    """L'utilisateur a choisi son mot de passe : l'invitation est terminée."""
    member = db.get(AccountMember, user_id)
    if member is not None and member.joined_at is None:
        member.joined_at = now_utc()
