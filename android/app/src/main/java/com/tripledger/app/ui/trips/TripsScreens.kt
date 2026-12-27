package com.tripledger.app.ui.trips

import androidx.compose.foundation.background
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
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.CalendarToday
import androidx.compose.material.icons.rounded.FlightTakeoff
import androidx.compose.material.icons.rounded.GroupAdd
import androidx.compose.material.icons.rounded.LocationOn
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.tripledger.app.BuildConfig
import com.tripledger.app.data.local.TripEntity
import com.tripledger.app.domain.FinanceEngine
import com.tripledger.app.ui.auth.ServerUrlDialog
import com.tripledger.app.ui.components.DatePickerField
import com.tripledger.app.ui.components.EmptyState
import com.tripledger.app.ui.components.ErrorBanner
import com.tripledger.app.ui.components.MemberAvatar
import com.tripledger.app.ui.components.ModernCard
import com.tripledger.app.ui.components.SyncStatusBanner
import com.tripledger.app.ui.components.TripStatusChip
import com.tripledger.app.ui.theme.HeroGradient
import com.tripledger.app.ui.theme.PineTealContainer
import java.time.LocalDate

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TripsScreen(
    onOpenTrip: (String) -> Unit,
    vm: TripsViewModel = hiltViewModel()
) {
    val trips by vm.trips.collectAsState()
    val pendingOps by vm.pendingOps.collectAsState()
    val session by vm.session.collectAsState()
    val ui by vm.uiState.collectAsState()

    var showCreateDialog by remember { mutableStateOf(false) }
    var showJoinDialog by remember { mutableStateOf(false) }
    var showProfileDialog by remember { mutableStateOf(false) }
    var showServerDialog by remember { mutableStateOf(false) }

    val pendingCount = pendingOps.count { it.status != "conflict" }
    val conflictCount = pendingOps.count { it.status == "conflict" }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        floatingActionButton = {
            ExtendedFloatingActionButton(
                onClick = { showCreateDialog = true },
                shape = RoundedCornerShape(18.dp),
                icon = { Icon(Icons.Rounded.Add, contentDescription = null) },
                text = { Text("New Trip", fontWeight = FontWeight.SemiBold) }
            )
        }
    ) { padding ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
            contentPadding = PaddingValues(horizontal = 18.dp, vertical = 14.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 6.dp, bottom = 4.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column {
                        Text(
                            "TripLedger",
                            style = MaterialTheme.typography.headlineSmall,
                            color = MaterialTheme.colorScheme.onBackground
                        )
                        Text(
                            session?.fullName?.let { "Hey, ${it.substringBefore(" ")}" } ?: "Your trips",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        IconButton(onClick = { showJoinDialog = true }) {
                            Icon(Icons.Rounded.GroupAdd, contentDescription = "Join trip")
                        }
                        IconButton(onClick = { vm.refresh() }) {
                            Icon(Icons.Rounded.Refresh, contentDescription = "Refresh")
                        }
                        Surface(
                            onClick = { showProfileDialog = true },
                            shape = RoundedCornerShape(999.dp),
                            color = Color.Transparent
                        ) {
                            MemberAvatar(session?.fullName ?: "?", size = 36.dp)
                        }
                    }
                }
            }

            item {
                if (ui.error != null) ErrorBanner(ui.error!!, vm::clearMessage)
                SyncStatusBanner(
                    pendingCount = pendingCount,
                    conflictCount = conflictCount,
                    onSyncNow = vm::syncNow,
                    onReviewConflicts = {
                        pendingOps.firstOrNull { it.status == "conflict" }?.tripId?.let(onOpenTrip)
                    }
                )
            }

            if (trips.isEmpty()) {
                item {
                    EmptyState(
                        title = "Where to next?",
                        subtitle = "Start a trip with a budget, or join your friends with a code.",
                        icon = Icons.Rounded.FlightTakeoff,
                        actionLabel = "Start a Trip",
                        onAction = { showCreateDialog = true }
                    )
                }
            } else {
                item {
                    Text(
                        "Your Trips",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(top = 4.dp)
                    )
                }
                items(trips, key = { it.id }) { trip ->
                    TripCard(trip = trip, onClick = { onOpenTrip(trip.id) })
                }
            }
            item { Spacer(Modifier.height(84.dp)) }
        }
    }

    if (showCreateDialog) {
        val today = remember { LocalDate.now().toString() }
        var name by remember { mutableStateOf("") }
        var destination by remember { mutableStateOf("") }
        var startDate by remember { mutableStateOf(today) }
        var endDate by remember { mutableStateOf(LocalDate.now().plusDays(2).toString()) }
        var budgetText by remember { mutableStateOf("") }

        AlertDialog(
            onDismissRequest = { showCreateDialog = false },
            title = { Text("New Trip") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    OutlinedTextField(name, { name = it }, label = { Text("Trip name (e.g. Goa Weekend)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(destination, { destination = it }, label = { Text("Where?") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(budgetText, { budgetText = it }, label = { Text("Budget (₹, optional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        DatePickerField(startDate, { startDate = it }, "Start", Modifier.weight(1f))
                        DatePickerField(endDate, { endDate = it }, "End", Modifier.weight(1f))
                    }
                }
            },
            confirmButton = {
                Button(onClick = {
                    val bPaise = if (budgetText.isBlank()) null else FinanceEngine.parseRupeesToPaise(budgetText)?.takeIf { it > 0L }
                    vm.createTrip(name, destination, "", startDate, endDate, "INR", bPaise) { id ->
                        showCreateDialog = false
                        onOpenTrip(id)
                    }
                }) { Text("Create") }
            },
            dismissButton = { TextButton(onClick = { showCreateDialog = false }) { Text("Cancel") } }
        )
    }

    if (showJoinDialog) {
        var token by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showJoinDialog = false },
            title = { Text("Join a Trip") },
            text = {
                OutlinedTextField(
                    value = token,
                    onValueChange = { token = it },
                    label = { Text("Paste invite code") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            },
            confirmButton = {
                Button(onClick = {
                    vm.joinTrip(token) { id ->
                        showJoinDialog = false
                        onOpenTrip(id)
                    }
                }) { Text("Join") }
            },
            dismissButton = { TextButton(onClick = { showJoinDialog = false }) { Text("Cancel") } }
        )
    }

    if (showProfileDialog && session != null) {
        var name by remember { mutableStateOf(session!!.fullName.orEmpty()) }
        var phone by remember { mutableStateOf(session!!.phone.orEmpty()) }
        AlertDialog(
            onDismissRequest = { showProfileDialog = false },
            title = { Text("Your Profile") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(session!!.email.orEmpty(), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    OutlinedTextField(name, { name = it }, label = { Text("Name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(phone, { phone = it }, label = { Text("Phone (optional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    if (BuildConfig.DEBUG) {
                        TextButton(onClick = { showProfileDialog = false; showServerDialog = true }) {
                            Text("Server: ${session!!.baseUrl.removePrefix("http://").removeSuffix("/")}")
                        }
                    }
                }
            },
            confirmButton = {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TextButton(onClick = { showProfileDialog = false; vm.logout() }) {
                        Text("Log out", color = MaterialTheme.colorScheme.error)
                    }
                    Button(onClick = { vm.updateProfile(name, phone); showProfileDialog = false }) { Text("Save") }
                }
            },
            dismissButton = { TextButton(onClick = { showProfileDialog = false }) { Text("Close") } }
        )
    }

    if (showServerDialog && session != null) {
        ServerUrlDialog(
            currentUrl = session!!.baseUrl,
            onDismiss = { showServerDialog = false },
            onSave = { vm.saveBaseUrl(it); showServerDialog = false }
        )
    }
}

@Composable
private fun TripCard(trip: TripEntity, onClick: () -> Unit) {
    ModernCard(onClick = onClick) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(
                modifier = Modifier
                    .size(52.dp)
                    .clip(RoundedCornerShape(16.dp))
                    .background(HeroGradient),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    trip.destination.take(1).uppercase(),
                    style = MaterialTheme.typography.titleLarge,
                    color = Color.White,
                    fontWeight = FontWeight.Bold
                )
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(trip.name, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                    TripStatusChip(trip.status)
                }
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    Icon(Icons.Rounded.LocationOn, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(14.dp))
                    Text(trip.destination, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text("•", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text("${trip.memberCount} going", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
        Spacer(Modifier.height(10.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                Icon(Icons.Rounded.CalendarToday, contentDescription = null, tint = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(13.dp))
                Text("${trip.startDate} → ${trip.endDate}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            trip.budgetPaise?.let { b ->
                Surface(color = PineTealContainer, shape = RoundedCornerShape(999.dp)) {
                    Text(
                        "Budget ${FinanceEngine.formatPaise(b)}",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.padding(horizontal = 9.dp, vertical = 3.dp)
                    )
                }
            }
        }
    }
}
