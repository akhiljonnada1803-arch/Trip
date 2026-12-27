package com.tripledger.app.data.remote

import java.util.concurrent.atomic.AtomicBoolean
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Coordinates single-fire session expiration on HTTP 401 responses so concurrent
 * failing requests wipe local session data exactly once and never loop.
 */
@Singleton
class SessionExpiryHandler @Inject constructor() {
    private val expiring = AtomicBoolean(false)

    @Volatile
    private var onExpired: (() -> Unit)? = null

    fun registerListener(listener: () -> Unit) {
        onExpired = listener
    }

    fun reset() {
        expiring.set(false)
    }

    fun shouldHandle(encodedPath: String, httpCode: Int): Boolean {
        if (httpCode != 401) return false
        return !AUTH_EXEMPT_PATHS.any { encodedPath.endsWith(it) }
    }

    fun notifyIfExpired(encodedPath: String, httpCode: Int): Boolean {
        if (!shouldHandle(encodedPath, httpCode)) return false
        if (expiring.compareAndSet(false, true)) {
            onExpired?.invoke()
            return true
        }
        return false
    }

    companion object {
        private val AUTH_EXEMPT_PATHS = setOf(
            "/auth/login",
            "/auth/register",
            "/auth/recover",
            "/auth/reset-password",
            "/auth/logout"
        )
    }
}
