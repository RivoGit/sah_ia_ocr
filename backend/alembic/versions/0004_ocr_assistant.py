"""OCR Assistant : il n'est plus « bientôt » disponible dans la présentation des plans

Revision ID: 0004_ocr_assistant
Revises: 0003_security

Données uniquement : seule la ligne exacte d'origine est remplacée, les textes modifiés par l'administrateur restent.
"""
from alembic import op

revision = "0004_ocr_assistant"
down_revision = "0003_security"
branch_labels = None
depends_on = None

OLD = '["Assistant IA et API (bientôt)"]'
NEW = '["OCR Assistant (chat IA)", "API (bientôt)"]'


def _swap(before: str, after: str) -> None:
    """Remplace la suite `before` par `after` dans features.highlights, à la même place."""
    op.execute(f"""
        UPDATE plans SET features = jsonb_set(features, '{{highlights}}', to_jsonb(
            string_to_array(replace(
                array_to_string(ARRAY(SELECT jsonb_array_elements_text(features->'highlights')), E'\\n'),
                array_to_string(ARRAY(SELECT jsonb_array_elements_text('{before}'::jsonb)), E'\\n'),
                array_to_string(ARRAY(SELECT jsonb_array_elements_text('{after}'::jsonb)), E'\\n')), E'\\n')))
        WHERE features->'highlights' @> '{before}'::jsonb
    """)


def upgrade() -> None:
    _swap(OLD, NEW)


def downgrade() -> None:
    _swap(NEW, OLD)
