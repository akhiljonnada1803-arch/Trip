package com.tripledger.app

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import com.tripledger.app.data.remote.DriveCallbackBus
import com.tripledger.app.data.remote.DriveMediaHelper
import com.tripledger.app.ui.navigation.TripLedgerNavHost
import com.tripledger.app.ui.theme.TripLedgerTheme
import dagger.hilt.android.AndroidEntryPoint

@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()
        super.onCreate(savedInstanceState)
        handleDriveCallbackIntent(intent)
        enableEdgeToEdge()
        setContent {
            TripLedgerTheme {
                TripLedgerNavHost()
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleDriveCallbackIntent(intent)
    }

    private fun handleDriveCallbackIntent(intent: Intent?) {
        val event = DriveMediaHelper.parseDriveCallbackUri(intent?.data?.toString()) ?: return
        // Deep-link params only trigger a server-side status refresh — never trusted as proof of success.
        DriveCallbackBus.emit(event)
    }
}
