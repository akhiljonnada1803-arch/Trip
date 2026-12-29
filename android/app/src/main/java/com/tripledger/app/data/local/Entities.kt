package com.tripledger.app.data.local

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "trips")
data class TripEntity(
    @PrimaryKey val id: String,
    val name: String,
    val destination: String,
    val description: String?,
    val startDate: String,
    val endDate: String,
    val organizerId: String,
    val currency: String,
    val budgetPaise: Long? = null,
    val myPersonalBudgetPaise: Long? = null,
    val status: String,
    val version: Int,
    val memberCount: Int,
    val role: String?,
    val updatedAt: String
)

@Entity(tableName = "trip_members", primaryKeys = ["tripId", "userId"])
data class TripMemberEntity(
    val tripId: String,
    val userId: String,
    val fullName: String,
    val email: String,
    val role: String,
    val status: String,
    val joinedAt: String
)

@Entity(tableName = "expenses")
data class ExpenseEntity(
    @PrimaryKey val id: String,
    val tripId: String,
    val scope: String = "shared", // personal | shared
    val ownerId: String? = null,
    val fundingSource: String = "direct", // direct | common_fund | mixed
    val title: String,
    val description: String?,
    val category: String,
    val totalAmountPaise: Long,
    val expenseDate: String,
    val splitMethod: String,
    val isRefund: Boolean,
    val refundOfExpenseId: String?,
    val status: String,
    val version: Int,
    val payersJson: String,
    val sharesJson: String,
    val advanceAllocationsJson: String = "[]",
    val createdBy: String,
    val updatedBy: String,
    val updatedAt: String,
    val syncState: String = "synced" // synced | pending | conflict
)

@Entity(tableName = "trip_funds")
data class TripFundEntity(
    @PrimaryKey val tripId: String,
    val id: String,
    val name: String,
    val currency: String,
    val managerId: String,
    val status: String,
    val totalContributionsPaise: Long,
    val totalProviderPaymentsPaise: Long,
    val totalRefundsPaise: Long,
    val currentBalancePaise: Long,
    val totalAppliedToExpensesPaise: Long,
    val totalUnreconciledPaymentsPaise: Long,
    val memberSummariesJson: String,
    val transactionsJson: String
)

@Entity(tableName = "contributions")
data class ContributionEntity(
    @PrimaryKey val id: String,
    val tripId: String,
    val commitmentId: String?,
    val contributorId: String,
    val contributorName: String,
    val amountPaise: Long,
    val advanceType: String, // common_fund | direct_provider
    val providerName: String?,
    val reconciledPaise: Long,
    val refundedPaise: Long,
    val reconciliationStatus: String,
    val contributionDate: String,
    val paymentReference: String?,
    val status: String
)

@Entity(tableName = "commitments")
data class CommitmentEntity(
    @PrimaryKey val id: String,
    val tripId: String,
    val description: String,
    val expectedAmountPaise: Long,
    val totalRequiredAdvancePaise: Long,
    val totalContributedPaise: Long,
    val currency: String,
    val expectedDate: String,
    val status: String,
    val participantsJson: String
)

@Entity(tableName = "settlements")
data class SettlementEntity(
    @PrimaryKey val id: String,
    val tripId: String,
    val fromUserId: String,
    val fromUserName: String,
    val toUserId: String,
    val toUserName: String,
    val amountPaise: Long,
    val paymentReference: String?,
    val note: String?,
    val status: String,
    val recordedBy: String,
    val createdAt: String
)

@Entity(tableName = "pending_sync_ops")
data class PendingSyncOpEntity(
    @PrimaryKey val opId: String,
    val tripId: String,
    val entityType: String, // expense_create | expense_update
    val entityId: String,
    val idempotencyKey: String,
    val payloadJson: String,
    val baseVersion: Int?,
    val status: String = "pending", // pending | failed | conflict
    val errorMessage: String? = null,
    val serverRecordJson: String? = null,
    val attempts: Int = 0,
    val createdAtEpochMs: Long = System.currentTimeMillis()
)

@Entity(tableName = "trip_memories")
data class MemoryEntity(
    @PrimaryKey val id: String,
    val tripId: String,
    val authorId: String,
    val authorName: String,
    val stopId: String? = null,
    val stopTitle: String? = null,
    val caption: String,
    val place: String?,
    val memoryDate: String,
    val objectPath: String? = null,
    val storageProvider: String? = null,
    val driveFileId: String? = null,
    val downloadUrl: String? = null,
    val downloadUrlExpiresAt: String? = null,
    val fileSizeBytes: Long? = null,
    val originalFilename: String? = null,
    val storageStatus: String? = null,
    val photoBase64: String?,
    val mimeType: String?,
    val createdAt: String
)

@Entity(tableName = "trip_tickets")
data class TicketEntity(
    @PrimaryKey val id: String,
    val tripId: String,
    val addedBy: String,
    val addedByName: String,
    val title: String,
    val ticketType: String,
    val provider: String?,
    val pnrOrRef: String?,
    val travelDate: String,
    val travelTime: String?,
    val notes: String?,
    val objectPath: String? = null,
    val storageProvider: String? = null,
    val driveFileId: String? = null,
    val downloadUrl: String? = null,
    val downloadUrlExpiresAt: String? = null,
    val fileSizeBytes: Long? = null,
    val originalFilename: String? = null,
    val storageStatus: String? = null,
    val attachmentBase64: String?,
    val mimeType: String?,
    val createdAt: String
)

@Entity(tableName = "trip_stops")
data class TripStopEntity(
    @PrimaryKey val id: String,
    val tripId: String,
    val addedBy: String,
    val title: String,
    val stopOrder: Int,
    val isCovered: Boolean,
    val coveredAt: String?,
    val scheduledTime: String?,
    val createdAt: String
)
