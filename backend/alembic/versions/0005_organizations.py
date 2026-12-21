"""Organisations et utilisateurs : l'abonnement et les crédits passent de l'espace de travail au compte client

Revision ID: 0005_organizations
Revises: 0004_ocr_assistant

Un compte client (accounts) regroupe un propriétaire, ses utilisateurs, ses organisations (workspaces) et une seule
réserve de crédits. Chaque espace existant donne un compte **de même identifiant** : abonnements, crédits et paiements
gardent donc leur valeur, y compris dans les métadonnées déjà envoyées à Stripe.
"""
import sqlalchemy as sa
from alembic import op

revision = "0005_organizations"
down_revision = "0004_ocr_assistant"
branch_labels = None
depends_on = None

BYPASS = "current_setting('app.bypass_rls', true) = 'on'"
BILLING = ["subscriptions", "credit_ledger", "credit_holds", "payments"]

# plan -> (sièges avant, sièges après, puces avant, puces après) ; un plan modifié par l'administrateur n'est pas réécrit
PLANS = {
    "pro": (1, 3, '["2 000 crédits / mois"]', '["2 000 crédits / mois", "3 utilisateurs, organisations illimitées"]'),
    "business": (5, 5, '["5 utilisateurs (bientôt)"]', '["5 utilisateurs, organisations illimitées"]'),
}


def _swap_highlights(code: str, before: str, after: str) -> None:
    op.execute(f"""
        UPDATE plans SET features = jsonb_set(features, '{{highlights}}', to_jsonb(
            string_to_array(replace(
                array_to_string(ARRAY(SELECT jsonb_array_elements_text(features->'highlights')), E'\\n'),
                array_to_string(ARRAY(SELECT jsonb_array_elements_text('{before}'::jsonb)), E'\\n'),
                array_to_string(ARRAY(SELECT jsonb_array_elements_text('{after}'::jsonb)), E'\\n')), E'\\n')))
        WHERE code = '{code}' AND features->'highlights' @> '{before}'::jsonb
    """)


def _move(table: str, old: str, new: str, target: str) -> None:
    """Renomme la colonne de rattachement d'une table de facturation, sa clé étrangère, son index et sa règle RLS."""
    op.execute(f"DROP POLICY ws_isolation ON {table}")
    op.drop_constraint(f"{table}_{old}_fkey", table, type_="foreignkey")
    op.alter_column(table, old, new_column_name=new)
    if table == "subscriptions":
        op.execute(f"ALTER TABLE {table} RENAME CONSTRAINT {table}_{old}_key TO {table}_{new}_key")
    else:
        op.execute(f"ALTER INDEX ix_{table}_{old} RENAME TO ix_{table}_{new}")
    op.create_foreign_key(f"{table}_{new}_fkey", table, target, [new], ["id"], ondelete="CASCADE")
    same = f"{new}::text = current_setting('app.{new}', true)"
    op.execute(f"CREATE POLICY ws_isolation ON {table} USING ({BYPASS} OR {same}) WITH CHECK ({BYPASS} OR {same})")


