package com.tripledger.app.ui.dashboard

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.AltRoute
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.rounded.ReceiptLong
import androidx.compose.material.icons.rounded.AccountBalanceWallet
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Assessment
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.ConfirmationNumber
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.GridView
import androidx.compose.material.icons.rounded.Group
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.PhotoLibrary
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.SwapHoriz
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.tripledger.app.data.local.ContributionEntity
import com.tripledger.app.data.local.ExpenseEntity
import com.tripledger.app.data.local.PendingSyncOpEntity
import com.tripledger.app.data.local.TripMemberEntity
import com.tripledger.app.data.local.TripStopEntity
import com.tripledger.app.domain.ComputedSuggestion
import com.tripledger.app.domain.FinanceEngine
import com.tripledger.app.ui.components.BalanceText
import com.tripledger.app.ui.components.CategoryBadge
import com.tripledger.app.ui.components.DatePickerField
import com.tripledger.app.ui.components.EXPENSE_CATEGORIES
import com.tripledger.app.ui.components.EmptyState
import com.tripledger.app.ui.components.ErrorBanner
import com.tripledger.app.ui.components.MemberAvatar
import com.tripledger.app.ui.components.ModernCard
import com.tripledger.app.ui.components.StatusPill
import com.tripledger.app.ui.components.SyncStatusBanner
import com.tripledger.app.ui.components.TripStatusChip
import com.tripledger.app.ui.components.categoryMeta
import com.tripledger.app.ui.components.formatActivitySummary
import com.tripledger.app.ui.components.prettyLabel
import com.tripledger.app.ui.theme.AmberAccent
import com.tripledger.app.ui.theme.AmberContainer
import com.tripledger.app.ui.theme.CoralContainer
import com.tripledger.app.ui.theme.CoralNegative
import com.tripledger.app.ui.theme.EmeraldContainer
import com.tripledger.app.ui.theme.EmeraldPositive
import com.tripledger.app.ui.theme.HeroGradient
import com.tripledger.app.ui.theme.PineTeal
import com.tripledger.app.ui.theme.PineTealContainer
import java.time.LocalDate

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TripDetailScreen(
    onOpenTrips: () -> Unit,
    onSwitchTrip: (String) -> Unit,
    onAddExpense: (String, String) -> Unit,
    onEditExpense: (String, String) -> Unit,
    vm: TripDetailViewModel = hiltViewModel()
) {
    val allTrips by vm.allTrips.collectAsState()
    val trip by vm.trip.collectAsState()
    val members by vm.members.collectAsState()
    val expenses by vm.expenses.collectAsState()
    val contributions by vm.contributions.collectAsState()
    val settlements by vm.settlements.collectAsState()
    val memories by vm.memories.collectAsState()
    val tickets by vm.tickets.collectAsState()
    val stops by vm.stops.collectAsState()
    val pendingOps by vm.pendingOps.collectAsState()
    val computed by vm.computed.collectAsState()
    val session by vm.session.collectAsState()
    val ui by vm.uiState.collectAsState()

    var selectedTab by remember { mutableIntStateOf(0) } // 0=Trip, 1=Spends, 2=Split, 3=Moments
    var activeTool by remember { mutableStateOf<String?>(null) } // wallet | tickets | stops | members | reports

    androidx.activity.compose.BackHandler(enabled = activeTool != null || selectedTab != 0) {
        if (activeTool != null) {
            activeTool = null
        } else {
            selectedTab = 0
        }
    }
    var expenseScopeFilter by remember { mutableStateOf("all") }
    var showTripSwitcher by remember { mutableStateOf(false) }

    LaunchedEffect(allTrips, vm.tripId) {
        if (allTrips.isNotEmpty() && allTrips.none { it.id == vm.tripId }) {
            onSwitchTrip(allTrips.first().id)
        }
    }

    var showAddMemoryDialog by remember { mutableStateOf(false) }
    var memoryTargetStopId by remember { mutableStateOf<String?>(null) }
    var showAddTicketDialog by remember { mutableStateOf(false) }
    var showAddStopDialog by remember { mutableStateOf(false) }
    var editStopTarget by remember { mutableStateOf<TripStopEntity?>(null) }
    var showEditTripDialog by remember { mutableStateOf(false) }
    var showDeleteTripDialog by remember { mutableStateOf(false) }
    var showPaidAheadDialog by remember { mutableStateOf(false) }
    var advanceRefundTarget by remember { mutableStateOf<ContributionEntity?>(null) }
    var showTripBudgetDialog by remember { mutableStateOf(false) }
    var showPersonalBudgetDialog by remember { mutableStateOf(false) }
    var showConflictDialog by remember { mutableStateOf(false) }
    var repaymentTarget by remember { mutableStateOf<ComputedSuggestion?>(null) }
    var showCustomRepay by remember { mutableStateOf(false) }
    var expenseActionTarget by remember { mutableStateOf<ExpenseEntity?>(null) }
    var convertScopeTarget by remember { mutableStateOf<ExpenseEntity?>(null) }
    var refundTarget by remember { mutableStateOf<ExpenseEntity?>(null) }
    var voidTarget by remember { mutableStateOf<ExpenseEntity?>(null) }

    val isOrganizer = trip?.role == "organizer"
    val myUserId = session?.userId.orEmpty()
    val activeMembers = remember(members) { members.filter { it.status == "active" } }
    val pendingCount = pendingOps.count { it.status != "conflict" }
    val conflicts = pendingOps.filter { it.status == "conflict" }
    val personalExpenses = remember(expenses, myUserId) {
        expenses.filter { it.scope == "personal" && it.ownerId == myUserId }
    }
    val visibleExpenses = remember(expenses, myUserId, expenseScopeFilter) {
        when (expenseScopeFilter) {
            "personal" -> expenses.filter { it.scope == "personal" && it.ownerId == myUserId }
            "shared" -> expenses.filter { it.scope == "shared" }
            else -> expenses.filter { it.scope == "shared" || it.ownerId == myUserId }
        }
    }

    val toolTitle = when (activeTool) {
        "wallet" -> "My Spend"
        "tickets" -> "Tickets"
        "stops" -> "Trip Plan"
        "members" -> "People"
        "reports" -> "Summary"
        else -> null
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = {
                    if (toolTitle != null) {
                        Column {
                            Text(toolTitle, maxLines = 1, fontWeight = FontWeight.Bold)
                            trip?.let {
                                Text(
                                    it.name,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                        }
                    } else {
                        Box {
                            Column(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(10.dp))
                                    .clickable { showTripSwitcher = true }
                                    .padding(horizontal = 4.dp, vertical = 2.dp)
                            ) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text(
                                        trip?.name ?: "Trip",
                                        maxLines = 1,
                                        fontWeight = FontWeight.Bold
                                    )
                                    Icon(
                                        Icons.Rounded.KeyboardArrowDown,
                                        contentDescription = "Switch trip",
                                        modifier = Modifier.size(22.dp)
                                    )
                                }
                                trip?.let {
                                    Text(
                                        it.destination,
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant
                                    )
                                }
                            }
                            DropdownMenu(
                                expanded = showTripSwitcher,
                                onDismissRequest = { showTripSwitcher = false }
                            ) {
                                allTrips.forEach { t ->
                                    DropdownMenuItem(
                                        text = {
                                            Column {
                                                Text(t.name, fontWeight = if (t.id == vm.tripId) FontWeight.Bold else FontWeight.Normal)
                                                Text(
                                                    t.destination,
                                                    style = MaterialTheme.typography.bodySmall,
                                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                                )
                                            }
                                        },
                                        trailingIcon = if (t.id == vm.tripId) {
                                            { Icon(Icons.Rounded.Check, contentDescription = null, tint = PineTeal) }
                                        } else null,
                                        onClick = {
                                            showTripSwitcher = false
                                            if (t.id != vm.tripId) onSwitchTrip(t.id)
                                        }
                                    )
                                }
                                if (allTrips.isNotEmpty()) HorizontalDivider()
                                DropdownMenuItem(
                                    text = { Text("New trip, join & account") },
                                    leadingIcon = { Icon(Icons.Rounded.GridView, contentDescription = null) },
                                    onClick = {
                                        showTripSwitcher = false
                                        onOpenTrips()
                                    }
                                )
                            }
                        }
                    }
                },
                navigationIcon = {
                    if (activeTool != null) {
                        IconButton(onClick = { activeTool = null }) {
                            Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "Back")
                        }
                    }
                },
                actions = {
                    IconButton(onClick = vm::refreshAll) {
                        Icon(Icons.Rounded.Refresh, contentDescription = "Refresh")
                    }
                }
            )
        },
        bottomBar = {
            if (activeTool == null) {
                NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                    NavigationBarItem(
                        selected = selectedTab == 0,
                        onClick = { selectedTab = 0 },
                        icon = { Icon(Icons.Rounded.Home, null) },
                        label = { Text("Trip") }
                    )
                    NavigationBarItem(
                        selected = selectedTab == 1,
                        onClick = { selectedTab = 1 },
                        icon = { Icon(Icons.AutoMirrored.Rounded.ReceiptLong, null) },
                        label = { Text("Spends") }
                    )
                    NavigationBarItem(
                        selected = selectedTab == 2,
                        onClick = { selectedTab = 2 },
                        icon = { Icon(Icons.Rounded.SwapHoriz, null) },
                        label = { Text("Split") }
                    )
                    NavigationBarItem(
                        selected = selectedTab == 3,
                        onClick = { selectedTab = 3 },
                        icon = { Icon(Icons.Rounded.PhotoLibrary, null) },
                        label = { Text("Moments") }
                    )
                }
            }
        },
        floatingActionButton = {
            when {
                activeTool == "wallet" -> ExtendedFloatingActionButton(
                    onClick = { onAddExpense(vm.tripId, "personal") },
                    shape = RoundedCornerShape(18.dp),
                    icon = { Icon(Icons.Rounded.Add, null) },
                    text = { Text("Just me") }
                )
                activeTool == "tickets" -> ExtendedFloatingActionButton(
                    onClick = { showAddTicketDialog = true },
                    shape = RoundedCornerShape(18.dp),
                    icon = { Icon(Icons.Rounded.Add, null) },
                    text = { Text("Ticket") }
                )
                activeTool == "stops" -> ExtendedFloatingActionButton(
                    onClick = { showAddStopDialog = true },
                    shape = RoundedCornerShape(18.dp),
                    icon = { Icon(Icons.Rounded.Add, null) },
                    text = { Text("Add stop") }
                )
                activeTool == null && selectedTab in listOf(0, 1) -> ExtendedFloatingActionButton(
                    onClick = { onAddExpense(vm.tripId, if (expenseScopeFilter == "personal" && selectedTab == 1) "personal" else "shared") },
                    shape = RoundedCornerShape(18.dp),
                    icon = { Icon(Icons.Rounded.Add, null) },
                    text = { Text("Add spend", fontWeight = FontWeight.SemiBold) }
                )
                activeTool == null && selectedTab == 3 -> ExtendedFloatingActionButton(
                    onClick = { memoryTargetStopId = null; showAddMemoryDialog = true },
                    shape = RoundedCornerShape(18.dp),
                    icon = { Icon(Icons.Rounded.Add, null) },
                    text = { Text("Moment", fontWeight = FontWeight.SemiBold) }
                )
            }
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
        ) {
            Column(modifier = Modifier.padding(horizontal = 18.dp)) {
                if (ui.error != null) ErrorBanner(ui.error!!, vm::clearMessage)
                if (ui.info != null) {
                    Surface(
                        color = PineTealContainer,
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp)
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Text(ui.info!!, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
                            TextButton(onClick = vm::clearMessage) { Text("OK") }
                        }
                    }
                }
                SyncStatusBanner(
                    pendingCount = pendingCount,
                    conflictCount = conflicts.size,
                    onSyncNow = vm::syncNow,
                    onReviewConflicts = { showConflictDialog = true }
                )
            }

            when (activeTool) {
                "wallet" -> MyWalletTab(
                    myUserId = myUserId,
                    personalBudgetPaise = trip?.myPersonalBudgetPaise,
                    personalExpenses = personalExpenses,
                    computed = computed,
                    contributions = contributions,
                    onAddPersonal = { onAddExpense(vm.tripId, "personal") },
                    onAddPaidAhead = { showPaidAheadDialog = true },
                    onRefundAdvance = { advanceRefundTarget = it },
                    onSetPersonalBudget = { showPersonalBudgetDialog = true },
                    onExpenseClick = { expenseActionTarget = it }
                )
                "tickets" -> TripTicketsTab(
                    tickets = tickets,
                    myUserId = myUserId,
                    isOrganizer = isOrganizer,
                    driveConnected = ui.driveStatus?.connected,
                    resolveMediaUrl = vm::resolveMediaUrl,
                    onAddTicket = { showAddTicketDialog = true },
                    onRefreshUrl = vm::refreshTicketUrl,
                    onFetchPdfBytes = vm::fetchTicketPdfBytes,
                    onDeleteTicket = vm::deleteTicket
                )
                "stops" -> TripPlanTab(
                    stops = stops,
                    memories = memories,
                    myUserId = myUserId,
                    isOrganizer = isOrganizer,
                    onAddStop = { showAddStopDialog = true },
                    onToggleStop = vm::toggleStopCovered,
                    onEditStop = { editStopTarget = it },
                    onMoveStop = vm::moveStop,
                    onDeleteStop = vm::deleteStop,
                    onAddPicForStop = { stopId ->
                        memoryTargetStopId = stopId
                        showAddMemoryDialog = true
                    },
                    onRefreshMemoryUrl = vm::refreshMemoryUrl,
                    resolveMediaUrl = vm::resolveMediaUrl
                )
                "members" -> MembersTab(
                    members = members,
                    invitations = ui.invitations,
                    isOrganizer = isOrganizer,
                    organizerId = trip?.organizerId.orEmpty(),
                    onInvite = { vm.createInvitation(it) },
                    onRevoke = vm::revokeInvitation,
                    onRemoveMember = vm::removeMember
                )
                "reports" -> ReportsTab(
                    members = members,
                    groupReport = ui.groupReport,
                    individualReport = ui.individualReport,
                    auditLogs = ui.auditLogs,
                    onSelectMember = vm::loadIndividualReport
                )
                else -> when (selectedTab) {
                    0 -> TripHomeTab(
                        tripStatus = trip?.status ?: "planning",
                        dates = trip?.let { "${it.startDate} → ${it.endDate}" }.orEmpty(),
                        myUserId = myUserId,
                        participantCount = activeMembers.size,
                        computed = computed,
                        tripBudgetPaise = trip?.budgetPaise,
                        personalBudgetPaise = trip?.myPersonalBudgetPaise,
                        personalTotalPaise = personalExpenses.sumOf { if (it.isRefund) -it.totalAmountPaise else it.totalAmountPaise },
                        ticketCount = tickets.size,
                        stopsCovered = stops.count { it.isCovered },
                        stopsTotal = stops.size,
                        recentLogs = ui.auditLogs.take(3),
                        isOrganizer = isOrganizer,
                        onChangeStatus = vm::changeTripStatus,
                        onSetTripBudget = { showTripBudgetDialog = true },
                        onEditTrip = { showEditTripDialog = true },
                        onDeleteTrip = { showDeleteTripDialog = true },
                        onOpenTool = { tool ->
                            activeTool = tool
                            if (tool == "members" && isOrganizer) vm.loadInvitations()
                        },
                        onGoToSplit = { selectedTab = 2 }
                    )
                    1 -> ExpensesTab(
                        expenses = visibleExpenses,
                        scopeFilter = expenseScopeFilter,
                        onScopeFilterChange = { expenseScopeFilter = it },
                        decodePayers = vm::decodePayers,
                        onExpenseClick = { expenseActionTarget = it },
                        onAdd = { onAddExpense(vm.tripId, if (expenseScopeFilter == "personal") "personal" else "shared") }
                    )
                    2 -> GroupLedgerTab(
                        tripName = trip?.name ?: "Trip",
                        computed = computed,
                        settlements = settlements,
                        myUserId = myUserId,
                        onRecordSuggested = { repaymentTarget = it },
                        onRecordCustom = { showCustomRepay = true },
                        onConfirm = { id, decision -> vm.confirmSettlement(id, decision) }
                    )
                    3 -> TripMemoriesTab(
                        memories = memories,
                        stops = stops,
                        myUserId = myUserId,
                        isOrganizer = isOrganizer,
                        driveConnected = ui.driveStatus?.connected,
                        resolveMediaUrl = vm::resolveMediaUrl,
                        onAddMemory = { memoryTargetStopId = null; showAddMemoryDialog = true },
                        onRefreshUrl = vm::refreshMemoryUrl,
                        onDeleteMemory = vm::deleteMemory
                    )
                }
            }
        }
    }

    // --- Dialogs ---

    if (showAddMemoryDialog) {
        AddMemoryDialog(
            stops = stops,
            initialStopId = memoryTargetStopId,
            onDismiss = { showAddMemoryDialog = false; memoryTargetStopId = null },
            onSave = { caption, place, stopId, date, mediaFiles ->
                vm.createMemories(caption, place, stopId, date, mediaFiles)
                showAddMemoryDialog = false
                memoryTargetStopId = null
            }
        )
    }

    if (showAddTicketDialog) {
        AddTicketDialog(
            onDismiss = { showAddTicketDialog = false },
            onSave = { title, type, date, media ->
                vm.createTicket(title, type, date, media)
                showAddTicketDialog = false
            }
        )
    }

    if (showAddStopDialog) {
        AddStopDialog(
            onDismiss = { showAddStopDialog = false },
            onSave = { title, time ->
                vm.createStop(title, time)
                showAddStopDialog = false
            }
        )
    }

    editStopTarget?.let { target ->
        AddStopDialog(
            initialTitle = target.title,
            initialTime = target.scheduledTime.orEmpty(),
            dialogTitle = "Edit stop",
            confirmLabel = "Save",
            onDismiss = { editStopTarget = null },
            onSave = { title, time ->
                vm.updateStop(target.id, title, time)
                editStopTarget = null
            }
        )
    }

    if (showEditTripDialog && trip != null) {
        val currentTrip = trip!!
        var name by remember { mutableStateOf(currentTrip.name) }
        var destination by remember { mutableStateOf(currentTrip.destination) }
        var startDate by remember { mutableStateOf(currentTrip.startDate) }
        var endDate by remember { mutableStateOf(currentTrip.endDate) }
        AlertDialog(
            onDismissRequest = { showEditTripDialog = false },
            title = { Text("Edit trip") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    OutlinedTextField(name, { name = it }, label = { Text("Trip name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(destination, { destination = it }, label = { Text("Where?") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        DatePickerField(startDate, { startDate = it }, "Start", Modifier.weight(1f))
                        DatePickerField(endDate, { endDate = it }, "End", Modifier.weight(1f))
                    }
                    if (isOrganizer) {
                        val ctx = androidx.compose.ui.platform.LocalContext.current
                        val ds = ui.driveStatus
                        Spacer(Modifier.height(4.dp))
                        Text("Google Drive Storage", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
                        Text(
                            text = if (ds?.connected == true) {
                                "Connected${ds.googleEmail?.let { " as $it" }.orEmpty()}"
                            } else {
                                "Not connected — connect to enable photos & ticket PDFs."
                            },
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            if (ds?.connected == true) {
                                OutlinedButton(onClick = { vm.disconnectGoogleDrive() }) {
                                    Text("Disconnect Drive")
                                }
                            } else {
                                OutlinedButton(onClick = {
                                    vm.connectGoogleDrive { authUrl ->
                                        runCatching {
                                            ctx.startActivity(
                                                android.content.Intent(
                                                    android.content.Intent.ACTION_VIEW,
                                                    android.net.Uri.parse(authUrl)
                                                )
                                            )
                                        }
                                    }
                                }) {
                                    Text("Connect Google Drive")
                                }
                            }
                        }
                    }
                    if (isOrganizer) {
                        Spacer(Modifier.height(4.dp))
                        TextButton(
                            onClick = {
                                showEditTripDialog = false
                                showDeleteTripDialog = true
                            }
                        ) {
                            Text("Delete this trip", color = CoralNegative)
                        }
                    }
                }
            },
            confirmButton = {
                Button(onClick = {
                    vm.updateTrip(name, destination, startDate, endDate)
                    showEditTripDialog = false
                }) { Text("Save") }
            },
            dismissButton = { TextButton(onClick = { showEditTripDialog = false }) { Text("Cancel") } }
        )
    }

    if (showDeleteTripDialog && trip != null) {
        AlertDialog(
            onDismissRequest = { showDeleteTripDialog = false },
            title = { Text("Delete ${trip!!.name}?") },
            text = { Text("This removes the trip along with its expenses, tickets, stops, and moments for everyone.") },
            confirmButton = {
                Button(
                    onClick = {
                        showDeleteTripDialog = false
                        vm.deleteTrip { onOpenTrips() }
                    }
                ) { Text("Delete") }
            },
            dismissButton = { TextButton(onClick = { showDeleteTripDialog = false }) { Text("Cancel") } }
        )
    }

    if (showPaidAheadDialog) {
        var provider by remember { mutableStateOf("") }
        var amt by remember { mutableStateOf("") }
        var ref by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showPaidAheadDialog = false },
            title = { Text("Paid ahead") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Counts in split once you link it to the final bill.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    OutlinedTextField(provider, { provider = it }, label = { Text("Hotel, tent, or cab") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(amt, { amt = it }, label = { Text("Amount (₹)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(ref, { ref = it }, label = { Text("Note (optional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                }
            },
            confirmButton = {
                Button(onClick = {
                    val paise = FinanceEngine.parseRupeesToPaise(amt) ?: 0L
                    vm.recordContribution(null, myUserId, paise, LocalDate.now().toString(), ref, "direct_provider", provider)
                    showPaidAheadDialog = false
                }) { Text("Save") }
            },
            dismissButton = { TextButton(onClick = { showPaidAheadDialog = false }) { Text("Cancel") } }
        )
    }

    advanceRefundTarget?.let { adv ->
        val maxPaise = (adv.amountPaise - adv.reconciledPaise - adv.refundedPaise).coerceAtLeast(0L)
        var amt by remember { mutableStateOf(FinanceEngine.paiseToPlainRupees(maxPaise)) }
        var reason by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { advanceRefundTarget = null },
            title = { Text("Got refund") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(amt, { amt = it }, label = { Text("Amount (₹)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(reason, { reason = it }, label = { Text("Reason (optional)") }, modifier = Modifier.fillMaxWidth())
                }
            },
            confirmButton = {
                Button(onClick = {
                    val paise = FinanceEngine.parseRupeesToPaise(amt) ?: 0L
                    vm.refundContribution(adv.id, paise, reason)
                    advanceRefundTarget = null
                }) { Text("Save") }
            },
            dismissButton = { TextButton(onClick = { advanceRefundTarget = null }) { Text("Cancel") } }
        )
    }

    if (showTripBudgetDialog) {
        BudgetInputDialog(
            title = "Trip budget",
            subtitle = "Keep group spending inside this amount.",
            initialPaise = trip?.budgetPaise,
            onDismiss = { showTripBudgetDialog = false },
            onSave = { paise -> vm.updateTripBudget(paise); showTripBudgetDialog = false }
        )
    }

    if (showPersonalBudgetDialog) {
        BudgetInputDialog(
            title = "My budget",
            subtitle = "Keep your private spending inside this amount.",
            initialPaise = trip?.myPersonalBudgetPaise,
            onDismiss = { showPersonalBudgetDialog = false },
            onSave = { paise -> vm.updateMyPersonalBudget(paise); showPersonalBudgetDialog = false }
        )
    }

    if (showConflictDialog) {
        ConflictResolutionDialog(
            conflicts = conflicts,
            onKeepServer = { vm.keepServerVersion(it) },
            onDismiss = { showConflictDialog = false }
        )
    }

    if (expenseActionTarget != null) {
        val exp = expenseActionTarget!!
        val isOwner = exp.ownerId == myUserId
        val canEdit = !exp.isRefund && if (exp.scope == "personal") isOwner else (exp.createdBy == myUserId || isOrganizer)
        val canConvert = !exp.isRefund && exp.syncState == "synced" &&
            if (exp.scope == "personal") isOwner else (exp.createdBy == myUserId || isOrganizer)
        val shares = vm.decodeShares(exp.sharesJson)
        val payers = vm.decodePayers(exp.payersJson)
        AlertDialog(
            onDismissRequest = { expenseActionTarget = null },
            title = { Text(exp.title) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(
                        FinanceEngine.formatPaise(if (exp.isRefund) -exp.totalAmountPaise else exp.totalAmountPaise),
                        style = MaterialTheme.typography.headlineSmall.copy(fontFeatureSettings = "tnum"),
                        color = PineTeal
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        StatusPill(categoryMeta(exp.category).first, MaterialTheme.colorScheme.surfaceVariant, MaterialTheme.colorScheme.onSurfaceVariant)
                        StatusPill(if (exp.scope == "personal") "Just me" else "With group", if (exp.scope == "personal") AmberContainer else PineTealContainer, if (exp.scope == "personal") AmberAccent else PineTeal)
                        if (exp.syncState != "synced") StatusPill("Saving…", AmberContainer, AmberAccent)
                    }
                    Text(exp.expenseDate, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (payers.isNotEmpty()) {
                        Spacer(Modifier.height(4.dp))
                        Text("Paid by", style = MaterialTheme.typography.labelMedium)
                        payers.forEach { Text("• ${it.fullName}: ${FinanceEngine.formatPaise(it.amountPaise)}", style = MaterialTheme.typography.bodySmall) }
                    }
                    val allocs = vm.decodeAdvanceAllocations(exp.advanceAllocationsJson)
                    if (allocs.isNotEmpty()) {
                        Spacer(Modifier.height(4.dp))
                        Text("From earlier payments", style = MaterialTheme.typography.labelMedium)
                        allocs.forEach {
                            Text("• ${if (it.sourceType == "common_fund") "Group pool" else "Paid ahead"}: ${FinanceEngine.formatPaise(it.amountPaise)}", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                    Spacer(Modifier.height(4.dp))
                    Text("Each person's part", style = MaterialTheme.typography.labelMedium)
                    shares.forEach {
                        Text("• ${it.fullName}: ${FinanceEngine.formatPaise(it.sharePaise)}", style = MaterialTheme.typography.bodySmall)
                    }
                }
            },
            confirmButton = {
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    if (canConvert) {
                        TextButton(onClick = { convertScopeTarget = exp; expenseActionTarget = null }) {
                            Text(if (exp.scope == "personal") "Split" else "Just me")
                        }
                    }
                    if (!exp.isRefund && exp.syncState == "synced" && exp.scope == "shared") {
                        TextButton(onClick = { refundTarget = exp; expenseActionTarget = null }) { Text("Refund") }
                    }
                    if (isOrganizer && exp.syncState == "synced" && (exp.scope == "shared" || isOwner)) {
                        TextButton(onClick = { voidTarget = exp; expenseActionTarget = null }) {
                            Text("Remove", color = CoralNegative)
                        }
                    }
                    if (canEdit) {
                        Button(onClick = {
                            expenseActionTarget = null
                            onEditExpense(vm.tripId, exp.id)
                        }) { Text("Edit") }
                    }
                }
            },
            dismissButton = { TextButton(onClick = { expenseActionTarget = null }) { Text("Close") } }
        )
    }

    if (convertScopeTarget != null) {
        val exp = convertScopeTarget!!
        val targetScope = if (exp.scope == "personal") "shared" else "personal"
        var reason by remember { mutableStateOf("") }
        var selectedIds by remember(activeMembers) { mutableStateOf(activeMembers.map { it.userId }.toSet()) }
        AlertDialog(
            onDismissRequest = { convertScopeTarget = null },
            title = { Text(if (targetScope == "shared") "Split with group" else "Make just for me") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        if (targetScope == "shared") "Divide ${FinanceEngine.formatPaise(exp.totalAmountPaise)} equally."
                        else "Move ${FinanceEngine.formatPaise(exp.totalAmountPaise)} to My Spend.",
                        style = MaterialTheme.typography.bodySmall
                    )
                    if (targetScope == "shared") {
                        activeMembers.forEach { m ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Checkbox(
                                    checked = m.userId in selectedIds,
                                    onCheckedChange = { c ->
                                        selectedIds = if (c) selectedIds + m.userId else selectedIds - m.userId
                                    }
                                )
                                Text(m.fullName, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                    OutlinedTextField(reason, { reason = it }, label = { Text("Note (optional)") })
                }
            },
            confirmButton = {
                Button(onClick = {
                    vm.convertExpenseScope(exp, targetScope, selectedIds.toList(), reason)
                    convertScopeTarget = null
                }) { Text("Move") }
            },
            dismissButton = { TextButton(onClick = { convertScopeTarget = null }) { Text("Cancel") } }
        )
    }

    if (refundTarget != null) {
        val orig = refundTarget!!
        var amt by remember { mutableStateOf(FinanceEngine.paiseToPlainRupees(orig.totalAmountPaise)) }
        var reason by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { refundTarget = null },
            title = { Text("Add refund") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("For: ${orig.title}", style = MaterialTheme.typography.bodySmall)
                    OutlinedTextField(amt, { amt = it }, label = { Text("Refund amount (₹)") }, singleLine = true)
                    OutlinedTextField(reason, { reason = it }, label = { Text("Note") })
                }
            },
            confirmButton = {
                Button(onClick = {
                    val paise = FinanceEngine.parseRupeesToPaise(amt) ?: 0L
                    vm.refundExpense(orig, paise, LocalDate.now().toString(), reason)
                    refundTarget = null
                }) { Text("Save") }
            },
            dismissButton = { TextButton(onClick = { refundTarget = null }) { Text("Cancel") } }
        )
    }

    if (voidTarget != null) {
        val orig = voidTarget!!
        var reason by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { voidTarget = null },
            title = { Text("Remove bill?") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Removes it from totals while keeping history safe.", style = MaterialTheme.typography.bodySmall)
                    OutlinedTextField(reason, { reason = it }, label = { Text("Why? (required)") })
                }
            },
            confirmButton = { Button(onClick = { vm.voidExpense(orig, reason); voidTarget = null }) { Text("Remove") } },
            dismissButton = { TextButton(onClick = { voidTarget = null }) { Text("Cancel") } }
        )
    }

    if (repaymentTarget != null || showCustomRepay) {
        val sug = repaymentTarget
        var fromId by remember { mutableStateOf(sug?.fromUserId ?: myUserId.ifBlank { members.firstOrNull()?.userId.orEmpty() }) }
        var toId by remember { mutableStateOf(sug?.toUserId ?: members.firstOrNull { it.userId != fromId }?.userId.orEmpty()) }
        var amt by remember { mutableStateOf(sug?.let { FinanceEngine.paiseToPlainRupees(it.amountPaise) }.orEmpty()) }
        var ref by remember { mutableStateOf("") }

        AlertDialog(
            onDismissRequest = { repaymentTarget = null; showCustomRepay = false },
            title = { Text("Log payment") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("${computed.memberNames[fromId] ?: "Someone"} paid ${computed.memberNames[toId] ?: "Someone"}", fontWeight = FontWeight.SemiBold)
                    if (sug == null) {
                        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            members.take(4).forEach { m ->
                                FilterChip(selected = fromId == m.userId, onClick = { fromId = m.userId }, label = { Text(m.fullName.substringBefore(" ")) })
                            }
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            members.filter { it.userId != fromId }.take(4).forEach { m ->
                                FilterChip(selected = toId == m.userId, onClick = { toId = m.userId }, label = { Text(m.fullName.substringBefore(" ")) })
                            }
                        }
                    }
                    OutlinedTextField(amt, { amt = it }, label = { Text("Amount (₹)") }, singleLine = true)
                    OutlinedTextField(ref, { ref = it }, label = { Text("UPI ref or note (optional)") }, singleLine = true)
                }
            },
            confirmButton = {
                Button(onClick = {
                    val paise = FinanceEngine.parseRupeesToPaise(amt) ?: 0L
                    vm.recordSettlement(fromId, toId, paise, ref, "")
                    repaymentTarget = null; showCustomRepay = false
                }) { Text("I paid") }
            },
            dismissButton = { TextButton(onClick = { repaymentTarget = null; showCustomRepay = false }) { Text("Cancel") } }
        )
    }
}

@Composable
private fun TripHomeTab(
    tripStatus: String,
    dates: String,
    myUserId: String,
    participantCount: Int,
    computed: TripComputedState,
    tripBudgetPaise: Long?,
    personalBudgetPaise: Long?,
    personalTotalPaise: Long,
    ticketCount: Int,
    stopsCovered: Int,
    stopsTotal: Int,
    recentLogs: List<com.tripledger.app.data.remote.AuditLogDto>,
    isOrganizer: Boolean,
    onChangeStatus: (String, String?) -> Unit,
    onSetTripBudget: () -> Unit,
    onEditTrip: () -> Unit,
    onDeleteTrip: () -> Unit,
    onOpenTool: (String) -> Unit,
    onGoToSplit: () -> Unit
) {
    val myNet = computed.balances.firstOrNull { it.userId == myUserId }?.netBalancePaise ?: 0L
    val spent = computed.totalActualExpensesPaise
    val remaining = tripBudgetPaise?.let { it - spent }
    val progress = tripBudgetPaise?.let { (spent.toFloat() / it.toFloat()).coerceIn(0f, 1f) } ?: 0f

    LazyColumn(contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        item {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(24.dp))
                    .background(HeroGradient)
                    .padding(22.dp)
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Text(dates, style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.85f))
                        TripStatusChip(tripStatus)
                    }
                    Column {
                        Text(
                            when {
                                remaining == null -> "Group spent so far"
                                remaining < 0L -> "Group budget over by"
                                else -> "Group budget left"
                            },
                            style = MaterialTheme.typography.labelMedium,
                            color = Color.White.copy(alpha = 0.82f)
                        )
                        Text(
                            FinanceEngine.formatPaise(
                                when {
                                    remaining == null -> spent
                                    remaining < 0L -> -remaining
                                    else -> remaining
                                }
                            ),
                            style = MaterialTheme.typography.displaySmall.copy(fontFeatureSettings = "tnum"),
                            color = if (remaining != null && remaining < 0L) CoralContainer else Color.White
                        )
                        if (tripBudgetPaise != null) {
                            Spacer(Modifier.height(8.dp))
                            LinearProgressIndicator(
                                progress = { progress },
                                color = if (progress >= 1f) CoralContainer else if (progress >= 0.8f) AmberContainer else Color.White,
                                trackColor = Color.White.copy(alpha = 0.22f),
                                modifier = Modifier.fillMaxWidth().height(7.dp).clip(RoundedCornerShape(99.dp))
                            )
                            Spacer(Modifier.height(4.dp))
                            Text(
                                "${FinanceEngine.formatPaise(spent)} of ${FinanceEngine.formatPaise(tripBudgetPaise)} (shared)",
                                style = MaterialTheme.typography.bodySmall,
                                color = Color.White.copy(alpha = 0.85f)
                            )
                        } else if (isOrganizer) {
                            TextButton(onClick = onSetTripBudget, contentPadding = PaddingValues(0.dp)) {
                                Text("Set group budget →", color = Color.White, fontWeight = FontWeight.SemiBold)
                            }
                        }
                    }
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Column(Modifier.clickable { onGoToSplit() }) {
                            Text("Your status", style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.78f))
                            Text(
                                when {
                                    myNet > 0 -> "Get ${FinanceEngine.formatPaise(myNet)}"
                                    myNet < 0 -> "Owe ${FinanceEngine.formatPaise(-myNet)}"
                                    else -> "All even"
                                },
                                style = MaterialTheme.typography.titleMedium.copy(fontFeatureSettings = "tnum"),
                                color = Color.White
                            )
                        }
                        Column(horizontalAlignment = Alignment.End, modifier = Modifier.clickable { onOpenTool("wallet") }) {
                            val mySharedShare = computed.balances.firstOrNull { it.userId == myUserId }?.sharePaise ?: 0L
                            Text("My spend", style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.78f))
                            Text(
                                if (personalBudgetPaise != null) {
                                    "${FinanceEngine.formatPaise(mySharedShare)} / ${FinanceEngine.formatPaise(personalBudgetPaise)}"
                                } else {
                                    FinanceEngine.formatPaise(mySharedShare)
                                },
                                style = MaterialTheme.typography.titleMedium.copy(fontFeatureSettings = "tnum"),
                                color = Color.White
                            )
                        }
                    }
                }
            }
        }

        // Clean 2×2 visual tool grid (calm & scannable)
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                ToolTile(Icons.Rounded.AccountBalanceWallet, "My Spend", "Private", Modifier.weight(1f)) { onOpenTool("wallet") }
                ToolTile(
                    Icons.Rounded.ConfirmationNumber,
                    "Tickets",
                    if (ticketCount == 0) "PDFs & photos" else "$ticketCount saved",
                    Modifier.weight(1f)
                ) { onOpenTool("tickets") }
            }
            Spacer(Modifier.height(12.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                ToolTile(
                    Icons.AutoMirrored.Rounded.AltRoute,
                    "Trip Plan",
                    if (stopsTotal == 0) "Route & stops" else "$stopsCovered/$stopsTotal covered",
                    Modifier.weight(1f)
                ) { onOpenTool("stops") }
                ToolTile(Icons.Rounded.Group, "People", "$participantCount going", Modifier.weight(1f)) { onOpenTool("members") }
            }
            Spacer(Modifier.height(10.dp))
            ModernCard(onClick = { onOpenTool("reports") }) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Icon(Icons.Rounded.Assessment, null, tint = PineTeal)
                    Column(Modifier.weight(1f)) {
                        Text("Summary & updates", fontWeight = FontWeight.SemiBold)
                        Text("See where the money went", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Icon(Icons.Rounded.ChevronRight, null, tint = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }

        if (isOrganizer) {
            item {
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    if (tripBudgetPaise != null) OutlinedButton(onClick = onSetTripBudget, shape = RoundedCornerShape(12.dp)) { Text("Edit budget") }
                    OutlinedButton(onClick = onEditTrip, shape = RoundedCornerShape(12.dp)) { Text("Edit trip") }
                    when (tripStatus) {
                        "planning" -> OutlinedButton(onClick = { onChangeStatus("active", null) }, shape = RoundedCornerShape(12.dp)) { Text("Start trip") }
                        "active" -> OutlinedButton(onClick = { onChangeStatus("completed", null) }, shape = RoundedCornerShape(12.dp)) { Text("Finish trip") }
                        "completed" -> OutlinedButton(onClick = { onChangeStatus("active", "Reopened") }, shape = RoundedCornerShape(12.dp)) { Text("Reopen") }
                    }
                    TextButton(onClick = onDeleteTrip) { Text("Delete", color = CoralNegative) }
                }
            }
        }

        if (recentLogs.isNotEmpty()) {
            item {
                Text("Latest updates", style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(8.dp))
                ModernCard {
                    recentLogs.forEachIndexed { idx, log ->
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            modifier = Modifier.padding(vertical = if (idx == 0) 0.dp else 8.dp)
                        ) {
                            MemberAvatar(log.actorName, size = 28.dp)
                            Text(
                                formatActivitySummary(log.actorName, log.entityType, log.action, log.reason),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                }
            }
        }
        item { Spacer(Modifier.height(84.dp)) }
    }
}

@Composable
private fun ToolTile(
    icon: ImageVector,
    title: String,
    subtitle: String,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    ModernCard(modifier = modifier, onClick = onClick) {
        Box(
            modifier = Modifier
                .size(40.dp)
                .clip(RoundedCornerShape(12.dp))
                .background(PineTealContainer),
            contentAlignment = Alignment.Center
        ) {
            Icon(icon, contentDescription = null, tint = PineTeal, modifier = Modifier.size(21.dp))
        }
        Spacer(Modifier.height(10.dp))
        Text(title, style = MaterialTheme.typography.titleMedium)
        Text(subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun ExpensesTab(
    expenses: List<ExpenseEntity>,
    scopeFilter: String,
    onScopeFilterChange: (String) -> Unit,
    decodePayers: (String) -> List<com.tripledger.app.data.remote.ExpensePayerDto>,
    onExpenseClick: (ExpenseEntity) -> Unit,
    onAdd: () -> Unit
) {
    var query by remember { mutableStateOf("") }
    var categoryFilter by remember { mutableStateOf("all") }

    val filtered = remember(expenses, query, categoryFilter) {
        val q = query.trim().lowercase()
        expenses.filter { exp ->
            (categoryFilter == "all" || exp.category == categoryFilter) &&
                (q.isEmpty() || exp.title.lowercase().contains(q) || exp.description.orEmpty().lowercase().contains(q))
        }
    }

    LazyColumn(contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                placeholder = { Text("Search spends...") },
                leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null) },
                trailingIcon = if (query.isNotEmpty()) {
                    { IconButton(onClick = { query = "" }) { Icon(Icons.Rounded.Close, contentDescription = "Clear") } }
                } else null,
                singleLine = true,
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier.fillMaxWidth()
            )
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("all" to "All", "shared" to "With group", "personal" to "Just me").forEach { (key, label) ->
                    FilterChip(selected = scopeFilter == key, onClick = { onScopeFilterChange(key) }, label = { Text(label) })
                }
            }
            Row(
                modifier = Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                FilterChip(selected = categoryFilter == "all", onClick = { categoryFilter = "all" }, label = { Text("Any type") })
                EXPENSE_CATEGORIES.forEach { cat ->
                    FilterChip(
                        selected = categoryFilter == cat,
                        onClick = { categoryFilter = if (categoryFilter == cat) "all" else cat },
                        label = { Text(categoryMeta(cat).first) }
                    )
                }
            }
        }
        if (filtered.isEmpty()) {
            item {
                EmptyState(
                    title = if (expenses.isEmpty()) "No spends yet" else "No matching spends",
                    subtitle = if (expenses.isEmpty()) "Tap + Add spend to log your first bill." else "Try clearing your search or filters.",
                    actionLabel = if (expenses.isEmpty()) "Add spend" else null,
                    onAction = if (expenses.isEmpty()) onAdd else null
                )
            }
        } else {
            items(filtered, key = { it.id }) { exp ->
                val payers = decodePayers(exp.payersJson)
                val whoPaid = when {
                    exp.scope == "personal" -> "Just me"
                    exp.fundingSource == "common_fund" -> "From pool"
                    payers.size > 1 -> "${payers.size} people paid"
                    else -> payers.firstOrNull()?.fullName?.let { "$it paid" } ?: "Mixed"
                }
                ModernCard(onClick = { onExpenseClick(exp) }) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        CategoryBadge(exp.category)
                        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(exp.title, style = MaterialTheme.typography.titleMedium, maxLines = 1)
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    "$whoPaid • ${exp.expenseDate}",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                                if (exp.syncState == "pending") StatusPill("Saving…", AmberContainer, AmberAccent)
                                if (exp.syncState == "conflict") StatusPill("Check", CoralContainer, CoralNegative)
                            }
                        }
                        val signed = if (exp.isRefund) -exp.totalAmountPaise else exp.totalAmountPaise
                        Text(
                            FinanceEngine.formatPaise(signed),
                            style = MaterialTheme.typography.titleMedium.copy(fontFeatureSettings = "tnum"),
                            fontWeight = FontWeight.Bold,
                            color = if (exp.isRefund) EmeraldPositive else MaterialTheme.colorScheme.onSurface
                        )
                    }
                }
            }
        }
        item { Spacer(Modifier.height(84.dp)) }
    }
}

