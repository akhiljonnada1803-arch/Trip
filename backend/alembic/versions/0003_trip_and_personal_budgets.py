"""Add optional trip budget and per-member personal budget columns.

Revision ID: 0003_trip_and_personal_budgets
Revises: 0002_personal_group_funds
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_trip_and_personal_budgets"
down_revision = "0002_personal_group_funds"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    trip_cols = {c["name"] for c in inspector.get_columns("trips")}
    if "budget_paise" not in trip_cols:
        with op.batch_alter_table("trips") as batch:
            batch.add_column(sa.Column("budget_paise", sa.Integer(), nullable=True))

    member_cols = {c["name"] for c in inspector.get_columns("trip_members")}
    if "personal_budget_paise" not in member_cols:
        with op.batch_alter_table("trip_members") as batch:
            batch.add_column(sa.Column("personal_budget_paise", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("trip_members") as batch:
        batch.drop_column("personal_budget_paise")
    with op.batch_alter_table("trips") as batch:
        batch.drop_column("budget_paise")
