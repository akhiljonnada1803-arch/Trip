package com.tripledger.app.ui.dashboard

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.Base64
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.AltRoute
import androidx.compose.material.icons.rounded.AddAPhoto
import androidx.compose.material.icons.rounded.ArrowDownward
import androidx.compose.material.icons.rounded.ArrowUpward
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.Train
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.tripledger.app.data.local.MemoryEntity
import com.tripledger.app.data.local.TripStopEntity
import com.tripledger.app.ui.components.EmptyState
import com.tripledger.app.ui.components.ModernCard
import com.tripledger.app.ui.components.PhotoViewerDialog
import com.tripledger.app.ui.components.StatusPill
import com.tripledger.app.ui.theme.CoralNegative
import com.tripledger.app.ui.theme.EmeraldContainer
import com.tripledger.app.ui.theme.EmeraldPositive
import com.tripledger.app.ui.theme.PineTeal
import com.tripledger.app.ui.theme.PineTealContainer

@Composable
fun TripPlanTab(
    stops: List<TripStopEntity>,
    memories: List<MemoryEntity>,
    myUserId: String,
    isOrganizer: Boolean,
    onAddStop: () -> Unit,
    onToggleStop: (TripStopEntity) -> Unit,
    onEditStop: (TripStopEntity) -> Unit,
    onMoveStop: (String, String) -> Unit,
    onDeleteStop: (TripStopEntity) -> Unit,
    onAddPicForStop: (String) -> Unit,
    onRefreshMemoryUrl: (MemoryEntity) -> Unit,
    resolveMediaUrl: (String) -> String = { it }
) {
    var previewBitmap by remember { mutableStateOf<Pair<Bitmap, String>?>(null) }
    var previewUrl by remember { mutableStateOf<Pair<String, String>?>(null) }
    val memoriesByStop = remember(memories) { memories.filter { it.stopId != null }.groupBy { it.stopId!! } }
    val coveredCount = stops.count { it.isCovered }
    val leftCount = stops.size - coveredCount
    val nextStopIndex = stops.indexOfFirst { !it.isCovered }
    val progress = if (stops.isEmpty()) 0f else coveredCount.toFloat() / stops.size.toFloat()
    val trackMuted = MaterialTheme.colorScheme.outline

    LazyColumn(contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(0.dp)) {
        item {
            ModernCard {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column {
                        Text(
                            if (stops.isEmpty()) "No stops yet"
                            else if (leftCount == 0) "All stops covered!"
                            else "$coveredCount of ${stops.size} covered",
                            style = MaterialTheme.typography.titleMedium,
                            fontWeight = FontWeight.Bold
                        )
                        Text(
                            if (stops.isEmpty()) "Add your route stops like train stations."
                            else if (leftCount == 0) "Trip route complete."
                            else "$leftCount left • Tap a stop when you reach it",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    if (stops.isNotEmpty()) {
                        StatusPill(
                            if (leftCount == 0) "Done" else "$leftCount left",
                            if (leftCount == 0) EmeraldContainer else PineTealContainer,
                            if (leftCount == 0) EmeraldPositive else PineTeal
                        )
                    }
                }
                if (stops.isNotEmpty()) {
                    Spacer(Modifier.height(10.dp))
                    LinearProgressIndicator(
                        progress = { progress },
                        color = if (leftCount == 0) EmeraldPositive else PineTeal,
                        trackColor = PineTealContainer,
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(7.dp)
                            .clip(RoundedCornerShape(99.dp))
                    )
                }
            }
            Spacer(Modifier.height(14.dp))
        }

        if (stops.isEmpty()) {
            item {
                EmptyState(
                    title = "Build your trip route",
                    subtitle = "Add places like Borra Caves, Coffee Museum, or Check-in and tick them off as you go.",
                    icon = Icons.AutoMirrored.Rounded.AltRoute,
                    actionLabel = "Add first stop",
                    onAction = onAddStop
                )
            }
        } else {
            itemsIndexed(stops, key = { _, s -> s.id }) { idx, stop ->
                val isFirst = idx == 0
                val isLast = idx == stops.lastIndex
                val isNext = idx == nextStopIndex
                val topColor = if (isFirst) Color.Transparent else if (stops[idx - 1].isCovered) PineTeal else trackMuted
                val bottomColor = if (isLast) Color.Transparent else if (stop.isCovered) PineTeal else trackMuted
                val topSolid = !isFirst && stops[idx - 1].isCovered
                val bottomSolid = !isLast && stop.isCovered

                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(IntrinsicSize.Min)
                        .clickable { onToggleStop(stop) }
                        .padding(horizontal = 4.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    // Train-line vertical track + station node
                    Box(
                        modifier = Modifier
                            .width(40.dp)
                            .fillMaxHeight(),
                        contentAlignment = Alignment.Center
                    ) {
                        Canvas(modifier = Modifier.fillMaxHeight().width(4.dp)) {
                            val cx = size.width / 2f
                            val mid = size.height / 2f
                            val stroke = 3.5.dp.toPx()
                            val dash = PathEffect.dashPathEffect(floatArrayOf(10f, 8f), 0f)
                            if (!isFirst) {
                                drawLine(
                                    color = topColor,
                                    start = Offset(cx, 0f),
                                    end = Offset(cx, mid),
                                    strokeWidth = stroke,
                                    pathEffect = if (topSolid) null else dash
                                )
                            }
                            if (!isLast) {
                                drawLine(
                                    color = bottomColor,
                                    start = Offset(cx, mid),
                                    end = Offset(cx, size.height),
                                    strokeWidth = stroke,
                                    pathEffect = if (bottomSolid) null else dash
                                )
                            }
                        }

                        when {
                            stop.isCovered -> Box(
                                modifier = Modifier
                                    .size(26.dp)
                                    .clip(CircleShape)
                                    .background(PineTeal),
                                contentAlignment = Alignment.Center
                            ) {
                                Icon(Icons.Rounded.Check, null, tint = Color.White, modifier = Modifier.size(16.dp))
                            }
                            isNext -> Box(
                                modifier = Modifier
                                    .size(30.dp)
                                    .clip(CircleShape)
                                    .background(PineTealContainer),
                                contentAlignment = Alignment.Center
                            ) {
                                Icon(Icons.Rounded.Train, null, tint = PineTeal, modifier = Modifier.size(17.dp))
                            }
                            else -> Surface(
                                modifier = Modifier.size(18.dp),
                                shape = CircleShape,
                                color = MaterialTheme.colorScheme.surface,
                                border = androidx.compose.foundation.BorderStroke(2.5.dp, trackMuted)
                            ) {}
                        }
                    }

                    Spacer(Modifier.width(8.dp))

                    // Station card
                    ModernCard(
                        modifier = Modifier
                            .weight(1f)
                            .padding(vertical = 6.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    Text(
                                        stop.title,
                                        style = MaterialTheme.typography.titleMedium,
                                        textDecoration = if (stop.isCovered) TextDecoration.LineThrough else null,
                                        color = if (stop.isCovered) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface
                                    )
                                    if (isNext) StatusPill("Next", PineTealContainer, PineTeal)
                                }
                                stop.scheduledTime?.takeIf { it.isNotBlank() }?.let { t ->
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(4.dp)
                                    ) {
                                        Icon(
                                            Icons.Rounded.Schedule,
                                            null,
                                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                            modifier = Modifier.size(13.dp)
                                        )
                                        Text(t, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    }
                                }
                            }
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                if (!isFirst) {
                                    IconButton(onClick = { onMoveStop(stop.id, "up") }, modifier = Modifier.size(32.dp)) {
                                        Icon(Icons.Rounded.ArrowUpward, contentDescription = "Move up", modifier = Modifier.size(16.dp))
                                    }
                                }
                                if (!isLast) {
                                    IconButton(onClick = { onMoveStop(stop.id, "down") }, modifier = Modifier.size(32.dp)) {
                                        Icon(Icons.Rounded.ArrowDownward, contentDescription = "Move down", modifier = Modifier.size(16.dp))
                                    }
                                }
                                IconButton(onClick = { onEditStop(stop) }, modifier = Modifier.size(32.dp)) {
                                    Icon(Icons.Rounded.Edit, contentDescription = "Edit stop", modifier = Modifier.size(16.dp))
                                }
                                if (stop.addedBy == myUserId || isOrganizer) {
                                    IconButton(onClick = { onDeleteStop(stop) }, modifier = Modifier.size(32.dp)) {
                                        Icon(Icons.Rounded.DeleteOutline, contentDescription = "Remove stop", tint = CoralNegative, modifier = Modifier.size(18.dp))
                                    }
                                }
                            }
                        }

                        // Stop-wise photos strip + quick upload button
                        val stopPics = memoriesByStop[stop.id].orEmpty()
                        Spacer(Modifier.height(8.dp))
                        Row(
                            modifier = Modifier.horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Surface(
                                onClick = { onAddPicForStop(stop.id) },
                                color = PineTealContainer,
                                shape = RoundedCornerShape(10.dp)
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                                ) {
                                    Icon(Icons.Rounded.AddAPhoto, contentDescription = null, tint = PineTeal, modifier = Modifier.size(14.dp))
                                    Text(
                                        if (stopPics.isEmpty()) "Add pic" else "${stopPics.size} pic${if (stopPics.size == 1) "" else "s"} • +",
                                        style = MaterialTheme.typography.labelMedium,
                                        color = PineTeal
                                    )
                                }
                            }
                            stopPics.forEach { mem ->
                                if (!mem.downloadUrl.isNullOrBlank()) {
                                    val resolvedUrl = resolveMediaUrl(mem.downloadUrl)
                                    AsyncImage(
                                        model = resolvedUrl,
                                        contentDescription = mem.caption,
                                        contentScale = ContentScale.Crop,
                                        onError = {
                                            if (mem.objectPath != null && mem.storageProvider != "google_drive") {
                                                onRefreshMemoryUrl(mem)
                                            }
                                        },
                                        modifier = Modifier
                                            .size(44.dp)
                                            .clip(RoundedCornerShape(10.dp))
                                            .background(MaterialTheme.colorScheme.surfaceVariant)
                                            .clickable { previewUrl = resolvedUrl to mem.caption }
                                    )
                                } else {
                                    val thumb = remember(mem.photoBase64) {
                                        mem.photoBase64?.let { b64 ->
                                            runCatching {
                                                val bytes = Base64.decode(b64, Base64.DEFAULT)
                                                BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                                            }.getOrNull()
                                        }
                                    }
                                    if (thumb != null) {
                                        Image(
                                            bitmap = thumb.asImageBitmap(),
                                            contentDescription = mem.caption,
                                            contentScale = ContentScale.Crop,
                                            modifier = Modifier
                                                .size(44.dp)
                                                .clip(RoundedCornerShape(10.dp))
                                                .clickable { previewBitmap = thumb to mem.caption }
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        item { Spacer(Modifier.height(84.dp)) }
    }

    previewBitmap?.let { (bmp, desc) ->
        PhotoViewerDialog(bitmap = bmp, contentDescription = desc, onDismiss = { previewBitmap = null })
    }
    previewUrl?.let { (url, desc) ->
        PhotoViewerDialog(imageUrl = url, contentDescription = desc, onDismiss = { previewUrl = null })
    }
}

@Composable
fun AddStopDialog(
    initialTitle: String = "",
    initialTime: String = "",
    dialogTitle: String = "Add a stop",
    confirmLabel: String = "Add",
    onDismiss: () -> Unit,
    onSave: (title: String, scheduledTime: String) -> Unit
) {
    var title by remember(initialTitle) { mutableStateOf(initialTitle) }
    var time by remember(initialTime) { mutableStateOf(initialTime) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(dialogTitle) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    title,
                    { title = it },
                    label = { Text("Place or stop (e.g. Borra Caves)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    time,
                    { time = it },
                    label = { Text("When? (optional, e.g. Day 1 • 9 AM)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = {
            Button(onClick = { onSave(title, time) }, enabled = title.isNotBlank()) { Text(confirmLabel) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } }
    )
}
