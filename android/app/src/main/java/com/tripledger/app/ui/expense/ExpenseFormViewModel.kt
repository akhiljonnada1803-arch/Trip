package com.tripledger.app.ui.expense

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.tripledger.app.data.local.ContributionEntity
import com.tripledger.app.data.local.ExpenseEntity
import com.tripledger.app.data.local.TripMemberEntity
import com.tripledger.app.data.remote.AdvanceAllocationInputDto
import com.tripledger.app.data.remote.ExpensePayerInputDto
import com.tripledger.app.data.remote.FundTransactionDto
import com.tripledger.app.data.repository.AuthRepository
import com.tripledger.app.data.repository.TripRepository
import com.tripledger.app.domain.FinanceEngine
import com.tripledger.app.domain.PayerEntry
import com.tripledger.app.domain.ShareAllocation
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.util.UUID
import javax.inject.Inject

data class UnreconciledAdvanceOption(
    val sourceType: String, // common_fund | direct_provider
    val id: String,
    val label: String,
    val availablePaise: Long
)

data class ExpenseFormState(
    val existing: ExpenseEntity? = null,
    val scope: String = "shared", // personal | shared
    val tripBudgetPaise: Long? = null,
    val sharedSpentExclCurrentPaise: Long = 0L,
    val mySharedShareExclCurrentPaise: Long = 0L,
    val personalBudgetPaise: Long? = null,
    val personalSpentExclCurrentPaise: Long = 0L,
    val myUserId: String = "",
    val title: String = "",
    val description: String = "",
    val category: String = "food",
    val amountText: String = "",
    val date: String = LocalDate.now().toString(),
    val splitMethod: String = "equal", // equal | exact | percentage
    val multiPayer: Boolean = false,
    val singlePayerId: String = "",
    val payerAmounts: Map<String, String> = emptyMap(),
    val selectedParticipants: Set<String> = emptySet(),
    val exactShareTexts: Map<String, String> = emptyMap(),
    val percentTexts: Map<String, String> = emptyMap(),
    val selectedAdvanceAmounts: Map<String, String> = emptyMap(), // advanceId -> ₹ text
    val editReason: String = "",
    val error: String? = null,
    val saving: Boolean = false
)

