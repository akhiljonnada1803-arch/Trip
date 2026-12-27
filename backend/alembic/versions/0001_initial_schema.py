"""Initial TripLedger MVP schema (all 13 PRD entities).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-27
"""
from alembic import op

from app import models  # noqa: F401
from app.db import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
