from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


TripStatus = Literal["planning", "active", "completed", "cancelled"]
ExpenseCategory = Literal[
    "accommodation", "food", "transportation", "tickets", "activities", "shopping", "other"
]
SplitMethod = Literal["equal", "exact", "percentage"]
ExpenseScope = Literal["personal", "shared"]
FundingSource = Literal["direct", "common_fund", "mixed"]
AdvanceType = Literal["common_fund", "direct_provider"]
CommitmentStatus = Literal["planned", "partially_funded", "fully_funded", "cancelled", "fulfilled"]


# --- Auth & Users ---

class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=32)


class LoginRequest(BaseModel):
    email: str
    password: str


class RecoverRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    email: str
    reset_token: str
    new_password: str = Field(min_length=8, max_length=128)


class UserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    profile_picture_url: str | None = Field(default=None, max_length=500)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    full_name: str
    email: str
    phone: str | None = None
    profile_picture_url: str | None = None
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Trips ---

class TripCreateRequest(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=140)
    destination: str = Field(min_length=1, max_length=140)
    description: str | None = None
    start_date: date
    end_date: date
    currency: str = Field(default="INR", min_length=3, max_length=3)
    budget_paise: int | None = Field(default=None, gt=0)


class TripUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=140)
    destination: str | None = Field(default=None, min_length=1, max_length=140)
    description: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    budget_paise: int | None = Field(default=None, ge=0)  # 0 clears budget to None


class PersonalBudgetRequest(BaseModel):
    personal_budget_paise: int | None = Field(default=None, ge=0)  # 0 or None clears


class TripStatusRequest(BaseModel):
    status: TripStatus
    reason: str | None = None


class TripMemberOut(BaseModel):
    id: str
    trip_id: str
    user_id: str
    full_name: str
    email: str
    role: str
    personal_budget_paise: int | None = None
    status: str
    joined_at: datetime
    removed_at: datetime | None = None


class TripOut(BaseModel):
    id: str
    name: str
    destination: str
    description: str | None = None
    start_date: date
    end_date: date
    organizer_id: str
    currency: str
    budget_paise: int | None = None
    my_personal_budget_paise: int | None = None
    status: str
    version: int
    member_count: int = 0
    role: str | None = None
    created_at: datetime
    updated_at: datetime


# --- Invitations ---

class InvitationCreateRequest(BaseModel):
    email: str | None = None
    expire_hours: int = Field(default=72, ge=1, le=720)


class InvitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    trip_id: str
    token: str
    invited_by: str
    email: str | None = None
    status: str
    expires_at: datetime
    accepted_by: str | None = None
    created_at: datetime


class InvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=4, max_length=64)


# --- Commitments & Contributions ---

class CommitmentParticipantInput(BaseModel):
    user_id: str
    expected_share_paise: int = Field(ge=0)
    required_advance_paise: int = Field(default=0, ge=0)


class CommitmentCreateRequest(BaseModel):
    id: str | None = None
    description: str = Field(min_length=1, max_length=255)
    expected_date: date
    currency: str = Field(default="INR", min_length=3, max_length=3)
    participants: list[CommitmentParticipantInput] = Field(min_length=1)


class CommitmentStatusRequest(BaseModel):
    status: CommitmentStatus
    reason: str | None = None


class CommitmentParticipantOut(BaseModel):
    user_id: str
    full_name: str
    expected_share_paise: int
    required_advance_paise: int
    contributed_paise: int


class CommitmentOut(BaseModel):
    id: str
    trip_id: str
    description: str
    expected_amount_paise: int
    total_required_advance_paise: int
    total_contributed_paise: int
    currency: str
    expected_date: date
    status: str
    created_by: str
    participants: list[CommitmentParticipantOut]
    created_at: datetime
    updated_at: datetime


class ContributionCreateRequest(BaseModel):
    id: str | None = None
    commitment_id: str | None = None
    contributor_id: str
    receiver_id: str | None = None
    amount_paise: int = Field(gt=0)
    advance_type: AdvanceType = "common_fund"
    provider_name: str | None = Field(default=None, max_length=160)
    contribution_date: date
    payment_reference: str | None = Field(default=None, max_length=120)
    idempotency_key: str | None = Field(default=None, max_length=100)


class ContributionOut(BaseModel):
    id: str
    trip_id: str
    commitment_id: str | None = None
    contributor_id: str
    contributor_name: str
    receiver_id: str | None = None
    amount_paise: int
    advance_type: str = "common_fund"
    provider_name: str | None = None
    reconciled_paise: int = 0
    refunded_paise: int = 0
    reconciliation_status: str = "unreconciled"
    contribution_date: date
    payment_reference: str | None = None
    status: str
    created_by: str
    created_at: datetime


