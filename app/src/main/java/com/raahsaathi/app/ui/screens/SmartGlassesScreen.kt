package com.raahsaathi.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.BluetoothDisabled
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.raahsaathi.app.ui.components.GlassesIllustration
import com.raahsaathi.app.ui.components.GroupedCard
import com.raahsaathi.app.ui.components.GroupedDivider
import com.raahsaathi.app.ui.components.HonestNote
import com.raahsaathi.app.ui.components.RaahSaathiBackground
import com.raahsaathi.app.ui.components.ScreenHeader
import com.raahsaathi.app.ui.components.SectionLabel
import com.raahsaathi.app.ui.components.SelectableOptionCard
import com.raahsaathi.app.ui.components.SettingsRow
import com.raahsaathi.app.ui.components.StatusPill
import com.raahsaathi.app.ui.viewmodel.AppUiState
import com.raahsaathi.app.ui.viewmodel.CameraSource

@Composable
fun SmartGlassesScreen(
    state: AppUiState,
    onSelectSource: (CameraSource) -> Unit,
    onOpenSettings: () -> Unit,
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
            ScreenHeader(
                title = "Smart Glasses",
                onBack = onBack,
                actions = {
                    IconButton(
                        onClick = onOpenSettings,
                        modifier = Modifier.semantics {
                            contentDescription = "Open settings"
                        },
                    ) {
                        Icon(
                            Icons.Filled.Settings,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.onBackground,
                        )
                    }
                },
            )

            GlassesIllustration(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(150.dp)
                    .padding(horizontal = 24.dp, vertical = 8.dp),
            )

            // Honest connection status — no fake Bluetooth or battery state.
            Surface(
                shape = RoundedCornerShape(22.dp),
                color = MaterialTheme.colorScheme.surface,
                shadowElevation = 1.dp,
                tonalElevation = 1.dp,
                modifier = Modifier
                    .fillMaxWidth()
                    .semantics {
                        contentDescription =
                            "Smart glasses not connected. Bluetooth discovery and battery reading are not integrated."
                    },
            ) {
                Row(
                    modifier = Modifier.padding(16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    Surface(
                        shape = CircleShape,
                        color = MaterialTheme.colorScheme.surfaceVariant,
                        modifier = Modifier.size(48.dp),
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Icon(
                                Icons.Filled.BluetoothDisabled,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.size(24.dp),
                            )
                        }
                    }
                    Column(
                        modifier = Modifier.weight(1f),
                        verticalArrangement = Arrangement.spacedBy(3.dp),
                    ) {
                        Text(
                            "Not connected",
                            style = MaterialTheme.typography.titleMedium,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                        Text(
                            "Bluetooth discovery and battery reading are not integrated in this build.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    StatusPill(
                        text = "Offline",
                        dotColor = MaterialTheme.colorScheme.outline,
                        containerColor = MaterialTheme.colorScheme.surfaceVariant,
                        contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            GroupedCard {
                SettingsRow(
                    icon = Icons.Filled.Visibility,
                    title = "Live Feed",
                    value = "Unavailable · glasses not connected",
                    enabled = false,
                )
                GroupedDivider()
                SettingsRow(
                    icon = Icons.Filled.Settings,
                    title = "Settings",
                    supporting = "Camera source and preferences",
                    onClick = onOpenSettings,
                )
                GroupedDivider()
                SettingsRow(
                    icon = Icons.Filled.BluetoothDisabled,
                    title = "Bluetooth connection",
                    value = "Not available in this build",
                    enabled = false,
                )
            }

            SectionLabel("CAMERA SOURCE")
            CameraSource.entries.forEach { source ->
                SelectableOptionCard(
                    label = source.label,
                    sublabel = if (state.cameraSource == source) {
                        "Selected for this session"
                    } else {
                        "Session preference only"
                    },
                    selected = state.cameraSource == source,
                    onClick = { onSelectSource(source) },
                )
            }

            HonestNote(
                "Camera capture, live feed and object detection are not active. Your selection is a session-only preference.",
            )

            Surface(
                shape = RoundedCornerShape(20.dp),
                color = MaterialTheme.colorScheme.primaryContainer,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(
                    "Keep glasses properly aligned for best results once a device is connected.",
                    modifier = Modifier.padding(16.dp),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onPrimaryContainer,
                    textAlign = TextAlign.Center,
                )
            }
            Spacer(Modifier.height(4.dp))
        }
    }
}
