"""Add trip_memories table for notes and photos.

Revision ID: 0004_trip_memories
Revises: 0003_trip_and_personal_budgets
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_trip_memories"
down_revision = "0003_trip_and_personal_budgets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    existing_tables = set(sa.inspect(bind).get_table_names())
    if "trip_memories" not in existing_tables:
        op.create_table(
            "trip_memories",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
            sa.Column("author_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("caption", sa.Text(), nullable=False),
            sa.Column("place", sa.String(140), nullable=True),
            sa.Column("memory_date", sa.Date(), nullable=False),
            sa.Column("photo_filename", sa.String(120), nullable=True),
            sa.Column("mime_type", sa.String(60), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_trip_memories_trip_id", "trip_memories", ["trip_id"])
        op.create_index("ix_trip_memories_author_id", "trip_memories", ["author_id"])


def downgrade() -> None:
    op.drop_table("trip_memories")