class ContributionRefundRequest(BaseModel):
    amount_paise: int = Field(gt=0)
    reason: str | None = Field(default=None, max_length=500)


# --- Trip Funds & Ledger ---

class TripFundCreateRequest(BaseModel):
    name: str = Field(default="Trip Common Fund", min_length=1, max_length=120)
    currency: str = Field(default="INR", min_length=3, max_length=3)


class FundContributionRequest(BaseModel):
    id: str | None = None
    member_id: str
    amount_paise: int = Field(gt=0)
    tx_date: date
    payment_reference: str | None = Field(default=None, max_length=120)
    note: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=100)


class FundProviderPaymentRequest(BaseModel):
    id: str | None = None
    provider_name: str = Field(min_length=1, max_length=160)
    amount_paise: int = Field(gt=0)
    tx_date: date
    payment_reference: str | None = Field(default=None, max_length=120)
    note: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=100)


class FundRefundRequest(BaseModel):
    id: str | None = None
    related_tx_id: str | None = None
    provider_name: str | None = Field(default=None, max_length=160)
    amount_paise: int = Field(gt=0)
    tx_date: date
    payment_reference: str | None = Field(default=None, max_length=120)
    note: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=100)


class FundTransactionOut(BaseModel):
    id: str
    fund_id: str
    trip_id: str
    tx_type: str
    member_id: str | None = None
    member_name: str | None = None
    amount_paise: int
    reconciled_paise: int
    refunded_paise: int
    unreconciled_paise: int
    reconciliation_status: str
    provider_name: str | None = None
    related_tx_id: str | None = None
    tx_date: date
    payment_reference: str | None = None
    note: str | None = None
    created_by: str
    created_at: datetime


class TripFundMemberSummaryOut(BaseModel):
    user_id: str
    full_name: str
    contributed_paise: int
    applied_paise: int
    unspent_paise: int


class TripFundOverviewOut(BaseModel):
    id: str
    trip_id: str
    name: str
    currency: str
    manager_id: str
    status: str
    total_contributions_paise: int
    total_provider_payments_paise: int
    total_refunds_paise: int
    current_balance_paise: int
    total_applied_to_expenses_paise: int
    total_unreconciled_payments_paise: int
    member_summaries: list[TripFundMemberSummaryOut]
    transactions: list[FundTransactionOut]


class AdvanceAllocationInput(BaseModel):
    source_type: AdvanceType
    fund_transaction_id: str | None = None
    contribution_id: str | None = None
    amount_paise: int = Field(gt=0)
    idempotency_key: str | None = Field(default=None, max_length=100)


class AdvanceAllocationOut(BaseModel):
    id: str
    expense_id: str
    source_type: str
    fund_transaction_id: str | None = None
    contribution_id: str | None = None
    amount_paise: int
    member_credit_breakdown: dict[str, int] = Field(default_factory=dict)
    created_at: datetime


class ReconcileExpenseRequest(BaseModel):
    allocations: list[AdvanceAllocationInput] = Field(min_length=1)


# --- Expenses ---

class ExpensePayerInput(BaseModel):
    user_id: str
    amount_paise: int = Field(gt=0)


class ExpenseShareInput(BaseModel):
    user_id: str
    share_paise: int | None = Field(default=None, ge=0)
    percentage_bps: int | None = Field(default=None, ge=0, le=10_000)


class ExpenseCreateRequest(BaseModel):
    id: str | None = None  # client-generated UUID for offline creation
    scope: ExpenseScope = "shared"
    owner_id: str | None = None
    title: str = Field(min_length=1, max_length=160)
    description: str | None = None
    category: ExpenseCategory
    total_amount_paise: int = Field(gt=0)
    expense_date: date
    split_method: SplitMethod = "equal"
    payers: list[ExpensePayerInput] = Field(default_factory=list)
    advance_allocations: list[AdvanceAllocationInput] = Field(default_factory=list)
    participant_ids: list[str] = Field(default_factory=list)
    shares: list[ExpenseShareInput] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class ExpenseUpdateRequest(BaseModel):
    expected_version: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=500)
    title: str = Field(min_length=1, max_length=160)
    description: str | None = None
    category: ExpenseCategory
    total_amount_paise: int = Field(gt=0)
    expense_date: date
    split_method: SplitMethod
    payers: list[ExpensePayerInput] = Field(default_factory=list)
    participant_ids: list[str] = Field(default_factory=list)
    shares: list[ExpenseShareInput] = Field(default_factory=list)


