package com.tripledger.app.data.remote

import com.google.gson.annotations.SerializedName

// --- Auth ---

data class RegisterDto(
    @SerializedName("full_name") val fullName: String,
    val email: String,
    val password: String,
    val phone: String? = null
)

data class LoginDto(val email: String, val password: String)

data class RecoverDto(val email: String)

data class RecoverResponseDto(
    val message: String,
    @SerializedName("reset_token") val resetToken: String? = null
)

data class ResetPasswordDto(
    val email: String,
    @SerializedName("reset_token") val resetToken: String,
    @SerializedName("new_password") val newPassword: String
)

data class UserUpdateDto(
    @SerializedName("full_name") val fullName: String? = null,
    val phone: String? = null
)

data class UserDto(
    val id: String,
    @SerializedName("full_name") val fullName: String,
    val email: String,
    val phone: String? = null,
    @SerializedName("created_at") val createdAt: String
)

data class AuthResponseDto(
    @SerializedName("access_token") val accessToken: String,
    @SerializedName("token_type") val tokenType: String,
    val user: UserDto
)

// --- Trips ---

data class TripCreateDto(
    val name: String,
    val destination: String,
    val description: String? = null,
    @SerializedName("start_date") val startDate: String,
    @SerializedName("end_date") val endDate: String,
    val currency: String = "INR",
    @SerializedName("budget_paise") val budgetPaise: Long? = null
)

data class TripUpdateBudgetDto(
    @SerializedName("budget_paise") val budgetPaise: Long
)

data class TripUpdateDto(
    val name: String? = null,
    val destination: String? = null,
    @SerializedName("start_date") val startDate: String? = null,
    @SerializedName("end_date") val endDate: String? = null,
    @SerializedName("budget_paise") val budgetPaise: Long? = null
)

data class PersonalBudgetDto(
    @SerializedName("personal_budget_paise") val personalBudgetPaise: Long
)

data class TripStatusDto(val status: String, val reason: String? = null)

data class TripDto(
    val id: String,
    val name: String,
    val destination: String,
    val description: String? = null,
    @SerializedName("start_date") val startDate: String,
    @SerializedName("end_date") val endDate: String,
    @SerializedName("organizer_id") val organizerId: String,
    val currency: String,
    @SerializedName("budget_paise") val budgetPaise: Long? = null,
    @SerializedName("my_personal_budget_paise") val myPersonalBudgetPaise: Long? = null,
    val status: String,
    val version: Int,
    @SerializedName("member_count") val memberCount: Int,
    val role: String? = null,
    @SerializedName("created_at") val createdAt: String,
    @SerializedName("updated_at") val updatedAt: String
)

data class TripMemberDto(
    val id: String,
    @SerializedName("trip_id") val tripId: String,
    @SerializedName("user_id") val userId: String,
    @SerializedName("full_name") val fullName: String,
    val email: String,
    val role: String,
    val status: String,
    @SerializedName("joined_at") val joinedAt: String
)

// --- Invitations ---

data class InvitationCreateDto(
    val email: String? = null,
    @SerializedName("expire_hours") val expireHours: Int = 72
)

data class InvitationAcceptDto(val token: String)

data class InvitationDto(
    val id: String,
    @SerializedName("trip_id") val tripId: String,
    val token: String,
    val email: String? = null,
    val status: String,
    @SerializedName("expires_at") val expiresAt: String,
    @SerializedName("created_at") val createdAt: String
)

// --- Commitments & Contributions ---

data class CommitmentParticipantInputDto(
    @SerializedName("user_id") val userId: String,
    @SerializedName("expected_share_paise") val expectedSharePaise: Long,
    @SerializedName("required_advance_paise") val requiredAdvancePaise: Long = 0L
)

data class CommitmentCreateDto(
    val description: String,
    @SerializedName("expected_date") val expectedDate: String,
    val currency: String = "INR",
    val participants: List<CommitmentParticipantInputDto>
)

data class CommitmentStatusDto(val status: String, val reason: String? = null)

