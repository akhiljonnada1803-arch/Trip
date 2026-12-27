"""Link trip_memories to trip_stops for stop-wise photo uploads.

Revision ID: 0007_memory_stop_id
Revises: 0006_trip_stops
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_memory_stop_id"
down_revision = "0006_trip_stops"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("trip_memories")}
    indexes = {idx["name"] for idx in inspector.get_indexes("trip_memories")}
    fks = inspector.get_foreign_keys("trip_memories")
    has_stop_fk = any("stop_id" in (fk.get("constrained_columns") or []) for fk in fks)

    with op.batch_alter_table("trip_memories") as batch_op:
        if "stop_id" not in cols:
            batch_op.add_column(sa.Column("stop_id", sa.String(36), nullable=True))
        if "ix_trip_memories_stop_id" not in indexes:
            batch_op.create_index("ix_trip_memories_stop_id", ["stop_id"])
        if not has_stop_fk:
            batch_op.create_foreign_key(
                "fk_trip_memories_stop_id", "trip_stops", ["stop_id"], ["id"], ondelete="SET NULL"
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("trip_memories")}
    indexes = {idx["name"] for idx in inspector.get_indexes("trip_memories")}
    fks = inspector.get_foreign_keys("trip_memories")
    stop_fk_names = [
        fk["name"] for fk in fks if "stop_id" in (fk.get("constrained_columns") or []) and fk.get("name")
    ]

    # When 0001 created trip_memories via Base.metadata.create_all(), SQLite stores an unnamed FK.
    # Passing recreate="always" lets SQLite drop the column cleanly without requiring a named FK constraint.
    if bind.dialect.name == "sqlite" and not stop_fk_names and "stop_id" in cols:
        with op.batch_alter_table("trip_memories", recreate="always") as batch_op:
            if "ix_trip_memories_stop_id" in indexes:
                batch_op.drop_index("ix_trip_memories_stop_id")
            batch_op.drop_column("stop_id")
        return

    with op.batch_alter_table("trip_memories") as batch_op:
        for fk_name in stop_fk_names:
            batch_op.drop_constraint(fk_name, type_="foreignkey")
        if "ix_trip_memories_stop_id" in indexes:
            batch_op.drop_index("ix_trip_memories_stop_id")
        if "stop_id" in cols:
            batch_op.drop_column("stop_id")