class ExpenseConvertScopeRequest(BaseModel):
    expected_version: int = Field(ge=1)
    target_scope: ExpenseScope
    owner_id: str | None = None
    reason: str | None = Field(default=None, max_length=500)
    split_method: SplitMethod = "equal"
    payers: list[ExpensePayerInput] = Field(default_factory=list)
    participant_ids: list[str] = Field(default_factory=list)
    shares: list[ExpenseShareInput] = Field(default_factory=list)


class ExpenseVoidRequest(BaseModel):
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)


class ExpenseRefundRequest(BaseModel):
    id: str | None = None
    total_amount_paise: int = Field(gt=0)
    expense_date: date
    title: str | None = Field(default=None, max_length=160)
    reason: str | None = Field(default=None, max_length=500)
    split_method: SplitMethod = "equal"
    payers: list[ExpensePayerInput] = Field(min_length=1)
    participant_ids: list[str] = Field(default_factory=list)
    shares: list[ExpenseShareInput] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=100)


class ExpensePayerOut(BaseModel):
    user_id: str
    full_name: str
    amount_paise: int


class ExpenseShareOut(BaseModel):
    user_id: str
    full_name: str
    share_paise: int
    percentage_bps: int | None = None


class ExpenseOut(BaseModel):
    id: str
    trip_id: str
    scope: str = "shared"
    owner_id: str | None = None
    funding_source: str = "direct"
    title: str
    description: str | None = None
    category: str
    total_amount_paise: int
    expense_date: date
    split_method: str
    is_refund: bool
    refund_of_expense_id: str | None = None
    status: str
    version: int
    payers: list[ExpensePayerOut]
    shares: list[ExpenseShareOut]
    advance_allocations: list[AdvanceAllocationOut] = Field(default_factory=list)
    created_by: str
    updated_by: str
    created_at: datetime
    updated_at: datetime


# --- Balances & Settlements ---

class MemberBalanceOut(BaseModel):
    user_id: str
    full_name: str
    member_status: str
    paid_paise: int
    share_paise: int
    applied_fund_contributions_paise: int = 0
    repayments_received_paise: int
    repayments_sent_paise: int
    net_balance_paise: int


class SuggestedSettlementOut(BaseModel):
    from_user_id: str
    from_user_name: str
    to_user_id: str
    to_user_name: str
    amount_paise: int


class SettlementCreateRequest(BaseModel):
    id: str | None = None
    from_user_id: str
    to_user_id: str
    amount_paise: int = Field(gt=0)
    payment_reference: str | None = Field(default=None, max_length=120)
    note: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=100)


class SettlementConfirmRequest(BaseModel):
    decision: Literal["confirmed", "rejected"]
    note: str | None = None


class SettlementOut(BaseModel):
    id: str
    trip_id: str
    from_user_id: str
    from_user_name: str
    to_user_id: str
    to_user_name: str
    amount_paise: int
    payment_reference: str | None = None
    note: str | None = None
    status: str
    recorded_by: str
    created_at: datetime
    updated_at: datetime


class BalancesResponse(BaseModel):
    trip_id: str
    currency: str
    balances: list[MemberBalanceOut]
    suggested_settlements: list[SuggestedSettlementOut]
    total_net_paise: int


# --- Audit & Reports ---

class AuditLogOut(BaseModel):
    id: str
    trip_id: str
    entity_type: str
    entity_id: str
    action: str
    actor_id: str
    actor_name: str
    reason: str | None = None
    previous_value: str | None = None
    new_value: str | None = None
    created_at: datetime


class DashboardOut(BaseModel):
    trip: TripOut
    participant_count: int
    total_actual_expenses_paise: int
    budget_paise: int | None = None
    budget_remaining_paise: int | None = None
    total_contributions_paise: int
    balances: list[MemberBalanceOut]
    suggested_settlements: list[SuggestedSettlementOut]
    pending_settlements_count: int
    recent_activity: list[AuditLogOut]


class IndividualReportOut(BaseModel):
    trip_id: str
    user_id: str
    full_name: str
    currency: str
    total_paid_paise: int
    total_share_paise: int
    personal_spending_paise: int = 0
    personal_budget_paise: int | None = None
    personal_budget_remaining_paise: int | None = None
    shared_share_paise: int = 0
    applied_fund_contributions_paise: int = 0
    unspent_fund_contributions_paise: int = 0
    unreconciled_direct_advances_paise: int = 0
    total_contributions_paise: int
    net_balance_paise: int
    outstanding_amount_paise: int
    receivable_amount_paise: int
    settlement_history: list[SettlementOut]


class GroupReportOut(BaseModel):
    trip_id: str
    currency: str
    total_actual_spending_paise: int
    budget_paise: int | None = None
    budget_remaining_paise: int | None = None
    total_contributions_paise: int
    common_fund_balance_paise: int = 0
    common_fund_contributions_paise: int = 0
    common_fund_applied_paise: int = 0
    unreconciled_direct_advances_paise: int = 0
    category_spending_paise: dict[str, int]
    member_contributions_paise: dict[str, int]
    member_shares_paise: dict[str, int]
    balances: list[MemberBalanceOut]
    confirmed_settlements_paise: int
    pending_settlements_paise: int


