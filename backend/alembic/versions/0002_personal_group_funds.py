"""Personal-to-group expense scopes, common trip funds, and advance allocations.

Revision ID: 0002_personal_group_funds
Revises: 0001_initial_schema
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_personal_group_funds"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Extend expenses with scope, owner_id, funding_source (safe defaults for existing rows)
    exp_cols = {c["name"] for c in inspector.get_columns("expenses")}
    with op.batch_alter_table("expenses") as batch:
        if "scope" not in exp_cols:
            batch.add_column(sa.Column("scope", sa.String(16), nullable=False, server_default="shared"))
        if "owner_id" not in exp_cols:
            batch.add_column(sa.Column("owner_id", sa.String(36), nullable=True))
        if "funding_source" not in exp_cols:
            batch.add_column(sa.Column("funding_source", sa.String(20), nullable=False, server_default="direct"))
    op.execute("UPDATE expenses SET owner_id = created_by WHERE owner_id IS NULL")

    # 2. Extend contributions for direct provider advances
    ctr_cols = {c["name"] for c in inspector.get_columns("contributions")}
    with op.batch_alter_table("contributions") as batch:
        if "advance_type" not in ctr_cols:
            batch.add_column(sa.Column("advance_type", sa.String(24), nullable=False, server_default="common_fund"))
        if "provider_name" not in ctr_cols:
            batch.add_column(sa.Column("provider_name", sa.String(160), nullable=True))
        if "reconciled_paise" not in ctr_cols:
            batch.add_column(sa.Column("reconciled_paise", sa.Integer(), nullable=False, server_default="0"))
        if "refunded_paise" not in ctr_cols:
            batch.add_column(sa.Column("refunded_paise", sa.Integer(), nullable=False, server_default="0"))
        if "reconciliation_status" not in ctr_cols:
            batch.add_column(
                sa.Column("reconciliation_status", sa.String(24), nullable=False, server_default="unreconciled")
            )

    # 3. trip_funds
    if "trip_funds" not in existing_tables:
        op.create_table(
            "trip_funds",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("name", sa.String(120), nullable=False, server_default="Trip Common Fund"),
            sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
            sa.Column("manager_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="active"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("status IN ('active','closed')", name="ck_trip_funds_status"),
        )
        op.create_index("ix_trip_funds_trip_id", "trip_funds", ["trip_id"], unique=True)

    # 4. fund_transactions
    if "fund_transactions" not in existing_tables:
        op.create_table(
            "fund_transactions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("fund_id", sa.String(36), sa.ForeignKey("trip_funds.id", ondelete="CASCADE"), nullable=False),
            sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
            sa.Column("tx_type", sa.String(24), nullable=False),
            sa.Column("member_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("amount_paise", sa.Integer(), nullable=False),
            sa.Column("reconciled_paise", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("refunded_paise", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("reconciliation_status", sa.String(24), nullable=False, server_default="not_applicable"),
            sa.Column("provider_name", sa.String(160), nullable=True),
            sa.Column("related_tx_id", sa.String(36), sa.ForeignKey("fund_transactions.id"), nullable=True),
            sa.Column("tx_date", sa.Date(), nullable=False),
            sa.Column("payment_reference", sa.String(120), nullable=True),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("idempotency_key", sa.String(100), nullable=True, unique=True),
            sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("tx_type IN ('contribution','provider_payment','refund')", name="ck_ft_type"),
            sa.CheckConstraint("amount_paise > 0", name="ck_ft_positive_amount"),
            sa.CheckConstraint("reconciled_paise >= 0", name="ck_ft_reconciled_nonneg"),
            sa.CheckConstraint("refunded_paise >= 0", name="ck_ft_refunded_nonneg"),
            sa.CheckConstraint(
                "reconciliation_status IN ('not_applicable','unreconciled','partially_reconciled','reconciled','refunded')",
                name="ck_ft_recon_status",
            ),
        )
        op.create_index("ix_fund_transactions_fund_id", "fund_transactions", ["fund_id"])
        op.create_index("ix_fund_transactions_trip_id", "fund_transactions", ["trip_id"])
        op.create_index("ix_fund_transactions_member_id", "fund_transactions", ["member_id"])

    # 5. advance_allocations
    if "advance_allocations" not in existing_tables:
        op.create_table(
            "advance_allocations",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
            sa.Column("expense_id", sa.String(36), sa.ForeignKey("expenses.id", ondelete="CASCADE"), nullable=False),
            sa.Column("source_type", sa.String(24), nullable=False),
            sa.Column("fund_transaction_id", sa.String(36), sa.ForeignKey("fund_transactions.id"), nullable=True),
            sa.Column("contribution_id", sa.String(36), sa.ForeignKey("contributions.id"), nullable=True),
            sa.Column("amount_paise", sa.Integer(), nullable=False),
            sa.Column("member_credit_breakdown_json", sa.Text(), nullable=True),
            sa.Column("idempotency_key", sa.String(100), nullable=True, unique=True),
            sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("source_type IN ('common_fund','direct_provider')", name="ck_aa_source_type"),
            sa.CheckConstraint("amount_paise > 0", name="ck_aa_positive_amount"),
            sa.CheckConstraint(
                "(source_type = 'common_fund' AND fund_transaction_id IS NOT NULL AND contribution_id IS NULL) "
                "OR (source_type = 'direct_provider' AND contribution_id IS NOT NULL AND fund_transaction_id IS NULL)",
                name="ck_aa_source_xor",
            ),
            sa.UniqueConstraint("expense_id", "fund_transaction_id", name="uq_aa_expense_fund_tx"),
            sa.UniqueConstraint("expense_id", "contribution_id", name="uq_aa_expense_contribution"),
        )
        op.create_index("ix_advance_allocations_trip_id", "advance_allocations", ["trip_id"])
        op.create_index("ix_advance_allocations_expense_id", "advance_allocations", ["expense_id"])


def downgrade() -> None:
    op.drop_table("advance_allocations")
    op.drop_table("fund_transactions")
    op.drop_table("trip_funds")
    with op.batch_alter_table("contributions") as batch:
        batch.drop_column("reconciliation_status")
        batch.drop_column("refunded_paise")
        batch.drop_column("reconciled_paise")
        batch.drop_column("provider_name")
        batch.drop_column("advance_type")
    with op.batch_alter_table("expenses") as batch:
        batch.drop_column("funding_source")
        batch.drop_column("owner_id")
        batch.drop_column("scope")
