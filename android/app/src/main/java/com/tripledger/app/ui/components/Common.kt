package com.tripledger.app.ui.components

import android.graphics.Bitmap
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ReceiptLong
import androidx.compose.material.icons.rounded.Bed
import androidx.compose.material.icons.rounded.CalendarToday
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.ConfirmationNumber
import androidx.compose.material.icons.rounded.DirectionsCar
import androidx.compose.material.icons.rounded.Landscape
import androidx.compose.material.icons.rounded.Restaurant
import androidx.compose.material.icons.rounded.ShoppingBag
import androidx.compose.material.icons.rounded.SyncProblem
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset
import com.tripledger.app.domain.FinanceEngine
import com.tripledger.app.ui.theme.AmberAccent
import com.tripledger.app.ui.theme.AmberContainer
import com.tripledger.app.ui.theme.AvatarPalettes
import com.tripledger.app.ui.theme.CoralContainer
import com.tripledger.app.ui.theme.CoralNegative
import com.tripledger.app.ui.theme.EmeraldContainer
import com.tripledger.app.ui.theme.EmeraldPositive
import com.tripledger.app.ui.theme.PineTeal
import com.tripledger.app.ui.theme.PineTealContainer
import kotlin.math.abs

val EXPENSE_CATEGORIES = listOf(
    "food", "transportation", "accommodation", "tickets", "activities", "shopping", "other"
)

fun categoryMeta(category: String): Triple<String, ImageVector, Pair<Color, Color>> = when (category) {
    "accommodation" -> Triple("Stay", Icons.Rounded.Bed, Color(0xFFE0E7FF) to Color(0xFF3730A3))
    "food" -> Triple("Food", Icons.Rounded.Restaurant, Color(0xFFFFEDD5) to Color(0xFF9A3412))
    "transportation" -> Triple("Travel", Icons.Rounded.DirectionsCar, Color(0xFFDBEAFE) to Color(0xFF1E40AF))
    "tickets" -> Triple("Tickets", Icons.Rounded.ConfirmationNumber, Color(0xFFEDE9FE) to Color(0xFF5B21B6))
    "activities" -> Triple("Fun", Icons.Rounded.Landscape, Color(0xFFD1FAE5) to Color(0xFF065F46))
    "shopping" -> Triple("Shopping", Icons.Rounded.ShoppingBag, Color(0xFFFCE7F3) to Color(0xFF9D174D))
    else -> Triple("Other", Icons.AutoMirrored.Rounded.ReceiptLong, Color(0xFFEAF0EE) to Color(0xFF334155))
}

fun prettyLabel(raw: String): String =
    raw.replace("_", " ").replaceFirstChar { it.uppercase() }

fun formatActivitySummary(actorName: String, entityType: String, action: String, reason: String?): String {
    val phrase = when (entityType to action) {
        "trip" to "created" -> "started the trip"
        "trip" to "updated" -> "updated trip info"
        "trip" to "status_changed" -> "changed trip status"
        "trip" to "reopened" -> "reopened the trip"
        "member" to "joined" -> "joined"
        "member" to "removed" -> "removed someone"
        "invitation" to "created" -> "made an invite code"
        "invitation" to "revoked" -> "cancelled an invite"
        "expense" to "created" -> "added a bill"
        "personal_expense" to "created" -> "saved a private spend"
        "expense" to "updated", "personal_expense" to "updated" -> "edited a bill"
        "expense" to "voided", "personal_expense" to "voided" -> "removed a bill"
        "expense" to "refund_created", "personal_expense" to "refund_created" -> "got a refund"
        "expense" to "scope_converted" -> "moved a bill"
        "expense" to "advances_reconciled" -> "matched a booking"
        "trip_fund" to "created" -> "started the group pool"
        "fund_transaction" to "contribution_recorded" -> "put cash in the pool"
        "fund_transaction" to "provider_payment_recorded" -> "booked ahead from pool"
        "fund_transaction" to "refund_recorded" -> "put refund in pool"
        "contribution" to "created" -> "paid ahead"
        "contribution" to "refunded" -> "got cash back"
        "commitment" to "created" -> "added a plan"
        "commitment" to "status_changed" -> "updated a plan"
        "settlement" to "recorded" -> "paid back"
        "settlement" to "confirmed" -> "confirmed payment"
        "settlement" to "rejected" -> "flagged a payment"
        "memory" to "created" -> "shared a moment"
        "ticket" to "created" -> "added a ticket"
        "trip_stop" to "created" -> "added a stop"
        "sync_conflict" to "version_mismatch", "sync_conflict" to "edit_on_voided" -> "kept latest version"
        else -> "${prettyLabel(action).lowercase()} ${prettyLabel(entityType).lowercase()}"
    }
    return "$actorName $phrase${reason?.takeIf { it.isNotBlank() }?.let { " • $it" }.orEmpty()}"
}

