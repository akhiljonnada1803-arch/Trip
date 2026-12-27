"""Add Google Drive OAuth connections, replay nonces, and media provider columns.

Revision ID: 0010_google_drive_storage
Revises: 0009_database_integrity_hardening
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_google_drive_storage"
down_revision = "0009_database_integrity_hardening"
branch_labels = None
depends_on = None


def _add_drive_media_columns(table: str, legacy_col: str, ck_name: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns(table)}
    indexes = {i["name"] for i in inspector.get_indexes(table) if i.get("name")}
    try:
        checks = {c["name"] for c in inspector.get_check_constraints(table) if c.get("name")}
    except NotImplementedError:
        checks = set()
    idx_name = f"ix_{table}_drive_file_id"

    with op.batch_alter_table(table) as batch_op:
        if "storage_provider" not in cols:
            batch_op.add_column(
                sa.Column("storage_provider", sa.String(20), nullable=False, server_default="none")
            )
        if "drive_file_id" not in cols:
            batch_op.add_column(sa.Column("drive_file_id", sa.String(128), nullable=True))
        if idx_name not in indexes:
            batch_op.create_index(idx_name, ["drive_file_id"], unique=True)
        if ck_name not in checks:
            batch_op.create_check_constraint(
                ck_name, "storage_provider IN ('none','legacy_local','supabase','google_drive')"
            )

    # Backfill existing rows safely without deleting any legacy metadata.
    op.execute(
        f"UPDATE {table} SET storage_provider = 'supabase' "
        f"WHERE object_path IS NOT NULL AND storage_provider = 'none'"
    )
    op.execute(
        f"UPDATE {table} SET storage_provider = 'legacy_local' "
        f"WHERE {legacy_col} IS NOT NULL AND object_path IS NULL AND storage_provider = 'none'"
    )


def _drop_drive_media_columns(table: str, ck_name: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns(table)}
    indexes = {i["name"] for i in inspector.get_indexes(table) if i.get("name")}
    try:
        checks = {c["name"] for c in inspector.get_check_constraints(table) if c.get("name")}
    except NotImplementedError:
        checks = set()
    idx_name = f"ix_{table}_drive_file_id"

    with op.batch_alter_table(table) as batch_op:
        if ck_name in checks:
            batch_op.drop_constraint(ck_name, type_="check")
        if idx_name in indexes:
            batch_op.drop_index(idx_name)
        if "drive_file_id" in cols:
            batch_op.drop_column("drive_file_id")
        if "storage_provider" in cols:
            batch_op.drop_column("storage_provider")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "trip_drive_connections" not in existing_tables:
        op.create_table(
            "trip_drive_connections",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
            sa.Column("organizer_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("google_email", sa.String(255), nullable=True),
            sa.Column("encrypted_refresh_token", sa.Text(), nullable=True),
            sa.Column("root_folder_id", sa.String(128), nullable=True),
            sa.Column("trip_folder_id", sa.String(128), nullable=True),
            sa.Column("memories_folder_id", sa.String(128), nullable=True),
            sa.Column("tickets_folder_id", sa.String(128), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="connected"),
            sa.Column("last_error", sa.String(255), nullable=True),
            sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("status IN ('connected','disconnected','error')", name="ck_tdc_status"),
        )
        op.create_index("ix_trip_drive_connections_trip_id", "trip_drive_connections", ["trip_id"], unique=True)
        op.create_index(
            "ix_trip_drive_connections_organizer_id", "trip_drive_connections", ["organizer_id"], unique=False
        )

    if "drive_oauth_nonces" not in existing_tables:
        op.create_table(
            "drive_oauth_nonces",
            sa.Column("nonce", sa.String(64), primary_key=True),
            sa.Column("trip_id", sa.String(36), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
            sa.Column("organizer_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_drive_oauth_nonces_trip_id", "drive_oauth_nonces", ["trip_id"], unique=False)

    _add_drive_media_columns("trip_memories", "photo_filename", "ck_trip_memories_storage_provider")
    _add_drive_media_columns("trip_tickets", "file_filename", "ck_trip_tickets_storage_provider")


def downgrade() -> None:
    _drop_drive_media_columns("trip_tickets", "ck_trip_tickets_storage_provider")
    _drop_drive_media_columns("trip_memories", "ck_trip_memories_storage_provider")

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "drive_oauth_nonces" in existing_tables:
        op.drop_index("ix_drive_oauth_nonces_trip_id", table_name="drive_oauth_nonces")
        op.drop_table("drive_oauth_nonces")

    if "trip_drive_connections" in existing_tables:
        op.drop_index("ix_trip_drive_connections_organizer_id", table_name="trip_drive_connections")
        op.drop_index("ix_trip_drive_connections_trip_id", table_name="trip_drive_connections")
        op.drop_table("trip_drive_connections")
