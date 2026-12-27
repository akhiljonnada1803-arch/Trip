"""Initial TripLedger MVP schema (13 base entities, explicit Alembic ops).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("profile_picture_url", sa.String(500), nullable=True),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("reset_token", sa.String(128), nullable=True),
        sa.Column("reset_token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_reset_token", "users", ["reset_token"], unique=False)

    op.create_table(
        "trips",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(140), nullable=False),
        sa.Column("destination", sa.String(140), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("organizer_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(20), nullable=False, server_default="planning"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('planning','active','completed','cancelled')",
            name="ck_trips_status",
        ),
    )
    op.create_index("ix_trips_organizer_id", "trips", ["organizer_id"], unique=False)

    op.create_table(
        "trip_members",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False, server_default="member"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("trip_id", "user_id", name="uq_trip_members_trip_user"),
        sa.CheckConstraint("role IN ('organizer','member')", name="ck_trip_members_role"),
        sa.CheckConstraint("status IN ('active','removed')", name="ck_trip_members_status"),
    )
    op.create_index("ix_trip_members_trip_id", "trip_members", ["trip_id"], unique=False)
    op.create_index("ix_trip_members_user_id", "trip_members", ["user_id"], unique=False)

    op.create_table(
        "invitations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token", sa.String(64), nullable=False),
        sa.Column("invited_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','accepted','expired','revoked')",
            name="ck_invitations_status",
        ),
    )
    op.create_index("ix_invitations_trip_id", "invitations", ["trip_id"], unique=False)
    op.create_index("ix_invitations_token", "invitations", ["token"], unique=True)

    op.create_table(
        "commitments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("expected_amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("expected_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="planned"),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expected_amount_paise > 0", name="ck_commitments_positive_amount"),
        sa.CheckConstraint(
            "status IN ('planned','partially_funded','fully_funded','cancelled','fulfilled')",
            name="ck_commitments_status",
        ),
    )
    op.create_index("ix_commitments_trip_id", "commitments", ["trip_id"], unique=False)

    op.create_table(
        "commitment_participants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "commitment_id",
            sa.String(36),
            sa.ForeignKey("commitments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expected_share_paise", sa.Integer(), nullable=False),
        sa.Column("required_advance_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("commitment_id", "user_id", name="uq_commitment_participant"),
        sa.CheckConstraint("expected_share_paise >= 0", name="ck_cp_expected_nonneg"),
        sa.CheckConstraint("required_advance_paise >= 0", name="ck_cp_advance_nonneg"),
    )
    op.create_index(
        "ix_commitment_participants_commitment_id", "commitment_participants", ["commitment_id"], unique=False
    )
    op.create_index("ix_commitment_participants_user_id", "commitment_participants", ["user_id"], unique=False)

    op.create_table(
        "contributions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "commitment_id",
            sa.String(36),
            sa.ForeignKey("commitments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("contributor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("receiver_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("contribution_date", sa.Date(), nullable=False),
        sa.Column("payment_reference", sa.String(120), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="recorded"),
        sa.Column("idempotency_key", sa.String(100), nullable=True),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name="ck_contributions_positive_amount"),
        sa.CheckConstraint("status IN ('recorded','confirmed','refunded')", name="ck_contributions_status"),
    )
    op.create_index("ix_contributions_trip_id", "contributions", ["trip_id"], unique=False)
    op.create_index("ix_contributions_commitment_id", "contributions", ["commitment_id"], unique=False)
    op.create_index("ix_contributions_contributor_id", "contributions", ["contributor_id"], unique=False)
    op.create_index("ix_contributions_idempotency_key", "contributions", ["idempotency_key"], unique=True)

    op.create_table(
        "expenses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("total_amount_paise", sa.Integer(), nullable=False),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("split_method", sa.String(20), nullable=False),
        sa.Column("is_refund", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("refund_of_expense_id", sa.String(36), sa.ForeignKey("expenses.id"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="posted"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("idempotency_key", sa.String(100), nullable=True),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("total_amount_paise > 0", name="ck_expenses_positive_amount"),
        sa.CheckConstraint(
            "category IN ('accommodation','food','transportation','tickets','activities','shopping','other')",
            name="ck_expenses_category",
        ),
        sa.CheckConstraint("split_method IN ('equal','exact','percentage')", name="ck_expenses_split_method"),
        sa.CheckConstraint("status IN ('posted','voided')", name="ck_expenses_status"),
    )
    op.create_index("ix_expenses_trip_id", "expenses", ["trip_id"], unique=False)
    op.create_index("ix_expenses_idempotency_key", "expenses", ["idempotency_key"], unique=True)

    op.create_table(
        "expense_payers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("expense_id", sa.String(36), sa.ForeignKey("expenses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.UniqueConstraint("expense_id", "user_id", name="uq_expense_payer"),
        sa.CheckConstraint("amount_paise > 0", name="ck_expense_payers_positive"),
    )
    op.create_index("ix_expense_payers_expense_id", "expense_payers", ["expense_id"], unique=False)
    op.create_index("ix_expense_payers_user_id", "expense_payers", ["user_id"], unique=False)

    op.create_table(
        "expense_shares",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("expense_id", sa.String(36), sa.ForeignKey("expenses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("share_paise", sa.Integer(), nullable=False),
        sa.Column("percentage_bps", sa.Integer(), nullable=True),
        sa.UniqueConstraint("expense_id", "user_id", name="uq_expense_share"),
        sa.CheckConstraint("share_paise >= 0", name="ck_expense_shares_nonneg"),
    )
    op.create_index("ix_expense_shares_expense_id", "expense_shares", ["expense_id"], unique=False)
    op.create_index("ix_expense_shares_user_id", "expense_shares", ["user_id"], unique=False)

    op.create_table(
        "settlements",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("to_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("payment_reference", sa.String(120), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="recorded"),
        sa.Column("idempotency_key", sa.String(100), nullable=True),
        sa.Column("recorded_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name="ck_settlements_positive_amount"),
        sa.CheckConstraint("from_user_id <> to_user_id", name="ck_settlements_distinct_users"),
        sa.CheckConstraint("status IN ('recorded','confirmed','rejected')", name="ck_settlements_status"),
    )
    op.create_index("ix_settlements_trip_id", "settlements", ["trip_id"], unique=False)
    op.create_index("ix_settlements_from_user_id", "settlements", ["from_user_id"], unique=False)
    op.create_index("ix_settlements_to_user_id", "settlements", ["to_user_id"], unique=False)
    op.create_index("ix_settlements_idempotency_key", "settlements", ["idempotency_key"], unique=True)

    op.create_table(
        "settlement_confirmations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "settlement_id",
            sa.String(36),
            sa.ForeignKey("settlements.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("confirmed_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decision IN ('confirmed','rejected')", name="ck_sc_decision"),
    )
    op.create_index(
        "ix_settlement_confirmations_settlement_id", "settlement_confirmations", ["settlement_id"], unique=False
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entity_type", sa.String(40), nullable=False),
        sa.Column("entity_id", sa.String(36), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("previous_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_trip_id", "audit_logs", ["trip_id"], unique=False)
    op.create_index("ix_audit_logs_entity_type", "audit_logs", ["entity_type"], unique=False)
    op.create_index("ix_audit_logs_entity_id", "audit_logs", ["entity_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_audit_logs_entity_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity_type", table_name="audit_logs")
    op.drop_index("ix_audit_logs_trip_id", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_settlement_confirmations_settlement_id", table_name="settlement_confirmations")
    op.drop_table("settlement_confirmations")

    op.drop_index("ix_settlements_idempotency_key", table_name="settlements")
    op.drop_index("ix_settlements_to_user_id", table_name="settlements")
    op.drop_index("ix_settlements_from_user_id", table_name="settlements")
    op.drop_index("ix_settlements_trip_id", table_name="settlements")
    op.drop_table("settlements")

    op.drop_index("ix_expense_shares_user_id", table_name="expense_shares")
    op.drop_index("ix_expense_shares_expense_id", table_name="expense_shares")
    op.drop_table("expense_shares")

    op.drop_index("ix_expense_payers_user_id", table_name="expense_payers")
    op.drop_index("ix_expense_payers_expense_id", table_name="expense_payers")
    op.drop_table("expense_payers")

    op.drop_index("ix_expenses_idempotency_key", table_name="expenses")
    op.drop_index("ix_expenses_trip_id", table_name="expenses")
    op.drop_table("expenses")

    op.drop_index("ix_contributions_idempotency_key", table_name="contributions")
    op.drop_index("ix_contributions_contributor_id", table_name="contributions")
    op.drop_index("ix_contributions_commitment_id", table_name="contributions")
    op.drop_index("ix_contributions_trip_id", table_name="contributions")
    op.drop_table("contributions")

    op.drop_index("ix_commitment_participants_user_id", table_name="commitment_participants")
    op.drop_index("ix_commitment_participants_commitment_id", table_name="commitment_participants")
    op.drop_table("commitment_participants")

    op.drop_index("ix_commitments_trip_id", table_name="commitments")
    op.drop_table("commitments")

    op.drop_index("ix_invitations_token", table_name="invitations")
    op.drop_index("ix_invitations_trip_id", table_name="invitations")
    op.drop_table("invitations")

    op.drop_index("ix_trip_members_user_id", table_name="trip_members")
    op.drop_index("ix_trip_members_trip_id", table_name="trip_members")
    op.drop_table("trip_members")

    op.drop_index("ix_trips_organizer_id", table_name="trips")
    op.drop_table("trips")

    op.drop_index("ix_users_reset_token", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