data class CommitmentParticipantDto(
    @SerializedName("user_id") val userId: String,
    @SerializedName("full_name") val fullName: String,
    @SerializedName("expected_share_paise") val expectedSharePaise: Long,
    @SerializedName("required_advance_paise") val requiredAdvancePaise: Long,
    @SerializedName("contributed_paise") val contributedPaise: Long
)

data class CommitmentDto(
    val id: String,
    @SerializedName("trip_id") val tripId: String,
    val description: String,
    @SerializedName("expected_amount_paise") val expectedAmountPaise: Long,
    @SerializedName("total_required_advance_paise") val totalRequiredAdvancePaise: Long,
    @SerializedName("total_contributed_paise") val totalContributedPaise: Long,
    val currency: String,
    @SerializedName("expected_date") val expectedDate: String,
    val status: String,
    val participants: List<CommitmentParticipantDto>
)

data class ContributionCreateDto(
    @SerializedName("commitment_id") val commitmentId: String? = null,
    @SerializedName("contributor_id") val contributorId: String,
    @SerializedName("receiver_id") val receiverId: String? = null,
    @SerializedName("amount_paise") val amountPaise: Long,
    @SerializedName("advance_type") val advanceType: String = "common_fund",
    @SerializedName("provider_name") val providerName: String? = null,
    @SerializedName("contribution_date") val contributionDate: String,
    @SerializedName("payment_reference") val paymentReference: String? = null,
    @SerializedName("idempotency_key") val idempotencyKey: String? = null
)

data class ContributionRefundDto(
    @SerializedName("amount_paise") val amountPaise: Long,
    val reason: String? = null
)

data class ContributionDto(
    val id: String,
    @SerializedName("trip_id") val tripId: String,
    @SerializedName("commitment_id") val commitmentId: String? = null,
    @SerializedName("contributor_id") val contributorId: String,
    @SerializedName("contributor_name") val contributorName: String,
    @SerializedName("amount_paise") val amountPaise: Long,
    @SerializedName("advance_type") val advanceType: String = "common_fund",
    @SerializedName("provider_name") val providerName: String? = null,
    @SerializedName("reconciled_paise") val reconciledPaise: Long = 0L,
    @SerializedName("refunded_paise") val refundedPaise: Long = 0L,
    @SerializedName("reconciliation_status") val reconciliationStatus: String = "unreconciled",
    @SerializedName("contribution_date") val contributionDate: String,
    @SerializedName("payment_reference") val paymentReference: String? = null,
    val status: String
)

// --- Common Trip Fund & Advance Allocations ---

data class TripFundCreateDto(
    val name: String = "Trip Common Fund",
    val currency: String = "INR"
)

data class FundContributionDto(
    @SerializedName("member_id") val memberId: String,
    @SerializedName("amount_paise") val amountPaise: Long,
    @SerializedName("tx_date") val txDate: String,
    @SerializedName("payment_reference") val paymentReference: String? = null,
    val note: String? = null,
    @SerializedName("idempotency_key") val idempotencyKey: String? = null
)

data class FundProviderPaymentDto(
    @SerializedName("provider_name") val providerName: String,
    @SerializedName("amount_paise") val amountPaise: Long,
    @SerializedName("tx_date") val txDate: String,
    @SerializedName("payment_reference") val paymentReference: String? = null,
    val note: String? = null,
    @SerializedName("idempotency_key") val idempotencyKey: String? = null
)

data class FundRefundDto(
    @SerializedName("related_tx_id") val relatedTxId: String? = null,
    @SerializedName("provider_name") val providerName: String? = null,
    @SerializedName("amount_paise") val amountPaise: Long,
    @SerializedName("tx_date") val txDate: String,
    @SerializedName("payment_reference") val paymentReference: String? = null,
    val note: String? = null,
    @SerializedName("idempotency_key") val idempotencyKey: String? = null
)

