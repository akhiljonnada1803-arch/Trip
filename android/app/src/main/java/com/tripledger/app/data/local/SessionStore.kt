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

    // shortcut: DataStore Preferences stores token unencrypted in app sandbox; upgrade to EncryptedSharedPreferences/Keystore before Play Store release.
    val sessionFlow: Flow<UserSession> = context.dataStore.data.map { prefs ->
        UserSession(
            token = prefs[Keys.TOKEN],
            userId = prefs[Keys.USER_ID],
            fullName = prefs[Keys.FULL_NAME],
            email = prefs[Keys.EMAIL],
            phone = prefs[Keys.PHONE],
            baseUrl = normalizeUrl(prefs[Keys.BASE_URL] ?: BuildConfig.DEFAULT_BASE_URL),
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
        val s = sessionFlow.first()
        cachedToken = s.token
        cachedBaseUrl = s.baseUrl
        return s
    }

    suspend fun saveAuth(token: String, userId: String, fullName: String, email: String, phone: String?) {
        cachedToken = token
        context.dataStore.edit { prefs ->
            prefs[Keys.TOKEN] = token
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
            return if (trimmed.endsWith("/")) trimmed else "$trimmed/"
        }
    }
}
