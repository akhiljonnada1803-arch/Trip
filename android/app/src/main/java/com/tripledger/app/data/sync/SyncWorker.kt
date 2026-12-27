package com.tripledger.app.data.sync

import android.content.Context
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.google.gson.Gson
import com.tripledger.app.data.local.TripLedgerDatabase
import com.tripledger.app.data.remote.ExpenseCreateDto
import com.tripledger.app.data.remote.ExpenseUpdateDto
import com.tripledger.app.data.remote.TripLedgerApi
import com.tripledger.app.data.repository.toEntity
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import java.io.IOException

@HiltWorker
class SyncWorker @AssistedInject constructor(
    @Assisted appContext: Context,
    @Assisted params: WorkerParameters,
    private val api: TripLedgerApi,
    private val db: TripLedgerDatabase,
    private val gson: Gson
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val pendingDao = db.pendingSyncDao()
        val expenseDao = db.expenseDao()
        val ops = pendingDao.getRetryableOps()
        var needsRetry = false

        for (op in ops) {
            try {
                val resp = when (op.entityType) {
                    "expense_create" -> {
                        val dto = gson.fromJson(op.payloadJson, ExpenseCreateDto::class.java)
                        api.createExpense(op.tripId, dto)
                    }
                    "expense_update" -> {
                        val dto = gson.fromJson(op.payloadJson, ExpenseUpdateDto::class.java)
                        api.updateExpense(op.tripId, op.entityId, dto)
                    }
                    else -> {
                        pendingDao.deleteById(op.opId)
                        continue
                    }
                }

                when {
                    resp.isSuccessful -> {
                        val saved = resp.body()
                        if (saved != null) {
                            expenseDao.upsert(saved.toEntity(gson))
                        }
                        pendingDao.deleteById(op.opId)
                    }
                    resp.code() == 409 -> {
                        // Preserve conflict without silent overwrite so user can inspect and decide.
                        val errBody = resp.errorBody()?.string().orEmpty()
                        val conflictMsg = parseConflictMessage(errBody)
                        pendingDao.upsert(
                            op.copy(
                                status = "conflict",
                                errorMessage = conflictMsg,
                                serverRecordJson = errBody,
                                attempts = op.attempts + 1
                            )
                        )
                        expenseDao.getById(op.entityId)?.let {
                            expenseDao.upsert(it.copy(syncState = "conflict"))
                        }
                    }
                    resp.code() >= 500 -> {
                        pendingDao.upsert(
                            op.copy(
                                status = "failed",
                                errorMessage = "Server error (${resp.code()}). Will retry.",
                                attempts = op.attempts + 1
                            )
                        )
                        needsRetry = true
                    }
                    else -> {
                        pendingDao.upsert(
                            op.copy(
                                status = "failed",
                                errorMessage = "Sync rejected (HTTP ${resp.code()}).",
                                attempts = op.attempts + 1
                            )
                        )
                    }
                }
            } catch (_: IOException) {
                pendingDao.upsert(
                    op.copy(
                        status = "pending",
                        errorMessage = "Waiting for network connection.",
                        attempts = op.attempts + 1
                    )
                )
                needsRetry = true
            } catch (e: Exception) {
                pendingDao.upsert(
                    op.copy(
                        status = "failed",
                        errorMessage = e.message ?: "Unexpected sync error.",
                        attempts = op.attempts + 1
                    )
                )
            }
        }

        return if (needsRetry && runAttemptCount < 5) Result.retry() else Result.success()
    }

    private fun parseConflictMessage(body: String): String {
        return try {
            val map = gson.fromJson(body, Map::class.java)
            val detail = map["detail"]
            if (detail is Map<*, *>) {
                detail["message"]?.toString() ?: "Conflict detected on server."
            } else {
                detail?.toString() ?: "Conflict detected on server."
            }
        } catch (_: Exception) {
            "Conflict detected on server."
        }
    }
}
