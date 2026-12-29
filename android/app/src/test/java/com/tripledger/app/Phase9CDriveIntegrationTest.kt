package com.tripledger.app

import com.google.gson.Gson
import com.tripledger.app.data.remote.DRIVE_RANGE_CHUNK_BYTES
import com.tripledger.app.data.remote.DriveConnectionStatusDto
import com.tripledger.app.data.remote.DriveMediaHelper
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.nio.file.Files

class Phase9CDriveIntegrationTest {

    private val gson = Gson()

    @Test
    fun parseDriveStatusDto() {
        val json = """
            {"trip_id":"t-123","connected":true,"status":"connected","google_email":"org@gmail.com","organizer_id":"u-1"}
        """.trimIndent()
        val dto = gson.fromJson(json, DriveConnectionStatusDto::class.java)
        assertEquals("t-123", dto.tripId)
        assertTrue(dto.connected)
        assertEquals("org@gmail.com", dto.googleEmail)
    }

    @Test
    fun parseDriveCallbackUriValidation() {
        val ok = DriveMediaHelper.parseDriveCallbackUri("tripledger://drive-connected?trip_id=trip-1234&status=connected")
        assertNotNull(ok)
        assertEquals("trip-1234", ok!!.tripId)
        assertEquals("connected", ok.status)

        assertNull(DriveMediaHelper.parseDriveCallbackUri("https://evil.example/drive-connected?trip_id=trip-1&status=connected"))
        assertNull(DriveMediaHelper.parseDriveCallbackUri("tripledger://other-host?trip_id=trip-1&status=connected"))
        assertNull(DriveMediaHelper.parseDriveCallbackUri("tripledger://drive-connected?trip_id=trip-1&status=failed"))
        assertNull(DriveMediaHelper.parseDriveCallbackUri("tripledger://drive-connected?status=connected"))
        assertNull(DriveMediaHelper.parseDriveCallbackUri("tripledger://drive-connected?trip_id=../evil&status=connected"))
    }

    @Test
    fun extractDriveFileIdValidation() {
        assertEquals("1AbCdEfGhIjKl_99", DriveMediaHelper.extractDriveFileId("""{"id":"1AbCdEfGhIjKl_99","name":"a.jpg"}"""))

        for (bad in listOf(null, "", "not-json", "{}", """{"id":""}""", """{"id":"a/b"}""")) {
            val failed = runCatching { DriveMediaHelper.extractDriveFileId(bad) }.isFailure
            assertTrue("Expected failure for $bad", failed)
        }
    }

    @Test
    fun resolveContentUrlHandlesRelativeAndAbsolute() {
        assertEquals(
            "https://tripledger-api.vercel.app/trips/t1/memories/m1/content",
            DriveMediaHelper.resolveContentUrl("https://tripledger-api.vercel.app/", "/trips/t1/memories/m1/content")
        )
        assertEquals(
            "https://example.com/file.jpg",
            DriveMediaHelper.resolveContentUrl("https://tripledger-api.vercel.app/", "https://example.com/file.jpg")
        )
    }

    @Test
    fun rangeChunkingReconstructs5MbPdfInThreeChunks() {
        val size5Mb = 5 * 1024 * 1024
        val source = ByteArray(size5Mb) { (it % 251).toByte() }
        val assembled = ByteArrayOutputStream()
        var offset = 0L
        var chunks = 0

        while (offset < size5Mb.toLong()) {
            val (start, end) = DriveMediaHelper.nextRangeChunk(offset, size5Mb.toLong(), DRIVE_RANGE_CHUNK_BYTES)
            val slice = source.copyOfRange(start.toInt(), (end + 1L).toInt())
            val cr = DriveMediaHelper.parseContentRange("bytes $start-$end/$size5Mb")
            assertEquals(slice.size.toLong(), cr.length)
            assertTrue(slice.size <= DRIVE_RANGE_CHUNK_BYTES)
            assembled.write(slice)
            offset += slice.size.toLong()
            chunks++
        }

        assertEquals(3, chunks)
        assertArrayEquals(source, assembled.toByteArray())
    }

    @Test
    fun parseContentRangeRejectsInvalidHeaders() {
        for (bad in listOf(null, "", "bytes 0-10/*", "bytes 50-10/100", "bytes 0-100/100", "items 0-5/10")) {
            assertTrue("Expected failure for $bad", runCatching { DriveMediaHelper.parseContentRange(bad) }.isFailure)
        }
    }

    @Test
    fun atomicCacheWriteAndLogoutCleanup() {
        val cacheRoot = Files.createTempDirectory("tl_media_test").toFile()
        try {
            val target = DriveMediaHelper.mediaCacheFile(cacheRoot, "trip_1", "mem_1", "2048")
            val payload = byteArrayOf(1, 2, 3, 4, 5)
            DriveMediaHelper.writeAtomicCacheFile(target, payload)
            assertTrue(target.isFile)
            assertArrayEquals(payload, target.readBytes())
            assertEquals(1, target.parentFile!!.listFiles()!!.size) // no stray .tmp files

            DriveMediaHelper.clearMediaCache(cacheRoot)
            assertFalse(DriveMediaHelper.mediaCacheDir(cacheRoot).exists())
        } finally {
            cacheRoot.deleteRecursively()
        }
    }
}
