package com.tripledger.app.data.repository

import android.content.Context
import com.google.gson.Gson
import com.tripledger.app.data.local.SessionStore
import com.tripledger.app.data.local.TripLedgerDatabase
import com.tripledger.app.data.remote.DriveMediaHelper
import com.tripledger.app.data.remote.LoginDto
import com.tripledger.app.data.remote.RecoverDto
import com.tripledger.app.data.remote.RecoverResponseDto
import com.tripledger.app.data.remote.RegisterDto
import com.tripledger.app.data.remote.ResetPasswordDto
import com.tripledger.app.data.remote.SessionExpiryHandler
import com.tripledger.app.data.remote.TripLedgerApi
import com.tripledger.app.data.remote.UserUpdateDto
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import retrofit2.HttpException
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class AuthRepository @Inject constructor(
    @ApplicationContext private val context: Context,
    private val api: TripLedgerApi,
    private val sessionStore: SessionStore,
    private val db: TripLedgerDatabase,
    private val sessionExpiryHandler: SessionExpiryHandler,
    private val gson: Gson
) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    init {
        sessionExpiryHandler.registerListener {
            scope.launch { clearLocalSessionAndCache() }
        }
    }

    val sessionFlow = sessionStore.sessionFlow

    suspend fun login(email: String, password: String): Result<Unit> = runCatching {
        val resp = api.login(LoginDto(email.trim(), password))
        sessionStore.saveAuth(resp.accessToken, resp.user.id, resp.user.fullName, resp.user.email, resp.user.phone)
        sessionExpiryHandler.reset()
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun register(fullName: String, email: String, password: String, phone: String?): Result<Unit> =
        runCatching {
            val resp = api.register(RegisterDto(fullName.trim(), email.trim(), password, phone?.ifBlank { null }))
            sessionStore.saveAuth(resp.accessToken, resp.user.id, resp.user.fullName, resp.user.email, resp.user.phone)
            sessionExpiryHandler.reset()
        }.recoverCatching { throw readableError(it, gson) }

    suspend fun recover(email: String): Result<RecoverResponseDto> = runCatching {
        api.recover(RecoverDto(email.trim()))
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun resetPassword(email: String, token: String, newPassword: String): Result<Unit> = runCatching {
        api.resetPassword(ResetPasswordDto(email.trim(), token.trim(), newPassword))
        Unit
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun updateProfile(fullName: String, phone: String?): Result<Unit> = runCatching {
        val updated = api.updateMe(UserUpdateDto(fullName.trim(), phone?.ifBlank { null }))
        sessionStore.updateProfile(updated.fullName, updated.phone)
    }.recoverCatching { throw readableError(it, gson) }

    suspend fun saveBaseUrl(url: String) = sessionStore.saveBaseUrl(url)

    suspend fun logout() {
        runCatching { api.logout() }
        clearLocalSessionAndCache()
    }

    /** Wipes encrypted auth token, saved trip pointer, cached media files, and ALL Room tables off the main thread. */
    suspend fun clearLocalSessionAndCache() = withContext(Dispatchers.IO) {
        sessionStore.clearAuth()
        db.clearAllTables()
        runCatching { DriveMediaHelper.clearMediaCache(context.cacheDir) }
        runCatching {
            val coilDir = context.cacheDir.resolve("tripledger_media_coil")
            if (coilDir.exists()) coilDir.deleteRecursively()
        }
    }
}

fun readableError(t: Throwable, gson: Gson): Exception {
    if (t is HttpException) {
        val raw = t.response()?.errorBody()?.string()
        if (!raw.isNullOrBlank()) {
            try {
                val map = gson.fromJson(raw, Map::class.java)
                val detail = map["detail"]
                if (detail is String) return Exception(detail)
                if (detail is Map<*, *>) {
                    val msg = detail["message"]?.toString()
                    if (!msg.isNullOrBlank()) return Exception(msg)
                }
            } catch (_: Exception) {
                // fallback below
            }
        }
        return Exception("Request failed (HTTP ${t.code()}).")
    }
    return Exception(t.message ?: "Network error. Check server URL and connection.")
}
