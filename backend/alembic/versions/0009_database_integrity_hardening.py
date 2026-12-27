"""Harden missing indexes, expenses.owner_id FK, and CHECK constraints from 0002-0003.

Revision ID: 0009_database_integrity_hardening
Revises: 0008_cloud_media_metadata
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_database_integrity_hardening"
down_revision = "0008_cloud_media_metadata"
branch_labels = None
depends_on = None

# (table, index_name, columns, unique)
_INDEXES = (
    ("advance_allocations", "ix_advance_allocations_contribution_id", ["contribution_id"], False),
    ("advance_allocations", "ix_advance_allocations_fund_transaction_id", ["fund_transaction_id"], False),
    ("advance_allocations", "ix_advance_allocations_idempotency_key", ["idempotency_key"], True),
    ("expenses", "ix_expenses_owner_id", ["owner_id"], False),
    ("expenses", "ix_expenses_scope", ["scope"], False),
    ("fund_transactions", "ix_fund_transactions_idempotency_key", ["idempotency_key"], True),
)

# (table, constraint_name, sql_expression)
_CHECK_CONSTRAINTS = (
    ("expenses", "ck_expenses_scope", "scope IN ('personal','shared')"),
    ("expenses", "ck_expenses_funding_source", "funding_source IN ('direct','common_fund','mixed')"),
    ("contributions", "ck_contributions_advance_type", "advance_type IN ('common_fund','direct_provider')"),
    ("contributions", "ck_contributions_reconciled_nonneg", "reconciled_paise >= 0"),
    ("contributions", "ck_contributions_refunded_nonneg", "refunded_paise >= 0"),
    (
        "contributions",
        "ck_contributions_recon_status",
        "reconciliation_status IN ('unreconciled','partially_reconciled','reconciled','refunded')",
    ),
    ("trips", "ck_trips_budget_positive", "budget_paise IS NULL OR budget_paise > 0"),
    (
        "trip_members",
        "ck_trip_members_personal_budget_positive",
        "personal_budget_paise IS NULL OR personal_budget_paise > 0",
    ),
)

_OWNER_FK_NAME = "fk_expenses_owner_id_users"


def _existing_check_names(inspector: sa.Inspector, table: str) -> set[str]:
    try:
        return {c["name"] for c in inspector.get_check_constraints(table) if c.get("name")}
    except NotImplementedError:
        return set()


def _has_equivalent_unique(inspector: sa.Inspector, table: str, cols: list[str]) -> bool:
    target = tuple(cols)
    for idx in inspector.get_indexes(table):
        if idx.get("unique") and tuple(idx.get("column_names") or ()) == target:
            return True
    try:
        for uq in inspector.get_unique_constraints(table):
            if tuple(uq.get("column_names") or ()) == target:
                return True
    except NotImplementedError:
        pass
    return False


def _has_owner_fk(inspector: sa.Inspector) -> bool:
    for fk in inspector.get_foreign_keys("expenses"):
        if tuple(fk.get("constrained_columns") or ()) == ("owner_id",) and fk.get("referred_table") == "users":
            return True
    return False


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # 1. Fail loudly if orphaned expenses.owner_id values exist (never silently alter/delete financial rows).
    orphaned_owners = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM expenses e "
            "WHERE e.owner_id IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM users u WHERE u.id = e.owner_id)"
        )
    ).scalar_one()
    if orphaned_owners:
        raise RuntimeError(
            f"Cannot add {_OWNER_FK_NAME}: found {orphaned_owners} expenses with orphaned owner_id."
        )

    # 2. Missing indexes (skip duplicates or equivalent single-column UNIQUE constraints).
    for table, idx_name, cols, unique in _INDEXES:
        existing_idx = {i["name"] for i in inspector.get_indexes(table) if i.get("name")}
        if idx_name in existing_idx:
            continue
        if unique and _has_equivalent_unique(inspector, table, cols):
            continue
        op.create_index(idx_name, table, cols, unique=unique)

    # 3. Missing CHECK constraints and expenses.owner_id -> users.id FK, grouped per table.
    checks_by_table: dict[str, list[tuple[str, str]]] = {}
    for table, name, expr in _CHECK_CONSTRAINTS:
        checks_by_table.setdefault(table, []).append((name, expr))

    need_owner_fk = not _has_owner_fk(inspector)
    tables_to_alter = sorted(set(checks_by_table.keys()) | ({"expenses"} if need_owner_fk else set()))

    for table in tables_to_alter:
        existing_checks = _existing_check_names(inspector, table)
        pending_checks = [(n, e) for n, e in checks_by_table.get(table, []) if n not in existing_checks]
        add_fk = table == "expenses" and need_owner_fk
        if not pending_checks and not add_fk:
            continue
        with op.batch_alter_table(table) as batch_op:
            if add_fk:
                batch_op.create_foreign_key(_OWNER_FK_NAME, "users", ["owner_id"], ["id"])
            for name, expr in pending_checks:
                batch_op.create_check_constraint(name, expr)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    checks_by_table: dict[str, list[str]] = {}
    for table, name, _expr in _CHECK_CONSTRAINTS:
        checks_by_table.setdefault(table, []).append(name)

    for table in sorted(checks_by_table.keys()):
        existing_checks = _existing_check_names(inspector, table)
        drop_checks = [n for n in checks_by_table[table] if n in existing_checks]
        drop_fk = (
            table == "expenses"
            and any(fk.get("name") == _OWNER_FK_NAME for fk in inspector.get_foreign_keys("expenses"))
        )
        if not drop_checks and not drop_fk:
            continue
        with op.batch_alter_table(table) as batch_op:
            for name in drop_checks:
                batch_op.drop_constraint(name, type_="check")
            if drop_fk:
                batch_op.drop_constraint(_OWNER_FK_NAME, type_="foreignkey")

    for table, idx_name, _cols, _unique in reversed(_INDEXES):
        existing_idx = {i["name"] for i in inspector.get_indexes(table) if i.get("name")}
        if idx_name in existing_idx:
            op.drop_index(idx_name, table_name=table)
