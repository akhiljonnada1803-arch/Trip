import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    profile_picture_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reset_token: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    reset_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Trip(Base):
    __tablename__ = "trips"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planning','active','completed','cancelled')",
            name="ck_trips_status",
        ),
        CheckConstraint("budget_paise IS NULL OR budget_paise > 0", name="ck_trips_budget_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    destination: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    organizer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    budget_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="planning", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    members: Mapped[list["TripMember"]] = relationship(back_populates="trip", cascade="all, delete-orphan")


class TripMember(Base):
    __tablename__ = "trip_members"
    __table_args__ = (
        UniqueConstraint("trip_id", "user_id", name="uq_trip_members_trip_user"),
        CheckConstraint("role IN ('organizer','member')", name="ck_trip_members_role"),
        CheckConstraint("status IN ('active','removed')", name="ck_trip_members_status"),
        CheckConstraint(
            "personal_budget_paise IS NULL OR personal_budget_paise > 0",
            name="ck_trip_members_personal_budget_positive",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), default="member", nullable=False)
    personal_budget_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    trip: Mapped[Trip] = relationship(back_populates="members")
    user: Mapped[User] = relationship()


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','accepted','expired','revoked')",
            name="ck_invitations_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    invited_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Commitment(Base):
    __tablename__ = "commitments"
    __table_args__ = (
        CheckConstraint("expected_amount_paise > 0", name="ck_commitments_positive_amount"),
        CheckConstraint(
            "status IN ('planned','partially_funded','fully_funded','cancelled','fulfilled')",
            name="ck_commitments_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    expected_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    expected_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="planned", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    participants: Mapped[list["CommitmentParticipant"]] = relationship(
        back_populates="commitment", cascade="all, delete-orphan"
    )
    contributions: Mapped[list["Contribution"]] = relationship(back_populates="commitment")


class CommitmentParticipant(Base):
    __tablename__ = "commitment_participants"
    __table_args__ = (
        UniqueConstraint("commitment_id", "user_id", name="uq_commitment_participant"),
        CheckConstraint("expected_share_paise >= 0", name="ck_cp_expected_nonneg"),
        CheckConstraint("required_advance_paise >= 0", name="ck_cp_advance_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    commitment_id: Mapped[str] = mapped_column(
        ForeignKey("commitments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    expected_share_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    required_advance_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    commitment: Mapped[Commitment] = relationship(back_populates="participants")
    user: Mapped[User] = relationship()


class Contribution(Base):
    __tablename__ = "contributions"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_contributions_positive_amount"),
        CheckConstraint("status IN ('recorded','confirmed','refunded')", name="ck_contributions_status"),
        CheckConstraint("advance_type IN ('common_fund','direct_provider')", name="ck_contributions_advance_type"),
        CheckConstraint("reconciled_paise >= 0", name="ck_contributions_reconciled_nonneg"),
        CheckConstraint("refunded_paise >= 0", name="ck_contributions_refunded_nonneg"),
        CheckConstraint(
            "reconciliation_status IN ('unreconciled','partially_reconciled','reconciled','refunded')",
            name="ck_contributions_recon_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    commitment_id: Mapped[str | None] = mapped_column(
        ForeignKey("commitments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    contributor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    receiver_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    advance_type: Mapped[str] = mapped_column(String(24), default="common_fund", nullable=False)
    provider_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    reconciled_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    refunded_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reconciliation_status: Mapped[str] = mapped_column(String(24), default="unreconciled", nullable=False)
    contribution_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="recorded", nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True, index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    commitment: Mapped[Commitment | None] = relationship(back_populates="contributions")
    contributor: Mapped[User] = relationship(foreign_keys=[contributor_id])


class TripFund(Base):
    __tablename__ = "trip_funds"
    __table_args__ = (
        CheckConstraint("status IN ('active','closed')", name="ck_trip_funds_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), default="Trip Common Fund", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    manager_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    transactions: Mapped[list["FundTransaction"]] = relationship(
        back_populates="fund", cascade="all, delete-orphan"
    )


class FundTransaction(Base):
    __tablename__ = "fund_transactions"
    __table_args__ = (
        CheckConstraint("tx_type IN ('contribution','provider_payment','refund')", name="ck_ft_type"),
        CheckConstraint("amount_paise > 0", name="ck_ft_positive_amount"),
        CheckConstraint("reconciled_paise >= 0", name="ck_ft_reconciled_nonneg"),
        CheckConstraint("refunded_paise >= 0", name="ck_ft_refunded_nonneg"),
        CheckConstraint(
            "reconciliation_status IN ('not_applicable','unreconciled','partially_reconciled','reconciled','refunded')",
            name="ck_ft_recon_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    fund_id: Mapped[str] = mapped_column(
        ForeignKey("trip_funds.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    tx_type: Mapped[str] = mapped_column(String(24), nullable=False)
    member_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    reconciled_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    refunded_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reconciliation_status: Mapped[str] = mapped_column(String(24), default="not_applicable", nullable=False)
    provider_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    related_tx_id: Mapped[str | None] = mapped_column(ForeignKey("fund_transactions.id"), nullable=True)
    tx_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True, index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    fund: Mapped[TripFund] = relationship(back_populates="transactions")


class AdvanceAllocation(Base):
    __tablename__ = "advance_allocations"
    __table_args__ = (
        CheckConstraint("source_type IN ('common_fund','direct_provider')", name="ck_aa_source_type"),
        CheckConstraint("amount_paise > 0", name="ck_aa_positive_amount"),
        CheckConstraint(
            "(source_type = 'common_fund' AND fund_transaction_id IS NOT NULL AND contribution_id IS NULL) "
            "OR (source_type = 'direct_provider' AND contribution_id IS NOT NULL AND fund_transaction_id IS NULL)",
            name="ck_aa_source_xor",
        ),
        UniqueConstraint("expense_id", "fund_transaction_id", name="uq_aa_expense_fund_tx"),
        UniqueConstraint("expense_id", "contribution_id", name="uq_aa_expense_contribution"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    expense_id: Mapped[str] = mapped_column(
        ForeignKey("expenses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    fund_transaction_id: Mapped[str | None] = mapped_column(
        ForeignKey("fund_transactions.id"), nullable=True, index=True
    )
    contribution_id: Mapped[str | None] = mapped_column(
        ForeignKey("contributions.id"), nullable=True, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    # Exact JSON {user_id: paise} pro-rata member credit snapshot computed at allocation time.
    member_credit_breakdown_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True, index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        CheckConstraint("total_amount_paise > 0", name="ck_expenses_positive_amount"),
        CheckConstraint(
            "category IN ('accommodation','food','transportation','tickets','activities','shopping','other')",
            name="ck_expenses_category",
        ),
        CheckConstraint("split_method IN ('equal','exact','percentage')", name="ck_expenses_split_method"),
        CheckConstraint("status IN ('posted','voided')", name="ck_expenses_status"),
        CheckConstraint("scope IN ('personal','shared')", name="ck_expenses_scope"),
        CheckConstraint("funding_source IN ('direct','common_fund','mixed')", name="ck_expenses_funding_source"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    scope: Mapped[str] = mapped_column(String(16), default="shared", nullable=False, index=True)
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    funding_source: Mapped[str] = mapped_column(String(20), default="direct", nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    total_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    split_method: Mapped[str] = mapped_column(String(20), nullable=False)
    is_refund: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    refund_of_expense_id: Mapped[str | None] = mapped_column(ForeignKey("expenses.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="posted", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True, index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    payers: Mapped[list["ExpensePayer"]] = relationship(back_populates="expense", cascade="all, delete-orphan")
    shares: Mapped[list["ExpenseShare"]] = relationship(back_populates="expense", cascade="all, delete-orphan")
    advance_allocations: Mapped[list["AdvanceAllocation"]] = relationship(cascade="all, delete-orphan")


class ExpensePayer(Base):
    __tablename__ = "expense_payers"
    __table_args__ = (
        UniqueConstraint("expense_id", "user_id", name="uq_expense_payer"),
        CheckConstraint("amount_paise > 0", name="ck_expense_payers_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    expense_id: Mapped[str] = mapped_column(ForeignKey("expenses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)

    expense: Mapped[Expense] = relationship(back_populates="payers")


class ExpenseShare(Base):
    __tablename__ = "expense_shares"
    __table_args__ = (
        UniqueConstraint("expense_id", "user_id", name="uq_expense_share"),
        CheckConstraint("share_paise >= 0", name="ck_expense_shares_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    expense_id: Mapped[str] = mapped_column(ForeignKey("expenses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    share_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    percentage_bps: Mapped[int | None] = mapped_column(Integer, nullable=True)

    expense: Mapped[Expense] = relationship(back_populates="shares")


class Settlement(Base):
    __tablename__ = "settlements"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_settlements_positive_amount"),
        CheckConstraint("from_user_id <> to_user_id", name="ck_settlements_distinct_users"),
        CheckConstraint("status IN ('recorded','confirmed','rejected')", name="ck_settlements_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    from_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    to_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="recorded", nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True, index=True)
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    confirmations: Mapped[list["SettlementConfirmation"]] = relationship(
        back_populates="settlement", cascade="all, delete-orphan"
    )


class SettlementConfirmation(Base):
    __tablename__ = "settlement_confirmations"
    __table_args__ = (
        CheckConstraint("decision IN ('confirmed','rejected')", name="ck_sc_decision"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    settlement_id: Mapped[str] = mapped_column(
        ForeignKey("settlements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    confirmed_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    settlement: Mapped[Settlement] = relationship(back_populates="confirmations")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    previous_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class TripMemory(Base):
    __tablename__ = "trip_memories"
    __table_args__ = (
        CheckConstraint(
            "storage_provider IN ('none','legacy_local','supabase','google_drive')",
            name="ck_trip_memories_storage_provider",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    stop_id: Mapped[str | None] = mapped_column(ForeignKey("trip_stops.id", ondelete="SET NULL"), nullable=True, index=True)
    caption: Mapped[str] = mapped_column(Text, nullable=False)
    place: Mapped[str | None] = mapped_column(String(140), nullable=True)
    memory_date: Mapped[date] = mapped_column(Date, nullable=False)
    photo_filename: Mapped[str | None] = mapped_column(String(120), nullable=True)
    object_path: Mapped[str | None] = mapped_column(String(300), nullable=True, unique=True)
    storage_provider: Mapped[str] = mapped_column(String(20), default="none", nullable=False)
    drive_file_id: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True, index=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    storage_status: Mapped[str] = mapped_column(String(20), default="none", nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class TripTicket(Base):
    __tablename__ = "trip_tickets"
    __table_args__ = (
        CheckConstraint(
            "ticket_type IN ('train','bus','flight','stay','entry','other')",
            name="ck_trip_tickets_type",
        ),
        CheckConstraint(
            "storage_provider IN ('none','legacy_local','supabase','google_drive')",
            name="ck_trip_tickets_storage_provider",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    added_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    ticket_type: Mapped[str] = mapped_column(String(20), default="train", nullable=False)
    provider: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pnr_or_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    travel_date: Mapped[date] = mapped_column(Date, nullable=False)
    travel_time: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_filename: Mapped[str | None] = mapped_column(String(120), nullable=True)
    object_path: Mapped[str | None] = mapped_column(String(300), nullable=True, unique=True)
    storage_provider: Mapped[str] = mapped_column(String(20), default="none", nullable=False)
    drive_file_id: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True, index=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    storage_status: Mapped[str] = mapped_column(String(20), default="none", nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class TripDriveConnection(Base):
    __tablename__ = "trip_drive_connections"
    __table_args__ = (
        CheckConstraint("status IN ('connected','disconnected','error')", name="ck_tdc_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    organizer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    google_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    root_folder_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    trip_folder_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    memories_folder_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tickets_folder_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="connected", nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class DriveOAuthNonce(Base):
    """Single-use persisted nonce preventing OAuth callback replay across serverless instances."""

    __tablename__ = "drive_oauth_nonces"

    nonce: Mapped[str] = mapped_column(String(64), primary_key=True)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    organizer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class TripStop(Base):
    __tablename__ = "trip_stops"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    added_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    stop_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_covered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    covered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_time: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