@Composable
fun ModernCard(
    modifier: Modifier = Modifier,
    onClick: (() -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit
) {
    val shape = RoundedCornerShape(20.dp)
    val border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline)
    if (onClick != null) {
        Surface(
            modifier = modifier.fillMaxWidth(),
            onClick = onClick,
            shape = shape,
            color = MaterialTheme.colorScheme.surface,
            border = border
        ) {
            Column(modifier = Modifier.padding(16.dp), content = content)
        }
    } else {
        Surface(
            modifier = modifier.fillMaxWidth(),
            shape = shape,
            color = MaterialTheme.colorScheme.surface,
            border = border
        ) {
            Column(modifier = Modifier.padding(16.dp), content = content)
        }
    }
}

@Composable
fun MemberAvatar(name: String, size: Dp = 36.dp) {
    val palette = AvatarPalettes[abs(name.hashCode()) % AvatarPalettes.size]
    val initial = name.trim().firstOrNull()?.uppercaseChar()?.toString() ?: "?"
    Box(
        modifier = Modifier
            .size(size)
            .clip(CircleShape)
            .background(palette.first),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = initial,
            color = palette.second,
            fontWeight = FontWeight.Bold,
            style = if (size >= 40.dp) MaterialTheme.typography.titleMedium else MaterialTheme.typography.labelMedium
        )
    }
}

@Composable
fun CategoryBadge(category: String, size: Dp = 42.dp) {
    val (_, icon, colors) = categoryMeta(category)
    Box(
        modifier = Modifier
            .size(size)
            .clip(RoundedCornerShape(13.dp))
            .background(colors.first),
        contentAlignment = Alignment.Center
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            tint = colors.second,
            modifier = Modifier.size(size * 0.52f)
        )
    }
}

@Composable
fun StatusPill(label: String, container: Color, content: Color) {
    Surface(
        color = container,
        contentColor = content,
        shape = RoundedCornerShape(999.dp)
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
        )
    }
}

@Composable
fun TripStatusChip(status: String) {
    val (label, bg, fg) = when (status) {
        "active" -> Triple("Live", EmeraldContainer, EmeraldPositive)
        "completed" -> Triple("Done", PineTealContainer, PineTeal)
        "cancelled" -> Triple("Cancelled", CoralContainer, CoralNegative)
        else -> Triple("Planning", AmberContainer, AmberAccent)
    }
    StatusPill(label, bg, fg)
}

@Composable
fun BalanceText(paise: Long, showPlus: Boolean = true, modifier: Modifier = Modifier) {
    val color = when {
        paise > 0 -> EmeraldPositive
        paise < 0 -> CoralNegative
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    Text(
        text = FinanceEngine.formatPaise(paise, showPlus = showPlus),
        color = color,
        fontWeight = FontWeight.Bold,
        style = MaterialTheme.typography.titleMedium.copy(fontFeatureSettings = "tnum"),
        modifier = modifier
    )
}

@Composable
fun ErrorBanner(message: String, onDismiss: () -> Unit) {
    Surface(
        color = CoralContainer,
        contentColor = CoralNegative,
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp)
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text(message, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
            TextButton(onClick = onDismiss) {
                Text("OK", color = CoralNegative, fontWeight = FontWeight.SemiBold)
            }
        }
    }
}

@Composable
fun SyncStatusBanner(
    pendingCount: Int,
    conflictCount: Int,
    onSyncNow: () -> Unit,
    onReviewConflicts: () -> Unit
) {
    if (pendingCount == 0 && conflictCount == 0) return
    val isConflict = conflictCount > 0
    val bg = if (isConflict) CoralContainer else AmberContainer
    val fg = if (isConflict) CoralNegative else AmberAccent
    Surface(
        color = bg,
        contentColor = fg,
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 6.dp)
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Icon(
                imageVector = if (isConflict) Icons.Rounded.SyncProblem else Icons.Rounded.CloudOff,
                contentDescription = null,
                modifier = Modifier.size(20.dp)
            )
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = if (isConflict) "$conflictCount item(s) need a look"
                    else "$pendingCount waiting to save online",
                    style = MaterialTheme.typography.labelMedium
                )
                Text(
                    text = if (isConflict) "Someone else edited it too."
                    else "Saved safely on your phone.",
                    style = MaterialTheme.typography.bodySmall
                )
            }
            if (isConflict) {
                Button(
                    onClick = onReviewConflicts,
                    colors = ButtonDefaults.buttonColors(containerColor = fg, contentColor = Color.White),
                    shape = RoundedCornerShape(10.dp)
                ) {
                    Text("Fix", style = MaterialTheme.typography.labelMedium)
                }
            } else {
                TextButton(onClick = onSyncNow) {
                    Text("Sync", color = fg, fontWeight = FontWeight.SemiBold)
                }
            }
        }
    }
}

