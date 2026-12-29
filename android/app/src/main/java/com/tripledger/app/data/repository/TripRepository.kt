package com.tripledger.app.data.repository

import android.content.Context
import androidx.work.Constraints
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import com.tripledger.app.BuildConfig
import com.tripledger.app.data.local.CommitmentEntity
import com.tripledger.app.data.local.ContributionEntity
import com.tripledger.app.data.local.ExpenseEntity
import com.tripledger.app.data.local.MemoryEntity
import com.tripledger.app.data.local.PendingSyncOpEntity
import com.tripledger.app.data.local.SessionStore
import com.tripledger.app.data.local.SettlementEntity
import com.tripledger.app.data.local.TicketEntity
import com.tripledger.app.data.local.TripEntity
import com.tripledger.app.data.local.TripFundEntity
import com.tripledger.app.data.local.TripLedgerDatabase
import com.tripledger.app.data.local.TripMemberEntity
import com.tripledger.app.data.local.TripStopEntity
import com.tripledger.app.data.remote.AdvanceAllocationDto
import com.tripledger.app.data.remote.AdvanceAllocationInputDto
import com.tripledger.app.data.remote.AuditLogDto
import com.tripledger.app.data.remote.CommitmentCreateDto
import com.tripledger.app.data.remote.CommitmentDto
import com.tripledger.app.data.remote.CommitmentParticipantDto
import com.tripledger.app.data.remote.CommitmentParticipantInputDto
import com.tripledger.app.data.remote.CommitmentStatusDto
import com.tripledger.app.data.remote.ContributionCreateDto
import com.tripledger.app.data.remote.ContributionDto
import com.tripledger.app.data.remote.ContributionRefundDto
import com.tripledger.app.data.remote.DRIVE_RANGE_CHUNK_BYTES
import com.tripledger.app.data.remote.DriveConnectUrlDto
import com.tripledger.app.data.remote.DriveConnectionStatusDto
import com.tripledger.app.data.remote.DriveMediaHelper
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.ByteArrayOutputStream
import com.tripledger.app.data.remote.ExpenseConvertScopeDto
import com.tripledger.app.data.remote.ExpenseCreateDto
import com.tripledger.app.data.remote.ExpenseDto
import com.tripledger.app.data.remote.ExpensePayerDto
import com.tripledger.app.data.remote.ExpensePayerInputDto
import com.tripledger.app.data.remote.ExpenseRefundDto
import com.tripledger.app.data.remote.ExpenseShareDto
import com.tripledger.app.data.remote.ExpenseShareInputDto
import com.tripledger.app.data.remote.ExpenseUpdateDto
import com.tripledger.app.data.remote.ExpenseVoidDto
import com.tripledger.app.data.remote.FundContributionDto
import com.tripledger.app.data.remote.FundProviderPaymentDto
import com.tripledger.app.data.remote.FundRefundDto
import com.tripledger.app.data.remote.FundTransactionDto
import com.tripledger.app.data.remote.GroupReportDto
import com.tripledger.app.data.remote.IndividualReportDto
import com.tripledger.app.data.remote.InvitationAcceptDto
import com.tripledger.app.data.remote.InvitationCreateDto
import com.tripledger.app.data.remote.InvitationDto
import com.tripledger.app.data.remote.MediaUploadUrlRequestDto
import com.tripledger.app.data.remote.MoveStopDto
import com.tripledger.app.data.remote.PersonalBudgetDto
import com.tripledger.app.data.remote.ReconcileExpenseDto
import com.tripledger.app.data.remote.SettlementConfirmDto
import com.tripledger.app.data.remote.SettlementCreateDto
import com.tripledger.app.data.remote.SettlementDto
import com.tripledger.app.data.remote.TripCreateDto
import com.tripledger.app.data.remote.TripDto
import com.tripledger.app.data.remote.TripFundCreateDto
import com.tripledger.app.data.remote.TripFundMemberSummaryDto
import com.tripledger.app.data.remote.TripFundOverviewDto
import com.tripledger.app.data.remote.TripLedgerApi
import com.tripledger.app.data.remote.TripMemberDto
import com.tripledger.app.data.remote.TripMemoryCreateDto
import com.tripledger.app.data.remote.TripMemoryDto
import com.tripledger.app.data.remote.TripStatusDto
import com.tripledger.app.data.remote.TripStopCreateDto
import com.tripledger.app.data.remote.TripStopDto
import com.tripledger.app.data.remote.TripStopUpdateDto
import com.tripledger.app.data.remote.TripTicketCreateDto
import com.tripledger.app.data.remote.TripTicketDto
import com.tripledger.app.data.remote.TripUpdateBudgetDto
import com.tripledger.app.data.remote.TripUpdateDto
import com.tripledger.app.data.sync.SyncWorker
import com.tripledger.app.domain.ShareAllocation
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.time.Instant
import java.util.UUID
import javax.inject.Inject
import javax.inject.Named
import javax.inject.Singleton

data class UploadMediaFile(
    val bytes: ByteArray,
    val mimeType: String,
    val filename: String?
)

