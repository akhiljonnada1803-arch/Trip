package com.tripledger.app.data.local

import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

@Database(
    entities = [
        TripEntity::class,
        TripMemberEntity::class,
        ExpenseEntity::class,
        CommitmentEntity::class,
        SettlementEntity::class,
        PendingSyncOpEntity::class,
        TripFundEntity::class,
        ContributionEntity::class,
        MemoryEntity::class,
        TicketEntity::class,
        TripStopEntity::class
    ],
    version = 9,
    exportSchema = false
)
abstract class TripLedgerDatabase : RoomDatabase() {
    abstract fun tripDao(): TripDao
    abstract fun memberDao(): TripMemberDao
    abstract fun expenseDao(): ExpenseDao
    abstract fun commitmentDao(): CommitmentDao
    abstract fun settlementDao(): SettlementDao
    abstract fun pendingSyncDao(): PendingSyncDao
    abstract fun tripFundDao(): TripFundDao
    abstract fun contributionDao(): ContributionDao
    abstract fun memoryDao(): MemoryDao
    abstract fun ticketDao(): TicketDao
    abstract fun tripStopDao(): TripStopDao

    companion object {
        val MIGRATION_1_2 = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("ALTER TABLE expenses ADD COLUMN scope TEXT NOT NULL DEFAULT 'shared'")
                db.execSQL("ALTER TABLE expenses ADD COLUMN ownerId TEXT")
                db.execSQL("ALTER TABLE expenses ADD COLUMN fundingSource TEXT NOT NULL DEFAULT 'direct'")
                db.execSQL("ALTER TABLE expenses ADD COLUMN advanceAllocationsJson TEXT NOT NULL DEFAULT '[]'")
                db.execSQL("UPDATE expenses SET ownerId = createdBy WHERE ownerId IS NULL")

                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS trip_funds (
                        tripId TEXT NOT NULL PRIMARY KEY,
                        id TEXT NOT NULL,
                        name TEXT NOT NULL,
                        currency TEXT NOT NULL,
                        managerId TEXT NOT NULL,
                        status TEXT NOT NULL,
                        totalContributionsPaise INTEGER NOT NULL,
                        totalProviderPaymentsPaise INTEGER NOT NULL,
                        totalRefundsPaise INTEGER NOT NULL,
                        currentBalancePaise INTEGER NOT NULL,
                        totalAppliedToExpensesPaise INTEGER NOT NULL,
                        totalUnreconciledPaymentsPaise INTEGER NOT NULL,
                        memberSummariesJson TEXT NOT NULL,
                        transactionsJson TEXT NOT NULL
                    )
                    """.trimIndent()
                )
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS contributions (
                        id TEXT NOT NULL PRIMARY KEY,
                        tripId TEXT NOT NULL,
                        commitmentId TEXT,
                        contributorId TEXT NOT NULL,
                        contributorName TEXT NOT NULL,
                        amountPaise INTEGER NOT NULL,
                        advanceType TEXT NOT NULL,
                        providerName TEXT,
                        reconciledPaise INTEGER NOT NULL,
                        refundedPaise INTEGER NOT NULL,
                        reconciliationStatus TEXT NOT NULL,
                        contributionDate TEXT NOT NULL,
                        paymentReference TEXT,
                        status TEXT NOT NULL
                    )
                    """.trimIndent()
                )
            }
        }

        val MIGRATION_2_3 = object : Migration(2, 3) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("ALTER TABLE trips ADD COLUMN budgetPaise INTEGER")
                db.execSQL("ALTER TABLE trips ADD COLUMN myPersonalBudgetPaise INTEGER")
            }
        }

        val MIGRATION_3_4 = object : Migration(3, 4) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS trip_memories (
                        id TEXT NOT NULL PRIMARY KEY,
                        tripId TEXT NOT NULL,
                        authorId TEXT NOT NULL,
                        authorName TEXT NOT NULL,
                        caption TEXT NOT NULL,
                        place TEXT,
                        memoryDate TEXT NOT NULL,
                        photoBase64 TEXT,
                        mimeType TEXT,
                        createdAt TEXT NOT NULL
                    )
                    """.trimIndent()
                )
            }
        }

        val MIGRATION_4_5 = object : Migration(4, 5) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS trip_tickets (
                        id TEXT NOT NULL PRIMARY KEY,
                        tripId TEXT NOT NULL,
                        addedBy TEXT NOT NULL,
                        addedByName TEXT NOT NULL,
                        title TEXT NOT NULL,
                        ticketType TEXT NOT NULL,
                        provider TEXT,
                        pnrOrRef TEXT,
                        travelDate TEXT NOT NULL,
                        travelTime TEXT,
                        notes TEXT,
                        attachmentBase64 TEXT,
                        mimeType TEXT,
                        createdAt TEXT NOT NULL
                    )
                    """.trimIndent()
                )
            }
        }

        val MIGRATION_5_6 = object : Migration(5, 6) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS trip_stops (
                        id TEXT NOT NULL PRIMARY KEY,
                        tripId TEXT NOT NULL,
                        addedBy TEXT NOT NULL,
                        title TEXT NOT NULL,
                        stopOrder INTEGER NOT NULL,
                        isCovered INTEGER NOT NULL,
                        coveredAt TEXT,
                        scheduledTime TEXT,
                        createdAt TEXT NOT NULL
                    )
                    """.trimIndent()
                )
            }
        }

        val MIGRATION_6_7 = object : Migration(6, 7) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("ALTER TABLE trip_memories ADD COLUMN stopId TEXT")
                db.execSQL("ALTER TABLE trip_memories ADD COLUMN stopTitle TEXT")
            }
        }

        val MIGRATION_7_8 = object : Migration(7, 8) {
            override fun migrate(db: SupportSQLiteDatabase) {
                for (table in listOf("trip_memories", "trip_tickets")) {
                    db.execSQL("ALTER TABLE $table ADD COLUMN objectPath TEXT")
                    db.execSQL("ALTER TABLE $table ADD COLUMN downloadUrl TEXT")
                    db.execSQL("ALTER TABLE $table ADD COLUMN downloadUrlExpiresAt TEXT")
                    db.execSQL("ALTER TABLE $table ADD COLUMN fileSizeBytes INTEGER")
                    db.execSQL("ALTER TABLE $table ADD COLUMN originalFilename TEXT")
                    db.execSQL("ALTER TABLE $table ADD COLUMN storageStatus TEXT")
                }
            }
        }

        val MIGRATION_8_9 = object : Migration(8, 9) {
            override fun migrate(db: SupportSQLiteDatabase) {
                for (table in listOf("trip_memories", "trip_tickets")) {
                    db.execSQL("ALTER TABLE $table ADD COLUMN storageProvider TEXT")
                    db.execSQL("ALTER TABLE $table ADD COLUMN driveFileId TEXT")
                }
            }
        }
    }
}