data class FundTransactionDto(
    val id: String,
    @SerializedName("fund_id") val fundId: String,
    @SerializedName("trip_id") val tripId: String,
    @SerializedName("tx_type") val txType: String,
    @SerializedName("member_id") val memberId: String? = null,
    @SerializedName("member_name") val memberName: String? = null,
    @SerializedName("amount_paise") val amountPaise: Long,
    @SerializedName("reconciled_paise") val reconciledPaise: Long,
    @SerializedName("refunded_paise") val refundedPaise: Long,
    @SerializedName("unreconciled_paise") val unreconciledPaise: Long,
    @SerializedName("reconciliation_status") val reconciliationStatus: String,
    @SerializedName("provider_name") val providerName: String? = null,
    @SerializedName("related_tx_id") val relatedTxId: String? = null,
    @SerializedName("tx_date") val txDate: String,
    @SerializedName("payment_reference") val paymentReference: String? = null,
    val note: String? = null
)

data class TripFundMemberSummaryDto(
    @SerializedName("user_id") val userId: String,
    @SerializedName("full_name") val fullName: String,
    @SerializedName("contributed_paise") val contributedPaise: Long,
    @SerializedName("applied_paise") val appliedPaise: Long,
    @SerializedName("unspent_paise") val unspentPaise: Long
)

data class TripFundOverviewDto(
    val id: String,
    @SerializedName("trip_id") val tripId: String,
    val name: String,
    val currency: String,
    @SerializedName("manager_id") val managerId: String,
    val status: String,
    @SerializedName("total_contributions_paise") val totalContributionsPaise: Long,
    @SerializedName("total_provider_payments_paise") val totalProviderPaymentsPaise: Long,
    @SerializedName("total_refunds_paise") val totalRefundsPaise: Long,
    @SerializedName("current_balance_paise") val currentBalancePaise: Long,
    @SerializedName("total_applied_to_expenses_paise") val totalAppliedToExpensesPaise: Long,
    @SerializedName("total_unreconciled_payments_paise") val totalUnreconciledPaymentsPaise: Long,
    @SerializedName("member_summaries") val memberSummaries: List<TripFundMemberSummaryDto>,
    val transactions: List<FundTransactionDto>
)

data class AdvanceAllocationInputDto(
    @SerializedName("source_type") val sourceType: String,
    @SerializedName("fund_transaction_id") val fundTransactionId: String? = null,
    @SerializedName("contribution_id") val contributionId: String? = null,
    @SerializedName("amount_paise") val amountPaise: Long,
    @SerializedName("idempotency_key") val idempotencyKey: String? = null
)

data class AdvanceAllocationDto(
    val id: String,
    @SerializedName("expense_id") val expenseId: String,
    @SerializedName("source_type") val sourceType: String,
    @SerializedName("fund_transaction_id") val fundTransactionId: String? = null,
    @SerializedName("contribution_id") val contributionId: String? = null,
    @SerializedName("amount_paise") val amountPaise: Long,
    @SerializedName("member_credit_breakdown") val memberCreditBreakdown: Map<String, Long> = emptyMap()
)

data class ReconcileExpenseDto(
    val allocations: List<AdvanceAllocationInputDto>
)

// --- Expenses ---

data class ExpensePayerInputDto(
    @SerializedName("user_id") val userId: String,
    @SerializedName("amount_paise") val amountPaise: Long
)

data class ExpenseShareInputDto(
    @SerializedName("user_id") val userId: String,
    @SerializedName("share_paise") val sharePaise: Long? = null,
    @SerializedName("percentage_bps") val percentageBps: Int? = null
)

data class ExpenseCreateDto(
    val id: String,
    val scope: String = "shared",
    @SerializedName("owner_id") val ownerId: String? = null,
    val title: String,
    val description: String? = null,
    val category: String,
    @SerializedName("total_amount_paise") val totalAmountPaise: Long,
    @SerializedName("expense_date") val expenseDate: String,
    @SerializedName("split_method") val splitMethod: String,
    val payers: List<ExpensePayerInputDto>,
    @SerializedName("advance_allocations") val advanceAllocations: List<AdvanceAllocationInputDto> = emptyList(),
    @SerializedName("participant_ids") val participantIds: List<String> = emptyList(),
    val shares: List<ExpenseShareInputDto> = emptyList(),
    @SerializedName("idempotency_key") val idempotencyKey: String
)