@Singleton
class TripRepository @Inject constructor(
    @ApplicationContext private val context: Context,
    private val api: TripLedgerApi,
    private val db: TripLedgerDatabase,
    private val workManager: WorkManager,
    private val gson: Gson,
    private val sessionStore: SessionStore,
    private val authClient: OkHttpClient,
    @Named("storage") private val storageClient: OkHttpClient
) {
    fun observeTrips(): Flow<List<TripEntity>> = db.tripDao().observeTrips()
    fun observeTrip(tripId: String): Flow<TripEntity?> = db.tripDao().observeTrip(tripId)
    fun observeMembers(tripId: String): Flow<List<TripMemberEntity>> = db.memberDao().observeMembers(tripId)
    fun observeExpenses(tripId: String): Flow<List<ExpenseEntity>> = db.expenseDao().observeExpenses(tripId)
    fun observeSharedExpenses(tripId: String): Flow<List<ExpenseEntity>> = db.expenseDao().observeSharedExpenses(tripId)
    fun observePersonalExpenses(tripId: String, ownerId: String): Flow<List<ExpenseEntity>> =
        db.expenseDao().observePersonalExpenses(tripId, ownerId)
    fun observeCommitments(tripId: String): Flow<List<CommitmentEntity>> = db.commitmentDao().observeCommitments(tripId)
    fun observeSettlements(tripId: String): Flow<List<SettlementEntity>> = db.settlementDao().observeSettlements(tripId)
    fun observeTripFund(tripId: String): Flow<TripFundEntity?> = db.tripFundDao().observeFund(tripId)
    fun observeContributions(tripId: String): Flow<List<ContributionEntity>> = db.contributionDao().observeForTrip(tripId)
    fun observeMemories(tripId: String): Flow<List<MemoryEntity>> = db.memoryDao().observeForTrip(tripId)
    fun observeTickets(tripId: String): Flow<List<TicketEntity>> = db.ticketDao().observeForTrip(tripId)
    fun observeStops(tripId: String): Flow<List<TripStopEntity>> = db.tripStopDao().observeForTrip(tripId)
    fun observeAllPendingOps(): Flow<List<PendingSyncOpEntity>> = db.pendingSyncDao().observeAll()
    fun observeTripPendingOps(tripId: String): Flow<List<PendingSyncOpEntity>> = db.pendingSyncDao().observeForTrip(tripId)

    suspend fun refreshTrips(): Result<Unit> = runCatching {
        val trips = api.listTrips().map { it.toEntity() }
        db.tripDao().clearAll()
        db.tripDao().upsertAll(trips)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun createTrip(
        name: String,
        destination: String,
        description: String?,
        startDate: String,
        endDate: String,
        currency: String,
        budgetPaise: Long? = null
    ): Result<TripEntity> = runCatching {
        val dto = api.createTrip(
            TripCreateDto(name.trim(), destination.trim(), description?.ifBlank { null }, startDate, endDate, currency, budgetPaise)
        )
        val entity = dto.toEntity()
        db.tripDao().upsert(entity)
        entity
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun updateTripBudget(tripId: String, budgetPaise: Long): Result<Unit> = runCatching {
        val dto = api.updateTripBudget(tripId, TripUpdateBudgetDto(budgetPaise.coerceAtLeast(0L)))
        db.tripDao().upsert(dto.toEntity())
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun updateTrip(
        tripId: String,
        name: String,
        destination: String,
        startDate: String,
        endDate: String
    ): Result<Unit> = runCatching {
        val dto = api.updateTrip(tripId, TripUpdateDto(name.trim(), destination.trim(), startDate, endDate))
        db.tripDao().upsert(dto.toEntity())
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun deleteTrip(tripId: String): Result<Unit> = runCatching {
        api.deleteTrip(tripId)
        db.tripDao().deleteById(tripId)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun updateMyPersonalBudget(tripId: String, personalBudgetPaise: Long): Result<Unit> = runCatching {
        api.updateMyPersonalBudget(tripId, PersonalBudgetDto(personalBudgetPaise.coerceAtLeast(0L)))
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun changeTripStatus(tripId: String, status: String, reason: String? = null): Result<Unit> = runCatching {
        val dto = api.changeTripStatus(tripId, TripStatusDto(status, reason))
        db.tripDao().upsert(dto.toEntity())
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun acceptInvitation(token: String): Result<String> = runCatching {
        val member = api.acceptInvitation(InvitationAcceptDto(token.trim()))
        refreshTrips()
        member.tripId
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun refreshTripBundle(tripId: String): Result<Unit> = runCatching {
        coroutineScope {
            val dashDef = async { api.getDashboard(tripId) }
            val membersDef = async { api.listMembers(tripId).map { it.toEntity() } }
            val expensesDef = async { api.listExpenses(tripId).map { it.toEntity(gson) } }
            val settlementsDef = async { api.listSettlements(tripId).map { it.toEntity() } }
            val memoriesDef = async { api.listMemories(tripId).map { it.toEntity() } }
            val ticketsDef = async { api.listTickets(tripId).map { it.toEntity() } }
            val stopsDef = async { api.listStops(tripId).map { it.toEntity() } }

            val dash = dashDef.await()
            val members = membersDef.await()
            val remoteExpenses = expensesDef.await()
            val settlements = settlementsDef.await()
            val memories = memoriesDef.await()
            val tickets = ticketsDef.await()
            val stops = stopsDef.await()

            db.tripDao().upsert(dash.trip.toEntity())
            db.memberDao().deleteForTrip(tripId)
            db.memberDao().upsertAll(members)

            val pendingIds = db.pendingSyncDao().getAllEntityIds().toSet()
            db.expenseDao().deleteSyncedForTrip(tripId)
            db.expenseDao().upsertAll(remoteExpenses.filter { it.id !in pendingIds })

            db.settlementDao().deleteForTrip(tripId)
            db.settlementDao().upsertAll(settlements)

            db.memoryDao().deleteForTrip(tripId)
            db.memoryDao().upsertAll(memories)

            db.ticketDao().deleteForTrip(tripId)
            db.ticketDao().upsertAll(tickets)

            db.tripStopDao().deleteForTrip(tripId)
            db.tripStopDao().upsertAll(stops)
        }
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun listInvitations(tripId: String): Result<List<InvitationDto>> = runCatching {
        api.listInvitations(tripId)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun createInvitation(tripId: String, email: String?): Result<InvitationDto> = runCatching {
        api.createInvitation(tripId, InvitationCreateDto(email?.trim()?.ifBlank { null }))
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun revokeInvitation(tripId: String, invId: String): Result<Unit> = runCatching {
        api.revokeInvitation(tripId, invId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun removeMember(tripId: String, userId: String): Result<Unit> = runCatching {
        api.removeMember(tripId, userId)
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun createCommitment(
        tripId: String,
        description: String,
        expectedDate: String,
        participants: List<CommitmentParticipantInputDto>
    ): Result<Unit> = runCatching {
        api.createCommitment(tripId, CommitmentCreateDto(description.trim(), expectedDate, "INR", participants))
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun updateCommitmentStatus(tripId: String, commitmentId: String, status: String): Result<Unit> =
        runCatching {
            api.updateCommitmentStatus(tripId, commitmentId, CommitmentStatusDto(status))
            refreshTripBundle(tripId)
            Unit
        }.recoverCatching { throw readableError(it, gson) }

    suspend fun listContributions(tripId: String): Result<List<ContributionDto>> = runCatching {
        api.listContributions(tripId)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun recordContribution(
        tripId: String,
        commitmentId: String?,
        contributorId: String,
        receiverId: String?,
        amountPaise: Long,
        date: String,
        reference: String?,
        advanceType: String = "common_fund",
        providerName: String? = null
    ): Result<Unit> = runCatching {
        api.recordContribution(
            tripId,
            ContributionCreateDto(
                commitmentId = commitmentId,
                contributorId = contributorId,
                receiverId = receiverId,
                amountPaise = amountPaise,
                advanceType = advanceType,
                providerName = providerName?.ifBlank { null },
                contributionDate = date,
                paymentReference = reference?.ifBlank { null },
                idempotencyKey = "ctr-${UUID.randomUUID()}"
            )
        )
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun refundContribution(
        tripId: String,
        contributionId: String,
        amountPaise: Long,
        reason: String?
    ): Result<Unit> = runCatching {
        api.refundContribution(tripId, contributionId, ContributionRefundDto(amountPaise, reason?.ifBlank { null }))
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    // --- Common Trip Fund ---

    suspend fun createTripFund(tripId: String, name: String, currency: String = "INR"): Result<Unit> = runCatching {
        val dto = api.createTripFund(tripId, TripFundCreateDto(name.trim().ifBlank { "Trip Common Fund" }, currency))
        db.tripFundDao().upsert(dto.toEntity(gson))
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun addFundContribution(
        tripId: String,
        memberId: String,
        amountPaise: Long,
        date: String,
        reference: String?,
        note: String?
    ): Result<Unit> = runCatching {
        api.addFundContribution(
            tripId,
            FundContributionDto(
                memberId = memberId,
                amountPaise = amountPaise,
                txDate = date,
                paymentReference = reference?.ifBlank { null },
                note = note?.ifBlank { null },
                idempotencyKey = "fc-${UUID.randomUUID()}"
            )
        )
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun recordProviderPayment(
        tripId: String,
        providerName: String,
        amountPaise: Long,
        date: String,
        reference: String?,
        note: String?
    ): Result<Unit> = runCatching {
        api.recordProviderPayment(
            tripId,
            FundProviderPaymentDto(
                providerName = providerName.trim(),
                amountPaise = amountPaise,
                txDate = date,
                paymentReference = reference?.ifBlank { null },
                note = note?.ifBlank { null },
                idempotencyKey = "fp-${UUID.randomUUID()}"
            )
        )
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun recordFundRefund(
        tripId: String,
        relatedTxId: String?,
        providerName: String?,
        amountPaise: Long,
        date: String,
        reference: String?,
        note: String?
    ): Result<Unit> = runCatching {
        api.recordFundRefund(
            tripId,
            FundRefundDto(
                relatedTxId = relatedTxId,
                providerName = providerName?.ifBlank { null },
                amountPaise = amountPaise,
                txDate = date,
                paymentReference = reference?.ifBlank { null },
                note = note?.ifBlank { null },
                idempotencyKey = "fr-${UUID.randomUUID()}"
            )
        )
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    // --- Expenses ---

    suspend fun saveExpenseOfflineFirst(
        tripId: String,
        currentUserId: String,
        scope: String = "shared",
        title: String,
        description: String?,
        category: String,
        totalAmountPaise: Long,
        expenseDate: String,
        splitMethod: String,
        payers: List<ExpensePayerInputDto>,
        computedShares: List<ShareAllocation>,
        participantIds: List<String>,
        memberNames: Map<String, String>,
        advanceAllocations: List<AdvanceAllocationInputDto> = emptyList()
    ): String {
        val expenseId = UUID.randomUUID().toString()
        val idempotencyKey = "exp-${UUID.randomUUID()}"
        val nowIso = Instant.now().toString()

        val payerDtos = payers.map {
            ExpensePayerDto(it.userId, memberNames[it.userId] ?: "Member", it.amountPaise)
        }
        val shareDtos = computedShares.map {
            ExpenseShareDto(it.userId, memberNames[it.userId] ?: "Member", it.sharePaise, it.percentageBps)
        }
        val fundingSource = when {
            advanceAllocations.isEmpty() -> "direct"
            payers.isEmpty() && advanceAllocations.all { it.sourceType == "common_fund" } -> "common_fund"
            else -> "mixed"
        }

        val entity = ExpenseEntity(
            id = expenseId,
            tripId = tripId,
            scope = scope,
            ownerId = currentUserId,
            fundingSource = fundingSource,
            title = title.trim(),
            description = description?.ifBlank { null },
            category = category,
            totalAmountPaise = totalAmountPaise,
            expenseDate = expenseDate,
            splitMethod = if (scope == "personal") "exact" else splitMethod,
            isRefund = false,
            refundOfExpenseId = null,
            status = "posted",
            version = 1,
            payersJson = gson.toJson(payerDtos),
            sharesJson = gson.toJson(shareDtos),
            advanceAllocationsJson = "[]",
            createdBy = currentUserId,
            updatedBy = currentUserId,
            updatedAt = nowIso,
            syncState = "pending"
        )
        val createPayload = ExpenseCreateDto(
            id = expenseId,
            scope = scope,
            ownerId = currentUserId,
            title = entity.title,
            description = entity.description,
            category = category,
            totalAmountPaise = totalAmountPaise,
            expenseDate = expenseDate,
            splitMethod = entity.splitMethod,
            payers = payers,
            advanceAllocations = advanceAllocations,
            participantIds = if (scope == "shared" && splitMethod == "equal") participantIds else emptyList(),
            shares = when {
                scope == "personal" -> emptyList()
                splitMethod == "exact" -> computedShares.map { ExpenseShareInputDto(it.userId, sharePaise = it.sharePaise) }
                splitMethod == "percentage" -> computedShares.map { ExpenseShareInputDto(it.userId, percentageBps = it.percentageBps) }
                else -> emptyList()
            },
            idempotencyKey = idempotencyKey
        )
        db.expenseDao().upsert(entity)
        db.pendingSyncDao().upsert(
            PendingSyncOpEntity(
                opId = UUID.randomUUID().toString(),
                tripId = tripId,
                entityType = "expense_create",
                entityId = expenseId,
                idempotencyKey = idempotencyKey,
                payloadJson = gson.toJson(createPayload),
                baseVersion = 1,
                status = "pending"
            )
        )
        enqueueSync()
        return expenseId
    }

    suspend fun updateExpenseOfflineFirst(
        tripId: String,
        existing: ExpenseEntity,
        currentUserId: String,
        reason: String?,
        title: String,
        description: String?,
        category: String,
        totalAmountPaise: Long,
        expenseDate: String,
        splitMethod: String,
        payers: List<ExpensePayerInputDto>,
        computedShares: List<ShareAllocation>,
        participantIds: List<String>,
        memberNames: Map<String, String>
    ) {
        val idempotencyKey = "upd-${UUID.randomUUID()}"
        val payerDtos = payers.map {
            ExpensePayerDto(it.userId, memberNames[it.userId] ?: "Member", it.amountPaise)
        }
        val shareDtos = computedShares.map {
            ExpenseShareDto(it.userId, memberNames[it.userId] ?: "Member", it.sharePaise, it.percentageBps)
        }
        val updatedEntity = existing.copy(
            title = title.trim(),
            description = description?.ifBlank { null },
            category = category,
            totalAmountPaise = totalAmountPaise,
            expenseDate = expenseDate,
            splitMethod = splitMethod,
            payersJson = gson.toJson(payerDtos),
            sharesJson = gson.toJson(shareDtos),
            updatedBy = currentUserId,
            updatedAt = Instant.now().toString(),
            syncState = "pending"
        )
        val updateDto = ExpenseUpdateDto(
            expectedVersion = existing.version,
            reason = reason?.ifBlank { null },
            title = updatedEntity.title,
            description = updatedEntity.description,
            category = category,
            totalAmountPaise = totalAmountPaise,
            expenseDate = expenseDate,
            splitMethod = splitMethod,
            payers = payers,
            participantIds = if (splitMethod == "equal") participantIds else emptyList(),
            shares = when (splitMethod) {
                "exact" -> computedShares.map { ExpenseShareInputDto(it.userId, sharePaise = it.sharePaise) }
                "percentage" -> computedShares.map { ExpenseShareInputDto(it.userId, percentageBps = it.percentageBps) }
                else -> emptyList()
            }
        )
        db.expenseDao().upsert(updatedEntity)
        db.pendingSyncDao().upsert(
            PendingSyncOpEntity(
                opId = UUID.randomUUID().toString(),
                tripId = tripId,
                entityType = "expense_update",
                entityId = existing.id,
                idempotencyKey = idempotencyKey,
                payloadJson = gson.toJson(updateDto),
                baseVersion = existing.version,
                status = "pending"
            )
        )
        enqueueSync()
    }

    suspend fun convertExpenseScope(
        tripId: String,
        expense: ExpenseEntity,
        targetScope: String,
        ownerId: String?,
        participantIds: List<String>,
        reason: String?
    ): Result<Unit> = runCatching {
        api.convertExpenseScope(
            tripId,
            expense.id,
            ExpenseConvertScopeDto(
                expectedVersion = expense.version,
                targetScope = targetScope,
                ownerId = ownerId,
                reason = reason?.ifBlank { null },
                splitMethod = "equal",
                participantIds = if (targetScope == "shared") participantIds else emptyList()
            )
        )
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun reconcileExpense(
        tripId: String,
        expenseId: String,
        allocations: List<AdvanceAllocationInputDto>
    ): Result<Unit> = runCatching {
        api.reconcileExpense(tripId, expenseId, ReconcileExpenseDto(allocations))
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun voidExpense(tripId: String, expense: ExpenseEntity, reason: String): Result<Unit> = runCatching {
        api.voidExpense(tripId, expense.id, ExpenseVoidDto(expense.version, reason.trim()))
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun refundExpense(
        tripId: String,
        original: ExpenseEntity,
        amountPaise: Long,
        date: String,
        reason: String,
        payers: List<ExpensePayerInputDto>,
        participantIds: List<String>
    ): Result<Unit> = runCatching {
        api.refundExpense(
            tripId,
            original.id,
            ExpenseRefundDto(
                id = UUID.randomUUID().toString(),
                totalAmountPaise = amountPaise,
                expenseDate = date,
                title = "Refund: ${original.title}",
                reason = reason.ifBlank { null },
                splitMethod = "equal",
                payers = payers,
                participantIds = participantIds,
                idempotencyKey = "ref-${UUID.randomUUID()}"
            )
        )
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun recordSettlement(
        tripId: String,
        fromUserId: String,
        toUserId: String,
        amountPaise: Long,
        reference: String?,
        note: String?
    ): Result<Unit> = runCatching {
        api.recordSettlement(
            tripId,
            SettlementCreateDto(
                fromUserId = fromUserId,
                toUserId = toUserId,
                amountPaise = amountPaise,
                paymentReference = reference?.ifBlank { null },
                note = note?.ifBlank { null },
                idempotencyKey = "stl-${UUID.randomUUID()}"
            )
        )
        refreshTripBundle(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun confirmSettlement(tripId: String, settlementId: String, decision: String, note: String?): Result<Unit> =
        runCatching {
            api.confirmSettlement(tripId, settlementId, SettlementConfirmDto(decision, note?.ifBlank { null }))
            refreshTripBundle(tripId)
            Unit
        }.recoverCatching { throw readableError(it, gson) }

    suspend fun getGroupReport(tripId: String): Result<GroupReportDto> = runCatching {
        api.getGroupReport(tripId)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun getIndividualReport(tripId: String, memberId: String?): Result<IndividualReportDto> = runCatching {
        api.getIndividualReport(tripId, memberId)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun getAuditLogs(tripId: String): Result<List<AuditLogDto>> = runCatching {
        api.getAuditLogs(tripId)
    }.recoverCatching { throw readableError(it, gson) }

    // --- Google Drive OAuth ---

    suspend fun getDriveStatus(tripId: String): Result<DriveConnectionStatusDto> = runCatching {
        api.getDriveStatus(tripId)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun createDriveConnectUrl(tripId: String): Result<DriveConnectUrlDto> = runCatching {
        api.createDriveConnectUrl(tripId)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun disconnectDrive(tripId: String): Result<Unit> = runCatching {
        api.disconnectDrive(tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    fun resolveMediaUrl(downloadUrl: String): String {
        val base = if (BuildConfig.DEBUG) sessionStore.cachedBaseUrl else BuildConfig.DEFAULT_BASE_URL
        return DriveMediaHelper.resolveContentUrl(base, downloadUrl)
    }

    /** Direct PUT to Google Drive resumable upload session URI (no TripLedger JWT attached). */
    private suspend fun putBinaryToDriveUploadUrl(uploadUrl: String, bytes: ByteArray, mimeType: String): String =
        withContext(Dispatchers.IO) {
            val req = Request.Builder()
                .url(uploadUrl)
                .put(bytes.toRequestBody(mimeType.toMediaType()))
                .header("Content-Type", mimeType)
                .build()
            storageClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) {
                    throw Exception("Google Drive upload failed (HTTP ${resp.code}).")
                }
                DriveMediaHelper.extractDriveFileId(resp.body?.string())
            }
        }

    /**
     * Download authenticated media using 2 MB HTTP Range chunks, validating Content-Range and total length,
     * and atomically caching the completed bytes in app-private storage.
     */
    suspend fun downloadBinary(
        downloadUrl: String,
        tripId: String? = null,
        entityId: String? = null,
        expectedSizeBytes: Long? = null
    ): Result<ByteArray> = runCatching {
        withContext(Dispatchers.IO) {
            val resolved = resolveMediaUrl(downloadUrl)
            val cacheFile = if (!tripId.isNullOrBlank() && !entityId.isNullOrBlank()) {
                val versionKey = expectedSizeBytes?.toString() ?: "v1"
                DriveMediaHelper.mediaCacheFile(context.cacheDir, tripId, entityId, versionKey)
            } else null

            if (cacheFile != null && cacheFile.isFile && cacheFile.length() > 0L) {
                if (expectedSizeBytes == null || cacheFile.length() == expectedSizeBytes) {
                    return@withContext cacheFile.readBytes()
                }
            }

            val isApiProxy = resolved.contains("/trips/") && resolved.contains("/content")
            if (!isApiProxy) {
                // Legacy external signed URL path
                val req = Request.Builder().url(resolved).get().build()
                val bytes = storageClient.newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) throw Exception("Cloud download failed (HTTP ${resp.code}).")
                    resp.body?.bytes() ?: throw Exception("Empty file received.")
                }
                if (cacheFile != null) DriveMediaHelper.writeAtomicCacheFile(cacheFile, bytes)
                return@withContext bytes
            }

            val out = ByteArrayOutputStream()
            var offset = 0L
            var totalSize: Long? = expectedSizeBytes?.takeIf { it > 0L }

            while (true) {
                val rangeEnd = if (totalSize != null) {
                    DriveMediaHelper.nextRangeChunk(offset, totalSize, DRIVE_RANGE_CHUNK_BYTES).second
                } else {
                    offset + DRIVE_RANGE_CHUNK_BYTES - 1L
                }
                val req = Request.Builder()
                    .url(resolved)
                    .get()
                    .header("Range", "bytes=$offset-$rangeEnd")
                    .build()

                val chunkBytes = authClient.newCall(req).execute().use { resp ->
                    when (resp.code) {
                        206 -> {
                            val cr = DriveMediaHelper.parseContentRange(resp.header("Content-Range"))
                            if (cr.start != offset) {
                                throw Exception("Server returned unexpected range start.")
                            }
                            if (totalSize != null && cr.total != totalSize) {
                                throw Exception("Server reported inconsistent file size.")
                            }
                            totalSize = cr.total
                            val body = resp.body?.bytes() ?: throw Exception("Empty chunk received.")
                            if (body.size.toLong() != cr.length) {
                                throw Exception("Downloaded chunk was truncated.")
                            }
                            body
                        }
                        200 -> {
                            val body = resp.body?.bytes() ?: throw Exception("Empty file received.")
                            if (offset != 0L) throw Exception("Server ignored Range header on non-zero offset.")
                            totalSize = body.size.toLong()
                            body
                        }
                        401 -> throw Exception("Session expired. Please log in again.")
                        403 -> throw Exception("You do not have access to this file.")
                        404 -> throw Exception("File not found.")
                        416 -> throw Exception("Requested file range could not be satisfied.")
                        503 -> throw Exception("Google Drive is disconnected for this trip.")
                        else -> throw Exception("Cloud download failed (HTTP ${resp.code}).")
                    }
                }
                out.write(chunkBytes)
                offset += chunkBytes.size.toLong()
                if (totalSize != null && offset >= totalSize!!) break
                if (chunkBytes.isEmpty()) break
            }

            val finalBytes = out.toByteArray()
            if (totalSize != null && finalBytes.size.toLong() != totalSize) {
                throw Exception("Downloaded file size did not match expected size.")
            }
            if (cacheFile != null) {
                DriveMediaHelper.writeAtomicCacheFile(cacheFile, finalBytes)
            }
            finalBytes
        }
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun createMemory(
        tripId: String,
        caption: String,
        place: String?,
        stopId: String?,
        date: String,
        media: UploadMediaFile?
    ): Result<Unit> = runCatching {
        val dto = if (media != null) {
            val auth = api.requestMemoryUploadUrl(
                tripId,
                MediaUploadUrlRequestDto(
                    filename = media.filename,
                    mimeType = media.mimeType,
                    fileSizeBytes = media.bytes.size.toLong()
                )
            )
            val driveFileId = putBinaryToDriveUploadUrl(auth.uploadUrl, media.bytes, auth.mimeType)
            api.createMemory(
                tripId,
                TripMemoryCreateDto(
                    id = auth.entityId,
                    caption = caption.trim(),
                    place = place?.ifBlank { null },
                    stopId = stopId?.ifBlank { null },
                    memoryDate = date,
                    driveFileId = driveFileId,
                    fileSizeBytes = auth.fileSizeBytes,
                    originalFilename = media.filename,
                    mimeType = auth.mimeType
                )
            )
        } else {
            api.createMemory(
                tripId,
                TripMemoryCreateDto(
                    caption = caption.trim(),
                    place = place?.ifBlank { null },
                    stopId = stopId?.ifBlank { null },
                    memoryDate = date
                )
            )
        }
        db.memoryDao().upsert(dto.toEntity())
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun refreshMemoryDownloadUrl(tripId: String, memory: MemoryEntity): Result<String> = runCatching {
        val fresh = api.getMemoryDownloadUrl(tripId, memory.id)
        db.memoryDao().upsert(
            memory.copy(downloadUrl = fresh.downloadUrl, downloadUrlExpiresAt = fresh.expiresAt)
        )
        fresh.downloadUrl
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun deleteMemory(tripId: String, memoryId: String): Result<Unit> = runCatching {
        api.deleteMemory(tripId, memoryId)
        db.memoryDao().deleteById(memoryId)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun createTicket(
        tripId: String,
        title: String,
        ticketType: String,
        provider: String?,
        pnrOrRef: String?,
        travelDate: String,
        travelTime: String?,
        notes: String?,
        media: UploadMediaFile?
    ): Result<Unit> = runCatching {
        val dto = if (media != null) {
            val auth = api.requestTicketUploadUrl(
                tripId,
                MediaUploadUrlRequestDto(
                    filename = media.filename,
                    mimeType = media.mimeType,
                    fileSizeBytes = media.bytes.size.toLong()
                )
            )
            val driveFileId = putBinaryToDriveUploadUrl(auth.uploadUrl, media.bytes, auth.mimeType)
            api.createTicket(
                tripId,
                TripTicketCreateDto(
                    id = auth.entityId,
                    title = title.trim(),
                    ticketType = ticketType,
                    provider = provider?.ifBlank { null },
                    pnrOrRef = pnrOrRef?.ifBlank { null },
                    travelDate = travelDate,
                    travelTime = travelTime?.ifBlank { null },
                    notes = notes?.ifBlank { null },
                    driveFileId = driveFileId,
                    fileSizeBytes = auth.fileSizeBytes,
                    originalFilename = media.filename,
                    mimeType = auth.mimeType
                )
            )
        } else {
            api.createTicket(
                tripId,
                TripTicketCreateDto(
                    title = title.trim(),
                    ticketType = ticketType,
                    provider = provider?.ifBlank { null },
                    pnrOrRef = pnrOrRef?.ifBlank { null },
                    travelDate = travelDate,
                    travelTime = travelTime?.ifBlank { null },
                    notes = notes?.ifBlank { null }
                )
            )
        }
        db.ticketDao().upsert(dto.toEntity())
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun refreshTicketDownloadUrl(tripId: String, ticket: TicketEntity): Result<String> = runCatching {
        val fresh = api.getTicketDownloadUrl(tripId, ticket.id)
        db.ticketDao().upsert(
            ticket.copy(downloadUrl = fresh.downloadUrl, downloadUrlExpiresAt = fresh.expiresAt)
        )
        fresh.downloadUrl
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun deleteTicket(tripId: String, ticketId: String): Result<Unit> = runCatching {
        api.deleteTicket(tripId, ticketId)
        db.ticketDao().deleteById(ticketId)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun createStop(tripId: String, title: String, scheduledTime: String?): Result<Unit> = runCatching {
        val dto = api.createStop(tripId, TripStopCreateDto(title.trim(), scheduledTime?.ifBlank { null }))
        db.tripStopDao().upsert(dto.toEntity())
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun toggleStopCovered(tripId: String, stop: TripStopEntity): Result<Unit> = runCatching {
        val dto = api.updateStop(tripId, stop.id, TripStopUpdateDto(isCovered = !stop.isCovered))
        db.tripStopDao().upsert(dto.toEntity())
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun updateStop(tripId: String, stopId: String, title: String, scheduledTime: String?): Result<Unit> = runCatching {
        val dto = api.updateStop(
            tripId,
            stopId,
            TripStopUpdateDto(title = title.trim(), scheduledTime = scheduledTime?.trim().orEmpty())
        )
        db.tripStopDao().upsert(dto.toEntity())
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun moveStop(tripId: String, stopId: String, direction: String): Result<Unit> = runCatching {
        val stops = api.moveStop(tripId, stopId, MoveStopDto(direction)).map { it.toEntity() }
        db.tripStopDao().deleteForTrip(tripId)
        db.tripStopDao().upsertAll(stops)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun deleteStop(tripId: String, stopId: String): Result<Unit> = runCatching {
        api.deleteStop(tripId, stopId)
        db.tripStopDao().deleteById(stopId)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun discardPendingOpAndRefresh(op: PendingSyncOpEntity): Result<Unit> = runCatching {
        db.pendingSyncDao().deleteById(op.opId)
        db.expenseDao().deleteById(op.entityId)
        refreshTripBundle(op.tripId)
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun getExpenseOnce(id: String): ExpenseEntity? = db.expenseDao().getById(id)

    fun enqueueSync() {
        val req = OneTimeWorkRequestBuilder<SyncWorker>()
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .build()
        workManager.enqueueUniqueWork("tripledger_sync", ExistingWorkPolicy.REPLACE, req)
    }

    fun decodePayers(json: String): List<ExpensePayerDto> =
        gson.fromJson(json, object : TypeToken<List<ExpensePayerDto>>() {}.type) ?: emptyList()

    fun decodeShares(json: String): List<ExpenseShareDto> =
        gson.fromJson(json, object : TypeToken<List<ExpenseShareDto>>() {}.type) ?: emptyList()

    fun decodeAdvanceAllocations(json: String): List<AdvanceAllocationDto> =
        gson.fromJson(json, object : TypeToken<List<AdvanceAllocationDto>>() {}.type) ?: emptyList()

    fun decodeCommitmentParticipants(json: String): List<CommitmentParticipantDto> =
        gson.fromJson(json, object : TypeToken<List<CommitmentParticipantDto>>() {}.type) ?: emptyList()

    fun decodeFundMemberSummaries(json: String): List<TripFundMemberSummaryDto> =
        gson.fromJson(json, object : TypeToken<List<TripFundMemberSummaryDto>>() {}.type) ?: emptyList()

    fun decodeFundTransactions(json: String): List<FundTransactionDto> =
        gson.fromJson(json, object : TypeToken<List<FundTransactionDto>>() {}.type) ?: emptyList()
}

private fun TripDto.toEntity() = TripEntity(
    id, name, destination, description, startDate, endDate, organizerId, currency, budgetPaise, myPersonalBudgetPaise, status, version, memberCount, role, updatedAt
)

private fun TripMemberDto.toEntity() = TripMemberEntity(tripId, userId, fullName, email, role, status, joinedAt)

fun ExpenseDto.toEntity(gson: Gson) = ExpenseEntity(
    id = id,
    tripId = tripId,
    scope = scope,
    ownerId = ownerId,
    fundingSource = fundingSource,
    title = title,
    description = description,
    category = category,
    totalAmountPaise = totalAmountPaise,
    expenseDate = expenseDate,
    splitMethod = splitMethod,
    isRefund = isRefund,
    refundOfExpenseId = refundOfExpenseId,
    status = status,
    version = version,
    payersJson = gson.toJson(payers),
    sharesJson = gson.toJson(shares),
    advanceAllocationsJson = gson.toJson(advanceAllocations),
    createdBy = createdBy,
    updatedBy = updatedBy,
    updatedAt = updatedAt,
    syncState = "synced"
)

private fun CommitmentDto.toEntity(gson: Gson) = CommitmentEntity(
    id, tripId, description, expectedAmountPaise, totalRequiredAdvancePaise, totalContributedPaise,
    currency, expectedDate, status, gson.toJson(participants)
)

private fun ContributionDto.toEntity() = ContributionEntity(
    id, tripId, commitmentId, contributorId, contributorName, amountPaise, advanceType,
    providerName, reconciledPaise, refundedPaise, reconciliationStatus, contributionDate, paymentReference, status
)

private fun TripFundOverviewDto.toEntity(gson: Gson) = TripFundEntity(
    tripId = tripId,
    id = id,
    name = name,
    currency = currency,
    managerId = managerId,
    status = status,
    totalContributionsPaise = totalContributionsPaise,
    totalProviderPaymentsPaise = totalProviderPaymentsPaise,
    totalRefundsPaise = totalRefundsPaise,
    currentBalancePaise = currentBalancePaise,
    totalAppliedToExpensesPaise = totalAppliedToExpensesPaise,
    totalUnreconciledPaymentsPaise = totalUnreconciledPaymentsPaise,
    memberSummariesJson = gson.toJson(memberSummaries),
    transactionsJson = gson.toJson(transactions)
)

private fun SettlementDto.toEntity() = SettlementEntity(
    id, tripId, fromUserId, fromUserName, toUserId, toUserName, amountPaise, paymentReference, note, status, recordedBy, createdAt
)

private fun TripMemoryDto.toEntity() = MemoryEntity(
    id, tripId, authorId, authorName, stopId, stopTitle, caption, place, memoryDate,
    objectPath, storageProvider, driveFileId, downloadUrl, downloadUrlExpiresAt, fileSizeBytes, originalFilename, storageStatus,
    photoBase64, mimeType, createdAt
)

private fun TripTicketDto.toEntity() = TicketEntity(
    id, tripId, addedBy, addedByName, title, ticketType, provider, pnrOrRef, travelDate, travelTime, notes,
    objectPath, storageProvider, driveFileId, downloadUrl, downloadUrlExpiresAt, fileSizeBytes, originalFilename, storageStatus,
    attachmentBase64, mimeType, createdAt
)

private fun TripStopDto.toEntity() = TripStopEntity(
    id, tripId, addedBy, title, stopOrder, isCovered, coveredAt, scheduledTime, createdAt
)
