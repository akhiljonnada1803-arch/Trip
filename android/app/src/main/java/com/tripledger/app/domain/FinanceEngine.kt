package com.tripledger.app.domain

import java.math.BigDecimal
import java.math.RoundingMode
import kotlin.math.abs

data class ShareAllocation(
    val userId: String,
    val sharePaise: Long,
    val percentageBps: Int? = null
)

data class PayerEntry(
    val userId: String,
    val amountPaise: Long
)

data class LedgerExpenseInput(
    val payers: List<PayerEntry>,
    val shares: List<ShareAllocation>,
    val appliedFundCredits: List<PayerEntry> = emptyList(),
    val isRefund: Boolean = false
)

data class LedgerSettlementInput(
    val fromUserId: String,
    val toUserId: String,
    val amountPaise: Long,
    val status: String
)

data class ComputedBalance(
    val userId: String,
    val paidPaise: Long,
    val sharePaise: Long,
    val appliedFundContributionsPaise: Long = 0L,
    val repaymentsReceivedPaise: Long,
    val repaymentsSentPaise: Long,
    val netBalancePaise: Long
)

data class ComputedSuggestion(
    val fromUserId: String,
    val toUserId: String,
    val amountPaise: Long
)

/**
 * Pure integer-paise financial engine mirroring backend `app/finance.py`.
 * Never uses Double/Float for money or percentages.
 */
object FinanceEngine {

    /** Parse a rupee text string (e.g. "123.45") into exact integer paise, or null if invalid. */
    fun parseRupeesToPaise(input: String): Long? {
        val cleaned = input.trim().replace(",", "").removePrefix("₹")
        if (cleaned.isEmpty()) return null
        return try {
            val bd = BigDecimal(cleaned).setScale(2, RoundingMode.UNNECESSARY)
            bd.movePointRight(2).longValueExact()
        } catch (_: Exception) {
            null
        }
    }

    /** Parse percentage text (e.g. "33.33") into integer basis points (10000 = 100.00%). */
    fun parsePercentToBps(input: String): Int? {
        val cleaned = input.trim().removeSuffix("%")
        if (cleaned.isEmpty()) return null
        return try {
            val bd = BigDecimal(cleaned).setScale(2, RoundingMode.UNNECESSARY)
            bd.movePointRight(2).intValueExact()
        } catch (_: Exception) {
            null
        }
    }

    /** Format integer paise deterministically, e.g. 123456 -> "₹1,234.56", -5000 -> "-₹50.00". */
    fun formatPaise(paise: Long, currencySymbol: String = "₹", showPlus: Boolean = false): String {
        val sign = when {
            paise < 0 -> "-"
            paise > 0 && showPlus -> "+"
            else -> ""
        }
        val absVal = abs(paise)
        val rupees = absVal / 100
        val frac = (absVal % 100).toString().padStart(2, '0')
        val formattedRupees = formatIndianGrouping(rupees)
        return "$sign$currencySymbol$formattedRupees.$frac"
    }

    fun paiseToPlainRupees(paise: Long): String {
        if (paise == 0L) return "0.00"
        val bd = BigDecimal.valueOf(paise).movePointLeft(2)
        return bd.toPlainString()
    }

    fun bpsToPlainPercent(bps: Int): String =
        BigDecimal.valueOf(bps.toLong()).movePointLeft(2).stripTrailingZeros().toPlainString()

    private fun formatIndianGrouping(value: Long): String {
        val s = value.toString()
        if (s.length <= 3) return s
        val last3 = s.takeLast(3)
        var rest = s.dropLast(3)
        val chunks = mutableListOf<String>()
        while (rest.length > 2) {
            chunks.add(0, rest.takeLast(2))
            rest = rest.dropLast(2)
        }
        if (rest.isNotEmpty()) chunks.add(0, rest)
        return chunks.joinToString(",") + "," + last3
    }

    fun splitEqual(totalPaise: Long, participantIds: List<String>): Result<List<ShareAllocation>> {
        if (totalPaise <= 0) return Result.failure(IllegalArgumentException("Amount must be greater than zero."))
        if (participantIds.isEmpty()) return Result.failure(IllegalArgumentException("Select at least one participant."))
        if (participantIds.toSet().size != participantIds.size) {
            return Result.failure(IllegalArgumentException("Duplicate participants are not allowed."))
        }
        val ordered = participantIds.sorted()
        val base = totalPaise / ordered.size
        val rem = (totalPaise % ordered.size).toInt()
        return Result.success(
            ordered.mapIndexed { idx, id ->
                ShareAllocation(userId = id, sharePaise = base + if (idx < rem) 1L else 0L)
            }
        )
    }

