"""Add cloud media metadata columns for private Supabase Storage.

Revision ID: 0008_cloud_media_metadata
Revises: 0007_memory_stop_id
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_cloud_media_metadata"
down_revision = "0007_memory_stop_id"
branch_labels = None
depends_on = None


def _add_media_columns(table: str, legacy_col: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns(table)}
    indexes = {idx["name"] for idx in inspector.get_indexes(table)}
    idx_name = f"ix_{table}_object_path"

    with op.batch_alter_table(table) as batch_op:
        if "object_path" not in cols:
            batch_op.add_column(sa.Column("object_path", sa.String(300), nullable=True))
        if "file_size_bytes" not in cols:
            batch_op.add_column(sa.Column("file_size_bytes", sa.Integer(), nullable=True))
        if "original_filename" not in cols:
            batch_op.add_column(sa.Column("original_filename", sa.String(255), nullable=True))
        if "storage_status" not in cols:
            batch_op.add_column(sa.Column("storage_status", sa.String(20), nullable=False, server_default="none"))
        if idx_name not in indexes:
            batch_op.create_index(idx_name, ["object_path"], unique=True)

    # Mark pre-existing local-disk media rows cleanly without deleting any local files.
    op.execute(
        f"UPDATE {table} SET storage_status = 'legacy_local' "
        f"WHERE {legacy_col} IS NOT NULL AND object_path IS NULL AND storage_status = 'none'"
    )


def _drop_media_columns(table: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns(table)}
    indexes = {idx["name"] for idx in inspector.get_indexes(table)}
    idx_name = f"ix_{table}_object_path"
    with op.batch_alter_table(table) as batch_op:
        if idx_name in indexes:
            batch_op.drop_index(idx_name)
        for col in ("storage_status", "original_filename", "file_size_bytes", "object_path"):
            if col in cols:
                batch_op.drop_column(col)


def upgrade() -> None:
    _add_media_columns("trip_memories", "photo_filename")
    _add_media_columns("trip_tickets", "file_filename")


def downgrade() -> None:
    _drop_media_columns("trip_tickets")
    _drop_media_columns("trip_memories")
