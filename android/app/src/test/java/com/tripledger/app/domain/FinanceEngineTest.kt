package com.tripledger.app.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class FinanceEngineTest {

    @Test
    fun equalSplitDeterministicLargestRemainder() {
        val res = FinanceEngine.splitEqual(10_000L, listOf("c", "a", "b")).getOrThrow()
        assertEquals(listOf("a" to 3334L, "b" to 3333L, "c" to 3333L), res.map { it.userId to it.sharePaise })
        assertEquals(10_000L, res.sumOf { it.sharePaise })
    }

    @Test
    fun percentageSplitLargestRemainderTieBreak() {
        val res = FinanceEngine.splitPercentage(101L, listOf("b" to 3333, "a" to 3333, "c" to 3334)).getOrThrow()
        val map = res.associate { it.userId to it.sharePaise }
        assertEquals(mapOf("a" to 34L, "b" to 33L, "c" to 34L), map)
    }

    @Test
    fun parseAndFormatIndianCurrencyWithoutFloats() {
        assertEquals(123_450L, FinanceEngine.parseRupeesToPaise("1,234.5"))
        assertEquals("₹1,23,456.78", FinanceEngine.formatPaise(12_345_678L))
        assertEquals("-₹50.00", FinanceEngine.formatPaise(-5_000L))
        assertEquals("+₹500.00", FinanceEngine.formatPaise(50_000L, showPlus = true))
        assertEquals(3333, FinanceEngine.parsePercentToBps("33.33"))
    }

    @Test
    fun balancesAndConfirmedOnlySettlements() {
        val expenses = listOf(
            LedgerExpenseInput(
                payers = listOf(PayerEntry("a", 250_000L), PayerEntry("b", 150_000L)),
                shares = listOf(
                    ShareAllocation("a", 150_000L),
                    ShareAllocation("b", 150_000L),
                    ShareAllocation("c", 100_000L)
                )
            )
        )
        // Pending repayment must NOT change net balance
        val pendingBalances = FinanceEngine.calculateBalances(
            listOf("a", "b", "c"),
            expenses,
            listOf(LedgerSettlementInput("c", "a", 50_000L, "recorded"))
        )
        assertEquals(
            mapOf("a" to 100_000L, "b" to 0L, "c" to -100_000L),
            pendingBalances.associate { it.userId to it.netBalancePaise }
        )

        // Confirmed repayment updates balance cleanly
        val confirmedBalances = FinanceEngine.calculateBalances(
            listOf("a", "b", "c"),
            expenses,
            listOf(LedgerSettlementInput("c", "a", 50_000L, "confirmed"))
        )
        assertEquals(
            mapOf("a" to 50_000L, "b" to 0L, "c" to -50_000L),
            confirmedBalances.associate { it.userId to it.netBalancePaise }
        )
        assertEquals(0L, confirmedBalances.sumOf { it.netBalancePaise })

        val suggestions = FinanceEngine.suggestSettlements(confirmedBalances)
        assertEquals(listOf(ComputedSuggestion("c", "a", 50_000L)), suggestions)
    }

    @Test
    fun validationRejectsBadExactAndPayerTotals() {
        assertTrue(FinanceEngine.splitExact(1000L, listOf("a" to 400L, "b" to 400L)).isFailure)
        assertTrue(FinanceEngine.validatePayers(1000L, listOf(PayerEntry("a", 700L))).isFailure)
    }

    @Test
    fun proRataFundAllocationAndCombinedBalances() {
        val alloc = FinanceEngine.allocateProRataLargestRemainder(
            50_000L,
            mapOf("b" to 40_000L, "a" to 60_000L)
        ).getOrThrow()
        assertEquals(mapOf("a" to 30_000L, "b" to 20_000L), alloc)

        // Personal expense offsets cleanly; shared Tent Camp ₹1,200 combines
        // common fund (₹500: A=300, B=200) + Charlie direct advance (₹300) + Bob direct (₹400).
        val balances = FinanceEngine.calculateBalances(
            memberIds = listOf("a", "b", "c"),
            expenses = listOf(
                LedgerExpenseInput(
                    payers = listOf(PayerEntry("a", 25_000L)),
                    shares = listOf(ShareAllocation("a", 25_000L))
                ),
                LedgerExpenseInput(
                    payers = listOf(PayerEntry("b", 40_000L), PayerEntry("c", 30_000L)),
                    shares = listOf(
                        ShareAllocation("a", 40_000L),
                        ShareAllocation("b", 40_000L),
                        ShareAllocation("c", 40_000L)
                    ),
                    appliedFundCredits = listOf(PayerEntry("a", 30_000L), PayerEntry("b", 20_000L))
                )
            ),
            settlements = emptyList()
        )
        assertEquals(0L, balances.sumOf { it.netBalancePaise })
        assertEquals(
            mapOf("a" to -10_000L, "b" to 20_000L, "c" to -10_000L),
            balances.associate { it.userId to it.netBalancePaise }
        )
        assertEquals(
            mapOf("a" to 30_000L, "b" to 20_000L, "c" to 0L),
            balances.associate { it.userId to it.appliedFundContributionsPaise }
        )
    }

    @Test
    fun proRataTieBreakAndInsufficientPoolRejected() {
        val tie = FinanceEngine.allocateProRataLargestRemainder(
            100L, mapOf("c" to 100L, "a" to 100L, "b" to 100L)
        ).getOrThrow()
        assertEquals(mapOf("a" to 34L, "b" to 33L, "c" to 33L), tie)
        assertTrue(FinanceEngine.allocateProRataLargestRemainder(1000L, mapOf("a" to 500L)).isFailure)
    }
}
