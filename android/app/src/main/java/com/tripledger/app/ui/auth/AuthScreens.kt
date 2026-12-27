package com.tripledger.app.ui.auth

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Dns
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.tripledger.app.BuildConfig
import com.tripledger.app.ui.components.ErrorBanner
import com.tripledger.app.ui.theme.PineTeal
import com.tripledger.app.ui.theme.PineTealContainer

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AuthScreen(
    uiState: AuthUiState,
    currentBaseUrl: String,
    onLogin: (String, String) -> Unit,
    onRegister: (String, String, String, String) -> Unit,
    onRecover: (String) -> Unit,
    onResetPassword: (String, String, String) -> Unit,
    onSaveBaseUrl: (String) -> Unit,
    onDismissMessage: () -> Unit
) {
    var mode by remember { mutableStateOf(0) } // 0 = Login, 1 = Register
    var fullName by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var phone by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var showServerDialog by remember { mutableStateOf(false) }
    var showResetDialog by remember { mutableStateOf(false) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { },
                actions = {
                    if (BuildConfig.DEBUG) {
                        IconButton(onClick = { showServerDialog = true }) {
                            Icon(Icons.Rounded.Dns, contentDescription = "Server URL")
                        }
                    }
                }
            )
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 24.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Spacer(Modifier.height(12.dp))
            Text(
                text = "TripLedger",
                style = MaterialTheme.typography.headlineSmall.copy(fontWeight = FontWeight.Bold),
                color = PineTeal
            )
            Text(
                text = "Transparent group travel expenses, advances, and settlements.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Spacer(Modifier.height(6.dp))

            SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                SegmentedButton(
                    selected = mode == 0,
                    onClick = { mode = 0; onDismissMessage() },
                    shape = SegmentedButtonDefaults.itemShape(0, 2)
                ) { Text("Log in") }
                SegmentedButton(
                    selected = mode == 1,
                    onClick = { mode = 1; onDismissMessage() },
                    shape = SegmentedButtonDefaults.itemShape(1, 2)
                ) { Text("Create account") }
            }

            if (uiState.error != null) ErrorBanner(uiState.error, onDismissMessage)
            if (uiState.info != null) {
                Surface(
                    color = PineTealContainer,
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = uiState.info,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(12.dp)
                    )
                }
            }

            if (mode == 1) {
                OutlinedTextField(
                    value = fullName,
                    onValueChange = { fullName = it },
                    label = { Text("Full name") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }
            OutlinedTextField(
                value = email,
                onValueChange = { email = it },
                label = { Text("Email address") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                modifier = Modifier.fillMaxWidth()
            )
            if (mode == 1) {
                OutlinedTextField(
                    value = phone,
                    onValueChange = { phone = it },
                    label = { Text("Phone (optional)") },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
                    modifier = Modifier.fillMaxWidth()
                )
            }
            OutlinedTextField(
                value = password,
                onValueChange = { password = it },
                label = { Text(if (mode == 1) "Password (8+ characters)" else "Password") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                modifier = Modifier.fillMaxWidth()
            )

            Spacer(Modifier.height(4.dp))
            Button(
                onClick = {
                    if (mode == 0) onLogin(email, password)
                    else onRegister(fullName, email, password, phone)
                },
                enabled = !uiState.loading,
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .height(50.dp)
            ) {
                if (uiState.loading) CircularProgressIndicator(strokeWidth = 2.dp)
                else Text(if (mode == 0) "Log in" else "Create account")
            }

            if (mode == 0) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    TextButton(onClick = { showResetDialog = true }) {
                        Text("Forgot password?")
                    }
                    if (BuildConfig.DEBUG) {
                        TextButton(onClick = { showServerDialog = true }) {
                            Text("Server: ${currentBaseUrl.removePrefix("http://").removeSuffix("/")}", maxLines = 1)
                        }
                    }
                }
            }
        }
    }

    if (showServerDialog) {
        ServerUrlDialog(
            currentUrl = currentBaseUrl,
            onDismiss = { showServerDialog = false },
            onSave = {
                onSaveBaseUrl(it)
                showServerDialog = false
            }
        )
    }

    if (showResetDialog) {
        var rEmail by remember { mutableStateOf(email) }
        var token by remember { mutableStateOf(uiState.devResetToken.orEmpty()) }
        var newPass by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showResetDialog = false },
            title = { Text("Recover account") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(rEmail, { rEmail = it }, label = { Text("Email") }, singleLine = true)
                    TextButton(onClick = { onRecover(rEmail) }) { Text("Request reset token") }
                    if (BuildConfig.DEBUG && uiState.devResetToken != null) {
                        Text("Dev reset token: ${uiState.devResetToken}", style = MaterialTheme.typography.bodySmall)
                    }
                    OutlinedTextField(token, { token = it }, label = { Text("Reset token") }, singleLine = true)
                    OutlinedTextField(
                        newPass,
                        { newPass = it },
                        label = { Text("New password (8+ chars)") },
                        singleLine = true,
                        visualTransformation = PasswordVisualTransformation()
                    )
                }
            },
            confirmButton = {
                Button(onClick = {
                    onResetPassword(rEmail, token.ifBlank { uiState.devResetToken.orEmpty() }, newPass)
                    showResetDialog = false
                }) { Text("Reset") }
            },
            dismissButton = { TextButton(onClick = { showResetDialog = false }) { Text("Cancel") } }
        )
    }
}

@Composable
fun ServerUrlDialog(currentUrl: String, onDismiss: () -> Unit, onSave: (String) -> Unit) {
    var draft by remember { mutableStateOf(currentUrl) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("API Server URL") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    "Use http://10.0.2.2:8000/ for Android emulator, or your PC LAN IP (e.g. http://192.168.1.5:8000/) for a physical device.",
                    style = MaterialTheme.typography.bodySmall
                )
                OutlinedTextField(
                    value = draft,
                    onValueChange = { draft = it },
                    label = { Text("Base URL") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = { Button(onClick = { onSave(draft) }) { Text("Save") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } }
    )
}
