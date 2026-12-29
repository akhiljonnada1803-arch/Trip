package com.tripledger.app.ui.dashboard

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.util.Base64
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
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
import androidx.compose.material.icons.automirrored.rounded.OpenInNew
import androidx.compose.material.icons.rounded.AttachFile
import androidx.compose.material.icons.rounded.ConfirmationNumber
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.DirectionsBus
import androidx.compose.material.icons.rounded.Flight
import androidx.compose.material.icons.rounded.Hotel
import androidx.compose.material.icons.rounded.LocalActivity
import androidx.compose.material.icons.rounded.PictureAsPdf
import androidx.compose.material.icons.rounded.Train
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import coil.compose.AsyncImage
import com.tripledger.app.data.local.TicketEntity
import com.tripledger.app.data.repository.UploadMediaFile
import com.tripledger.app.ui.components.DatePickerField
import com.tripledger.app.ui.components.EmptyState
import com.tripledger.app.ui.components.ModernCard
import com.tripledger.app.ui.components.PhotoViewerDialog
import com.tripledger.app.ui.components.StatusPill
import com.tripledger.app.ui.components.isUrlExpired
import com.tripledger.app.ui.theme.CoralNegative
import java.io.File
import java.time.LocalDate

private const val MAX_PDF_BYTES = 5 * 1024 * 1024

private val TICKET_TYPES = listOf(
    "train" to "Train",
    "bus" to "Bus",
    "flight" to "Flight",
    "stay" to "Stay",
    "entry" to "Entry",
    "other" to "Other"
)

private fun ticketTypeMeta(type: String): Triple<String, ImageVector, Pair<Color, Color>> = when (type) {
    "train" -> Triple("Train", Icons.Rounded.Train, Color(0xFFDBEAFE) to Color(0xFF1E40AF))
    "bus" -> Triple("Bus", Icons.Rounded.DirectionsBus, Color(0xFFFFEDD5) to Color(0xFF9A3412))
    "flight" -> Triple("Flight", Icons.Rounded.Flight, Color(0xFFEDE9FE) to Color(0xFF5B21B6))
    "stay" -> Triple("Stay", Icons.Rounded.Hotel, Color(0xFFE0E7FF) to Color(0xFF3730A3))
    "entry" -> Triple("Entry", Icons.Rounded.LocalActivity, Color(0xFFD1FAE5) to Color(0xFF065F46))
    else -> Triple("Other", Icons.Rounded.ConfirmationNumber, Color(0xFFEAF0EE) to Color(0xFF334155))
}

