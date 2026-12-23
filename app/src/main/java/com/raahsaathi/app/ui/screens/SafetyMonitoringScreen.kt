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
import com.raahsaathi.app.domain.alerting.AlertBurdenLevel
import com.raahsaathi.app.domain.alerting.SceneComplexityLevel
import com.raahsaathi.app.ui.components.SettingsRow
import com.raahsaathi.app.ui.components.StatusPill
import com.raahsaathi.app.ui.viewmodel.SafetyMonitoringState
import kotlin.math.roundToInt

@Composable
fun SafetyMonitoringScreen(
    state: SafetyMonitoringState,
    onOpenSettings: () -> Unit,
    onBack: () -> Unit,
) {
    val heroDescription = if (state.hasReceivedFrame) {
        "Monitoring active. Scene complexity is " +
            "${state.sceneComplexity.level.prettyLabel()} at " +
            "${state.sceneComplexity.score.percentage()}. " +
            "Estimated alert burden is ${state.alertBurden.level.prettyLabel()} at " +
            "${state.alertBurden.score.percentage()}. This is an estimate of alert load, " +
            "not a measurement of your mental state."
    } else {
        "Monitoring paused. Camera and smart glasses are not connected. No live detection is active."
    }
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
                        contentDescription = heroDescription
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
                        if (state.hasReceivedFrame) "Monitoring active" else "Monitoring paused",
                        style = MaterialTheme.typography.headlineSmall,
                        color = MaterialTheme.colorScheme.onSurface,
                        textAlign = TextAlign.Center,
                        modifier = Modifier.semantics { heading() },
                    )
                    StatusPill(
                        text = if (state.hasReceivedFrame) {
                            "External inputs active"
                        } else {
                            "Detection not active"
                        },
                        dotColor = if (state.hasReceivedFrame) {
                            MaterialTheme.colorScheme.primary
                        } else {
                            MaterialTheme.colorScheme.outline
                        },
                        containerColor = if (state.hasReceivedFrame) {
                            MaterialTheme.colorScheme.primaryContainer
                        } else {
                            MaterialTheme.colorScheme.surfaceVariant
                        },
                        contentColor = if (state.hasReceivedFrame) {
                            MaterialTheme.colorScheme.primary
                        } else {
                            MaterialTheme.colorScheme.onSurfaceVariant
                        },
                    )
                    Text(
                        if (state.hasReceivedFrame) {
                            "Hazard alerts are produced from detection, tracking and risk results supplied by the connected modules."
                        } else {
                            "Camera and smart glasses are not connected, so hazards in your surroundings cannot be detected yet."
                        },
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center,
                    )
                    if (state.hasReceivedFrame) {
                        Text(
                            "Scene complexity: ${state.sceneComplexity.level.prettyLabel()} (${state.sceneComplexity.score.percentage()})",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurface,
                            textAlign = TextAlign.Center,
                        )
                        Text(
                            "Estimated alert burden: ${state.alertBurden.level.prettyLabel()} (${state.alertBurden.score.percentage()}) · estimate only, not a measurement of your mental state",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            textAlign = TextAlign.Center,
                        )
                        if (state.deliveredAlertCount > 0) {
                            Text(
                                "Alerts delivered this session: ${state.deliveredAlertCount}",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                textAlign = TextAlign.Center,
                            )
                        }
                    }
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
                    value = if (state.hasReceivedFrame) "External inputs active" else "Not receiving inputs",
                    supporting = "Detection, tracking and risk results from connected modules",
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
                    title = if (state.hasReceivedFrame) "Inputs received" else "No live detection",
                    message = if (state.hasReceivedFrame) {
                        "Scene complexity and estimated alert burden are derived from detector, tracker and risk-engine outputs."
                    } else {
                        "This screen does not watch your surroundings and will not alert you to obstacles."
                    },
                    icon = Icons.Filled.Info,
                    modifier = Modifier.weight(1f),
                )
            }
            InfoCard(
                title = "Alert burden estimate",
                message = "Alert burden is an estimated alert load, not a measurement of your actual mental state. Critical HIGH-risk warnings are always delivered immediately.",
                icon = Icons.Filled.Vibration,
            )
        }
    }
}

private fun SceneComplexityLevel.prettyLabel(): String = when (this) {
    SceneComplexityLevel.CALM -> "calm"
    SceneComplexityLevel.MODERATE -> "moderate"
    SceneComplexityLevel.BUSY -> "busy"
}

private fun AlertBurdenLevel.prettyLabel(): String = when (this) {
    AlertBurdenLevel.LOW -> "low"
    AlertBurdenLevel.MODERATE -> "moderate"
    AlertBurdenLevel.HIGH -> "high"
}

private fun Double.percentage(): String =
    "${(coerceIn(0.0, 1.0) * 100).roundToInt()}%"
