package com.raahsaathi.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val LightColors = lightColorScheme(
    primary = RoyalBlue,
    onPrimary = Color.White,
    primaryContainer = LightBlue,
    onPrimaryContainer = DeepNavy,
    secondary = Navy,
    onSecondary = Color.White,
    secondaryContainer = SoftBlue,
    onSecondaryContainer = DeepNavy,
    tertiary = Teal,
    tertiaryContainer = LightTeal,
    onTertiaryContainer = DeepNavy,
    background = PaleBlue,
    onBackground = DeepNavy,
    surface = Color.White,
    onSurface = DeepNavy,
    surfaceVariant = SoftBlue,
    onSurfaceVariant = SlateBlue,
    outline = Color(0xFFB9CBE8),
    outlineVariant = Color(0xFFD8E4F5),
    error = SosRed,
    onError = Color.White,
    errorContainer = SosPink,
    onErrorContainer = Color(0xFF8A1010),
)

private val DarkColors = darkColorScheme(
    primary = SkyBlue,
    onPrimary = MidnightNavy,
    primaryContainer = Navy,
    onPrimaryContainer = Color.White,
    secondary = LightBlue,
    onSecondary = DeepNavy,
    secondaryContainer = DarkSurfaceVariant,
    onSecondaryContainer = Color.White,
    tertiary = LightTeal,
    tertiaryContainer = DarkSurfaceVariant,
    onTertiaryContainer = Color.White,
    background = DarkBackground,
    onBackground = Color(0xFFEAF2FF),
    surface = DarkSurface,
    onSurface = Color(0xFFEAF2FF),
    surfaceVariant = DarkSurfaceVariant,
    onSurfaceVariant = Color(0xFFB9CBE8),
    outline = Color(0xFF3A5480),
    outlineVariant = Color(0xFF2A4066),
    error = Color(0xFFFF8A80),
    onError = Color(0xFF4A0000),
    errorContainer = Color(0xFF5C1A1A),
    onErrorContainer = Color(0xFFFFDAD6),
)

@Composable
fun RaahSaathiTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        typography = RaahSaathiTypography,
        content = content,
    )
}
