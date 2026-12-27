package com.tripledger.app.ui.trips

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.tripledger.app.data.local.PendingSyncOpEntity
import com.tripledger.app.data.local.TripEntity
import com.tripledger.app.data.local.UserSession
import com.tripledger.app.data.repository.AuthRepository
import com.tripledger.app.data.repository.TripRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class TripsUiState(
    val loading: Boolean = false,
    val error: String? = null,
    val info: String? = null
)

@HiltViewModel
class TripsViewModel @Inject constructor(
    private val tripRepo: TripRepository,
    private val authRepo: AuthRepository
) : ViewModel() {

    val trips: StateFlow<List<TripEntity>> = tripRepo.observeTrips()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())

    val pendingOps: StateFlow<List<PendingSyncOpEntity>> = tripRepo.observeAllPendingOps()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())

    val session: StateFlow<UserSession?> = authRepo.sessionFlow
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), null)

    private val _uiState = MutableStateFlow(TripsUiState())
    val uiState: StateFlow<TripsUiState> = _uiState.asStateFlow()

    init {
        refresh()
    }

    fun clearMessage() = _uiState.update { it.copy(error = null, info = null) }

    fun refresh() {
        viewModelScope.launch {
            _uiState.update { it.copy(loading = true, error = null) }
            tripRepo.enqueueSync()
            tripRepo.refreshTrips()
                .onFailure { e -> _uiState.update { it.copy(loading = false, error = "Offline cache shown: ${e.message}") } }
                .onSuccess { _uiState.update { it.copy(loading = false) } }
        }
    }

    fun createTrip(
        name: String,
        destination: String,
        description: String,
        startDate: String,
        endDate: String,
        currency: String,
        budgetPaise: Long? = null,
        onCreated: (String) -> Unit
    ) {
        if (name.isBlank() || destination.isBlank()) {
            _uiState.update { it.copy(error = "Trip name and destination are required.") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(loading = true, error = null) }
            tripRepo.createTrip(name, destination, description, startDate, endDate, currency, budgetPaise)
                .onSuccess { trip ->
                    _uiState.update { it.copy(loading = false, info = "Trip created.") }
                    onCreated(trip.id)
                }
                .onFailure { e -> _uiState.update { it.copy(loading = false, error = e.message) } }
        }
    }

    fun joinTrip(token: String, onJoined: (String) -> Unit) {
        if (token.isBlank()) {
            _uiState.update { it.copy(error = "Enter an invitation token.") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(loading = true, error = null) }
            tripRepo.acceptInvitation(token)
                .onSuccess { tripId ->
                    _uiState.update { it.copy(loading = false, info = "Joined trip.") }
                    onJoined(tripId)
                }
                .onFailure { e -> _uiState.update { it.copy(loading = false, error = e.message) } }
        }
    }

    fun updateProfile(fullName: String, phone: String) {
        viewModelScope.launch {
            authRepo.updateProfile(fullName, phone)
                .onSuccess { _uiState.update { it.copy(info = "Profile updated.") } }
                .onFailure { e -> _uiState.update { it.copy(error = e.message) } }
        }
    }

    fun saveBaseUrl(url: String) {
        viewModelScope.launch {
            authRepo.saveBaseUrl(url)
            _uiState.update { it.copy(info = "Server URL updated.") }
        }
    }

    fun syncNow() {
        tripRepo.enqueueSync()
        refresh()
    }

    fun logout() {
        viewModelScope.launch { authRepo.logout() }
    }
}
