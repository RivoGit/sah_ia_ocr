"""Isolation des données par workspace : Row-Level Security PostgreSQL

Revision ID: 0002_rls
Revises: 0001_initial
"""
from alembic import op

revision = "0002_rls"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

BYPASS = "current_setting('app.bypass_rls', true) = 'on'"
SAME_WS = "workspace_id::text = current_setting('app.workspace_id', true)"

TABLES = ["subscriptions", "credit_ledger", "credit_holds", "payments", "documents", "jobs", "extractions", "llm_usage"]


def upgrade() -> None:
    for t in TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY ws_isolation ON {t} USING ({BYPASS} OR {SAME_WS}) WITH CHECK ({BYPASS} OR {SAME_WS})")
    # modèles : les modèles système (workspace_id NULL) sont lisibles par tous, modifiables seulement par le système
    op.execute("ALTER TABLE templates ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE templates FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY ws_isolation ON templates USING ({BYPASS} OR workspace_id IS NULL OR {SAME_WS}) "
               f"WITH CHECK ({BYPASS} OR {SAME_WS})")


def downgrade() -> None:
    for t in [*TABLES, "templates"]:
        op.execute(f"DROP POLICY IF EXISTS ws_isolation ON {t}")
        op.execute(f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY")