    fun splitExact(totalPaise: Long, entries: List<Pair<String, Long>>): Result<List<ShareAllocation>> {
        if (totalPaise <= 0) return Result.failure(IllegalArgumentException("Amount must be greater than zero."))
        if (entries.isEmpty()) return Result.failure(IllegalArgumentException("Add at least one participant share."))
        if (entries.map { it.first }.toSet().size != entries.size) {
            return Result.failure(IllegalArgumentException("Duplicate participants are not allowed."))
        }
        if (entries.any { it.second < 0 }) {
            return Result.failure(IllegalArgumentException("Share amounts cannot be negative."))
        }
        val sum = entries.sumOf { it.second }
        if (sum != totalPaise) {
            return Result.failure(
                IllegalArgumentException("Exact shares total ${formatPaise(sum)} but expense is ${formatPaise(totalPaise)}.")
            )
        }
        return Result.success(
            entries.sortedBy { it.first }.map { ShareAllocation(userId = it.first, sharePaise = it.second) }
        )
    }

    fun splitPercentage(totalPaise: Long, entries: List<Pair<String, Int>>): Result<List<ShareAllocation>> {
        if (totalPaise <= 0) return Result.failure(IllegalArgumentException("Amount must be greater than zero."))
        if (entries.isEmpty()) return Result.failure(IllegalArgumentException("Add at least one participant percentage."))
        if (entries.map { it.first }.toSet().size != entries.size) {
            return Result.failure(IllegalArgumentException("Duplicate participants are not allowed."))
        }
        if (entries.any { it.second < 0 }) {
            return Result.failure(IllegalArgumentException("Percentages cannot be negative."))
        }
        val bpsSum = entries.sumOf { it.second }
        if (bpsSum != 10_000) {
            return Result.failure(
                IllegalArgumentException("Percentages must total 100% (currently ${bpsToPlainPercent(bpsSum)}%).")
            )
        }
        val floors = mutableMapOf<String, Long>()
        val bpsMap = mutableMapOf<String, Int>()
        val remainders = mutableListOf<Pair<Long, String>>()
        for ((uid, bps) in entries) {
            val num = totalPaise * bps.toLong()
            floors[uid] = num / 10_000L
            bpsMap[uid] = bps
            remainders.add((num % 10_000L) to uid)
        }
        val leftover = (totalPaise - floors.values.sum()).toInt()
        remainders.sortWith(compareByDescending<Pair<Long, String>> { it.first }.thenBy { it.second })
        for (i in 0 until leftover) {
            val uid = remainders[i].second
            floors[uid] = (floors[uid] ?: 0L) + 1L
        }
        return Result.success(
            floors.keys.sorted().map { uid ->
                ShareAllocation(
                    userId = uid,
                    sharePaise = floors[uid] ?: 0L,
                    percentageBps = bpsMap[uid]
                )
            }
        )
    }

    fun validatePayers(totalPaise: Long, payers: List<PayerEntry>): Result<Unit> {
        if (totalPaise <= 0) return Result.failure(IllegalArgumentException("Amount must be greater than zero."))
        if (payers.isEmpty()) return Result.failure(IllegalArgumentException("Select at least one payer."))
        if (payers.map { it.userId }.toSet().size != payers.size) {
            return Result.failure(IllegalArgumentException("Duplicate payers are not allowed."))
        }
        if (payers.any { it.amountPaise <= 0 }) {
            return Result.failure(IllegalArgumentException("Each payer amount must be positive."))
        }
        val funded = payers.sumOf { it.amountPaise }
        if (funded != totalPaise) {
            return Result.failure(
                IllegalArgumentException("Payers funded ${formatPaise(funded)} but expense is ${formatPaise(totalPaise)}.")
            )
        }
        return Result.success(Unit)
    }

