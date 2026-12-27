"""Add trip_tickets table for organized bookings and ticket screenshots.

Revision ID: 0005_trip_tickets
Revises: 0004_trip_memories
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_trip_tickets"
down_revision = "0004_trip_memories"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    if "trip_tickets" not in existing:
        op.create_table(
            "trip_tickets",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
            sa.Column("added_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("title", sa.String(160), nullable=False),
            sa.Column("ticket_type", sa.String(20), nullable=False, server_default="train"),
            sa.Column("provider", sa.String(120), nullable=True),
            sa.Column("pnr_or_ref", sa.String(80), nullable=True),
            sa.Column("travel_date", sa.Date(), nullable=False),
            sa.Column("travel_time", sa.String(32), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("file_filename", sa.String(120), nullable=True),
            sa.Column("mime_type", sa.String(60), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "ticket_type IN ('train','bus','flight','stay','entry','other')",
                name="ck_trip_tickets_type",
            ),
        )
        op.create_index("ix_trip_tickets_trip_id", "trip_tickets", ["trip_id"])
        op.create_index("ix_trip_tickets_added_by", "trip_tickets", ["added_by"])


def downgrade() -> None:
    op.drop_table("trip_tickets")