@Composable
fun EmptyState(
    title: String,
    subtitle: String,
    icon: ImageVector = Icons.AutoMirrored.Rounded.ReceiptLong,
    actionLabel: String? = null,
    onAction: (() -> Unit)? = null
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 42.dp, horizontal = 28.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Box(
            modifier = Modifier
                .size(64.dp)
                .clip(RoundedCornerShape(20.dp))
                .background(PineTealContainer),
            contentAlignment = Alignment.Center
        ) {
            Icon(icon, contentDescription = null, tint = PineTeal, modifier = Modifier.size(30.dp))
        }
        Spacer(Modifier.height(14.dp))
        Text(title, style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center)
        Spacer(Modifier.height(4.dp))
        Text(
            subtitle,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center
        )
        if (actionLabel != null && onAction != null) {
            Spacer(Modifier.height(16.dp))
            Button(onClick = onAction, shape = RoundedCornerShape(14.dp)) {
                Text(actionLabel)
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DatePickerField(
    value: String,
    onValueChange: (String) -> Unit,
    label: String,
    modifier: Modifier = Modifier
) {
    var open by remember { mutableStateOf(false) }

    Box(modifier = modifier) {
        OutlinedTextField(
            value = value,
            onValueChange = {},
            readOnly = true,
            enabled = false,
            singleLine = true,
            label = { Text(label) },
            trailingIcon = { Icon(Icons.Rounded.CalendarToday, contentDescription = null, modifier = Modifier.size(18.dp)) },
            colors = OutlinedTextFieldDefaults.colors(
                disabledTextColor = MaterialTheme.colorScheme.onSurface,
                disabledBorderColor = MaterialTheme.colorScheme.outline,
                disabledLabelColor = MaterialTheme.colorScheme.onSurfaceVariant,
                disabledTrailingIconColor = MaterialTheme.colorScheme.primary
            ),
            modifier = Modifier.fillMaxWidth()
        )
        Box(
            modifier = Modifier
                .matchParentSize()
                .clickable { open = true }
        )
    }

    if (open) {
        val initialMillis = remember(value) {
            runCatching { LocalDate.parse(value).atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli() }.getOrNull()
        }
        val state = rememberDatePickerState(initialSelectedDateMillis = initialMillis)
        DatePickerDialog(
            onDismissRequest = { open = false },
            confirmButton = {
                TextButton(
                    onClick = {
                        state.selectedDateMillis?.let { millis ->
                            val picked = Instant.ofEpochMilli(millis).atZone(ZoneOffset.UTC).toLocalDate()
                            onValueChange(picked.toString())
                        }
                        open = false
                    }
                ) { Text("OK") }
            },
            dismissButton = { TextButton(onClick = { open = false }) { Text("Cancel") } }
        ) {
            DatePicker(state = state)
        }
    }
}

fun isUrlExpired(expiresAtIso: String?): Boolean {
    if (expiresAtIso.isNullOrBlank()) return false
    return runCatching {
        Instant.parse(expiresAtIso).isBefore(Instant.now().plusSeconds(30))
    }.getOrDefault(false)
}

@Composable
fun PhotoViewerDialog(
    bitmap: Bitmap? = null,
    imageUrl: String? = null,
    contentDescription: String,
    onDismiss: () -> Unit
) {
    var scale by remember { mutableFloatStateOf(1f) }
    var offset by remember { mutableStateOf(Offset.Zero) }

    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false)
    ) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(Color.Black.copy(alpha = 0.94f))
        ) {
            val zoomModifier = Modifier
                .fillMaxSize()
                .pointerInput(Unit) {
                    detectTransformGestures { _, pan, zoom, _ ->
                        val nextScale = (scale * zoom).coerceIn(1f, 4f)
                        scale = nextScale
                        offset = if (nextScale > 1f) offset + pan else Offset.Zero
                    }
                }
                .graphicsLayer(
                    scaleX = scale,
                    scaleY = scale,
                    translationX = offset.x,
                    translationY = offset.y
                )
            if (bitmap != null) {
                Image(
                    bitmap = bitmap.asImageBitmap(),
                    contentDescription = contentDescription,
                    contentScale = ContentScale.Fit,
                    modifier = zoomModifier
                )
            } else if (!imageUrl.isNullOrBlank()) {
                coil.compose.AsyncImage(
                    model = imageUrl,
                    contentDescription = contentDescription,
                    contentScale = ContentScale.Fit,
                    modifier = zoomModifier
                )
            }
            IconButton(
                onClick = onDismiss,
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(18.dp)
                    .background(Color.Black.copy(alpha = 0.55f), CircleShape)
            ) {
                Icon(Icons.Rounded.Close, contentDescription = "Close", tint = Color.White)
            }
        }
    }
}