@Composable
private fun MembersTab(
    members: List<TripMemberEntity>,
    invitations: List<com.tripledger.app.data.remote.InvitationDto>,
    isOrganizer: Boolean,
    organizerId: String,
    onInvite: (String?) -> Unit,
    onRevoke: (String) -> Unit,
    onRemoveMember: (String) -> Unit
) {
    val clipboard = LocalClipboardManager.current
    var email by remember { mutableStateOf("") }

    LazyColumn(contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (isOrganizer) {
            item {
                ModernCard {
                    Text("Invite friends", style = MaterialTheme.typography.titleMedium)
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(email, { email = it }, label = { Text("Email (optional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Spacer(Modifier.height(10.dp))
                    Button(onClick = { onInvite(email); email = "" }, shape = RoundedCornerShape(12.dp)) { Text("Get invite code") }
                }
            }
        }
        items(members, key = { it.userId }) { m ->
            ModernCard {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    MemberAvatar(m.fullName)
                    Column(Modifier.weight(1f)) {
                        Text(m.fullName, fontWeight = FontWeight.SemiBold)
                        Text(if (m.role == "organizer") "Organizer" else "Friend", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    if (m.status == "removed") {
                        StatusPill("Left", AmberContainer, AmberAccent)
                    } else if (isOrganizer && m.userId != organizerId) {
                        TextButton(onClick = { onRemoveMember(m.userId) }) { Text("Remove", color = CoralNegative) }
                    }
                }
            }
        }
        if (isOrganizer && invitations.isNotEmpty()) {
            item { Text("Invite codes", style = MaterialTheme.typography.titleMedium) }
            items(invitations, key = { it.id }) { inv ->
                ModernCard {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(inv.token, fontWeight = FontWeight.Bold)
                            Text(prettyLabel(inv.status), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        IconButton(onClick = { clipboard.setText(AnnotatedString(inv.token)) }) {
                            Icon(Icons.Rounded.ContentCopy, contentDescription = "Copy code")
                        }
                        if (inv.status == "pending") {
                            TextButton(onClick = { onRevoke(inv.id) }) { Text("Cancel", color = CoralNegative) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ReportsTab(
    members: List<TripMemberEntity>,
    groupReport: com.tripledger.app.data.remote.GroupReportDto?,
    individualReport: com.tripledger.app.data.remote.IndividualReportDto?,
    auditLogs: List<com.tripledger.app.data.remote.AuditLogDto>,
    onSelectMember: (String) -> Unit
) {
    LazyColumn(contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        item {
            ModernCard {
                Text("Where the money went", style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(8.dp))
                if (groupReport == null) {
                    Text("Go online to load summary.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                } else {
                    Text(
                        FinanceEngine.formatPaise(groupReport.totalActualSpendingPaise),
                        style = MaterialTheme.typography.headlineSmall.copy(fontFeatureSettings = "tnum")
                    )
                    Text("total group spend", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.height(10.dp))
                    val maxCat = (groupReport.categorySpendingPaise.values.maxOrNull() ?: 1L).coerceAtLeast(1L)
                    groupReport.categorySpendingPaise.forEach { (cat, amt) ->
                        Column(verticalArrangement = Arrangement.spacedBy(3.dp), modifier = Modifier.padding(vertical = 3.dp)) {
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                Text(categoryMeta(cat).first, style = MaterialTheme.typography.bodySmall)
                                Text(FinanceEngine.formatPaise(amt), style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.SemiBold)
                            }
                            Box(
                                Modifier
                                    .fillMaxWidth((amt.toFloat() / maxCat.toFloat()).coerceIn(0.03f, 1f))
                                    .height(7.dp)
                                    .background(PineTeal, RoundedCornerShape(99.dp))
                            )
                        }
                    }
                }
            }
        }
        item {
            ModernCard {
                Text("By person", style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    members.take(4).forEach { m ->
                        FilterChip(
                            selected = individualReport?.userId == m.userId,
                            onClick = { onSelectMember(m.userId) },
                            label = { Text(m.fullName.substringBefore(" ")) }
                        )
                    }
                }
                Spacer(Modifier.height(8.dp))
                individualReport?.let { r ->
                    Text("Paid: ${FinanceEngine.formatPaise(r.totalPaidPaise)} • Share: ${FinanceEngine.formatPaise(r.sharedSharePaise)}")
                    if (r.personalSpendingPaise > 0) Text("Just me: ${FinanceEngine.formatPaise(r.personalSpendingPaise)}", style = MaterialTheme.typography.bodySmall)
                    Spacer(Modifier.height(4.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) { Text("Balance: "); BalanceText(r.netBalancePaise) }
                }
            }
        }
        item { Text("All updates", style = MaterialTheme.typography.titleMedium) }
        items(auditLogs, key = { it.id }) { l ->
            ModernCard {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    MemberAvatar(l.actorName, size = 30.dp)
                    Text(formatActivitySummary(l.actorName, l.entityType, l.action, l.reason), style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}

@Composable
private fun BudgetInputDialog(
    title: String,
    subtitle: String,
    initialPaise: Long?,
    onDismiss: () -> Unit,
    onSave: (Long) -> Unit
) {
    var draft by remember { mutableStateOf(initialPaise?.let { FinanceEngine.paiseToPlainRupees(it) }.orEmpty()) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                OutlinedTextField(
                    value = draft,
                    onValueChange = { draft = it },
                    label = { Text("Amount (₹, blank to clear)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = {
            Button(onClick = {
                val paise = if (draft.isBlank()) 0L else (FinanceEngine.parseRupeesToPaise(draft) ?: 0L)
                onSave(paise)
            }) { Text("Save") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } }
    )
}

@Composable
private fun ConflictResolutionDialog(
    conflicts: List<PendingSyncOpEntity>,
    onKeepServer: (PendingSyncOpEntity) -> Unit,
    onDismiss: () -> Unit
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Needs a quick look") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("Someone else updated this while you were offline.", style = MaterialTheme.typography.bodySmall)
                conflicts.forEach { op ->
                    Surface(color = CoralContainer, shape = RoundedCornerShape(10.dp), modifier = Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text(op.errorMessage ?: "Conflict", style = MaterialTheme.typography.bodySmall, color = CoralNegative)
                            TextButton(onClick = { onKeepServer(op) }) { Text("Use latest version") }
                        }
                    }
                }
            }
        },
        confirmButton = { Button(onClick = onDismiss) { Text("Done") } }
    )
}
