"""Réglages de l'application modifiables dans l'administration (modèles OpenAI et leurs prix)

Revision ID: 0006_app_settings
Revises: 0005_organizations

Table globale, comme plans : aucune donnée client, donc pas de règle RLS. Vide, elle laisse les valeurs du fichier .env.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006_app_settings"
down_revision = "0005_organizations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(40), primary_key=True),
        sa.Column("value", JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("app_settings")