data class ExpenseConvertScopeDto(
    @SerializedName("expected_version") val expectedVersion: Int,
    @SerializedName("target_scope") val targetScope: String,
    @SerializedName("owner_id") val ownerId: String? = null,
    val reason: String? = null,
    @SerializedName("split_method") val splitMethod: String = "equal",
    val payers: List<ExpensePayerInputDto> = emptyList(),
    @SerializedName("participant_ids") val participantIds: List<String> = emptyList(),
    val shares: List<ExpenseShareInputDto> = emptyList()
)

data class ExpenseUpdateDto(
    @SerializedName("expected_version") val expectedVersion: Int,
    val reason: String? = null,
    val title: String,
    val description: String? = null,
    val category: String,
    @SerializedName("total_amount_paise") val totalAmountPaise: Long,
    @SerializedName("expense_date") val expenseDate: String,
    @SerializedName("split_method") val splitMethod: String,
    val payers: List<ExpensePayerInputDto>,
    @SerializedName("participant_ids") val participantIds: List<String> = emptyList(),
    val shares: List<ExpenseShareInputDto> = emptyList()
)

data class ExpenseVoidDto(
    @SerializedName("expected_version") val expectedVersion: Int,
    val reason: String
)

data class ExpenseRefundDto(
    val id: String,
    @SerializedName("total_amount_paise") val totalAmountPaise: Long,
    @SerializedName("expense_date") val expenseDate: String,
    val title: String? = null,
    val reason: String? = null,
    @SerializedName("split_method") val splitMethod: String = "equal",
    val payers: List<ExpensePayerInputDto>,
    @SerializedName("participant_ids") val participantIds: List<String> = emptyList(),
    val shares: List<ExpenseShareInputDto> = emptyList(),
    @SerializedName("idempotency_key") val idempotencyKey: String
)

data class ExpensePayerDto(
    @SerializedName("user_id") val userId: String,
    @SerializedName("full_name") val fullName: String,
    @SerializedName("amount_paise") val amountPaise: Long
)

data class ExpenseShareDto(
    @SerializedName("user_id") val userId: String,
    @SerializedName("full_name") val fullName: String,
    @SerializedName("share_paise") val sharePaise: Long,
    @SerializedName("percentage_bps") val percentageBps: Int? = null
)

data class ExpenseDto(
    val id: String,
    @SerializedName("trip_id") val tripId: String,
    val scope: String = "shared",
    @SerializedName("owner_id") val ownerId: String? = null,
    @SerializedName("funding_source") val fundingSource: String = "direct",
    val title: String,
    val description: String? = null,
    val category: String,
    @SerializedName("total_amount_paise") val totalAmountPaise: Long,
    @SerializedName("expense_date") val expenseDate: String,
    @SerializedName("split_method") val splitMethod: String,
    @SerializedName("is_refund") val isRefund: Boolean,
    @SerializedName("refund_of_expense_id") val refundOfExpenseId: String? = null,
    val status: String,
    val version: Int,
    val payers: List<ExpensePayerDto>,
    val shares: List<ExpenseShareDto>,
    @SerializedName("advance_allocations") val advanceAllocations: List<AdvanceAllocationDto> = emptyList(),
    @SerializedName("created_by") val createdBy: String,
    @SerializedName("updated_by") val updatedBy: String,
    @SerializedName("updated_at") val updatedAt: String
)

// --- Balances & Settlements ---

data class MemberBalanceDto(
    @SerializedName("user_id") val userId: String,
    @SerializedName("full_name") val fullName: String,
    @SerializedName("member_status") val memberStatus: String,
    @SerializedName("paid_paise") val paidPaise: Long,
    @SerializedName("share_paise") val sharePaise: Long,
    @SerializedName("applied_fund_contributions_paise") val appliedFundContributionsPaise: Long = 0L,
    @SerializedName("repayments_received_paise") val repaymentsReceivedPaise: Long,
    @SerializedName("repayments_sent_paise") val repaymentsSentPaise: Long,
    @SerializedName("net_balance_paise") val netBalancePaise: Long
)

