"""Connexion PostgreSQL + isolation des données par organisation et par compte client (Row-Level Security).

Chaque transaction pose trois réglages PostgreSQL locaux à la transaction :
- app.workspace_id : organisation visible (documents, extractions, modèles, tâches) ;
- app.account_id   : compte client visible (abonnement, crédits, paiements) ;
- app.bypass_rls   : 'on' uniquement pour les tâches système (worker, webhooks).
Les politiques RLS sont créées dans les migrations 0002 et 0005.
"""
from collections.abc import Iterator
from uuid import UUID

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def _apply_scope(session: Session, connection) -> None:
    ws, account = session.info.get("workspace_id"), session.info.get("account_id")
    bypass = session.info.get("bypass_rls", False)
    connection.execute(
        text("SELECT set_config('app.workspace_id', :ws, true), set_config('app.account_id', :ac, true), "
             "set_config('app.bypass_rls', :bp, true)"),
        {"ws": str(ws) if ws else "", "ac": str(account) if account else "", "bp": "on" if bypass else "off"},
    )


@event.listens_for(Session, "after_begin")
def _after_begin(session: Session, transaction, connection) -> None:  # noqa: ANN001
    _apply_scope(session, connection)


def scope_session(session: Session, workspace_id: UUID | None, account_id: UUID | None = None, bypass: bool = False) -> None:
    """Limite la session à une organisation et à un compte client (s'applique aussi à la transaction en cours)."""
    session.info["workspace_id"] = workspace_id
    session.info["account_id"] = account_id
    session.info["bypass_rls"] = bypass
    if session.in_transaction():
        _apply_scope(session, session.connection())


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def system_session() -> Session:
    """Session sans restriction RLS, réservée au worker et aux webhooks."""
    db = SessionLocal()
    db.info["bypass_rls"] = True
    return db
