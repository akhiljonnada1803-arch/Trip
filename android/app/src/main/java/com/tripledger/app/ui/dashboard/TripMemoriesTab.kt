package com.tripledger.app.ui.dashboard

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.provider.OpenableColumns
import android.util.Base64
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AddAPhoto
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.LocationOn
import androidx.compose.material.icons.rounded.PhotoLibrary
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import com.tripledger.app.data.local.MemoryEntity
import com.tripledger.app.data.local.TripStopEntity
import com.tripledger.app.data.repository.UploadMediaFile
import com.tripledger.app.ui.components.DatePickerField
import com.tripledger.app.ui.components.EmptyState
import com.tripledger.app.ui.components.MemberAvatar
import com.tripledger.app.ui.components.ModernCard
import com.tripledger.app.ui.components.PhotoViewerDialog
import com.tripledger.app.ui.components.StatusPill
import com.tripledger.app.ui.components.isUrlExpired
import com.tripledger.app.ui.theme.CoralNegative
import com.tripledger.app.ui.theme.PineTeal
import com.tripledger.app.ui.theme.PineTealContainer
import java.io.ByteArrayOutputStream
import java.time.LocalDate

@Composable
fun TripMemoriesTab(
    memories: List<MemoryEntity>,
    stops: List<TripStopEntity>,
    myUserId: String,
    isOrganizer: Boolean,
    driveConnected: Boolean? = null,
    resolveMediaUrl: (String) -> String = { it },
    onAddMemory: () -> Unit,
    onRefreshUrl: (MemoryEntity) -> Unit,
    onDeleteMemory: (MemoryEntity) -> Unit
) {
    var previewBitmap by remember { mutableStateOf<Pair<Bitmap, String>?>(null) }
    var previewUrl by remember { mutableStateOf<Pair<String, String>?>(null) }
    var stopFilter by remember { mutableStateOf("all") }

    val stopsWithMemories = remember(memories, stops) {
        val usedIds = memories.mapNotNull { it.stopId }.toSet()
        stops.filter { it.id in usedIds }
    }
    val filtered = remember(memories, stopFilter) {
        if (stopFilter == "all") memories else memories.filter { it.stopId == stopFilter }
    }

    LazyColumn(contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        if (driveConnected == false) {
            item {
                ModernCard(modifier = Modifier.fillMaxWidth()) {
                    Text(
                        text = if (isOrganizer) {
                            "Connect Google Drive in Edit Trip to upload trip photos."
                        } else {
                            "The trip organizer needs to connect Google Drive before photos can be uploaded."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        }
        if (stopsWithMemories.isNotEmpty()) {
            item {
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    FilterChip(selected = stopFilter == "all", onClick = { stopFilter = "all" }, label = { Text("All stops") })
                    stopsWithMemories.forEach { st ->
                        FilterChip(selected = stopFilter == st.id, onClick = { stopFilter = st.id }, label = { Text(st.title) })
                    }
                }
            }
        }
        if (filtered.isEmpty()) {
            item {
                EmptyState(
                    title = "No moments saved yet",
                    subtitle = "Keep your favorite photos and notes from each stop together.",
                    icon = Icons.Rounded.PhotoLibrary,
                    actionLabel = "Add a Moment",
                    onAction = onAddMemory
                )
            }
        } else {
            items(filtered, key = { it.id }) { mem ->
                LaunchedEffect(mem.id, mem.downloadUrlExpiresAt) {
                    if (mem.objectPath != null && (mem.downloadUrl.isNullOrBlank() || isUrlExpired(mem.downloadUrlExpiresAt))) {
                        onRefreshUrl(mem)
                    }
                }
                val legacyBmp = remember(mem.photoBase64) {
                    mem.photoBase64?.let { b64 ->
                        runCatching {
                            val bytes = Base64.decode(b64, Base64.DEFAULT)
                            BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                        }.getOrNull()
                    }
                }
                ModernCard {
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            MemberAvatar(mem.authorName, size = 34.dp)
                            Column {
                                Text(mem.authorName, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text(mem.memoryDate, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    mem.place?.takeIf { it.isNotBlank() }?.let { place ->
                                        Text("•", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        Icon(Icons.Rounded.LocationOn, null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(12.dp))
                                        Text(place, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    }
                                }
                            }
                        }
                        if (mem.authorId == myUserId || isOrganizer) {
                            IconButton(onClick = { onDeleteMemory(mem) }) {
                                Icon(Icons.Rounded.DeleteOutline, contentDescription = "Delete", tint = CoralNegative)
                            }
                        }
                    }
                    mem.stopTitle?.takeIf { it.isNotBlank() }?.let { stTitle ->
                        Spacer(Modifier.height(8.dp))
                        StatusPill(stTitle, PineTealContainer, PineTeal)
                    }
                    if (!mem.downloadUrl.isNullOrBlank()) {
                        val resolvedUrl = resolveMediaUrl(mem.downloadUrl)
                        Spacer(Modifier.height(12.dp))
                        AsyncImage(
                            model = resolvedUrl,
                            contentDescription = mem.caption,
                            contentScale = ContentScale.Crop,
                            onError = { state ->
                                android.util.Log.e("TripLedgerMedia", "Memory image load failed for ${mem.id} ($resolvedUrl)", state.result.throwable)
                                if (mem.objectPath != null && mem.storageProvider != "google_drive") {
                                    onRefreshUrl(mem)
                                }
                            },
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(220.dp)
                                .clip(RoundedCornerShape(16.dp))
                                .background(MaterialTheme.colorScheme.surfaceVariant)
                                .clickable { previewUrl = resolvedUrl to mem.caption }
                        )
                    } else if (legacyBmp != null) {
                        Spacer(Modifier.height(12.dp))
                        Image(
                            bitmap = legacyBmp.asImageBitmap(),
                            contentDescription = mem.caption,
                            contentScale = ContentScale.Crop,
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(220.dp)
                                .clip(RoundedCornerShape(16.dp))
                                .clickable { previewBitmap = legacyBmp to mem.caption }
                        )
                    }
                    Spacer(Modifier.height(10.dp))
                    Text(mem.caption, style = MaterialTheme.typography.bodyMedium)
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
fun AddMemoryDialog(
    stops: List<TripStopEntity> = emptyList(),
    initialStopId: String? = null,
    onDismiss: () -> Unit,
    onSave: (caption: String, place: String, stopId: String?, date: String, mediaFiles: List<UploadMediaFile>) -> Unit
) {
    val context = LocalContext.current
    var caption by remember { mutableStateOf("") }
    var place by remember { mutableStateOf("") }
    var selectedStopId by remember(initialStopId) { mutableStateOf(initialStopId) }
    var date by remember { mutableStateOf(LocalDate.now().toString()) }
    var photos by remember { mutableStateOf<List<Pair<UploadMediaFile, Bitmap>>>(emptyList()) }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(10)) { uris: List<Uri> ->
        if (uris.isNotEmpty()) {
            val encoded = uris.mapNotNull { uri ->
                val bytes = compressJpegBytes(context, uri) ?: return@mapNotNull null
                val bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: return@mapNotNull null
                val name = queryDisplayName(context, uri) ?: "photo.jpg"
                UploadMediaFile(bytes, "image/jpeg", name) to bmp
            }
            if (encoded.isNotEmpty()) {
                photos = encoded
            }
        }
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Save a Moment") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedButton(
                    onClick = { picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) },
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Icon(Icons.Rounded.AddAPhoto, contentDescription = null)
                    Text(
                        when (photos.size) {
                            0 -> "  Pick photos (up to 10)"
                            1 -> "  1 photo picked (change)"
                            else -> "  ${photos.size} photos picked (change)"
                        }
                    )
                }
                if (photos.isNotEmpty()) {
                    Row(
                        modifier = Modifier.horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        photos.forEachIndexed { idx, (_, bmp) ->
                            Box {
                                Image(
                                    bitmap = bmp.asImageBitmap(),
                                    contentDescription = null,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier
                                        .size(56.dp)
                                        .clip(RoundedCornerShape(10.dp))
                                        .clickable { photos = photos.filterIndexed { i, _ -> i != idx } }
                                )
                            }
                        }
                    }
                    Text(
                        "Tap a thumbnail to remove it.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                if (stops.isNotEmpty()) {
                    Text("Trip stop (optional)", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Row(
                        modifier = Modifier.horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        FilterChip(selected = selectedStopId == null, onClick = { selectedStopId = null }, label = { Text("None") })
                        stops.forEach { st ->
                            FilterChip(
                                selected = selectedStopId == st.id,
                                onClick = { selectedStopId = st.id },
                                label = { Text(st.title) }
                            )
                        }
                    }
                }
                OutlinedTextField(
                    caption,
                    { caption = it },
                    label = { Text(if (photos.isEmpty()) "Caption" else "Caption (optional)") },
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(place, { place = it }, label = { Text("Place (optional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                DatePickerField(date, { date = it }, "Date", Modifier.fillMaxWidth())
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    val finalCaption = caption.trim().ifBlank {
                        stops.firstOrNull { it.id == selectedStopId }?.title ?: "Trip photo"
                    }
                    onSave(finalCaption, place, selectedStopId, date, photos.map { it.first })
                },
                enabled = caption.isNotBlank() || photos.isNotEmpty()
            ) {
                Text(if (photos.size > 1) "Upload ${photos.size}" else "Save")
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } }
    )
}

internal fun compressJpegBytes(context: Context, uri: Uri): ByteArray? = runCatching {
    val input = context.contentResolver.openInputStream(uri) ?: return null
    val original = BitmapFactory.decodeStream(input)
    input.close()
    if (original == null) return null

    val maxSide = 1024
    val scale = minOf(1f, maxSide.toFloat() / maxOf(original.width, original.height).toFloat())
    val scaled = if (scale < 1f) {
        Bitmap.createScaledBitmap(original, (original.width * scale).toInt(), (original.height * scale).toInt(), true)
    } else original

    val out = ByteArrayOutputStream()
    scaled.compress(Bitmap.CompressFormat.JPEG, 72, out)
    out.toByteArray()
}.getOrNull()

internal fun queryDisplayName(context: Context, uri: Uri): String? = runCatching {
    context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
        if (c.moveToFirst()) c.getString(0) else null
    }
}.getOrNull()
