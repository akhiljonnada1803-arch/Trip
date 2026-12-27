package com.tripledger.app.ui.navigation

import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.tripledger.app.ui.auth.AuthScreen
import com.tripledger.app.ui.auth.AuthViewModel
import com.tripledger.app.ui.dashboard.TripDetailScreen
import com.tripledger.app.ui.expense.ExpenseFormScreen
import com.tripledger.app.ui.trips.TripsScreen

@Composable
fun TripLedgerNavHost(authViewModel: AuthViewModel = hiltViewModel()) {
    val session by authViewModel.session.collectAsState()
    val authUi by authViewModel.uiState.collectAsState()

    val current = session ?: return
    if (!current.isLoggedIn) {
        AuthScreen(
            uiState = authUi,
            currentBaseUrl = current.baseUrl,
            onLogin = authViewModel::login,
            onRegister = authViewModel::register,
            onRecover = authViewModel::requestReset,
            onResetPassword = authViewModel::resetPassword,
            onSaveBaseUrl = authViewModel::saveBaseUrl,
            onDismissMessage = authViewModel::clearMessages
        )
        return
    }

    val navController = rememberNavController()
    // Navigation Compose requires startDestination to be the route pattern ("trip/{tripId}"), not a concrete ID.
    val initialTripId = androidx.compose.runtime.remember(current.userId) { current.lastTripId.orEmpty() }
    val startDestination = if (initialTripId.isNotBlank()) "trip/{tripId}" else "trips"
    NavHost(navController = navController, startDestination = startDestination) {
        composable("trips") {
            TripsScreen(
                onOpenTrip = { tripId ->
                    navController.navigate("trip/$tripId") {
                        popUpTo("trips") { inclusive = true }
                        launchSingleTop = true
                    }
                }
            )
        }
        composable(
            route = "trip/{tripId}",
            arguments = listOf(
                navArgument("tripId") {
                    type = NavType.StringType
                    defaultValue = initialTripId
                }
            )
        ) {
            TripDetailScreen(
                onOpenTrips = { navController.navigate("trips") { launchSingleTop = true } },
                onSwitchTrip = { newTripId ->
                    navController.navigate("trip/$newTripId") {
                        popUpTo("trip/{tripId}") { inclusive = true }
                        launchSingleTop = true
                    }
                },
                onAddExpense = { tripId, scope -> navController.navigate("trip/$tripId/expense/new?scope=$scope") },
                onEditExpense = { tripId, expId -> navController.navigate("trip/$tripId/expense/$expId") }
            )
        }
        composable(
            route = "trip/{tripId}/expense/{expenseId}?scope={scope}",
            arguments = listOf(
                navArgument("tripId") { type = NavType.StringType },
                navArgument("expenseId") { type = NavType.StringType },
                navArgument("scope") { type = NavType.StringType; defaultValue = "shared" }
            )
        ) {
            ExpenseFormScreen(onBack = { navController.popBackStack() })
        }
    }
}