@HiltViewModel
class ExpenseFormViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val tripRepo: TripRepository,
    private val authRepo: AuthRepository
) : ViewModel() {

    val tripId: String = checkNotNull(savedStateHandle["tripId"])
    private val expenseId: String? = savedStateHandle.get<String>("expenseId")?.takeIf { it != "new" }
    private val initialScope: String = savedStateHandle.get<String>("scope") ?: "shared"

    val members: StateFlow<List<TripMemberEntity>> = tripRepo.observeMembers(tripId)
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())

    private val _advanceOptions = MutableStateFlow<List<UnreconciledAdvanceOption>>(emptyList())
    val advanceOptions: StateFlow<List<UnreconciledAdvanceOption>> = _advanceOptions.asStateFlow()

    private val _state = MutableStateFlow(ExpenseFormState(scope = initialScope))
    val state: StateFlow<ExpenseFormState> = _state.asStateFlow()

    private var myUserId: String = ""

    init {
        viewModelScope.launch {
            myUserId = authRepo.sessionFlow.first().userId.orEmpty()
            val tripEntity = tripRepo.observeTrip(tripId).first()
            val allExps = tripRepo.observeExpenses(tripId).first()
            val sharedSpent = allExps
                .filter { it.scope == "shared" && it.id != expenseId }
                .sumOf { if (it.isRefund) -it.totalAmountPaise else it.totalAmountPaise }
            val mySharedShare = allExps
                .filter { it.scope == "shared" && it.id != expenseId }
                .sumOf { exp ->
                    val s = tripRepo.decodeShares(exp.sharesJson).firstOrNull { it.userId == myUserId }?.sharePaise ?: 0L
                    if (exp.isRefund) -s else s
                }
            val personalSpent = allExps
                .filter { it.scope == "personal" && it.ownerId == myUserId && it.id != expenseId }
                .sumOf { if (it.isRefund) -it.totalAmountPaise else it.totalAmountPaise }
            _state.update {
                it.copy(
                    tripBudgetPaise = tripEntity?.budgetPaise,
                    sharedSpentExclCurrentPaise = sharedSpent,
                    mySharedShareExclCurrentPaise = mySharedShare,
                    personalBudgetPaise = tripEntity?.myPersonalBudgetPaise,
                    personalSpentExclCurrentPaise = personalSpent,
                    myUserId = myUserId
                )
            }
            val memberList = tripRepo.observeMembers(tripId).first()
            val activeIds = memberList.filter { it.status == "active" }.map { it.userId }.toSet()

            // Load unreconciled common fund provider payments + direct provider advances
            val options = mutableListOf<UnreconciledAdvanceOption>()
            val fund = tripRepo.observeTripFund(tripId).first()
            if (fund != null) {
                val txs: List<FundTransactionDto> = tripRepo.decodeFundTransactions(fund.transactionsJson)
                txs.filter { it.txType == "provider_payment" && it.unreconciledPaise > 0 }.forEach { tx ->
                    options.add(
                        UnreconciledAdvanceOption(
                            sourceType = "common_fund",
                            id = tx.id,
                            label = "Fund → ${tx.providerName ?: "Provider"}",
                            availablePaise = tx.unreconciledPaise
                        )
                    )
                }
            }
            val ctrs: List<ContributionEntity> = tripRepo.observeContributions(tripId).first()
            ctrs.filter { it.advanceType == "direct_provider" }.forEach { c ->
                val avail = c.amountPaise - c.reconciledPaise - c.refundedPaise
                if (avail > 0) {
                    options.add(
                        UnreconciledAdvanceOption(
                            sourceType = "direct_provider",
                            id = c.id,
                            label = "${c.contributorName} → ${c.providerName ?: "Provider"}",
                            availablePaise = avail
                        )
                    )
                }
            }
            _advanceOptions.value = options

            if (expenseId != null) {
                val exp = tripRepo.getExpenseOnce(expenseId)
                if (exp != null) {
                    val payers = tripRepo.decodePayers(exp.payersJson)
                    val shares = tripRepo.decodeShares(exp.sharesJson)
                    _state.update {
                        it.copy(
                            existing = exp,
                            scope = exp.scope,
                            title = exp.title,
                            description = exp.description.orEmpty(),
                            category = exp.category,
                            amountText = FinanceEngine.paiseToPlainRupees(exp.totalAmountPaise),
                            date = exp.expenseDate,
                            splitMethod = exp.splitMethod,
                            multiPayer = payers.size > 1,
                            singlePayerId = payers.firstOrNull()?.userId ?: myUserId,
                            payerAmounts = payers.associate { p -> p.userId to FinanceEngine.paiseToPlainRupees(p.amountPaise) },
                            selectedParticipants = shares.map { s -> s.userId }.toSet(),
                            exactShareTexts = shares.associate { s -> s.userId to FinanceEngine.paiseToPlainRupees(s.sharePaise) },
                            percentTexts = shares.mapNotNull { s ->
                                s.percentageBps?.let { bps -> s.userId to FinanceEngine.bpsToPlainPercent(bps) }
                            }.toMap()
                        )
                    }
                    return@launch
                }
            }
            _state.update {
                it.copy(
                    singlePayerId = myUserId.ifBlank { activeIds.firstOrNull().orEmpty() },
                    selectedParticipants = activeIds
                )
            }
        }
    }

    fun update(transform: (ExpenseFormState) -> ExpenseFormState) =
        _state.update { transform(it).copy(error = null) }

    fun previewShares(s: ExpenseFormState): Result<List<ShareAllocation>> {
        val total = FinanceEngine.parseRupeesToPaise(s.amountText)
            ?: return Result.failure(IllegalArgumentException("Enter a valid amount (up to 2 decimals)."))
        if (s.scope == "personal") {
            return Result.success(listOf(ShareAllocation(myUserId.ifBlank { "me" }, total)))
        }
        val participants = s.selectedParticipants.toList()
        return when (s.splitMethod) {
            "equal" -> FinanceEngine.splitEqual(total, participants)
            "exact" -> {
                val entries = participants.map { uid ->
                    val paise = FinanceEngine.parseRupeesToPaise(s.exactShareTexts[uid].orEmpty())
                        ?: return Result.failure(IllegalArgumentException("Enter valid exact shares for all selected members."))
                    uid to paise
                }
                FinanceEngine.splitExact(total, entries)
            }
            "percentage" -> {
                val entries = participants.map { uid ->
                    val bps = FinanceEngine.parsePercentToBps(s.percentTexts[uid].orEmpty())
                        ?: return Result.failure(IllegalArgumentException("Enter valid percentages for all selected members."))
                    uid to bps
                }
                FinanceEngine.splitPercentage(total, entries)
            }
            else -> Result.failure(IllegalArgumentException("Unsupported split method."))
        }
    }

    fun save(onDone: () -> Unit) {
        val s = _state.value
        if (s.title.isBlank()) {
            _state.update { it.copy(error = "Enter an expense title.") }
            return
        }
        val totalPaise = FinanceEngine.parseRupeesToPaise(s.amountText)
        if (totalPaise == null || totalPaise <= 0L) {
            _state.update { it.copy(error = "Enter a positive amount in ₹ (up to 2 decimals).") }
            return
        }

        // Enforce trip (shared) or personal budget locally before saving (server re-enforces on sync).
        if (s.scope == "personal") {
            s.personalBudgetPaise?.let { cap ->
                if (s.personalSpentExclCurrentPaise + totalPaise > cap) {
                    val rem = (cap - s.personalSpentExclCurrentPaise).coerceAtLeast(0L)
                    _state.update {
                        it.copy(error = "Exceeds your personal budget of ${FinanceEngine.formatPaise(cap)} (${FinanceEngine.formatPaise(rem)} remaining).")
                    }
                    return
                }
            }
        } else {
            s.tripBudgetPaise?.let { cap ->
                if (s.sharedSpentExclCurrentPaise + totalPaise > cap) {
                    val rem = (cap - s.sharedSpentExclCurrentPaise).coerceAtLeast(0L)
                    _state.update {
                        it.copy(error = "Exceeds trip budget of ${FinanceEngine.formatPaise(cap)} (${FinanceEngine.formatPaise(rem)} remaining).")
                    }
                    return
                }
            }
        }

        if (s.scope == "personal") {
            val owner = myUserId.ifBlank { s.singlePayerId }
            val nameMap = members.value.associate { it.userId to it.fullName }
            viewModelScope.launch {
                _state.update { it.copy(saving = true, error = null) }
                if (s.existing != null) {
                    tripRepo.updateExpenseOfflineFirst(
                        tripId = tripId,
                        existing = s.existing,
                        currentUserId = owner,
                        reason = s.editReason,
                        title = s.title,
                        description = s.description,
                        category = s.category,
                        totalAmountPaise = totalPaise,
                        expenseDate = s.date,
                        splitMethod = "exact",
                        payers = listOf(ExpensePayerInputDto(owner, totalPaise)),
                        computedShares = listOf(ShareAllocation(owner, totalPaise)),
                        participantIds = listOf(owner),
                        memberNames = nameMap
                    )
                } else {
                    tripRepo.saveExpenseOfflineFirst(
                        tripId = tripId,
                        currentUserId = owner,
                        scope = "personal",
                        title = s.title,
                        description = s.description,
                        category = s.category,
                        totalAmountPaise = totalPaise,
                        expenseDate = s.date,
                        splitMethod = "exact",
                        payers = listOf(ExpensePayerInputDto(owner, totalPaise)),
                        computedShares = listOf(ShareAllocation(owner, totalPaise)),
                        participantIds = listOf(owner),
                        memberNames = nameMap
                    )
                }
                onDone()
            }
            return
        }

        // Parse optional advance allocations (create mode)
        val allocs = mutableListOf<AdvanceAllocationInputDto>()
        if (s.existing == null) {
            for (opt in _advanceOptions.value) {
                val txt = s.selectedAdvanceAmounts[opt.id].orEmpty()
                if (txt.isNotBlank()) {
                    val amt = FinanceEngine.parseRupeesToPaise(txt)
                    if (amt == null || amt <= 0L || amt > opt.availablePaise) {
                        _state.update {
                            it.copy(error = "Invalid allocation for ${opt.label} (max ${FinanceEngine.formatPaise(opt.availablePaise)}).")
                        }
                        return
                    }
                    allocs.add(
                        AdvanceAllocationInputDto(
                            sourceType = opt.sourceType,
                            fundTransactionId = if (opt.sourceType == "common_fund") opt.id else null,
                            contributionId = if (opt.sourceType == "direct_provider") opt.id else null,
                            amountPaise = amt,
                            idempotencyKey = "aa-${UUID.randomUUID()}"
                        )
                    )
                }
            }
        }
        val allocSum = allocs.sumOf { it.amountPaise }
        val directNeeded = totalPaise - allocSum
        if (directNeeded < 0L) {
            _state.update { it.copy(error = "Selected advances exceed expense total.") }
            return
        }

        val payers = when {
            directNeeded == 0L -> emptyList()
            !s.multiPayer -> listOf(ExpensePayerInputDto(s.singlePayerId, directNeeded))
            else -> {
                s.payerAmounts.mapNotNull { (uid, txt) ->
                    if (txt.isBlank()) null else {
                        val p = FinanceEngine.parseRupeesToPaise(txt)
                        if (p == null) {
                            _state.update { it.copy(error = "Invalid payer amount entered.") }
                            return
                        }
                        if (p > 0) ExpensePayerInputDto(uid, p) else null
                    }
                }
            }
        }

        if (directNeeded > 0L) {
            val payerCheck = FinanceEngine.validatePayers(
                directNeeded,
                payers.map { PayerEntry(it.userId, it.amountPaise) }
            )
            if (payerCheck.isFailure) {
                _state.update { it.copy(error = payerCheck.exceptionOrNull()?.message) }
                return
            }
        }

        val sharesResult = previewShares(s)
        if (sharesResult.isFailure) {
            _state.update { it.copy(error = sharesResult.exceptionOrNull()?.message) }
            return
        }
        val computedShares = sharesResult.getOrThrow()
        val nameMap = members.value.associate { it.userId to it.fullName }

        viewModelScope.launch {
            _state.update { it.copy(saving = true, error = null) }
            if (s.existing != null) {
                tripRepo.updateExpenseOfflineFirst(
                    tripId = tripId,
                    existing = s.existing,
                    currentUserId = myUserId,
                    reason = s.editReason,
                    title = s.title,
                    description = s.description,
                    category = s.category,
                    totalAmountPaise = totalPaise,
                    expenseDate = s.date,
                    splitMethod = s.splitMethod,
                    payers = payers,
                    computedShares = computedShares,
                    participantIds = s.selectedParticipants.toList(),
                    memberNames = nameMap
                )
            } else {
                tripRepo.saveExpenseOfflineFirst(
                    tripId = tripId,
                    currentUserId = myUserId,
                    scope = "shared",
                    title = s.title,
                    description = s.description,
                    category = s.category,
                    totalAmountPaise = totalPaise,
                    expenseDate = s.date,
                    splitMethod = s.splitMethod,
                    payers = payers,
                    computedShares = computedShares,
                    participantIds = s.selectedParticipants.toList(),
                    memberNames = nameMap,
                    advanceAllocations = allocs
                )
            }
            onDone()
        }
    }
}
