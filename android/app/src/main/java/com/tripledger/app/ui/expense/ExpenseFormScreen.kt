package com.tripledger.app.ui.expense

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.tripledger.app.domain.FinanceEngine
import com.tripledger.app.ui.components.DatePickerField
import com.tripledger.app.ui.components.EXPENSE_CATEGORIES
import com.tripledger.app.ui.components.ErrorBanner
import com.tripledger.app.ui.components.MemberAvatar
import com.tripledger.app.ui.components.ModernCard
import com.tripledger.app.ui.components.categoryMeta
import com.tripledger.app.ui.components.prettyLabel
import com.tripledger.app.ui.theme.CoralContainer
import com.tripledger.app.ui.theme.CoralNegative
import com.tripledger.app.ui.theme.EmeraldContainer
import com.tripledger.app.ui.theme.EmeraldPositive
import com.tripledger.app.ui.theme.PineTealContainer

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ExpenseFormScreen(
    onBack: () -> Unit,
    vm: ExpenseFormViewModel = hiltViewModel()
) {
    val s by vm.state.collectAsState()
    val members by vm.members.collectAsState()
    val advanceOptions by vm.advanceOptions.collectAsState()
    val visibleMembers = if (s.existing != null) members else members.filter { it.status == "active" }
    val nameMap = members.associate { it.userId to it.fullName }
    val preview = vm.previewShares(s)
    var showMoreOptions by remember(s.existing?.id) {
        mutableStateOf(s.existing != null || s.multiPayer || s.splitMethod != "equal")
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        when {
                            s.existing != null -> "Edit spend"
                            s.scope == "personal" -> "Just me"
                            else -> "Add spend"
                        },
                        fontWeight = FontWeight.SemiBold
                    )
                },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "Back")
                    }
                }
            )
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            if (s.error != null) ErrorBanner(s.error!!) { vm.update { it } }

            if (s.existing == null) {
                SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                    SegmentedButton(
                        selected = s.scope == "shared",
                        onClick = { vm.update { it.copy(scope = "shared") } },
                        shape = SegmentedButtonDefaults.itemShape(0, 2)
                    ) { Text("With group") }
                    SegmentedButton(
                        selected = s.scope == "personal",
                        onClick = { vm.update { it.copy(scope = "personal", selectedAdvanceAmounts = emptyMap()) } },
                        shape = SegmentedButtonDefaults.itemShape(1, 2)
                    ) { Text("Just me") }
                }
            }

            ModernCard {
                OutlinedTextField(
                    value = s.amountText,
                    onValueChange = { v -> vm.update { it.copy(amountText = v) } },
                    label = { Text("How much? (₹)") },
                    textStyle = MaterialTheme.typography.displaySmall.copy(fontFeatureSettings = "tnum"),
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.fillMaxWidth()
                )
                Spacer(Modifier.height(10.dp))
                OutlinedTextField(
                    value = s.title,
                    onValueChange = { v -> vm.update { it.copy(title = v) } },
                    label = { Text("What was it for?") },
                    singleLine = true,
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.fillMaxWidth()
                )

                val mainBudget = s.tripBudgetPaise
                val mySpentBefore = s.mySharedShareExclCurrentPaise + s.personalSpentExclCurrentPaise
                val enteredPaise = FinanceEngine.parseRupeesToPaise(s.amountText) ?: 0L
                val myNewShare = if (s.scope == "personal") {
                    enteredPaise
                } else {
                    preview.getOrNull()?.firstOrNull { it.userId == s.myUserId }?.sharePaise ?: 0L
                }
                if (mainBudget != null) {
                    val remBefore = (mainBudget - mySpentBefore).coerceAtLeast(0L)
                    val over = mySpentBefore + myNewShare > mainBudget
                    Spacer(Modifier.height(10.dp))
                    Surface(
                        color = if (over) CoralContainer else EmeraldContainer,
                        contentColor = if (over) CoralNegative else EmeraldPositive,
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text(
                            text = if (over) {
                                "Over your budget — only ${FinanceEngine.formatPaise(remBefore)} left."
                            } else {
                                "${FinanceEngine.formatPaise(remBefore - myNewShare)} left in your budget (includes group share + just me)."
                            },
                            style = MaterialTheme.typography.bodySmall,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp)
                        )
                    }
                } else if (s.scope == "personal") {
                    Spacer(Modifier.height(8.dp))
                    Text(
                        "Only visible to you. Doesn't affect anyone else.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }

            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Type", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    EXPENSE_CATEGORIES.forEach { cat ->
                        val (label, icon, colors) = categoryMeta(cat)
                        FilterChip(
                            selected = s.category == cat,
                            onClick = { vm.update { it.copy(category = cat) } },
                            leadingIcon = { Icon(icon, null, tint = if (s.category == cat) colors.second else MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(18.dp)) },
                            label = { Text(label) }
                        )
                    }
                }
            }

            if (s.scope == "shared" && !showMoreOptions) {
                Text(
                    "You paid • Split equally with everyone • Today",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }

            TextButton(onClick = { showMoreOptions = !showMoreOptions }) {
                Text(
                    if (showMoreOptions) "Hide extra options"
                    else if (s.scope == "personal") "Add a note or date"
                    else "Change who paid, split, or date"
                )
            }

            if (showMoreOptions) {
                ModernCard {
                    DatePickerField(
                        value = s.date,
                        onValueChange = { v -> vm.update { it.copy(date = v) } },
                        label = "Date",
                        modifier = Modifier.fillMaxWidth()
                    )
                    Spacer(Modifier.height(10.dp))
                    OutlinedTextField(
                        value = s.description,
                        onValueChange = { v -> vm.update { it.copy(description = v) } },
                        label = { Text("Note (optional)") },
                        modifier = Modifier.fillMaxWidth()
                    )
                }
            }

            if (showMoreOptions && s.scope == "shared") {
                if (s.existing == null && advanceOptions.isNotEmpty()) {
                    ModernCard {
                        Text("Use money paid ahead", style = MaterialTheme.typography.titleMedium)
                        Spacer(Modifier.height(8.dp))
                        advanceOptions.forEach { opt ->
                            Row(
                                modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                Column(Modifier.weight(1f)) {
                                    Text(opt.label, style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.Medium)
                                    Text("${FinanceEngine.formatPaise(opt.availablePaise)} left", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                }
                                OutlinedTextField(
                                    value = s.selectedAdvanceAmounts[opt.id].orEmpty(),
                                    onValueChange = { v -> vm.update { it.copy(selectedAdvanceAmounts = it.selectedAdvanceAmounts + (opt.id to v)) } },
                                    label = { Text("₹") },
                                    singleLine = true,
                                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                                    modifier = Modifier.weight(0.6f)
                                )
                            }
                        }
                    }
                }

                ModernCard {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Text("More than one person paid", style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                        Switch(checked = s.multiPayer, onCheckedChange = { c -> vm.update { it.copy(multiPayer = c) } })
                    }
                    Spacer(Modifier.height(8.dp))
                    if (!s.multiPayer) {
                        Row(modifier = Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            visibleMembers.forEach { m ->
                                FilterChip(
                                    selected = s.singlePayerId == m.userId,
                                    onClick = { vm.update { it.copy(singlePayerId = m.userId) } },
                                    label = { Text(m.fullName) }
                                )
                            }
                        }
                    } else {
                        visibleMembers.forEach { m ->
                            OutlinedTextField(
                                value = s.payerAmounts[m.userId].orEmpty(),
                                onValueChange = { v -> vm.update { it.copy(payerAmounts = it.payerAmounts + (m.userId to v)) } },
                                label = { Text("${m.fullName} paid (₹)") },
                                singleLine = true,
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                                modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp)
                            )
                        }
                    }
                }

                ModernCard {
                    Text("How to split", style = MaterialTheme.typography.titleMedium)
                    Spacer(Modifier.height(8.dp))
                    val methods = listOf("equal" to "Equally", "exact" to "Exact ₹", "percentage" to "Percent %")
                    SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                        methods.forEachIndexed { idx, (key, label) ->
                            SegmentedButton(
                                selected = s.splitMethod == key,
                                onClick = { vm.update { it.copy(splitMethod = key) } },
                                shape = SegmentedButtonDefaults.itemShape(idx, methods.size)
                            ) { Text(label) }
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    visibleMembers.forEach { m ->
                        val checked = m.userId in s.selectedParticipants
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Checkbox(
                                checked = checked,
                                onCheckedChange = { c ->
                                    vm.update {
                                        it.copy(selectedParticipants = if (c) it.selectedParticipants + m.userId else it.selectedParticipants - m.userId)
                                    }
                                }
                            )
                            MemberAvatar(m.fullName, size = 30.dp)
                            Text(m.fullName, modifier = Modifier.weight(1f))
                            if (checked && s.splitMethod == "exact") {
                                OutlinedTextField(
                                    value = s.exactShareTexts[m.userId].orEmpty(),
                                    onValueChange = { v -> vm.update { it.copy(exactShareTexts = it.exactShareTexts + (m.userId to v)) } },
                                    label = { Text("₹") },
                                    singleLine = true,
                                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                                    modifier = Modifier.weight(0.8f)
                                )
                            } else if (checked && s.splitMethod == "percentage") {
                                OutlinedTextField(
                                    value = s.percentTexts[m.userId].orEmpty(),
                                    onValueChange = { v -> vm.update { it.copy(percentTexts = it.percentTexts + (m.userId to v)) } },
                                    label = { Text("%") },
                                    singleLine = true,
                                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                                    modifier = Modifier.weight(0.8f)
                                )
                            }
                        }
                    }
                    Spacer(Modifier.height(8.dp))
                    Surface(color = PineTealContainer, shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                            Text("Each person pays", style = MaterialTheme.typography.labelMedium)
                            preview.onSuccess { list ->
                                list.forEach { sh ->
                                    Text("• ${nameMap[sh.userId] ?: "Member"}: ${FinanceEngine.formatPaise(sh.sharePaise)}", style = MaterialTheme.typography.bodySmall)
                                }
                            }.onFailure { err ->
                                Text(err.message ?: "Fill in the amounts above", style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                }
            }

            if (s.existing != null) {
                OutlinedTextField(
                    value = s.editReason,
                    onValueChange = { v -> vm.update { it.copy(editReason = v) } },
                    label = { Text("Why the change? (optional)") },
                    modifier = Modifier.fillMaxWidth()
                )
            }

            Button(
                onClick = { vm.save(onBack) },
                enabled = !s.saving,
                shape = RoundedCornerShape(16.dp),
                modifier = Modifier.fillMaxWidth().height(54.dp)
            ) {
                Text(
                    when {
                        s.existing != null -> "Save Changes"
                        s.scope == "personal" -> "Save Private Spend"
                        else -> "Save Spend"
                    },
                    style = MaterialTheme.typography.titleMedium
                )
            }
            Spacer(Modifier.height(24.dp))
        }
    }
}
