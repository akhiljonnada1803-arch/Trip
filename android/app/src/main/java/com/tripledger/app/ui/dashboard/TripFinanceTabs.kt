package com.tripledger.app.ui.dashboard

import android.content.Intent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AccountBalanceWallet
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.tripledger.app.data.local.ContributionEntity
import com.tripledger.app.data.local.ExpenseEntity
import com.tripledger.app.data.local.SettlementEntity
import com.tripledger.app.domain.ComputedSuggestion
import com.tripledger.app.domain.FinanceEngine
import com.tripledger.app.ui.components.BalanceText
import com.tripledger.app.ui.components.CategoryBadge
import com.tripledger.app.ui.components.EmptyState
import com.tripledger.app.ui.components.MemberAvatar
import com.tripledger.app.ui.components.ModernCard
import com.tripledger.app.ui.components.StatusPill
import com.tripledger.app.ui.components.categoryMeta
import com.tripledger.app.ui.theme.AmberAccent
import com.tripledger.app.ui.theme.AmberContainer
import com.tripledger.app.ui.theme.CoralContainer
import com.tripledger.app.ui.theme.CoralNegative
import com.tripledger.app.ui.theme.EmeraldContainer
import com.tripledger.app.ui.theme.EmeraldPositive
import com.tripledger.app.ui.theme.PineTeal
import com.tripledger.app.ui.theme.PineTealContainer

