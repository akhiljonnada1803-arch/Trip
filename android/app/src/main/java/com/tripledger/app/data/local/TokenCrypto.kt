package com.tripledger.app.data.local

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyStore
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * AES-GCM token encryption backed by Android Keystore in production.
 * Ciphertext format: "enc:v1:<base64(12-byte-iv || ciphertext-with-128-bit-tag)>".
 */
class TokenCrypto(
    private val keyProvider: () -> SecretKey = ::getOrCreateAndroidKeystoreKey
) {
    fun encrypt(plainText: String): String {
        val key = keyProvider()
        val cipher = Cipher.getInstance(TRANSFORMATION)
        // Android Keystore enforces setRandomizedEncryptionRequired(true) and rejects caller-provided IVs.
        cipher.init(Cipher.ENCRYPT_MODE, key)
        val iv = cipher.iv
        require(iv.size == IV_LENGTH_BYTES) { "Unexpected GCM IV length: ${iv.size}" }
        val encrypted = cipher.doFinal(plainText.toByteArray(Charsets.UTF_8))
        val combined = ByteArray(iv.size + encrypted.size)
        System.arraycopy(iv, 0, combined, 0, iv.size)
        System.arraycopy(encrypted, 0, combined, iv.size, encrypted.size)
        return PREFIX + Base64.getEncoder().encodeToString(combined)
    }

    /**
     * Returns decrypted token, or legacy plaintext token as-is during migration.
     * Returns null (never throws) if the Keystore key is missing/invalidated or ciphertext is corrupt.
     */
    fun decryptOrNull(storedValue: String?): String? {
        if (storedValue.isNullOrBlank()) return null
        if (!storedValue.startsWith(PREFIX)) {
            // Legacy unencrypted token from older app versions; caller should re-encrypt via needsMigration().
            return storedValue
        }
        return runCatching {
            val combined = Base64.getDecoder().decode(storedValue.removePrefix(PREFIX))
            if (combined.size <= IV_LENGTH_BYTES) return null
            val iv = combined.copyOfRange(0, IV_LENGTH_BYTES)
            val cipherBytes = combined.copyOfRange(IV_LENGTH_BYTES, combined.size)
            val key = keyProvider()
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(TAG_LENGTH_BITS, iv))
            String(cipher.doFinal(cipherBytes), Charsets.UTF_8)
        }.getOrNull()
    }

    fun needsMigration(storedValue: String?): Boolean =
        !storedValue.isNullOrBlank() && !storedValue.startsWith(PREFIX)

    companion object {
        const val PREFIX = "enc:v1:"
        private const val KEYSTORE_PROVIDER = "AndroidKeyStore"
        private const val KEY_ALIAS = "tripledger_auth_key_v1"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"
        private const val IV_LENGTH_BYTES = 12
        private const val TAG_LENGTH_BITS = 128

        fun getOrCreateAndroidKeystoreKey(): SecretKey {
            val keyStore = KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }
            val existing = keyStore.getKey(KEY_ALIAS, null) as? SecretKey
            if (existing != null) return existing

            val keyGen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE_PROVIDER)
            val spec = KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .setRandomizedEncryptionRequired(true)
                .build()
            keyGen.init(spec)
            return keyGen.generateKey()
        }
    }
}
