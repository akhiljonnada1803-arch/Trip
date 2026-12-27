package com.tripledger.app.ui.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.tripledger.app.data.local.UserSession
import com.tripledger.app.data.repository.AuthRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class AuthUiState(
    val loading: Boolean = false,
    val error: String? = null,
    val info: String? = null,
    val devResetToken: String? = null
)

@HiltViewModel
class AuthViewModel @Inject constructor(
    private val authRepo: AuthRepository
) : ViewModel() {

    val session: StateFlow<UserSession?> = authRepo.sessionFlow
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), null)

    private val _uiState = MutableStateFlow(AuthUiState())
    val uiState: StateFlow<AuthUiState> = _uiState.asStateFlow()

    fun clearMessages() = _uiState.update { it.copy(error = null, info = null) }

    fun login(email: String, password: String) {
        if (email.isBlank() || password.isBlank()) {
            _uiState.update { it.copy(error = "Enter email and password.") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(loading = true, error = null, info = null) }
            authRepo.login(email, password)
                .onFailure { e -> _uiState.update { it.copy(loading = false, error = e.message) } }
                .onSuccess { _uiState.update { it.copy(loading = false) } }
        }
    }

    fun register(fullName: String, email: String, password: String, phone: String) {
        if (fullName.isBlank() || email.isBlank() || password.length < 8) {
            _uiState.update { it.copy(error = "Fill name, valid email, and password (8+ chars).") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(loading = true, error = null, info = null) }
            authRepo.register(fullName, email, password, phone)
                .onFailure { e -> _uiState.update { it.copy(loading = false, error = e.message) } }
                .onSuccess { _uiState.update { it.copy(loading = false) } }
        }
    }

    fun requestReset(email: String) {
        if (email.isBlank()) {
            _uiState.update { it.copy(error = "Enter your registered email.") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(loading = true, error = null, info = null) }
            authRepo.recover(email)
                .onSuccess { resp ->
                    _uiState.update {
                        it.copy(loading = false, info = resp.message, devResetToken = resp.resetToken)
                    }
                }
                .onFailure { e -> _uiState.update { it.copy(loading = false, error = e.message) } }
        }
    }

    fun resetPassword(email: String, token: String, newPassword: String) {
        if (email.isBlank() || token.isBlank() || newPassword.length < 8) {
            _uiState.update { it.copy(error = "Provide email, token, and 8+ char password.") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(loading = true, error = null, info = null) }
            authRepo.resetPassword(email, token, newPassword)
                .onSuccess {
                    _uiState.update { it.copy(loading = false, info = "Password updated. You can log in now.", devResetToken = null) }
                }
                .onFailure { e -> _uiState.update { it.copy(loading = false, error = e.message) } }
        }
    }

    fun saveBaseUrl(url: String) {
        viewModelScope.launch {
            authRepo.saveBaseUrl(url)
            _uiState.update { it.copy(info = "Server URL saved.") }
        }
    }
}