# --- Google Drive OAuth ---

class DriveConnectUrlOut(BaseModel):
    auth_url: str
    expires_at: datetime


class DriveConnectionStatusOut(BaseModel):
    trip_id: str
    connected: bool
    status: str
    google_email: str | None = None
    organizer_id: str | None = None
    connected_at: datetime | None = None
    updated_at: datetime | None = None


# --- Media Signed URLs / Resumable Upload Sessions ---

class MediaUploadUrlRequest(BaseModel):
    filename: str | None = Field(default=None, max_length=255)
    mime_type: str = Field(min_length=3, max_length=80)
    file_size_bytes: int = Field(gt=0)
    entity_id: str | None = Field(default=None, max_length=36)


class MediaUploadUrlOut(BaseModel):
    entity_id: str
    object_path: str
    upload_url: str
    storage_provider: str = "google_drive"
    mime_type: str
    file_size_bytes: int
    expires_at: datetime


class MediaDownloadUrlOut(BaseModel):
    id: str
    download_url: str
    mime_type: str | None = None
    expires_at: datetime


# --- Trip Memories ---

class TripMemoryCreateRequest(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    caption: str = Field(min_length=1, max_length=1000)
    place: str | None = Field(default=None, max_length=140)
    stop_id: str | None = None
    memory_date: date
    # Google Drive upload metadata (preferred)
    drive_file_id: str | None = Field(default=None, max_length=128)
    # Legacy cloud upload metadata (backward compatible)
    object_path: str | None = Field(default=None, max_length=300)
    file_size_bytes: int | None = Field(default=None, gt=0)
    original_filename: str | None = Field(default=None, max_length=255)
    # Legacy dev-only inline base64 (rejected in production)
    photo_base64: str | None = None
    mime_type: str | None = Field(default="image/jpeg", max_length=60)


class TripMemoryOut(BaseModel):
    id: str
    trip_id: str
    author_id: str
    author_name: str
    stop_id: str | None = None
    stop_title: str | None = None
    caption: str
    place: str | None = None
    memory_date: date
    storage_provider: str = "none"
    drive_file_id: str | None = None
    object_path: str | None = None
    file_size_bytes: int | None = None
    original_filename: str | None = None
    storage_status: str = "none"
    download_url: str | None = None
    download_url_expires_at: datetime | None = None
    photo_base64: str | None = None
    mime_type: str | None = None
    created_at: datetime


# --- Trip Tickets ---

TicketType = Literal["train", "bus", "flight", "stay", "entry", "other"]


class TripTicketCreateRequest(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    title: str = Field(min_length=1, max_length=160)
    ticket_type: TicketType = "train"
    provider: str | None = Field(default=None, max_length=120)
    pnr_or_ref: str | None = Field(default=None, max_length=80)
    travel_date: date
    travel_time: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=500)
    # Google Drive upload metadata (preferred)
    drive_file_id: str | None = Field(default=None, max_length=128)
    # Legacy cloud upload metadata (backward compatible)
    object_path: str | None = Field(default=None, max_length=300)
    file_size_bytes: int | None = Field(default=None, gt=0)
    original_filename: str | None = Field(default=None, max_length=255)
    # Legacy dev-only inline base64 (rejected in production)
    attachment_base64: str | None = None
    mime_type: str | None = Field(default="image/jpeg", max_length=60)


class TripTicketOut(BaseModel):
    id: str
    trip_id: str
    added_by: str
    added_by_name: str
    title: str
    ticket_type: str
    provider: str | None = None
    pnr_or_ref: str | None = None
    travel_date: date
    travel_time: str | None = None
    notes: str | None = None
    storage_provider: str = "none"
    drive_file_id: str | None = None
    object_path: str | None = None
    file_size_bytes: int | None = None
    original_filename: str | None = None
    storage_status: str = "none"
    download_url: str | None = None
    download_url_expires_at: datetime | None = None
    attachment_base64: str | None = None
    mime_type: str | None = None
    created_at: datetime


# --- Trip Plan Stops ---

class TripStopCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    scheduled_time: str | None = Field(default=None, max_length=40)


class TripStopUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    is_covered: bool | None = None
    scheduled_time: str | None = Field(default=None, max_length=40)


class TripStopOut(BaseModel):
    id: str
    trip_id: str
    added_by: str
    title: str
    stop_order: int
    is_covered: bool
    covered_at: datetime | None = None
    scheduled_time: str | None = None
    created_at: datetime