data class SuggestedSettlementDto(
    @SerializedName("from_user_id") val fromUserId: String,
    @SerializedName("from_user_name") val fromUserName: String,
    @SerializedName("to_user_id") val toUserId: String,
    @SerializedName("to_user_name") val toUserName: String,
    @SerializedName("amount_paise") val amountPaise: Long
)

data class SettlementCreateDto(
    @SerializedName("from_user_id") val fromUserId: String,
    @SerializedName("to_user_id") val toUserId: String,
    @SerializedName("amount_paise") val amountPaise: Long,
    @SerializedName("payment_reference") val paymentReference: String? = null,
    val note: String? = null,
    @SerializedName("idempotency_key") val idempotencyKey: String? = null
)

data class SettlementConfirmDto(val decision: String, val note: String? = null)

data class SettlementDto(
    val id: String,
    @SerializedName("trip_id") val tripId: String,
    @SerializedName("from_user_id") val fromUserId: String,
    @SerializedName("from_user_name") val fromUserName: String,
    @SerializedName("to_user_id") val toUserId: String,
    @SerializedName("to_user_name") val toUserName: String,
    @SerializedName("amount_paise") val amountPaise: Long,
    @SerializedName("payment_reference") val paymentReference: String? = null,
    val note: String? = null,
    val status: String,
    @SerializedName("recorded_by") val recordedBy: String,
    @SerializedName("created_at") val createdAt: String
)

data class BalancesResponseDto(
    @SerializedName("trip_id") val tripId: String,
    val currency: String,
    val balances: List<MemberBalanceDto>,
    @SerializedName("suggested_settlements") val suggestedSettlements: List<SuggestedSettlementDto>,
    @SerializedName("total_net_paise") val totalNetPaise: Long
)

// --- Reports & Audit ---

data class AuditLogDto(
    val id: String,
    @SerializedName("entity_type") val entityType: String,
    @SerializedName("entity_id") val entityId: String,
    val action: String,
    @SerializedName("actor_id") val actorId: String,
    @SerializedName("actor_name") val actorName: String,
    val reason: String? = null,
    @SerializedName("created_at") val createdAt: String
)

data class DashboardDto(
    val trip: TripDto,
    @SerializedName("participant_count") val participantCount: Int,
    @SerializedName("total_actual_expenses_paise") val totalActualExpensesPaise: Long,
    @SerializedName("budget_paise") val budgetPaise: Long? = null,
    @SerializedName("budget_remaining_paise") val budgetRemainingPaise: Long? = null,
    @SerializedName("total_contributions_paise") val totalContributionsPaise: Long,
    val balances: List<MemberBalanceDto>,
    @SerializedName("suggested_settlements") val suggestedSettlements: List<SuggestedSettlementDto>,
    @SerializedName("pending_settlements_count") val pendingSettlementsCount: Int,
    @SerializedName("recent_activity") val recentActivity: List<AuditLogDto>
)

data class IndividualReportDto(
    @SerializedName("trip_id") val tripId: String,
    @SerializedName("user_id") val userId: String,
    @SerializedName("full_name") val fullName: String,
    val currency: String,
    @SerializedName("total_paid_paise") val totalPaidPaise: Long,
    @SerializedName("total_share_paise") val totalSharePaise: Long,
    @SerializedName("personal_spending_paise") val personalSpendingPaise: Long = 0L,
    @SerializedName("personal_budget_paise") val personalBudgetPaise: Long? = null,
    @SerializedName("personal_budget_remaining_paise") val personalBudgetRemainingPaise: Long? = null,
    @SerializedName("shared_share_paise") val sharedSharePaise: Long = 0L,
    @SerializedName("applied_fund_contributions_paise") val appliedFundContributionsPaise: Long = 0L,
    @SerializedName("unspent_fund_contributions_paise") val unspentFundContributionsPaise: Long = 0L,
    @SerializedName("unreconciled_direct_advances_paise") val unreconciledDirectAdvancesPaise: Long = 0L,
    @SerializedName("total_contributions_paise") val totalContributionsPaise: Long,
    @SerializedName("net_balance_paise") val netBalancePaise: Long,
    @SerializedName("outstanding_amount_paise") val outstandingAmountPaise: Long,
    @SerializedName("receivable_amount_paise") val receivableAmountPaise: Long,
    @SerializedName("settlement_history") val settlementHistory: List<SettlementDto>
)

