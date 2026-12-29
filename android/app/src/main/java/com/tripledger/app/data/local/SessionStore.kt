package com.tripledger.app.data.local

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.tripledger.app.BuildConfig
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import javax.inject.Inject
import javax.inject.Singleton

private val Context.dataStore by preferencesDataStore(name = "tripledger_session")

data class UserSession(
    val token: String?,
    val userId: String?,
    val fullName: String?,
    val email: String?,
    val phone: String?,
    val baseUrl: String,
    val lastTripId: String? = null
) {
    val isLoggedIn: Boolean get() = !token.isNullOrBlank() && !userId.isNullOrBlank()
}

@Singleton
class SessionStore @Inject constructor(
    @ApplicationContext private val context: Context
) {
    private object Keys {
        val TOKEN = stringPreferencesKey("token")
        val USER_ID = stringPreferencesKey("user_id")
        val FULL_NAME = stringPreferencesKey("full_name")
        val EMAIL = stringPreferencesKey("email")
        val PHONE = stringPreferencesKey("phone")
        val BASE_URL = stringPreferencesKey("base_url")
        val LAST_TRIP_ID = stringPreferencesKey("last_trip_id")
    }

    private val crypto = TokenCrypto()

    val sessionFlow: Flow<UserSession> = context.dataStore.data.map { prefs ->
        val rawToken = prefs[Keys.TOKEN]
        val decryptedToken = crypto.decryptOrNull(rawToken)
        // Release builds always enforce the compiled HTTPS BuildConfig.DEFAULT_BASE_URL.
        val effectiveBaseUrl = if (BuildConfig.DEBUG) {
            normalizeUrl(prefs[Keys.BASE_URL] ?: BuildConfig.DEFAULT_BASE_URL)
        } else {
            normalizeUrl(BuildConfig.DEFAULT_BASE_URL)
        }
        UserSession(
            token = decryptedToken,
            userId = if (decryptedToken.isNullOrBlank()) null else prefs[Keys.USER_ID],
            fullName = prefs[Keys.FULL_NAME],
            email = prefs[Keys.EMAIL],
            phone = prefs[Keys.PHONE],
            baseUrl = effectiveBaseUrl,
            lastTripId = prefs[Keys.LAST_TRIP_ID]
        )
    }

    @Volatile
    var cachedToken: String? = null
        private set

    @Volatile
    var cachedBaseUrl: String = normalizeUrl(BuildConfig.DEFAULT_BASE_URL)
        private set

    suspend fun warmUp(): UserSession {
        val prefs = context.dataStore.data.first()
        val rawToken = prefs[Keys.TOKEN]
        val decrypted = crypto.decryptOrNull(rawToken)

        // Silently migrate legacy plaintext token to Android Keystore AES-GCM encryption,
        // or wipe unreadable/corrupted ciphertext cleanly.
        if (decrypted != null && crypto.needsMigration(rawToken)) {
            runCatching { crypto.encrypt(decrypted) }.getOrNull()?.let { encrypted ->
                context.dataStore.edit { it[Keys.TOKEN] = encrypted }
            }
        } else if (rawToken != null && decrypted == null) {
            clearAuth()
        }

        // Clear stale local loopback URL overrides saved by older debug installs when the build targets HTTPS.
        val savedUrl = prefs[Keys.BASE_URL]
        if (BuildConfig.DEFAULT_BASE_URL.startsWith("https://") && isLocalLoopbackUrl(savedUrl)) {
            context.dataStore.edit { it.remove(Keys.BASE_URL) }
        }

        val s = sessionFlow.first()
        cachedToken = s.token
        cachedBaseUrl = s.baseUrl
        return s
    }

    suspend fun saveAuth(token: String, userId: String, fullName: String, email: String, phone: String?) {
        val encrypted = crypto.encrypt(token)
        cachedToken = token
        context.dataStore.edit { prefs ->
            prefs[Keys.TOKEN] = encrypted
            prefs[Keys.USER_ID] = userId
            prefs[Keys.FULL_NAME] = fullName
            prefs[Keys.EMAIL] = email
            if (phone != null) prefs[Keys.PHONE] = phone else prefs.remove(Keys.PHONE)
        }
    }

    suspend fun updateProfile(fullName: String, phone: String?) {
        context.dataStore.edit { prefs ->
            prefs[Keys.FULL_NAME] = fullName
            if (phone != null) prefs[Keys.PHONE] = phone else prefs.remove(Keys.PHONE)
        }
    }

    suspend fun saveBaseUrl(url: String) {
        if (!BuildConfig.DEBUG) return
        val normalized = normalizeUrl(url)
        cachedBaseUrl = normalized
        context.dataStore.edit { prefs -> prefs[Keys.BASE_URL] = normalized }
    }

    suspend fun saveLastTripId(tripId: String?) {
        context.dataStore.edit { prefs ->
            if (tripId.isNullOrBlank()) prefs.remove(Keys.LAST_TRIP_ID) else prefs[Keys.LAST_TRIP_ID] = tripId
        }
    }

    suspend fun clearAuth() {
        cachedToken = null
        context.dataStore.edit { prefs ->
            prefs.remove(Keys.TOKEN)
            prefs.remove(Keys.USER_ID)
            prefs.remove(Keys.FULL_NAME)
            prefs.remove(Keys.EMAIL)
            prefs.remove(Keys.PHONE)
            prefs.remove(Keys.LAST_TRIP_ID)
        }
    }

    companion object {
        fun normalizeUrl(raw: String): String {
            val trimmed = raw.trim().ifEmpty { BuildConfig.DEFAULT_BASE_URL }
            val withScheme = if (trimmed.startsWith("https://") || trimmed.startsWith("http://")) {
                trimmed
            } else {
                "https://$trimmed"
            }
            return if (withScheme.endsWith("/")) withScheme else "$withScheme/"
        }

        fun isLocalLoopbackUrl(raw: String?): Boolean {
            if (raw.isNullOrBlank()) return false
            val lower = raw.trim().lowercase()
            return lower.startsWith("http://10.0.2.2") ||
                lower.startsWith("http://127.0.0.1") ||
                lower.startsWith("http://localhost")
        }
    }
}
