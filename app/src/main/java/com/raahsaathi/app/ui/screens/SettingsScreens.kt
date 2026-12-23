package com.raahsaathi.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Help
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.DarkMode
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Language
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.PhotoCamera
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Vibration
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.raahsaathi.app.ui.components.GroupedCard
import com.raahsaathi.app.ui.components.GroupedDivider
import com.raahsaathi.app.ui.components.HonestNote
import com.raahsaathi.app.ui.components.InfoCard
import com.raahsaathi.app.ui.components.PrimaryActionButton
import com.raahsaathi.app.ui.components.RaahSaathiBackground
import com.raahsaathi.app.ui.components.RaahSaathiTextField
import com.raahsaathi.app.ui.components.ScreenHeader
import com.raahsaathi.app.ui.components.SecondaryActionButton
import com.raahsaathi.app.ui.components.SettingsRow
import com.raahsaathi.app.ui.components.SettingsToggleRow
import com.raahsaathi.app.ui.viewmodel.AppUiState

private const val ABOUT_TEXT =
    "RaahSaathi 1.0 · Demo preview. Voice replies are mock text. Smart glasses, live detection, backend services and caregiver linking are not connected."

private const val HELP_TEXT =
    "Use the voice assistant and say “What is in front of me?” or “Read this text”. Essential actions also work with TalkBack: swipe to move focus, then double-tap to choose."

@Composable
fun AccessibleSettingsScreen(
    state: AppUiState,
    onAudioChange: (Boolean) -> Unit,
    onVibrationChange: (Boolean) -> Unit,
    onLanguage: () -> Unit,
    onPrivacy: () -> Unit,
    isDarkTheme: Boolean,
    onToggleTheme: () -> Unit,
    onCameraSource: () -> Unit,
) {
    var dialog by remember { mutableStateOf<String?>(null) }

    RaahSaathiBackground {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 14.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Surface(
                shape = CircleShape,
                color = MaterialTheme.colorScheme.surface,
                shadowElevation = 1.dp,
                modifier = Modifier.size(64.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(
                        Icons.Filled.Settings,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(32.dp),
                    )
                }
            }
            Text(
                "Settings",
                style = MaterialTheme.typography.headlineSmall,
                color = MaterialTheme.colorScheme.onBackground,
                textAlign = TextAlign.Center,
                modifier = Modifier.semantics { heading() },
            )

            GroupedCard {
                SettingsToggleRow(
                    icon = Icons.AutoMirrored.Filled.VolumeUp,
                    title = "Audio & Vibration",
                    description = "Audio alerts for this session",
                    checked = state.audioAlertsEnabled,
                    onCheckedChange = onAudioChange,
                )
                GroupedDivider()
                SettingsToggleRow(
                    icon = Icons.Filled.Vibration,
                    title = "Vibration alerts",
                    description = "Haptic preference for this session",
                    checked = state.vibrationEnabled,
                    onCheckedChange = onVibrationChange,
                )
            }

            GroupedCard {
                SettingsRow(
                    icon = Icons.Filled.PhotoCamera,
                    title = "Camera Source",
                    value = state.cameraSource.label,
                    onClick = onCameraSource,
                )
                GroupedDivider()
                SettingsRow(
                    icon = Icons.Filled.Language,
                    title = "Language",
                    value = state.language.label,
                    onClick = onLanguage,
                )
                GroupedDivider()
                SettingsToggleRow(
                    icon = if (isDarkTheme) Icons.Filled.DarkMode else Icons.Filled.LightMode,
                    title = "Dark Mode",
                    description = if (isDarkTheme) "Dark theme is on" else "Dark theme is off",
                    checked = isDarkTheme,
                    onCheckedChange = { if (it != isDarkTheme) onToggleTheme() },
                )
            }

            GroupedCard {
                SettingsRow(
                    icon = Icons.Filled.Info,
                    title = "About App",
                    onClick = { dialog = ABOUT_TEXT },
                )
                GroupedDivider()
                SettingsRow(
                    icon = Icons.Filled.Lock,
                    title = "Privacy & Safety",
                    onClick = onPrivacy,
                )
                GroupedDivider()
                SettingsRow(
                    icon = Icons.AutoMirrored.Filled.Help,
                    title = "Help & Support",
                    onClick = { dialog = HELP_TEXT },
                )
            }

            HonestNote(
                "Preferences stay in memory for this session and are not saved to an account.",
            )
        }
    }

    if (dialog != null) {
        AlertDialog(
            onDismissRequest = { dialog = null },
            title = {
                Text(if (dialog == ABOUT_TEXT) "About App" else "Help & Support")
            },
            text = { Text(dialog.orEmpty()) },
            confirmButton = {
                TextButton(onClick = { dialog = null }) {
                    Text("Close")
                }
            },
        )
    }
}

@Composable
fun PrivacyPermissionsScreen(
    onOpenSystemSettings: () -> Unit,
    onBack: () -> Unit,
) {
    RaahSaathiBackground {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            ScreenHeader(title = "Privacy & Safety", onBack = onBack)
            Text(
                "Permissions are requested only when a feature needs them.",
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            InfoCard(
                title = "Microphone",
                message = "Requested only when you start speech recognition. Android handles the recognition service; no audio is stored by this app.",
                icon = Icons.Filled.Mic,
            )
            InfoCard(
                title = "Location and camera",
                message = "No location or camera permission is requested because sharing, camera capture, and OCR are not integrated.",
                icon = Icons.Filled.LocationOn,
            )
            InfoCard(
                title = "Remote services",
                message = "No FastAPI endpoint has been configured. The app does not send personal data to a backend.",
                icon = Icons.Filled.Info,
            )
            SecondaryActionButton("Open Android app settings", onOpenSystemSettings)
        }
    }
}

@Composable
fun CompanionSettingsScreen(
    onTryLink: (String) -> Unit,
    onBack: () -> Unit,
) {
    var inviteCode by remember { mutableStateOf("") }
    RaahSaathiBackground {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            ScreenHeader(title = "Companion Settings", onBack = onBack)
            InfoCard(
                title = "Authorisation not configured",
                message = "This demonstration does not authenticate caregivers or link a device.",
                icon = Icons.Filled.Lock,
            )
            RaahSaathiTextField(
                value = inviteCode,
                onValueChange = { inviteCode = it },
                label = "Invite code",
                placeholder = "Enter a code from the user",
            )
            PrimaryActionButton(
                label = "Try linking",
                onClick = { onTryLink(inviteCode.trim()) },
            )
            InfoCard(
                title = "Privacy",
                message = "No location or alerts are shared. Invite codes are not sent or stored.",
                icon = Icons.Filled.Info,
            )
            Column(modifier = Modifier.fillMaxWidth()) {
                Text(
                    "Linking is a preview only; no account or device is connected.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}
