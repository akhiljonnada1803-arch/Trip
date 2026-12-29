package com.tripledger.app.data.remote

import com.google.gson.JsonParser
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.asSharedFlow
import java.io.File
import java.net.URI

const val DRIVE_RANGE_CHUNK_BYTES = 2 * 1024 * 1024 // 2 MB Vercel-safe cap

private val DRIVE_ID_REGEX = Regex("^[A-Za-z0-9_-]{4,128}$")
private val CONTENT_RANGE_REGEX = Regex("^bytes\\s+(\\d+)-(\\d+)/(\\d+)$", RegexOption.IGNORE_CASE)
private val SAFE_CACHE_SEG = Regex("[^A-Za-z0-9._-]+")

data class DriveCallbackEvent(
    val tripId: String,
    val status: String
)

object DriveCallbackBus {
    private val _events = MutableSharedFlow<DriveCallbackEvent>(extraBufferCapacity = 4)
    val events = _events.asSharedFlow()

    fun emit(event: DriveCallbackEvent) {
        _events.tryEmit(event)
    }
}

object DriveMediaHelper {

    /**
     * Validate a `tripledger://drive-connected?trip_id=...&status=connected` callback URI.
     * Callers MUST still verify actual Drive connection status with FastAPI — never trust query params alone.
     */
    fun parseDriveCallbackUri(rawUri: String?): DriveCallbackEvent? {
        if (rawUri.isNullOrBlank()) return null
        val uri = runCatching { URI(rawUri.trim()) }.getOrNull() ?: return null
        if (!uri.scheme.equals("tripledger", ignoreCase = true)) return null
        if (!uri.host.equals("drive-connected", ignoreCase = true)) return null
        val params = uri.rawQuery
            ?.split("&")
            ?.mapNotNull { pair ->
                val parts = pair.split("=", limit = 2)
                if (parts.size == 2) parts[0] to parts[1] else null
            }
            ?.toMap()
            ?: return null
        val tripId = params["trip_id"]?.trim().orEmpty()
        val status = params["status"]?.trim()?.lowercase().orEmpty()
        if (tripId.isBlank() || !DRIVE_ID_REGEX.matches(tripId)) return null
        if (status != "connected") return null
        return DriveCallbackEvent(tripId = tripId, status = status)
    }

    /** Extract and validate Google Drive `id` from a resumable upload PUT JSON response. */
    fun extractDriveFileId(responseBody: String?): String {
        if (responseBody.isNullOrBlank()) {
            throw IllegalStateException("Google Drive upload did not return file metadata.")
        }
        val json = runCatching { JsonParser.parseString(responseBody).asJsonObject }
            .getOrElse { throw IllegalStateException("Google Drive returned invalid JSON metadata.") }
        val id = if (json.has("id") && !json.get("id").isJsonNull) json.get("id").asString.trim() else ""
        if (!DRIVE_ID_REGEX.matches(id)) {
            throw IllegalStateException("Google Drive upload returned a missing or invalid file ID.")
        }
        return id
    }

    /** Resolve relative `/trips/.../content` URLs against the configured API base URL. */
    fun resolveContentUrl(baseUrl: String, urlOrPath: String): String {
        val trimmed = urlOrPath.trim()
        if (trimmed.startsWith("https://") || trimmed.startsWith("http://")) return trimmed
        val rawBase = baseUrl.trim().trimEnd('/')
        val normalizedBase = if (rawBase.startsWith("https://") || rawBase.startsWith("http://")) {
            rawBase
        } else {
            "https://$rawBase"
        }
        val normalizedPath = if (trimmed.startsWith("/")) trimmed else "/$trimmed"
        return "$normalizedBase$normalizedPath"
    }

    data class ContentRangeInfo(val start: Long, val endInclusive: Long, val total: Long) {
        val length: Long get() = endInclusive - start + 1L
    }

    /** Parse `Content-Range: bytes start-end/total` strictly. */
    fun parseContentRange(header: String?): ContentRangeInfo {
        val match = CONTENT_RANGE_REGEX.matchEntire(header?.trim().orEmpty())
            ?: throw IllegalStateException("Invalid Content-Range header.")
        val start = match.groupValues[1].toLong()
        val end = match.groupValues[2].toLong()
        val total = match.groupValues[3].toLong()
        if (start < 0L || end < start || total <= 0L || end >= total) {
            throw IllegalStateException("Inconsistent Content-Range values.")
        }
        return ContentRangeInfo(start, end, total)
    }

    /** Compute inclusive `[start, end]` for the next chunk, capped at [maxChunkBytes]. */
    fun nextRangeChunk(
        offset: Long,
        totalSize: Long,
        maxChunkBytes: Int = DRIVE_RANGE_CHUNK_BYTES
    ): Pair<Long, Long> {
        require(offset >= 0L && totalSize > 0L && offset < totalSize) { "Invalid range offset." }
        val end = minOf(totalSize - 1L, offset + maxChunkBytes.toLong() - 1L)
        return offset to end
    }

    fun mediaCacheDir(appCacheDir: File): File = File(appCacheDir, "tripledger_media")

    fun mediaCacheFile(
        appCacheDir: File,
        tripId: String,
        entityId: String,
        versionKey: String
    ): File {
        val safeTrip = SAFE_CACHE_SEG.replace(tripId, "_")
        val safeId = SAFE_CACHE_SEG.replace(entityId, "_")
        val safeVer = SAFE_CACHE_SEG.replace(versionKey, "_").take(32)
        return File(mediaCacheDir(appCacheDir), "${safeTrip}_${safeId}_${safeVer}.bin")
    }

    /** Atomically write completed media bytes using a temp file + rename so partial downloads never masquerade as complete. */
    fun writeAtomicCacheFile(target: File, bytes: ByteArray) {
        target.parentFile?.mkdirs()
        val tmp = File(target.parentFile, "${target.name}.tmp.${System.nanoTime()}")
        try {
            tmp.writeBytes(bytes)
            if (target.exists()) target.delete()
            if (!tmp.renameTo(target)) {
                tmp.copyTo(target, overwrite = true)
                tmp.delete()
            }
        } catch (t: Throwable) {
            tmp.delete()
            throw t
        }
    }

    /** Delete all cached authenticated media (called on logout for multi-user isolation). */
    fun clearMediaCache(appCacheDir: File) {
        val dir = mediaCacheDir(appCacheDir)
        if (dir.exists()) {
            dir.deleteRecursively()
        }
    }
}
