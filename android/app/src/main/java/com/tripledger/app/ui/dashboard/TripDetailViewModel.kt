package com.tripledger.app.ui.dashboard

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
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
import com.tripledger.app.data.local.TripMemberEntity
import com.tripledger.app.data.local.TripStopEntity
import com.tripledger.app.data.remote.AdvanceAllocationDto
import com.tripledger.app.data.remote.AuditLogDto
import com.tripledger.app.data.remote.CommitmentParticipantDto
import com.tripledger.app.data.remote.CommitmentParticipantInputDto
import com.tripledger.app.data.remote.DriveCallbackBus
import com.tripledger.app.data.remote.DriveConnectionStatusDto
import com.tripledger.app.data.remote.ExpensePayerDto
import com.tripledger.app.data.remote.ExpensePayerInputDto
import com.tripledger.app.data.remote.ExpenseShareDto
import com.tripledger.app.data.remote.FundTransactionDto
import com.tripledger.app.data.remote.GroupReportDto
import com.tripledger.app.data.remote.IndividualReportDto
import com.tripledger.app.data.remote.InvitationDto
import com.tripledger.app.data.remote.TripFundMemberSummaryDto
import com.tripledger.app.data.repository.AuthRepository
import com.tripledger.app.data.repository.TripRepository
import com.tripledger.app.data.repository.UploadMediaFile
import com.tripledger.app.domain.ComputedBalance
import com.tripledger.app.domain.ComputedSuggestion
import com.tripledger.app.domain.FinanceEngine
import com.tripledger.app.domain.LedgerExpenseInput
import com.tripledger.app.domain.LedgerSettlementInput
import com.tripledger.app.domain.PayerEntry
import com.tripledger.app.domain.ShareAllocation
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class TripComputedState(
    val balances: List<ComputedBalance> = emptyList(),
    val suggestions: List<ComputedSuggestion> = emptyList(),
    val totalActualExpensesPaise: Long = 0L,
    val totalContributionsPaise: Long = 0L,
    val totalUnreconciledDirectPaise: Long = 0L,
    val memberNames: Map<String, String> = emptyMap(),
    val memberStatuses: Map<String, String> = emptyMap()
)

data class TripDetailUiState(
    val loading: Boolean = false,
    val error: String? = null,
    val info: String? = null,
    val invitations: List<InvitationDto> = emptyList(),
    val groupReport: GroupReportDto? = null,
    val individualReport: IndividualReportDto? = null,
    val auditLogs: List<AuditLogDto> = emptyList(),
    val driveStatus: DriveConnectionStatusDto? = null
)