    /**
     * Net = paid (incl. reconciled direct advances once) - share
     *       + applied_common_fund_contributions + confirmed_sent - confirmed_received.
     * Matches backend finance.py; unspent fund contributions & unreconciled advances excluded.
     */
    fun calculateBalances(
        memberIds: Collection<String>,
        expenses: List<LedgerExpenseInput>,
        settlements: List<LedgerSettlementInput>
    ): List<ComputedBalance> {
        val allIds = memberIds.toMutableSet()
        val paid = mutableMapOf<String, Long>()
        val share = mutableMapOf<String, Long>()
        val fundCredit = mutableMapOf<String, Long>()
        val received = mutableMapOf<String, Long>()
        val sent = mutableMapOf<String, Long>()

        for (exp in expenses) {
            val sign = if (exp.isRefund) -1L else 1L
            for (p in exp.payers) {
                allIds.add(p.userId)
                paid[p.userId] = (paid[p.userId] ?: 0L) + sign * p.amountPaise
            }
            for (fc in exp.appliedFundCredits) {
                allIds.add(fc.userId)
                fundCredit[fc.userId] = (fundCredit[fc.userId] ?: 0L) + sign * fc.amountPaise
            }
            for (s in exp.shares) {
                allIds.add(s.userId)
                share[s.userId] = (share[s.userId] ?: 0L) + sign * s.sharePaise
            }
        }
        for (st in settlements) {
            allIds.add(st.fromUserId)
            allIds.add(st.toUserId)
            if (st.status == "confirmed") {
                sent[st.fromUserId] = (sent[st.fromUserId] ?: 0L) + st.amountPaise
                received[st.toUserId] = (received[st.toUserId] ?: 0L) + st.amountPaise
            }
        }
        val results = allIds.sorted().map { uid ->
            val p = paid[uid] ?: 0L
            val s = share[uid] ?: 0L
            val fc = fundCredit[uid] ?: 0L
            val r = received[uid] ?: 0L
            val sn = sent[uid] ?: 0L
            ComputedBalance(uid, p, s, fc, r, sn, p - s + fc + sn - r)
        }
        check(results.sumOf { it.netBalancePaise } == 0L) { "Ledger imbalance detected." }
        return results
    }

    fun allocateProRataLargestRemainder(
        totalToAllocatePaise: Long,
        availableByMember: Map<String, Long>
    ): Result<Map<String, Long>> {
        if (totalToAllocatePaise <= 0) return Result.failure(IllegalArgumentException("Amount must be positive."))
        val positive = availableByMember.filterValues { it > 0L }
        val poolTotal = positive.values.sum()
        if (poolTotal < totalToAllocatePaise) {
            return Result.failure(IllegalArgumentException("Insufficient unapplied common fund balance."))
        }
        val floors = mutableMapOf<String, Long>()
        val remainders = mutableListOf<Pair<Long, String>>()
        for ((uid, avail) in positive) {
            val num = totalToAllocatePaise * avail
            floors[uid] = num / poolTotal
            remainders.add((num % poolTotal) to uid)
        }
        val leftover = (totalToAllocatePaise - floors.values.sum()).toInt()
        remainders.sortWith(compareByDescending<Pair<Long, String>> { it.first }.thenBy { it.second })
        for (i in 0 until leftover) {
            val uid = remainders[i].second
            floors[uid] = (floors[uid] ?: 0L) + 1L
        }
        return Result.success(floors.filterValues { it > 0L }.toSortedMap())
    }

    fun suggestSettlements(balances: List<ComputedBalance>): List<ComputedSuggestion> {
        val debtors = balances.filter { it.netBalancePaise < 0 }
            .map { it.userId to -it.netBalancePaise }
            .sortedWith(compareByDescending<Pair<String, Long>> { it.second }.thenBy { it.first })
            .toMutableList()
        val creditors = balances.filter { it.netBalancePaise > 0 }
            .map { it.userId to it.netBalancePaise }
            .sortedWith(compareByDescending<Pair<String, Long>> { it.second }.thenBy { it.first })
            .toMutableList()
        val result = mutableListOf<ComputedSuggestion>()
        var di = 0
        var ci = 0
        while (di < debtors.size && ci < creditors.size) {
            val (dId, dAmt) = debtors[di]
            val (cId, cAmt) = creditors[ci]
            val transfer = minOf(dAmt, cAmt)
            if (transfer > 0) result.add(ComputedSuggestion(dId, cId, transfer))
            if (dAmt - transfer == 0L) di++ else debtors[di] = dId to (dAmt - transfer)
            if (cAmt - transfer == 0L) ci++ else creditors[ci] = cId to (cAmt - transfer)
        }
        return result
    }
}
