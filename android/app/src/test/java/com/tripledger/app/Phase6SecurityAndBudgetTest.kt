package com.tripledger.app

import com.tripledger.app.data.local.TokenCrypto
import com.tripledger.app.data.remote.SessionExpiryHandler
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.concurrent.atomic.AtomicInteger
import javax.crypto.KeyGenerator

class Phase6SecurityAndBudgetTest {

    private fun testKey() = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()

    @Test
    fun tokenCryptoEncryptsDecryptsAndMigratesLegacyPlaintext() {
        val key = testKey()
        val crypto = TokenCrypto { key }

        val plain = "eyJhbGciOiJIUzI1NiJ9.payload.sig"
        val enc1 = crypto.encrypt(plain)
        val enc2 = crypto.encrypt(plain)

        assertTrue(enc1.startsWith(TokenCrypto.PREFIX))
        assertNotEquals(plain, enc1)
        // Randomized IV produces different ciphertexts for same input.
        assertNotEquals(enc1, enc2)
        assertEquals(plain, crypto.decryptOrNull(enc1))
        assertFalse(crypto.needsMigration(enc1))

        // Legacy unencrypted token decrypts cleanly and is flagged for migration.
        assertTrue(crypto.needsMigration(plain))
        assertEquals(plain, crypto.decryptOrNull(plain))

        // Corrupted ciphertext returns null safely instead of throwing.
        assertNull(crypto.decryptOrNull("enc:v1:not-valid-base64!!!"))
        assertNull(crypto.decryptOrNull(null))
        assertNull(crypto.decryptOrNull(""))

        // Wrong / invalidated Keystore key returns null safely.
        val otherCrypto = TokenCrypto { testKey() }
        assertNull(otherCrypto.decryptOrNull(enc1))
    }

    @Test
    fun sessionExpiryHandlerFiresOnceForConcurrent401AndIgnoresAuthAndOtherErrors() {
        val handler = SessionExpiryHandler()
        val fired = AtomicInteger(0)
        handler.registerListener { fired.incrementAndGet() }

        // Unrelated HTTP codes never clear session.
        assertFalse(handler.notifyIfExpired("/trips", 200))
        assertFalse(handler.notifyIfExpired("/trips", 403))
        assertFalse(handler.notifyIfExpired("/trips", 500))
        assertEquals(0, fired.get())

        // Auth endpoints returning 401 (e.g. bad password) never trigger session expiry wipe.
        assertFalse(handler.notifyIfExpired("/auth/login", 401))
        assertFalse(handler.notifyIfExpired("/auth/register", 401))
        assertFalse(handler.notifyIfExpired("/auth/recover", 401))
        assertFalse(handler.notifyIfExpired("/auth/reset-password", 401))
        assertFalse(handler.notifyIfExpired("/auth/logout", 401))
        assertEquals(0, fired.get())

        // Concurrent 401 responses on protected endpoints fire logout callback exactly once.
        assertTrue(handler.notifyIfExpired("/trips", 401))
        assertFalse(handler.notifyIfExpired("/trips/123/expenses", 401))
        assertFalse(handler.notifyIfExpired("/trips/123/memories", 401))
        assertEquals(1, fired.get())

        // After re-login resets the guard, future 401 expiration fires again.
        handler.reset()
        assertTrue(handler.notifyIfExpired("/trips", 401))
        assertEquals(2, fired.get())
    }
}