@HiltViewModel
class TripDetailViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val tripRepo: TripRepository,
    private val sessionStore: SessionStore,
    authRepo: AuthRepository
) : ViewModel() {

    val tripId: String = checkNotNull(savedStateHandle["tripId"])

    val session = authRepo.sessionFlow.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), null)
    val allTrips: StateFlow<List<TripEntity>> = tripRepo.observeTrips()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())
    val trip: StateFlow<TripEntity?> = tripRepo.observeTrip(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), null)
    val members: StateFlow<List<TripMemberEntity>> = tripRepo.observeMembers(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())
    val expenses: StateFlow<List<ExpenseEntity>> = tripRepo.observeExpenses(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())
    val commitments: StateFlow<List<CommitmentEntity>> = tripRepo.observeCommitments(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())
    val contributions: StateFlow<List<ContributionEntity>> = tripRepo.observeContributions(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())
    val tripFund: StateFlow<TripFundEntity?> = tripRepo.observeTripFund(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), null)
    val settlements: StateFlow<List<SettlementEntity>> = tripRepo.observeSettlements(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())
    val memories: StateFlow<List<MemoryEntity>> = tripRepo.observeMemories(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())
    val tickets: StateFlow<List<TicketEntity>> = tripRepo.observeTickets(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())
    val stops: StateFlow<List<TripStopEntity>> = tripRepo.observeStops(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())
    val pendingOps: StateFlow<List<PendingSyncOpEntity>> = tripRepo.observeTripPendingOps(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())

    val computed: StateFlow<TripComputedState> = combine(
        members, expenses, contributions, settlements
    ) { m, e, ctrs, s ->
        val names = m.associate { it.userId to it.fullName }
        val statuses = m.associate { it.userId to it.status }
        // Only SHARED posted expenses enter group settlement balances (personal always offsets to 0).
        val sharedExpenses = e.filter { it.scope == "shared" }
        val ledgerExpenses = sharedExpenses.map { exp ->
            val payers = decodePayers(exp.payersJson).map { PayerEntry(it.userId, it.amountPaise) }.toMutableList()
            val fundCredits = mutableListOf<PayerEntry>()
            for (aa in decodeAdvanceAllocations(exp.advanceAllocationsJson)) {
                if (aa.sourceType == "direct_provider") {
                    aa.memberCreditBreakdown.forEach { (uid, amt) -> payers.add(PayerEntry(uid, amt)) }
                } else {
                    aa.memberCreditBreakdown.forEach { (uid, amt) -> fundCredits.add(PayerEntry(uid, amt)) }
                }
            }
            LedgerExpenseInput(
                payers = payers,
                shares = decodeShares(exp.sharesJson).map { ShareAllocation(it.userId, it.sharePaise, it.percentageBps) },
                appliedFundCredits = fundCredits,
                isRefund = exp.isRefund
            )
        }
        val ledgerSettlements = s.map { LedgerSettlementInput(it.fromUserId, it.toUserId, it.amountPaise, it.status) }
        val balances = runCatching { FinanceEngine.calculateBalances(statuses.keys, ledgerExpenses, ledgerSettlements) }
            .getOrDefault(emptyList())
        val suggestions = FinanceEngine.suggestSettlements(balances)
        val totalActual = sharedExpenses.sumOf { if (it.isRefund) -it.totalAmountPaise else it.totalAmountPaise }
        val totalContrib = ctrs.filter { it.status != "refunded" }.sumOf { it.amountPaise }
        val totalUnrecDirect = ctrs
            .filter { it.advanceType == "direct_provider" }
            .sumOf { (it.amountPaise - it.reconciledPaise - it.refundedPaise).coerceAtLeast(0L) }
        TripComputedState(balances, suggestions, totalActual, totalContrib, totalUnrecDirect, names, statuses)
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), TripComputedState())

    private val _uiState = MutableStateFlow(TripDetailUiState())
    val uiState: StateFlow<TripDetailUiState> = _uiState.asStateFlow()

    init {
        viewModelScope.launch { sessionStore.saveLastTripId(tripId) }
        viewModelScope.launch {
            DriveCallbackBus.events.collect { event ->
                if (event.tripId == tripId) {
                    // Always verify Drive status with FastAPI; never trust deep-link query params alone.
                    refreshDriveStatus(showConfirmation = true)
                }
            }
        }
        refreshAll()
    }

    fun clearMessage() = _uiState.update { it.copy(error = null, info = null) }

    fun decodePayers(json: String): List<ExpensePayerDto> = tripRepo.decodePayers(json)
    fun decodeShares(json: String): List<ExpenseShareDto> = tripRepo.decodeShares(json)
    fun decodeAdvanceAllocations(json: String): List<AdvanceAllocationDto> = tripRepo.decodeAdvanceAllocations(json)
    fun decodeCommitmentParticipants(json: String): List<CommitmentParticipantDto> =
        tripRepo.decodeCommitmentParticipants(json)
    fun decodeFundMemberSummaries(json: String): List<TripFundMemberSummaryDto> =
        tripRepo.decodeFundMemberSummaries(json)
    fun decodeFundTransactions(json: String): List<FundTransactionDto> =
        tripRepo.decodeFundTransactions(json)

    fun refreshAll() {
        viewModelScope.launch {
            _uiState.update { it.copy(loading = true, error = null) }
            tripRepo.enqueueSync()
            // Run primary bundle and secondary reports/status in parallel instead of a 15-call waterfall.
            val bundleJob = launch {
                tripRepo.refreshTripBundle(tripId)
                    .onFailure { e -> _uiState.update { it.copy(error = "Showing cached data: ${e.message}") } }
            }
            val extrasJob = launch { loadExtras() }
            bundleJob.join()
            extrasJob.join()
            _uiState.update { it.copy(loading = false) }
        }
    }

    private suspend fun loadExtras() = kotlinx.coroutines.coroutineScope {
        launch { tripRepo.getAuditLogs(tripId).onSuccess { l -> _uiState.update { it.copy(auditLogs = l) } } }
        launch { tripRepo.getDriveStatus(tripId).onSuccess { ds -> _uiState.update { it.copy(driveStatus = ds) } } }
        if (trip.value?.role == "organizer") {
            launch { tripRepo.listInvitations(tripId).onSuccess { i -> _uiState.update { it.copy(invitations = i) } } }
        }
        // Load heavier reports lazily in background without blocking main spinner.
        viewModelScope.launch {
            tripRepo.getGroupReport(tripId).onSuccess { r -> _uiState.update { it.copy(groupReport = r) } }
        }
        viewModelScope.launch {
            tripRepo.getIndividualReport(tripId, null).onSuccess { r -> _uiState.update { it.copy(individualReport = r) } }
        }
    }

    fun refreshDriveStatus(showConfirmation: Boolean = false) {
        viewModelScope.launch {
            tripRepo.getDriveStatus(tripId)
                .onSuccess { ds ->
                    _uiState.update {
                        it.copy(
                            driveStatus = ds,
                            info = if (showConfirmation && ds.connected) "Google Drive connected!" else it.info
                        )
                    }
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun connectGoogleDrive(onOpenAuthUrl: (String) -> Unit) {
        viewModelScope.launch {
            tripRepo.createDriveConnectUrl(tripId)
                .onSuccess { dto -> onOpenAuthUrl(dto.authUrl) }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun disconnectGoogleDrive() {
        viewModelScope.launch {
            tripRepo.disconnectDrive(tripId)
                .onSuccess {
                    _uiState.update { it.copy(info = "Google Drive disconnected.") }
                    refreshDriveStatus()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun resolveMediaUrl(url: String): String = tripRepo.resolveMediaUrl(url)

    fun loadInvitations() {
        viewModelScope.launch {
            tripRepo.listInvitations(tripId)
                .onSuccess { i -> _uiState.update { it.copy(invitations = i) } }
        }
    }

    fun loadIndividualReport(memberId: String) {
        viewModelScope.launch {
            tripRepo.getIndividualReport(tripId, memberId)
                .onSuccess { r -> _uiState.update { it.copy(individualReport = r) } }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun changeTripStatus(status: String, reason: String? = null) {
        viewModelScope.launch {
            tripRepo.changeTripStatus(tripId, status, reason)
                .onSuccess {
                    _uiState.update { it.copy(info = "Trip marked $status.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun updateTripBudget(budgetPaise: Long) {
        viewModelScope.launch {
            tripRepo.updateTripBudget(tripId, budgetPaise)
                .onSuccess {
                    _uiState.update {
                        it.copy(info = if (budgetPaise == 0L) "Trip budget cleared." else "Trip budget updated to ${FinanceEngine.formatPaise(budgetPaise)}.")
                    }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun updateTrip(name: String, destination: String, startDate: String, endDate: String) {
        if (name.isBlank() || destination.isBlank()) {
            _uiState.update { it.copy(error = "Trip name and destination are required.") }
            return
        }
        viewModelScope.launch {
            tripRepo.updateTrip(tripId, name, destination, startDate, endDate)
                .onSuccess { _uiState.update { it.copy(info = "Trip updated.") } }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun deleteTrip(onDeleted: () -> Unit) {
        viewModelScope.launch {
            tripRepo.deleteTrip(tripId)
                .onSuccess {
                    sessionStore.saveLastTripId(null)
                    onDeleted()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun updateMyPersonalBudget(personalBudgetPaise: Long) {
        viewModelScope.launch {
            tripRepo.updateMyPersonalBudget(tripId, personalBudgetPaise)
                .onSuccess {
                    _uiState.update {
                        it.copy(info = if (personalBudgetPaise == 0L) "Personal budget cleared." else "Personal budget updated to ${FinanceEngine.formatPaise(personalBudgetPaise)}.")
                    }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun createInvitation(email: String?) {
        viewModelScope.launch {
            tripRepo.createInvitation(tripId, email)
                .onSuccess { inv ->
                    _uiState.update { it.copy(info = "Invite token created: ${inv.token}") }
                    loadInvitations()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun revokeInvitation(invId: String) {
        viewModelScope.launch {
            tripRepo.revokeInvitation(tripId, invId)
                .onSuccess {
                    _uiState.update { it.copy(info = "Invitation revoked.") }
                    loadInvitations()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun removeMember(userId: String) {
        viewModelScope.launch {
            tripRepo.removeMember(tripId, userId)
                .onSuccess {
                    _uiState.update { it.copy(info = "Member removed. Financial history preserved.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun createCommitment(description: String, expectedDate: String, perPersonPaise: Long, advancePaise: Long, participantIds: List<String>) {
        if (description.isBlank() || perPersonPaise <= 0 || participantIds.isEmpty()) {
            _uiState.update { it.copy(error = "Enter description, positive per-person amount, and participants.") }
            return
        }
        viewModelScope.launch {
            val participants = participantIds.map {
                CommitmentParticipantInputDto(it, perPersonPaise, advancePaise.coerceAtLeast(0L))
            }
            tripRepo.createCommitment(tripId, description, expectedDate, participants)
                .onSuccess {
                    _uiState.update { it.copy(info = "Planned expense saved.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun updateCommitmentStatus(commitmentId: String, status: String) {
        viewModelScope.launch {
            tripRepo.updateCommitmentStatus(tripId, commitmentId, status)
                .onSuccess { loadExtras() }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun recordContribution(
        commitmentId: String?,
        contributorId: String,
        amountPaise: Long,
        date: String,
        reference: String,
        advanceType: String = "common_fund",
        providerName: String? = null
    ) {
        if (amountPaise <= 0) {
            _uiState.update { it.copy(error = "Advance amount must be greater than zero.") }
            return
        }
        viewModelScope.launch {
            tripRepo.recordContribution(
                tripId, commitmentId, contributorId, trip.value?.organizerId, amountPaise, date, reference, advanceType, providerName
            )
                .onSuccess {
                    _uiState.update { it.copy(info = "Advance recorded separately until reconciled.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun refundContribution(contributionId: String, amountPaise: Long, reason: String) {
        if (amountPaise <= 0) {
            _uiState.update { it.copy(error = "Refund amount must be positive.") }
            return
        }
        viewModelScope.launch {
            tripRepo.refundContribution(tripId, contributionId, amountPaise, reason)
                .onSuccess {
                    _uiState.update { it.copy(info = "Advance refund recorded.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    // --- Common Trip Fund ---

    fun createTripFund(name: String) {
        viewModelScope.launch {
            tripRepo.createTripFund(tripId, name, trip.value?.currency ?: "INR")
                .onSuccess {
                    _uiState.update { it.copy(info = "Common trip fund created.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun addFundContribution(memberId: String, amountPaise: Long, date: String, reference: String, note: String) {
        if (amountPaise <= 0) {
            _uiState.update { it.copy(error = "Contribution amount must be positive.") }
            return
        }
        viewModelScope.launch {
            tripRepo.addFundContribution(tripId, memberId, amountPaise, date, reference, note)
                .onSuccess {
                    _uiState.update { it.copy(info = "Common fund contribution recorded (excluded from settlements until spent).") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun recordProviderPayment(providerName: String, amountPaise: Long, date: String, reference: String, note: String) {
        if (providerName.isBlank() || amountPaise <= 0) {
            _uiState.update { it.copy(error = "Enter provider name and positive amount.") }
            return
        }
        viewModelScope.launch {
            tripRepo.recordProviderPayment(tripId, providerName, amountPaise, date, reference, note)
                .onSuccess {
                    _uiState.update { it.copy(info = "Fund provider payment recorded (unreconciled).") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun recordFundRefund(relatedTxId: String?, providerName: String?, amountPaise: Long, date: String, note: String) {
        if (amountPaise <= 0) {
            _uiState.update { it.copy(error = "Refund amount must be positive.") }
            return
        }
        viewModelScope.launch {
            tripRepo.recordFundRefund(tripId, relatedTxId, providerName, amountPaise, date, null, note)
                .onSuccess {
                    _uiState.update { it.copy(info = "Fund refund recorded.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun convertExpenseScope(expense: ExpenseEntity, targetScope: String, participantIds: List<String>, reason: String) {
        viewModelScope.launch {
            val ownerId = if (targetScope == "personal") session.value?.userId else expense.ownerId
            tripRepo.convertExpenseScope(tripId, expense, targetScope, ownerId, participantIds, reason)
                .onSuccess {
                    _uiState.update { it.copy(info = "Expense converted to $targetScope.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun recordSettlement(fromUserId: String, toUserId: String, amountPaise: Long, reference: String, note: String) {
        if (amountPaise <= 0) {
            _uiState.update { it.copy(error = "Repayment amount must be positive.") }
            return
        }
        viewModelScope.launch {
            tripRepo.recordSettlement(tripId, fromUserId, toUserId, amountPaise, reference, note)
                .onSuccess {
                    _uiState.update { it.copy(info = "Repayment recorded — awaiting receiver confirmation.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun confirmSettlement(settlementId: String, decision: String) {
        viewModelScope.launch {
            tripRepo.confirmSettlement(tripId, settlementId, decision, null)
                .onSuccess {
                    _uiState.update { it.copy(info = "Repayment $decision.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun voidExpense(expense: ExpenseEntity, reason: String) {
        if (reason.isBlank()) {
            _uiState.update { it.copy(error = "Provide a reason to void an expense.") }
            return
        }
        viewModelScope.launch {
            tripRepo.voidExpense(tripId, expense, reason)
                .onSuccess {
                    _uiState.update { it.copy(info = "Expense voided (preserved in audit history).") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun refundExpense(original: ExpenseEntity, amountPaise: Long, date: String, reason: String) {
        if (amountPaise <= 0) {
            _uiState.update { it.copy(error = "Refund amount must be positive.") }
            return
        }
        viewModelScope.launch {
            val origPayers = decodePayers(original.payersJson)
            val origShares = decodeShares(original.sharesJson)
            val payers = listOf(ExpensePayerInputDto(origPayers.first().userId, amountPaise))
            val partIds = origShares.map { it.userId }.ifEmpty { origPayers.map { it.userId } }
            tripRepo.refundExpense(tripId, original, amountPaise, date, reason, payers, partIds)
                .onSuccess {
                    _uiState.update { it.copy(info = "Refund recorded against original expense.") }
                    loadExtras()
                }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun keepServerVersion(op: PendingSyncOpEntity) {
        viewModelScope.launch {
            tripRepo.discardPendingOpAndRefresh(op)
                .onSuccess { _uiState.update { it.copy(info = "Local change discarded; server version restored.") } }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun syncNow() {
        tripRepo.enqueueSync()
        refreshAll()
    }

    fun createMemories(caption: String, place: String, stopId: String?, date: String, mediaFiles: List<UploadMediaFile>) {
        if (caption.isBlank() && mediaFiles.isEmpty()) {
            _uiState.update { it.copy(error = "Write a note or pick at least one photo.") }
            return
        }
        viewModelScope.launch {
            if (mediaFiles.isEmpty()) {
                tripRepo.createMemory(tripId, caption, place, stopId, date, null)
                    .onSuccess { _uiState.update { it.copy(info = "Memory saved!") } }
                    .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
                return@launch
            }
            var saved = 0
            var lastErr: String? = null
            if (mediaFiles.size > 1) {
                _uiState.update { it.copy(info = "Uploading ${mediaFiles.size} photos…", error = null) }
            }
            for (file in mediaFiles) {
                tripRepo.createMemory(tripId, caption, place, stopId, date, file)
                    .onSuccess { saved++ }
                    .onFailure { e -> lastErr = e.message }
            }
            _uiState.update {
                if (saved == mediaFiles.size) {
                    it.copy(info = if (saved == 1) "Photo saved!" else "Saved $saved photos!", error = null)
                } else {
                    it.copy(info = if (saved > 0) "Saved $saved of ${mediaFiles.size} photos." else null, error = lastErr)
                }
            }
        }
    }

    fun refreshMemoryUrl(memory: MemoryEntity) {
        viewModelScope.launch {
            tripRepo.refreshMemoryDownloadUrl(tripId, memory)
        }
    }

    fun deleteMemory(memory: MemoryEntity) {
        viewModelScope.launch {
            tripRepo.deleteMemory(tripId, memory.id)
                .onSuccess { _uiState.update { it.copy(info = "Memory removed.") } }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun createTicket(
        title: String,
        ticketType: String,
        travelDate: String,
        media: UploadMediaFile?
    ) {
        if (title.isBlank()) {
            _uiState.update { it.copy(error = "Give this ticket a title.") }
            return
        }
        viewModelScope.launch {
            tripRepo.createTicket(tripId, title, ticketType, null, null, travelDate, null, null, media)
                .onSuccess { _uiState.update { it.copy(info = "Ticket saved!") } }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun refreshTicketUrl(ticket: TicketEntity) {
        viewModelScope.launch {
            tripRepo.refreshTicketDownloadUrl(tripId, ticket)
        }
    }

    fun fetchTicketPdfBytes(ticket: TicketEntity, onReady: (ByteArray) -> Unit) {
        viewModelScope.launch {
            val url = if (ticket.downloadUrl.isNullOrBlank() || com.tripledger.app.ui.components.isUrlExpired(ticket.downloadUrlExpiresAt)) {
                tripRepo.refreshTicketDownloadUrl(tripId, ticket).getOrNull()
            } else {
                ticket.downloadUrl
            }
            if (url.isNullOrBlank()) {
                _uiState.update { it.copy(error = "Could not get PDF download link.") }
                return@launch
            }
            tripRepo.downloadBinary(
                downloadUrl = url,
                tripId = tripId,
                entityId = ticket.id,
                expectedSizeBytes = ticket.fileSizeBytes
            )
                .onSuccess(onReady)
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun deleteTicket(ticket: TicketEntity) {
        viewModelScope.launch {
            tripRepo.deleteTicket(tripId, ticket.id)
                .onSuccess { _uiState.update { it.copy(info = "Ticket removed.") } }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun createStop(title: String, scheduledTime: String) {
        if (title.isBlank()) {
            _uiState.update { it.copy(error = "Enter a stop name.") }
            return
        }
        viewModelScope.launch {
            tripRepo.createStop(tripId, title, scheduledTime)
                .onSuccess { _uiState.update { it.copy(info = "Stop added to trip plan!") } }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun toggleStopCovered(stop: TripStopEntity) {
        viewModelScope.launch {
            tripRepo.toggleStopCovered(tripId, stop)
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun updateStop(stopId: String, title: String, scheduledTime: String) {
        if (title.isBlank()) {
            _uiState.update { it.copy(error = "Enter a stop name.") }
            return
        }
        viewModelScope.launch {
            tripRepo.updateStop(tripId, stopId, title, scheduledTime)
                .onSuccess { _uiState.update { it.copy(info = "Stop updated.") } }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun moveStop(stopId: String, direction: String) {
        viewModelScope.launch {
            tripRepo.moveStop(tripId, stopId, direction)
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun deleteStop(stop: TripStopEntity) {
        viewModelScope.launch {
            tripRepo.deleteStop(tripId, stop.id)
                .onSuccess { _uiState.update { it.copy(info = "Stop removed.") } }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }
}