data class GroupReportDto(
    @SerializedName("trip_id") val tripId: String,
    val currency: String,
    @SerializedName("total_actual_spending_paise") val totalActualSpendingPaise: Long,
    @SerializedName("budget_paise") val budgetPaise: Long? = null,
    @SerializedName("budget_remaining_paise") val budgetRemainingPaise: Long? = null,
    @SerializedName("total_contributions_paise") val totalContributionsPaise: Long,
    @SerializedName("common_fund_balance_paise") val commonFundBalancePaise: Long = 0L,
    @SerializedName("common_fund_contributions_paise") val commonFundContributionsPaise: Long = 0L,
    @SerializedName("common_fund_applied_paise") val commonFundAppliedPaise: Long = 0L,
    @SerializedName("unreconciled_direct_advances_paise") val unreconciledDirectAdvancesPaise: Long = 0L,
    @SerializedName("category_spending_paise") val categorySpendingPaise: Map<String, Long>,
    @SerializedName("member_contributions_paise") val memberContributionsPaise: Map<String, Long>,
    @SerializedName("member_shares_paise") val memberSharesPaise: Map<String, Long>,
    val balances: List<MemberBalanceDto>,
    @SerializedName("confirmed_settlements_paise") val confirmedSettlementsPaise: Long,
    @SerializedName("pending_settlements_paise") val pendingSettlementsPaise: Long
)

// --- Media Signed URLs ---

data class MediaUploadUrlRequestDto(
    val filename: String? = null,
    @SerializedName("mime_type") val mimeType: String,
    @SerializedName("file_size_bytes") val fileSizeBytes: Long,
    @SerializedName("entity_id") val entityId: String? = null
)

data class MediaUploadUrlResponseDto(
    @SerializedName("entity_id") val entityId: String,
    @SerializedName("object_path") val objectPath: String,
    @SerializedName("upload_url") val uploadUrl: String,
    @SerializedName("mime_type") val mimeType: String,
    @SerializedName("file_size_bytes") val fileSizeBytes: Long,
    @SerializedName("expires_at") val expiresAt: String
)

// --- Google Drive OAuth ---

data class DriveConnectUrlDto(
    @SerializedName("auth_url") val authUrl: String,
    @SerializedName("expires_at") val expiresAt: String
)

data class DriveConnectionStatusDto(
    @SerializedName("trip_id") val tripId: String,
    val connected: Boolean,
    val status: String,
    @SerializedName("google_email") val googleEmail: String? = null,
    @SerializedName("organizer_id") val organizerId: String? = null,
    @SerializedName("connected_at") val connectedAt: String? = null,
    @SerializedName("updated_at") val updatedAt: String? = null
)

data class MediaDownloadUrlResponseDto(
    val id: String,
    @SerializedName("download_url") val downloadUrl: String,
    @SerializedName("mime_type") val mimeType: String? = null,
    @SerializedName("expires_at") val expiresAt: String
)

// --- Trip Memories ---

data class TripMemoryCreateDto(
    val id: String? = null,
    val caption: String,
    val place: String? = null,
    @SerializedName("stop_id") val stopId: String? = null,
    @SerializedName("memory_date") val memoryDate: String,
    @SerializedName("drive_file_id") val driveFileId: String? = null,
    @SerializedName("object_path") val objectPath: String? = null,
    @SerializedName("file_size_bytes") val fileSizeBytes: Long? = null,
    @SerializedName("original_filename") val originalFilename: String? = null,
    @SerializedName("photo_base64") val photoBase64: String? = null,
    @SerializedName("mime_type") val mimeType: String? = "image/jpeg"
)

