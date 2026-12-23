package com.raahsaathi.app.ui.screens

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DocumentScanner
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Security
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.raahsaathi.app.ui.components.AudioBars
import com.raahsaathi.app.ui.components.PulsingOrb
import com.raahsaathi.app.ui.components.RaahSaathiBackground
import com.raahsaathi.app.ui.components.StatusPill
import com.raahsaathi.app.ui.theme.SuccessGreen
import com.raahsaathi.app.ui.viewmodel.AppUiState

@Composable
fun AccessibleHomeScreen(
    state: AppUiState,
    onNavigate: (String) -> Unit,
    onOpenModes: () -> Unit,
    onOpenAlerts: () -> Unit,
) {
    val connected = rememberInternetConnected()
    val haptics = LocalHapticFeedback.current
    RaahSaathiBackground {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Surface(
                    shape = CircleShape,
                    color = MaterialTheme.colorScheme.surface,
                    shadowElevation = 1.dp,
                    modifier = Modifier.size(48.dp),
                ) {
                    IconButton(
                        onClick = onOpenModes,
                        modifier = Modifier.semantics {
                            contentDescription = "Open modes menu"
                        },
                    ) {
                        Icon(
                            Icons.Filled.Menu,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.onSurface,
                        )
                    }
                }
                Spacer(Modifier.weight(1f))
                StatusPill(
                    text = if (connected) "Online" else "Offline",
                    dotColor = if (connected) SuccessGreen else MaterialTheme.colorScheme.outline,
                    modifier = Modifier.semantics {
                        contentDescription = if (connected) {
                            "Internet connection available"
                        } else {
                            "Offline. No validated internet connection"
                        }
                    },
                )
                Surface(
                    shape = CircleShape,
                    color = MaterialTheme.colorScheme.surface,
                    shadowElevation = 1.dp,
                    modifier = Modifier.size(48.dp),
                ) {
                    IconButton(
                        onClick = onOpenAlerts,
                        modifier = Modifier.semantics {
                            contentDescription = "Emergency alerts. No alerts received"
                        },
                    ) {
                        Icon(
                            Icons.Filled.Notifications,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.onSurface,
                        )
                    }
                }
            }

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 2.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                Text(
                    "Hello",
                    style = MaterialTheme.typography.headlineMedium,
                    color = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.semantics { heading() },
                )
                Text(
                    "How can I help you today?",
                    style = MaterialTheme.typography.bodyLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 2.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.Center,
                ) {
                    AudioBars(
                        modifier = Modifier
                            .width(56.dp)
                            .height(40.dp),
                        color = MaterialTheme.colorScheme.primary.copy(alpha = 0.45f),
                        animated = true,
                    )
                    PulsingOrb(
                        icon = Icons.Filled.Mic,
                        size = 100.dp,
                        onClick = {
                            haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                            onNavigate("voice-assistant")
                        },
                        contentDescription =
                            "Start voice assistant. Say a command in ${state.language.label}",
                    )
                    AudioBars(
                        modifier = Modifier
                            .width(56.dp)
                            .height(40.dp),
                        color = MaterialTheme.colorScheme.primary.copy(alpha = 0.45f),
                        animated = true,
                    )
                }
                Text(
                    "Tap to speak",
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Text(
                    "Ask what is in front of you, or say “Read this text”.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                )
            }

            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    QuickTile(
                        icon = Icons.Filled.Visibility,
                        title = "Smart Glasses",
                        subtitle = "Not connected",
                        modifier = Modifier.weight(1f),
                        onClick = { onNavigate("smart-glasses") },
                    )
                    QuickTile(
                        icon = Icons.Filled.Security,
                        title = "Safety Monitor",
                        subtitle = "Paused",
                        modifier = Modifier.weight(1f),
                        onClick = { onNavigate("safety-monitoring") },
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    QuickTile(
                        icon = Icons.Filled.DocumentScanner,
                        title = "OCR Read Text",
                        subtitle = "Choose an image",
                        modifier = Modifier.weight(1f),
                        onClick = { onNavigate("ocr") },
                    )
                    QuickTile(
                        icon = null,
                        title = "SOS Emergency",
                        subtitle = "Open phone dialer",
                        sosStyle = true,
                        modifier = Modifier.weight(1f),
                        onClick = { onNavigate("emergency-sos") },
                    )
                }
            }

            Text(
                "Replies are mock text · glasses, live detection and online services are not connected",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 2.dp, bottom = 8.dp),
            )
        }
    }
}

@Composable
private fun QuickTile(
    icon: ImageVector?,
    title: String,
    subtitle: String,
    modifier: Modifier = Modifier,
    sosStyle: Boolean = false,
    onClick: () -> Unit,
) {
    Surface(
        modifier = modifier
            .heightIn(min = 114.dp)
            .clip(RoundedCornerShape(22.dp))
            .clickable { onClick() }
            .semantics(mergeDescendants = true) {
                contentDescription = "$title. $subtitle"
                role = Role.Button
            },
        shape = RoundedCornerShape(22.dp),
        color = MaterialTheme.colorScheme.surface,
        shadowElevation = 1.dp,
        tonalElevation = 1.dp,
    ) {
        Column(
            modifier = Modifier.padding(15.dp),
            verticalArrangement = Arrangement.spacedBy(7.dp),
        ) {
            if (sosStyle) {
                Box(
                    Modifier
                        .size(44.dp)
                        .clip(CircleShape)
                        .background(MaterialTheme.colorScheme.errorContainer),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        "SOS",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.error,
                        fontWeight = FontWeight.Bold,
                    )
                }
            } else if (icon != null) {
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = MaterialTheme.colorScheme.primaryContainer,
                    modifier = Modifier.size(44.dp),
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(
                            icon,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.primary,
                            modifier = Modifier.size(24.dp),
                        )
                    }
                }
            }
            Text(
                title,
                style = MaterialTheme.typography.titleSmall,
                color = if (sosStyle) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface,
            )
            Text(
                subtitle,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

private fun ConnectivityManager.hasValidatedInternet(): Boolean =
    activeNetwork?.let { network ->
        getNetworkCapabilities(network)?.hasCapability(
            NetworkCapabilities.NET_CAPABILITY_VALIDATED,
        ) == true
    } ?: false

@Composable
private fun rememberInternetConnected(): Boolean {
    val context = LocalContext.current
    val manager = remember(context) {
        context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
    }
    var connected by remember(manager) {
        mutableStateOf(manager.hasValidatedInternet())
    }
    DisposableEffect(manager) {
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                connected = manager.getNetworkCapabilities(network)?.hasCapability(
                    NetworkCapabilities.NET_CAPABILITY_VALIDATED,
                ) == true
            }

            override fun onCapabilitiesChanged(
                network: Network,
                capabilities: NetworkCapabilities,
            ) {
                connected = capabilities.hasCapability(
                    NetworkCapabilities.NET_CAPABILITY_VALIDATED,
                )
            }

            override fun onLost(network: Network) {
                connected = manager.hasValidatedInternet()
            }
        }
        manager.registerDefaultNetworkCallback(callback)
        onDispose { manager.unregisterNetworkCallback(callback) }
    }
    return connected
}