@Composable
fun MyWalletTab(
    myUserId: String,
    personalBudgetPaise: Long?,
    personalExpenses: List<ExpenseEntity>,
    computed: TripComputedState,
    contributions: List<ContributionEntity>,
    onAddPersonal: () -> Unit,
    onAddPaidAhead: () -> Unit,
    onRefundAdvance: (ContributionEntity) -> Unit,
    onSetPersonalBudget: () -> Unit,
    onExpenseClick: (ExpenseEntity) -> Unit
) {
    val myBalance = computed.balances.firstOrNull { it.userId == myUserId }
    val personalTotal = personalExpenses.sumOf { if (it.isRefund) -it.totalAmountPaise else it.totalAmountPaise }
    val myAdvances = contributions.filter { it.contributorId == myUserId && it.advanceType == "direct_provider" }
    val myPaidAhead = myAdvances.sumOf { (it.amountPaise - it.reconciledPaise - it.refundedPaise).coerceAtLeast(0L) }

    LazyColumn(contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        item {
            ModernCard {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Column {
                        Text("Spent just for you", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Text(
                            FinanceEngine.formatPaise(personalTotal),
                            style = MaterialTheme.typography.headlineSmall.copy(fontFeatureSettings = "tnum")
                        )
                    }
                    TextButton(onClick = onSetPersonalBudget) {
                        Text(if (personalBudgetPaise == null) "Set budget" else "Edit budget")
                    }
                }
                if (personalBudgetPaise != null) {
                    val rem = (personalBudgetPaise - personalTotal).coerceAtLeast(0L)
                    val progress = (personalTotal.toFloat() / personalBudgetPaise.toFloat()).coerceIn(0f, 1f)
                    Spacer(Modifier.height(10.dp))
                    LinearProgressIndicator(
                        progress = { progress },
                        color = if (progress >= 1f) CoralNegative else if (progress >= 0.8f) AmberAccent else PineTeal,
                        modifier = Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(99.dp))
                    )
                    Spacer(Modifier.height(6.dp))
                    Text(
                        "${FinanceEngine.formatPaise(rem)} left of ${FinanceEngine.formatPaise(personalBudgetPaise)}",
                        style = MaterialTheme.typography.bodySmall,
                        color = if (progress >= 1f) CoralNegative else MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Spacer(Modifier.height(12.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    SmallMetric("Group share", FinanceEngine.formatPaise(myBalance?.sharePaise ?: 0L), Modifier.weight(1f))
                    SmallMetric("Paid ahead", FinanceEngine.formatPaise(myPaidAhead), Modifier.weight(1f))
                }
            }
        }
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text("Paid ahead", style = MaterialTheme.typography.titleMedium)
                OutlinedButton(onClick = onAddPaidAhead, shape = RoundedCornerShape(12.dp)) { Text("+ Add") }
            }
        }
        if (myAdvances.isEmpty()) {
            item {
                Text(
                    "Booked a hotel, tent, or cab early? Record it here until the final bill is added.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        } else {
            items(myAdvances, key = { it.id }) { adv ->
                val remaining = (adv.amountPaise - adv.reconciledPaise - adv.refundedPaise).coerceAtLeast(0L)
                ModernCard {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                        Column(Modifier.weight(1f)) {
                            Text(adv.providerName ?: "Booking", fontWeight = FontWeight.SemiBold)
                            Text(
                                "${FinanceEngine.formatPaise(adv.amountPaise)} paid • ${FinanceEngine.formatPaise(remaining)} open",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        if (remaining > 0) {
                            TextButton(onClick = { onRefundAdvance(adv) }) { Text("Got refund") }
                        } else {
                            StatusPill("Used", EmeraldContainer, EmeraldPositive)
                        }
                    }
                }
            }
        }
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text("Just for me", style = MaterialTheme.typography.titleMedium)
                Button(onClick = onAddPersonal, shape = RoundedCornerShape(12.dp)) { Text("+ Add") }
            }
        }
        if (personalExpenses.isEmpty()) {
            item {
                EmptyState(
                    title = "Nothing here yet",
                    subtitle = "Anything you buy just for yourself stays private here.",
                    icon = Icons.Rounded.AccountBalanceWallet
                )
            }
        } else {
            items(personalExpenses, key = { it.id }) { exp ->
                ModernCard(onClick = { onExpenseClick(exp) }) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        CategoryBadge(exp.category)
                        Column(Modifier.weight(1f)) {
                            Text(exp.title, style = MaterialTheme.typography.titleMedium)
                            Text(
                                "${categoryMeta(exp.category).first} • ${exp.expenseDate}",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        Text(
                            FinanceEngine.formatPaise(if (exp.isRefund) -exp.totalAmountPaise else exp.totalAmountPaise),
                            style = MaterialTheme.typography.titleMedium.copy(fontFeatureSettings = "tnum"),
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
            }
        }
        item { Spacer(Modifier.height(84.dp)) }
    }
}

@Composable
fun GroupLedgerTab(
    tripName: String,
    computed: TripComputedState,
    settlements: List<SettlementEntity>,
    myUserId: String,
    onRecordSuggested: (ComputedSuggestion) -> Unit,
    onRecordCustom: () -> Unit,
    onConfirm: (String, String) -> Unit
) {
    val context = LocalContext.current

    fun shareSummary() {
        val text = buildString {
            appendLine("$tripName — Trip Split")
            appendLine("Total spent: ${FinanceEngine.formatPaise(computed.totalActualExpensesPaise)}")
            appendLine()
            if (computed.suggestions.isEmpty()) {
                appendLine("Everyone is settled up!")
            } else {
                appendLine("Who pays whom:")
                computed.suggestions.forEach { s ->
                    val from = computed.memberNames[s.fromUserId] ?: "Member"
                    val to = computed.memberNames[s.toUserId] ?: "Member"
                    appendLine("• $from pays $to: ${FinanceEngine.formatPaise(s.amountPaise)}")
                }
            }
        }.trim()
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, text)
        }
        context.startActivity(Intent.createChooser(intent, "Share trip summary"))
    }

    LazyColumn(contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Who pays whom", style = MaterialTheme.typography.titleMedium)
                    Spacer(Modifier.height(2.dp))
                    Text(
                        if (computed.suggestions.isEmpty()) "Nobody owes anything right now." else "The fewest payments to get everyone even.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                OutlinedButton(onClick = ::shareSummary, shape = RoundedCornerShape(12.dp)) {
                    Icon(Icons.Rounded.Share, contentDescription = null, modifier = Modifier.size(16.dp))
                    Text("  Share")
                }
            }
        }
        if (computed.suggestions.isEmpty()) {
            item {
                ModernCard {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        androidx.compose.material3.Icon(Icons.Rounded.CheckCircle, null, tint = EmeraldPositive)
                        Text("All settled up!", style = MaterialTheme.typography.titleMedium, color = EmeraldPositive)
                    }
                }
            }
        } else {
            items(computed.suggestions) { s ->
                val fromName = computed.memberNames[s.fromUserId] ?: "Member"
                val toName = computed.memberNames[s.toUserId] ?: "Member"
                ModernCard {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        MemberAvatar(fromName, size = 38.dp)
                        Column(Modifier.weight(1f)) {
                            Text("$fromName pays $toName", style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                            Text(
                                FinanceEngine.formatPaise(s.amountPaise),
                                style = MaterialTheme.typography.titleMedium.copy(fontFeatureSettings = "tnum"),
                                color = PineTeal
                            )
                        }
                        Button(onClick = { onRecordSuggested(s) }, shape = RoundedCornerShape(12.dp)) {
                            Text("Paid")
                        }
                    }
                }
            }
        }

        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text("Everyone's balance", style = MaterialTheme.typography.titleMedium)
                OutlinedButton(onClick = onRecordCustom, shape = RoundedCornerShape(12.dp)) { Text("Log payment") }
            }
        }
        items(computed.balances, key = { it.userId }) { b ->
            val name = computed.memberNames[b.userId] ?: "Member"
            ModernCard {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    MemberAvatar(name)
                    Column(Modifier.weight(1f)) {
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(name, fontWeight = FontWeight.SemiBold)
                            if (computed.memberStatuses[b.userId] == "removed") StatusPill("Left", AmberContainer, AmberAccent)
                        }
                        Text(
                            "Paid ${FinanceEngine.formatPaise(b.paidPaise + b.appliedFundContributionsPaise)} • Share ${FinanceEngine.formatPaise(b.sharePaise)}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    BalanceText(b.netBalancePaise)
                }
            }
        }

        if (settlements.isNotEmpty()) {
            item { Text("Past payments", style = MaterialTheme.typography.titleMedium) }
            items(settlements, key = { it.id }) { st ->
                ModernCard {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("${st.fromUserName} → ${st.toUserName}", fontWeight = FontWeight.SemiBold)
                            Text(
                                "${FinanceEngine.formatPaise(st.amountPaise)}${st.paymentReference?.let { " • $it" }.orEmpty()}",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        val (lbl, bg, fg) = when (st.status) {
                            "confirmed" -> Triple("Done", EmeraldContainer, EmeraldPositive)
                            "rejected" -> Triple("Flagged", CoralContainer, CoralNegative)
                            else -> Triple("Waiting", AmberContainer, AmberAccent)
                        }
                        StatusPill(lbl, bg, fg)
                    }
                    if (st.status == "recorded" && st.toUserId == myUserId) {
                        Spacer(Modifier.height(10.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = { onConfirm(st.id, "confirmed") }, shape = RoundedCornerShape(12.dp)) { Text("Got it") }
                            OutlinedButton(onClick = { onConfirm(st.id, "rejected") }, shape = RoundedCornerShape(12.dp)) {
                                Text("Not yet", color = CoralNegative)
                            }
                        }
                    }
                }
            }
        }
        item { Spacer(Modifier.height(84.dp)) }
    }
}

@Composable
private fun SmallMetric(label: String, value: String, modifier: Modifier = Modifier) {
    Surface(color = MaterialTheme.colorScheme.surfaceVariant, shape = RoundedCornerShape(13.dp), modifier = modifier) {
        Column(Modifier.padding(10.dp)) {
            Text(label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.height(2.dp))
            Text(value, style = MaterialTheme.typography.bodyMedium.copy(fontFeatureSettings = "tnum"), fontWeight = FontWeight.Bold)
        }
    }
}