data class TripMemoryDto(
    val id: String,
    @SerializedName("trip_id") val tripId: String,
    @SerializedName("author_id") val authorId: String,
    @SerializedName("author_name") val authorName: String,
    @SerializedName("stop_id") val stopId: String? = null,
    @SerializedName("stop_title") val stopTitle: String? = null,
    val caption: String,
    val place: String? = null,
    @SerializedName("memory_date") val memoryDate: String,
    @SerializedName("storage_provider") val storageProvider: String? = null,
    @SerializedName("drive_file_id") val driveFileId: String? = null,
    @SerializedName("object_path") val objectPath: String? = null,
    @SerializedName("file_size_bytes") val fileSizeBytes: Long? = null,
    @SerializedName("original_filename") val originalFilename: String? = null,
    @SerializedName("storage_status") val storageStatus: String? = null,
    @SerializedName("download_url") val downloadUrl: String? = null,
    @SerializedName("download_url_expires_at") val downloadUrlExpiresAt: String? = null,
    @SerializedName("photo_base64") val photoBase64: String? = null,
    @SerializedName("mime_type") val mimeType: String? = null,
    @SerializedName("created_at") val createdAt: String
)

// --- Trip Tickets ---

data class TripTicketCreateDto(
    val id: String? = null,
    val title: String,
    @SerializedName("ticket_type") val ticketType: String = "train",
    val provider: String? = null,
    @SerializedName("pnr_or_ref") val pnrOrRef: String? = null,
    @SerializedName("travel_date") val travelDate: String,
    @SerializedName("travel_time") val travelTime: String? = null,
    val notes: String? = null,
    @SerializedName("drive_file_id") val driveFileId: String? = null,
    @SerializedName("object_path") val objectPath: String? = null,
    @SerializedName("file_size_bytes") val fileSizeBytes: Long? = null,
    @SerializedName("original_filename") val originalFilename: String? = null,
    @SerializedName("attachment_base64") val attachmentBase64: String? = null,
    @SerializedName("mime_type") val mimeType: String? = "image/jpeg"
)

data class TripTicketDto(
    val id: String,
    @SerializedName("trip_id") val tripId: String,
    @SerializedName("added_by") val addedBy: String,
    @SerializedName("added_by_name") val addedByName: String,
    val title: String,
    @SerializedName("ticket_type") val ticketType: String,
    val provider: String? = null,
    @SerializedName("pnr_or_ref") val pnrOrRef: String? = null,
    @SerializedName("travel_date") val travelDate: String,
    @SerializedName("travel_time") val travelTime: String? = null,
    val notes: String? = null,
    @SerializedName("storage_provider") val storageProvider: String? = null,
    @SerializedName("drive_file_id") val driveFileId: String? = null,
    @SerializedName("object_path") val objectPath: String? = null,
    @SerializedName("file_size_bytes") val fileSizeBytes: Long? = null,
    @SerializedName("original_filename") val originalFilename: String? = null,
    @SerializedName("storage_status") val storageStatus: String? = null,
    @SerializedName("download_url") val downloadUrl: String? = null,
    @SerializedName("download_url_expires_at") val downloadUrlExpiresAt: String? = null,
    @SerializedName("attachment_base64") val attachmentBase64: String? = null,
    @SerializedName("mime_type") val mimeType: String? = null,
    @SerializedName("created_at") val createdAt: String
)

// --- Trip Plan Stops ---

data class TripStopCreateDto(
    val title: String,
    @SerializedName("scheduled_time") val scheduledTime: String? = null
)

data class TripStopUpdateDto(
    @SerializedName("is_covered") val isCovered: Boolean? = null,
    val title: String? = null,
    @SerializedName("scheduled_time") val scheduledTime: String? = null
)

data class MoveStopDto(
    val direction: String // "up" | "down"
)

data class TripStopDto(
    val id: String,
    @SerializedName("trip_id") val tripId: String,
    @SerializedName("added_by") val addedBy: String,
    val title: String,
    @SerializedName("stop_order") val stopOrder: Int,
    @SerializedName("is_covered") val isCovered: Boolean,
    @SerializedName("covered_at") val coveredAt: String? = null,
    @SerializedName("scheduled_time") val scheduledTime: String? = null,
    @SerializedName("created_at") val createdAt: String
)
