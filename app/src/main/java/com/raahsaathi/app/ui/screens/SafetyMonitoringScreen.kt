package com.raahsaathi.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Security
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Vibration
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.raahsaathi.app.ui.components.GroupedCard
import com.raahsaathi.app.ui.components.GroupedDivider
import com.raahsaathi.app.ui.components.InfoCard
import com.raahsaathi.app.ui.components.RaahSaathiBackground
import com.raahsaathi.app.ui.components.ScreenHeader
import com.raahsaathi.app.ui.components.SectionLabel
import com.raahsaathi.app.ui.components.SettingsRow
import com.raahsaathi.app.ui.components.StatusPill

@Composable
fun SafetyMonitoringScreen(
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
            ScreenHeader(title = "Safety Monitoring", onBack = onBack)

            Surface(
                shape = RoundedCornerShape(28.dp),
                color = MaterialTheme.colorScheme.surface,
                shadowElevation = 2.dp,
                tonalElevation = 1.dp,
                modifier = Modifier
                    .fillMaxWidth()
                    .semantics {
                        contentDescription =
                            "Monitoring paused. Camera and smart glasses are not connected. No live detection is active."
                    },
            ) {
                Column(
                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 24.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Surface(
                        shape = CircleShape,
                        color = MaterialTheme.colorScheme.primaryContainer,
                        modifier = Modifier.size(92.dp),
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Icon(
                                Icons.Filled.Security,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.size(44.dp),
                            )
                        }
                    }
                    Text(
                        "Monitoring paused",
                        style = MaterialTheme.typography.headlineSmall,
                        color = MaterialTheme.colorScheme.onSurface,
                        textAlign = TextAlign.Center,
                        modifier = Modifier.semantics { heading() },
                    )
                    StatusPill(
                        text = "Detection not active",
                        dotColor = MaterialTheme.colorScheme.outline,
                        containerColor = MaterialTheme.colorScheme.surfaceVariant,
                        contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Text(
                        "Camera and smart glasses are not connected, so hazards in your surroundings cannot be detected yet.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center,
                    )
                }
            }

            SectionLabel("STATUS")
            GroupedCard {
                SettingsRow(
                    icon = Icons.Filled.Visibility,
                    title = "Camera and glasses",
                    value = "Not connected",
                    enabled = false,
                )
                GroupedDivider()
                SettingsRow(
                    icon = Icons.Filled.Security,
                    title = "Live hazard detection",
                    value = "Unavailable in this build",
                    enabled = false,
                )
                GroupedDivider()
                SettingsRow(
                    icon = Icons.Filled.Settings,
                    title = "Alert settings",
                    supporting = "Audio alerts and vibration preferences",
                    onClick = onOpenSettings,
                )
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                InfoCard(
                    title = "No live detection",
                    message = "This screen does not watch your surroundings and will not alert you to obstacles.",
                    icon = Icons.Filled.Info,
                    modifier = Modifier.weight(1f),
                )
            }
            InfoCard(
                title = "Alert preferences",
                message = "Audio and vibration preferences can be adjusted in Settings. No sensor-driven alerts are active.",
                icon = Icons.Filled.Vibration,
            )
        }
    }
}
