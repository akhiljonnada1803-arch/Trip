package com.tripledger.app.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface TripDao {
    @Query("SELECT * FROM trips ORDER BY updatedAt DESC")
    fun observeTrips(): Flow<List<TripEntity>>

    @Query("SELECT * FROM trips WHERE id = :tripId")
    fun observeTrip(tripId: String): Flow<TripEntity?>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(trips: List<TripEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(trip: TripEntity)

    @Query("DELETE FROM trips WHERE id = :tripId")
    suspend fun deleteById(tripId: String)

    @Query("DELETE FROM trips")
    suspend fun clearAll()
}

@Dao
interface TripMemberDao {
    @Query("SELECT * FROM trip_members WHERE tripId = :tripId ORDER BY status ASC, fullName ASC")
    fun observeMembers(tripId: String): Flow<List<TripMemberEntity>>

    @Query("SELECT * FROM trip_members WHERE tripId = :tripId")
    suspend fun getMembersOnce(tripId: String): List<TripMemberEntity>

    @Query("DELETE FROM trip_members WHERE tripId = :tripId")
    suspend fun deleteForTrip(tripId: String)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(members: List<TripMemberEntity>)
}

@Dao
interface ExpenseDao {
    @Query("SELECT * FROM expenses WHERE tripId = :tripId AND status = 'posted' ORDER BY expenseDate DESC, updatedAt DESC")
    fun observeExpenses(tripId: String): Flow<List<ExpenseEntity>>

    @Query("SELECT * FROM expenses WHERE tripId = :tripId AND status = 'posted' AND scope = 'shared' ORDER BY expenseDate DESC, updatedAt DESC")
    fun observeSharedExpenses(tripId: String): Flow<List<ExpenseEntity>>

    @Query("SELECT * FROM expenses WHERE tripId = :tripId AND status = 'posted' AND scope = 'personal' AND ownerId = :ownerId ORDER BY expenseDate DESC, updatedAt DESC")
    fun observePersonalExpenses(tripId: String, ownerId: String): Flow<List<ExpenseEntity>>

    @Query("SELECT * FROM expenses WHERE id = :id")
    suspend fun getById(id: String): ExpenseEntity?

    @Query("SELECT * FROM expenses WHERE tripId = :tripId AND status = 'posted'")
    suspend fun getPostedOnce(tripId: String): List<ExpenseEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(expense: ExpenseEntity)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(expenses: List<ExpenseEntity>)

    @Query("DELETE FROM expenses WHERE tripId = :tripId AND syncState = 'synced'")
    suspend fun deleteSyncedForTrip(tripId: String)

    @Query("DELETE FROM expenses WHERE id = :id")
    suspend fun deleteById(id: String)
}

@Dao
interface TripFundDao {
    @Query("SELECT * FROM trip_funds WHERE tripId = :tripId")
    fun observeFund(tripId: String): Flow<TripFundEntity?>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(fund: TripFundEntity)

    @Query("DELETE FROM trip_funds WHERE tripId = :tripId")
    suspend fun deleteForTrip(tripId: String)
}

@Dao
interface ContributionDao {
    @Query("SELECT * FROM contributions WHERE tripId = :tripId ORDER BY contributionDate DESC")
    fun observeForTrip(tripId: String): Flow<List<ContributionEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(items: List<ContributionEntity>)

    @Query("DELETE FROM contributions WHERE tripId = :tripId")
    suspend fun deleteForTrip(tripId: String)
}

@Dao
interface MemoryDao {
    @Query("SELECT * FROM trip_memories WHERE tripId = :tripId ORDER BY memoryDate DESC, createdAt DESC")
    fun observeForTrip(tripId: String): Flow<List<MemoryEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(items: List<MemoryEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: MemoryEntity)

    @Query("DELETE FROM trip_memories WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("DELETE FROM trip_memories WHERE tripId = :tripId")
    suspend fun deleteForTrip(tripId: String)
}

@Dao
interface TicketDao {
    @Query("SELECT * FROM trip_tickets WHERE tripId = :tripId ORDER BY travelDate ASC, createdAt DESC")
    fun observeForTrip(tripId: String): Flow<List<TicketEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(items: List<TicketEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: TicketEntity)

    @Query("DELETE FROM trip_tickets WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("DELETE FROM trip_tickets WHERE tripId = :tripId")
    suspend fun deleteForTrip(tripId: String)
}

@Dao
interface TripStopDao {
    @Query("SELECT * FROM trip_stops WHERE tripId = :tripId ORDER BY stopOrder ASC, createdAt ASC")
    fun observeForTrip(tripId: String): Flow<List<TripStopEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(items: List<TripStopEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(item: TripStopEntity)

    @Query("DELETE FROM trip_stops WHERE id = :id")
    suspend fun deleteById(id: String)

    @Query("DELETE FROM trip_stops WHERE tripId = :tripId")
    suspend fun deleteForTrip(tripId: String)
}

@Dao
interface CommitmentDao {
    @Query("SELECT * FROM commitments WHERE tripId = :tripId ORDER BY expectedDate ASC")
    fun observeCommitments(tripId: String): Flow<List<CommitmentEntity>>

    @Query("DELETE FROM commitments WHERE tripId = :tripId")
    suspend fun deleteForTrip(tripId: String)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(items: List<CommitmentEntity>)
}

@Dao
interface SettlementDao {
    @Query("SELECT * FROM settlements WHERE tripId = :tripId ORDER BY createdAt DESC")
    fun observeSettlements(tripId: String): Flow<List<SettlementEntity>>

    @Query("SELECT * FROM settlements WHERE tripId = :tripId")
    suspend fun getOnce(tripId: String): List<SettlementEntity>

    @Query("DELETE FROM settlements WHERE tripId = :tripId")
    suspend fun deleteForTrip(tripId: String)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(items: List<SettlementEntity>)
}

@Dao
interface PendingSyncDao {
    @Query("SELECT * FROM pending_sync_ops ORDER BY createdAtEpochMs ASC")
    fun observeAll(): Flow<List<PendingSyncOpEntity>>

    @Query("SELECT * FROM pending_sync_ops WHERE tripId = :tripId ORDER BY createdAtEpochMs ASC")
    fun observeForTrip(tripId: String): Flow<List<PendingSyncOpEntity>>

    @Query("SELECT * FROM pending_sync_ops WHERE status IN ('pending', 'failed') ORDER BY createdAtEpochMs ASC")
    suspend fun getRetryableOps(): List<PendingSyncOpEntity>

    @Query("SELECT entityId FROM pending_sync_ops")
    suspend fun getAllEntityIds(): List<String>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(op: PendingSyncOpEntity)

    @Query("DELETE FROM pending_sync_ops WHERE opId = :opId")
    suspend fun deleteById(opId: String)

    @Query("DELETE FROM pending_sync_ops")
    suspend fun clearAll()
}