@Composable
fun TripTicketsTab(
    tickets: List<TicketEntity>,
    myUserId: String,
    isOrganizer: Boolean,
    driveConnected: Boolean? = null,
    resolveMediaUrl: (String) -> String = { it },
    onAddTicket: () -> Unit,
    onRefreshUrl: (TicketEntity) -> Unit,
    onFetchPdfBytes: (TicketEntity, (ByteArray) -> Unit) -> Unit,
    onDeleteTicket: (TicketEntity) -> Unit
) {
    val context = LocalContext.current
    var filter by remember { mutableStateOf("all") }
    var previewBitmap by remember { mutableStateOf<Pair<Bitmap, String>?>(null) }
    var previewUrl by remember { mutableStateOf<Pair<String, String>?>(null) }

    val filtered = remember(tickets, filter) {
        if (filter == "all") tickets else tickets.filter { it.ticketType == filter }
    }

    LazyColumn(contentPadding = PaddingValues(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (driveConnected == false) {
            item {
                ModernCard(modifier = Modifier.fillMaxWidth()) {
                    Text(
                        text = if (isOrganizer) {
                            "Connect Google Drive in Edit Trip to upload ticket PDFs and images."
                        } else {
                            "The trip organizer needs to connect Google Drive before tickets can be uploaded."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
        }
        item {
            Row(
                modifier = Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                FilterChip(selected = filter == "all", onClick = { filter = "all" }, label = { Text("All") })
                TICKET_TYPES.forEach { (key, label) ->
                    FilterChip(selected = filter == key, onClick = { filter = key }, label = { Text(label) })
                }
            }
        }

        if (filtered.isEmpty()) {
            item {
                EmptyState(
                    title = if (filter == "all") "No tickets saved yet" else "No ${ticketTypeMeta(filter).first.lowercase()} tickets",
                    subtitle = "Save train, bus, flight, stay, and entry PDFs or photos in one place.",
                    icon = Icons.Rounded.ConfirmationNumber,
                    actionLabel = "Add a ticket",
                    onAction = onAddTicket
                )
            }
        } else {
            items(filtered, key = { it.id }) { ticket ->
                LaunchedEffect(ticket.id, ticket.downloadUrlExpiresAt) {
                    if (ticket.objectPath != null && (ticket.downloadUrl.isNullOrBlank() || isUrlExpired(ticket.downloadUrlExpiresAt))) {
                        onRefreshUrl(ticket)
                    }
                }
                val (typeLabel, icon, colors) = ticketTypeMeta(ticket.ticketType)
                val isPdf = ticket.mimeType == "application/pdf"
                val hasCloudAttachment = ticket.objectPath != null || !ticket.downloadUrl.isNullOrBlank()
                val legacyBmp = remember(ticket.attachmentBase64, isPdf) {
                    if (isPdf) null else ticket.attachmentBase64?.let { b64 ->
                        runCatching {
                            val bytes = Base64.decode(b64, Base64.DEFAULT)
                            BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                        }.getOrNull()
                    }
                }
                ModernCard {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(44.dp)
                                .clip(RoundedCornerShape(13.dp))
                                .background(colors.first),
                            contentAlignment = Alignment.Center
                        ) {
                            Icon(icon, contentDescription = null, tint = colors.second, modifier = Modifier.size(22.dp))
                        }
                        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                            Text(ticket.title, style = MaterialTheme.typography.titleMedium, maxLines = 1)
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                StatusPill(typeLabel, colors.first, colors.second)
                                Text(
                                    "${ticket.travelDate} • ${ticket.addedByName}",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                        }
                        if (ticket.addedBy == myUserId || isOrganizer) {
                            IconButton(onClick = { onDeleteTicket(ticket) }) {
                                Icon(Icons.Rounded.DeleteOutline, contentDescription = "Delete ticket", tint = CoralNegative)
                            }
                        }
                    }

                    if (isPdf && (hasCloudAttachment || ticket.attachmentBase64 != null)) {
                        Spacer(Modifier.height(10.dp))
                        Surface(
                            onClick = {
                                val cached = File(File(context.cacheDir, "tickets"), "${ticket.id}.pdf")
                                when {
                                    cached.isFile && cached.length() > 0L -> openPdfFile(context, cached)
                                    hasCloudAttachment -> onFetchPdfBytes(ticket) { bytes ->
                                        openPdfBytes(context, ticket.id, bytes)
                                    }
                                    ticket.attachmentBase64 != null -> openPdfBytes(
                                        context,
                                        ticket.id,
                                        Base64.decode(ticket.attachmentBase64, Base64.DEFAULT)
                                    )
                                }
                            },
                            color = MaterialTheme.colorScheme.surfaceVariant,
                            shape = RoundedCornerShape(14.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(10.dp)
                            ) {
                                Icon(Icons.Rounded.PictureAsPdf, contentDescription = null, tint = CoralNegative)
                                Column(Modifier.weight(1f)) {
                                    Text(
                                        ticket.originalFilename ?: "Ticket PDF",
                                        style = MaterialTheme.typography.bodyMedium,
                                        fontWeight = FontWeight.SemiBold,
                                        maxLines = 1
                                    )
                                    Text("Tap to open", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                }
                                Icon(Icons.AutoMirrored.Rounded.OpenInNew, contentDescription = "Open PDF", modifier = Modifier.size(18.dp))
                            }
                        }
                    } else if (!ticket.downloadUrl.isNullOrBlank()) {
                        val resolvedUrl = resolveMediaUrl(ticket.downloadUrl)
                        Spacer(Modifier.height(10.dp))
                        AsyncImage(
                            model = resolvedUrl,
                            contentDescription = ticket.title,
                            contentScale = ContentScale.Crop,
                            onError = {
                                if (ticket.objectPath != null && ticket.storageProvider != "google_drive") {
                                    onRefreshUrl(ticket)
                                }
                            },
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(200.dp)
                                .clip(RoundedCornerShape(14.dp))
                                .background(MaterialTheme.colorScheme.surfaceVariant)
                                .clickable { previewUrl = resolvedUrl to ticket.title }
                        )
                    } else if (legacyBmp != null) {
                        Spacer(Modifier.height(10.dp))
                        Image(
                            bitmap = legacyBmp.asImageBitmap(),
                            contentDescription = ticket.title,
                            contentScale = ContentScale.Crop,
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(200.dp)
                                .clip(RoundedCornerShape(14.dp))
                                .clickable { previewBitmap = legacyBmp to ticket.title }
                        )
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
fun AddTicketDialog(
    onDismiss: () -> Unit,
    onSave: (title: String, ticketType: String, travelDate: String, media: UploadMediaFile?) -> Unit
) {
    val context = LocalContext.current
    var title by remember { mutableStateOf("") }
    var ticketType by remember { mutableStateOf("train") }
    var travelDate by remember { mutableStateOf(LocalDate.now().toString()) }
    var media by remember { mutableStateOf<UploadMediaFile?>(null) }
    var fileError by remember { mutableStateOf<String?>(null) }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        fileError = null
        val mime = context.contentResolver.getType(uri).orEmpty().lowercase()
        val displayName = queryDisplayName(context, uri)
        if (mime == "application/pdf" || displayName?.lowercase()?.endsWith(".pdf") == true) {
            val bytes = runCatching {
                context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
            }.getOrNull()
            when {
                bytes == null -> fileError = "Could not read PDF file."
                bytes.size > MAX_PDF_BYTES -> fileError = "PDF must be 5 MB or smaller."
                else -> media = UploadMediaFile(bytes, "application/pdf", displayName ?: "ticket.pdf")
            }
        } else {
            val bytes = compressJpegBytes(context, uri)
            if (bytes != null) {
                media = UploadMediaFile(bytes, "image/jpeg", displayName ?: "ticket.jpg")
            } else {
                fileError = "Could not read selected image."
            }
        }
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Add a ticket") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    TICKET_TYPES.forEach { (key, label) ->
                        FilterChip(selected = ticketType == key, onClick = { ticketType = key }, label = { Text(label) })
                    }
                }
                OutlinedTextField(
                    title,
                    { title = it },
                    label = { Text("Title (e.g. BLR → Munnar Bus)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                DatePickerField(travelDate, { travelDate = it }, "Date", Modifier.fillMaxWidth())
                OutlinedButton(
                    onClick = { picker.launch(arrayOf("application/pdf", "image/*")) },
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Icon(
                        if (media?.mimeType == "application/pdf") Icons.Rounded.PictureAsPdf else Icons.Rounded.AttachFile,
                        contentDescription = null
                    )
                    Text(
                        media?.filename?.let { "  $it" } ?: "  Attach PDF or photo",
                        maxLines = 1
                    )
                }
                fileError?.let {
                    Text(it, style = MaterialTheme.typography.bodySmall, color = CoralNegative)
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { onSave(title, ticketType, travelDate, media) },
                enabled = title.isNotBlank()
            ) { Text("Save") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } }
    )
}

private fun openPdfBytes(context: Context, ticketId: String, bytes: ByteArray) {
    val dir = File(context.cacheDir, "tickets").apply { mkdirs() }
    val file = File(dir, "$ticketId.pdf")
    file.writeBytes(bytes)
    openPdfFile(context, file)
}

private fun openPdfFile(context: Context, file: File) {
    runCatching {
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/pdf")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(intent)
    }.onFailure { err ->
        val msg = if (err is ActivityNotFoundException) "No PDF viewer app found" else "Could not open PDF"
        Toast.makeText(context, msg, Toast.LENGTH_SHORT).show()
    }
}
