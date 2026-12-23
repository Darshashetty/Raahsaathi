package com.raahsaathi.app

import android.graphics.Color
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.core.view.WindowCompat
import com.raahsaathi.app.navigation.RaahSaathiNavHost
import com.raahsaathi.app.ui.theme.RaahSaathiTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            window.isNavigationBarContrastEnforced = false
        }
        setContent {
            val darkTheme = remember { mutableStateOf(false) }
            SideEffect {
                WindowCompat.getInsetsController(window, window.decorView).apply {
                    isAppearanceLightStatusBars = !darkTheme.value
                    isAppearanceLightNavigationBars = !darkTheme.value
                }
            }
            RaahSaathiTheme(darkTheme = darkTheme.value) {
                RaahSaathiNavHost(
                    isDarkTheme = darkTheme.value,
                    onToggleTheme = { darkTheme.value = !darkTheme.value },
                )
            }
        }
    }
}
