"""Add trip_stops table for route-style trip plan checklist.

Revision ID: 0006_trip_stops
Revises: 0005_trip_tickets
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_trip_stops"
down_revision = "0005_trip_tickets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    if "trip_stops" not in existing_tables:
        op.create_table(
            "trip_stops",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
            sa.Column("added_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("title", sa.String(160), nullable=False),
            sa.Column("stop_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_covered", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("covered_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("scheduled_time", sa.String(40), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("trip_stops")}
    if "ix_trip_stops_trip_id" not in existing_indexes:
        op.create_index("ix_trip_stops_trip_id", "trip_stops", ["trip_id"])
    if "ix_trip_stops_added_by" not in existing_indexes:
        op.create_index("ix_trip_stops_added_by", "trip_stops", ["added_by"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "trip_stops" not in set(inspector.get_table_names()):
        return
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("trip_stops")}
    if "ix_trip_stops_added_by" in existing_indexes:
        op.drop_index("ix_trip_stops_added_by", table_name="trip_stops")
    if "ix_trip_stops_trip_id" in existing_indexes:
        op.drop_index("ix_trip_stops_trip_id", table_name="trip_stops")
    op.drop_table("trip_stops")
