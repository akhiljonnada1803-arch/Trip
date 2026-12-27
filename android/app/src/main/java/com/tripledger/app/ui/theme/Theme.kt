package com.tripledger.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

val PineTeal = Color(0xFF0B6660)
val PineTealDeep = Color(0xFF074643)
val PineTealLight = Color(0xFF4FC1B6)
val PineTealContainer = Color(0xFFE0F4F1)

val AmberAccent = Color(0xFFB45309)
val AmberContainer = Color(0xFFFEF3C7)
val EmeraldPositive = Color(0xFF047857)
val EmeraldContainer = Color(0xFFD1FAE5)
val CoralNegative = Color(0xFFB91C1C)
val CoralContainer = Color(0xFFFEE2E2)

val CanvasLight = Color(0xFFF3F6F5)
val CardBorderLight = Color(0xFFE2E9E7)
val CardBorderDark = Color(0xFF283634)

val HeroGradient = Brush.linearGradient(
    colors = listOf(Color(0xFF063E3B), Color(0xFF0E746C), Color(0xFF149184))
)

// Soft, readable pastel avatar backgrounds + deep matching foregrounds.
val AvatarPalettes = listOf(
    Color(0xFFD1FAE5) to Color(0xFF065F46),
    Color(0xFFDBEAFE) to Color(0xFF1E40AF),
    Color(0xFFFEF3C7) to Color(0xFF92400E),
    Color(0xFFFCE7F3) to Color(0xFF9D174D),
    Color(0xFFEDE9FE) to Color(0xFF5B21B6),
    Color(0xFFFFEDD5) to Color(0xFF9A3412)
)

private val LightColors = lightColorScheme(
    primary = PineTeal,
    onPrimary = Color.White,
    primaryContainer = PineTealContainer,
    onPrimaryContainer = Color(0xFF053532),
    secondary = Color(0xFF3E6361),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFDDE8E7),
    onSecondaryContainer = Color(0xFF153230),
    tertiary = AmberAccent,
    onTertiary = Color.White,
    tertiaryContainer = AmberContainer,
    onTertiaryContainer = Color(0xFF452400),
    background = CanvasLight,
    onBackground = Color(0xFF10201E),
    surface = Color.White,
    onSurface = Color(0xFF10201E),
    surfaceVariant = Color(0xFFEAF0EE),
    onSurfaceVariant = Color(0xFF526361),
    outline = CardBorderLight,
    error = CoralNegative,
    onError = Color.White,
    errorContainer = CoralContainer,
    onErrorContainer = Color(0xFF7F1D1D)
)

private val DarkColors = darkColorScheme(
    primary = PineTealLight,
    onPrimary = Color(0xFF003734),
    primaryContainer = Color(0xFF0B4E4A),
    onPrimaryContainer = PineTealContainer,
    secondary = Color(0xFFA8C7C4),
    onSecondary = Color(0xFF133330),
    tertiary = Color(0xFFFBBF24),
    onTertiary = Color(0xFF451A03),
    background = Color(0xFF0C1312),
    onBackground = Color(0xFFE4ECEA),
    surface = Color(0xFF141E1D),
    onSurface = Color(0xFFE4ECEA),
    surfaceVariant = Color(0xFF1E2B29),
    onSurfaceVariant = Color(0xFF9DB0AD),
    outline = CardBorderDark,
    error = Color(0xFFFCA5A5),
    onError = Color(0xFF450A0A)
)

private val AppTypography = Typography(
    displaySmall = TextStyle(fontSize = 32.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.8).sp),
    headlineSmall = TextStyle(fontSize = 24.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.4).sp),
    titleLarge = TextStyle(fontSize = 20.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.2).sp),
    titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold),
    bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 20.sp),
    bodySmall = TextStyle(fontSize = 12.sp, lineHeight = 16.sp),
    labelMedium = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
)

@Composable
fun TripLedgerTheme(darkTheme: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        typography = AppTypography,
        content = content
    )
}