def upgrade() -> None:
    op.execute("SELECT set_config('app.bypass_rls', 'on', true)")  # le propriétaire du schéma est lui aussi soumis à la RLS

    op.create_table(
        "accounts",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "account_members",
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("account_id", sa.UUID(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("suspended_at", sa.DateTime(timezone=True)),
        sa.Column("joined_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_account_members_account_id", "account_members", ["account_id"])
    op.create_index("uq_account_members_owner", "account_members", ["account_id"], unique=True,
                    postgresql_where=sa.text("role = 'owner'"))
    op.execute("INSERT INTO accounts (id, created_at) SELECT id, created_at FROM workspaces")
    op.execute("INSERT INTO account_members (user_id, account_id, role, joined_at, created_at) "
               "SELECT owner_id, id, 'owner', created_at, created_at FROM workspaces")

    op.add_column("workspaces", sa.Column("account_id", sa.UUID()))
    op.execute("UPDATE workspaces SET account_id = id")
    op.alter_column("workspaces", "account_id", nullable=False)
    op.create_foreign_key("workspaces_account_id_fkey", "workspaces", "accounts", ["account_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_workspaces_account_id", "workspaces", ["account_id"])
    op.drop_column("workspaces", "owner_id")

    # workspace_members ne liste plus que les accès donnés aux utilisateurs : le propriétaire voit toutes ses organisations
    op.execute("DELETE FROM workspace_members WHERE role = 'owner'")
    op.drop_column("workspace_members", "role")

    for table in BILLING:
        _move(table, "workspace_id", "account_id", "accounts")

    # détail de la consommation : organisation et utilisateur
    op.add_column("credit_ledger", sa.Column("workspace_id", sa.UUID()))
    op.add_column("credit_ledger", sa.Column("user_id", sa.UUID()))
    op.execute("UPDATE credit_ledger SET workspace_id = account_id WHERE kind = 'usage'")
    op.execute("UPDATE credit_ledger l SET user_id = d.uploaded_by FROM documents d "
               "WHERE l.kind = 'usage' AND d.id = l.document_id")
    op.create_foreign_key("credit_ledger_workspace_id_fkey", "credit_ledger", "workspaces", ["workspace_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("credit_ledger_user_id_fkey", "credit_ledger", "users", ["user_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_credit_ledger_workspace_id", "credit_ledger", ["workspace_id"])

    # un utilisateur retiré laisse ses documents à l'organisation
    op.drop_constraint("documents_uploaded_by_fkey", "documents", type_="foreignkey")
    op.create_foreign_key("documents_uploaded_by_fkey", "documents", "users", ["uploaded_by"], ["id"], ondelete="SET NULL")

    for code, (seats, new_seats, before, after) in PLANS.items():
        op.execute(f"UPDATE plans SET seats = {new_seats} WHERE code = '{code}' AND seats = {seats}")
        _swap_highlights(code, before, after)
    op.execute("""UPDATE plans SET features = features || jsonb_build_object('organizations', code IN ('pro', 'business'))""")
    op.execute("SELECT set_config('app.bypass_rls', 'off', true)")


def downgrade() -> None:
    op.execute("SELECT set_config('app.bypass_rls', 'on', true)")
    # l'ancien schéma ne connaît qu'un espace et qu'un utilisateur par compte : on refuse plutôt que de perdre des données
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM workspaces WHERE id <> account_id) OR EXISTS (SELECT 1 FROM account_members WHERE role <> 'owner')
            THEN RAISE EXCEPTION 'Retour impossible : des organisations ou des utilisateurs ont été ajoutés'; END IF;
        END $$""")

    op.execute("UPDATE plans SET features = features - 'organizations'")
    for code, (seats, new_seats, before, after) in PLANS.items():
        op.execute(f"UPDATE plans SET seats = {seats} WHERE code = '{code}' AND seats = {new_seats}")
        _swap_highlights(code, after, before)

    op.drop_constraint("documents_uploaded_by_fkey", "documents", type_="foreignkey")
    op.create_foreign_key("documents_uploaded_by_fkey", "documents", "users", ["uploaded_by"], ["id"])

    op.drop_column("credit_ledger", "user_id")
    op.drop_column("credit_ledger", "workspace_id")
    for table in BILLING:
        _move(table, "account_id", "workspace_id", "workspaces")

    op.add_column("workspace_members", sa.Column("role", sa.String(20), nullable=False, server_default="owner"))
    op.alter_column("workspace_members", "role", server_default=None)
    op.execute("DELETE FROM workspace_members")
    op.execute("INSERT INTO workspace_members (workspace_id, user_id, role, created_at) "
               "SELECT account_id, user_id, 'owner', created_at FROM account_members")
    op.add_column("workspaces", sa.Column("owner_id", sa.UUID()))
    op.execute("UPDATE workspaces w SET owner_id = m.user_id FROM account_members m WHERE m.account_id = w.account_id")
    op.alter_column("workspaces", "owner_id", nullable=False)
    op.create_foreign_key("workspaces_owner_id_fkey", "workspaces", "users", ["owner_id"], ["id"])
    op.drop_column("workspaces", "account_id")
    op.drop_table("account_members")
    op.drop_table("accounts")
    op.execute("SELECT set_config('app.bypass_rls', 'off', true)")
