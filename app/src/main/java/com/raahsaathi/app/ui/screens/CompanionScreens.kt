package com.raahsaathi.app.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.People
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Phone
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.raahsaathi.app.ui.components.EmptyStateCard
import com.raahsaathi.app.ui.components.GroupedCard
import com.raahsaathi.app.ui.components.GroupedDivider
import com.raahsaathi.app.ui.components.HonestNote
import com.raahsaathi.app.ui.components.IconTile
import com.raahsaathi.app.ui.components.InfoCard
import com.raahsaathi.app.ui.components.PrimaryActionButton
import com.raahsaathi.app.ui.components.RaahSaathiBackground
import com.raahsaathi.app.ui.components.RaahSaathiTextField
import com.raahsaathi.app.ui.components.ScreenHeader
import com.raahsaathi.app.ui.components.SettingToggleCard
import com.raahsaathi.app.ui.components.SettingsRow
import com.raahsaathi.app.ui.components.StatusPill
import com.raahsaathi.app.ui.theme.SuccessContainer
import com.raahsaathi.app.ui.theme.SuccessGreen
import com.raahsaathi.app.ui.viewmodel.AppUiState
import com.raahsaathi.app.ui.viewmodel.EmergencyContact

@Composable
fun CompanionDashboardScreen(
    state: AppUiState,
    onNavigate: (String) -> Unit,
) {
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
                        Icons.Filled.People,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(32.dp),
                    )
                }
            }
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(3.dp),
            ) {
                Text(
                    "Companion Mode",
                    style = MaterialTheme.typography.headlineSmall,
                    color = MaterialTheme.colorScheme.onBackground,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.semantics { heading() },
                )
                Text(
                    "Stay connected and informed",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                )
            }

            // Honest linked-person status: nobody is linked in this build.
            Surface(
                shape = RoundedCornerShape(24.dp),
                color = MaterialTheme.colorScheme.surface,
                shadowElevation = 1.dp,
                tonalElevation = 1.dp,
                modifier = Modifier
                    .fillMaxWidth()
                    .semantics {
                        contentDescription =
                            "No one linked yet. Link a device to get started. Caregiver authorisation is not configured."
                    },
            ) {
                Row(
                    modifier = Modifier.padding(16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    Surface(
                        shape = CircleShape,
                        color = MaterialTheme.colorScheme.primaryContainer,
                        modifier = Modifier.size(54.dp),
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Icon(
                                Icons.Filled.Person,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.size(28.dp),
                            )
                        }
                    }
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            "No one linked yet",
                            style = MaterialTheme.typography.titleMedium,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                        Text(
                            "Link a device to get started",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    StatusPill(
                        text = "Not linked",
                        dotColor = MaterialTheme.colorScheme.outline,
                        containerColor = MaterialTheme.colorScheme.surfaceVariant,
                        contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    CompanionTile(
                        icon = Icons.Filled.LocationOn,
                        title = "Live Location",
                        subtitle = "Not sharing",
                        modifier = Modifier.weight(1f),
                        onClick = { onNavigate("location-sharing") },
                    )
                    CompanionTile(
                        icon = Icons.Filled.Notifications,
                        title = "Alerts",
                        subtitle = "No alerts received",
                        iconContainer = MaterialTheme.colorScheme.errorContainer,
                        iconTint = MaterialTheme.colorScheme.error,
                        modifier = Modifier.weight(1f),
                        onClick = { onNavigate("emergency-alerts") },
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    CompanionTile(
                        icon = Icons.Filled.Phone,
                        title = "Contacts",
                        subtitle = "${state.emergencyContacts.size} emergency · this session",
                        modifier = Modifier.weight(1f),
                        onClick = { onNavigate("emergency-contacts") },
                    )
                    CompanionTile(
                        icon = Icons.Filled.Settings,
                        title = "Settings",
                        subtitle = "Companion preferences",
                        modifier = Modifier.weight(1f),
                        onClick = { onNavigate("companion-settings") },
                    )
                }
            }

            PrimaryActionButton(
                label = "Link with invite code",
                onClick = { onNavigate("companion-settings") },
            )
            HonestNote(
                "Invite-code linking is a preview only; no account or device is connected.",
            )

            GroupedCard {
                SettingsRow(
                    icon = Icons.Filled.Shield,
                    title = "Glasses status",
                    value = "Unavailable · no glasses linked",
                    enabled = false,
                )
                GroupedDivider()
                SettingsRow(
                    icon = Icons.Filled.Notifications,
                    title = "Emergency updates",
                    value = "No alerts received or sent",
                    enabled = false,
                )
                GroupedDivider()
                SettingsRow(
                    icon = Icons.Filled.Lock,
                    title = "Privacy and permissions",
                    supporting = "Review integration and permission limits",
                    onClick = { onNavigate("privacy-permissions") },
                )
            }
        }
    }
}

@Composable
private fun CompanionTile(
    icon: ImageVector,
    title: String,
    subtitle: String,
    modifier: Modifier = Modifier,
    iconContainer: Color = MaterialTheme.colorScheme.primaryContainer,
    iconTint: Color = MaterialTheme.colorScheme.primary,
    onClick: () -> Unit,
) {
    val shape = RoundedCornerShape(22.dp)
    Surface(
        modifier = modifier
            .heightIn(min = 114.dp)
            .clip(shape)
            .clickable { onClick() }
            .semantics(mergeDescendants = true) {
                contentDescription = "$title. $subtitle"
                role = Role.Button
            },
        shape = shape,
        color = MaterialTheme.colorScheme.surface,
        shadowElevation = 1.dp,
        tonalElevation = 1.dp,
    ) {
        Column(
            modifier = Modifier.padding(15.dp),
            verticalArrangement = Arrangement.spacedBy(7.dp),
        ) {
            IconTile(
                icon = icon,
                size = 42.dp,
                containerColor = iconContainer,
                contentColor = iconTint,
            )
            Text(
                title,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
                fontWeight = FontWeight.SemiBold,
            )
            Text(
                subtitle,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
fun EmergencyAlertsScreen(onBack: (() -> Unit)? = null) {
    RaahSaathiBackground {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 14.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            if (onBack != null) {
                ScreenHeader(
                    title = "",
                    onBack = onBack,
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            Surface(
                shape = CircleShape,
                color = MaterialTheme.colorScheme.surface,
                shadowElevation = 1.dp,
                modifier = Modifier.size(64.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(
                        Icons.Filled.Notifications,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(32.dp),
                    )
                }
            }
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Text(
                    "Emergency Alerts",
                    style = MaterialTheme.typography.headlineSmall,
                    color = MaterialTheme.colorScheme.onBackground,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.semantics { heading() },
                )
                Text(
                    "There is no connected alert service in this build.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                )
            }
            EmptyStateCard(
                title = "No alerts",
                message = "No emergency alerts have been received or sent. This screen does not monitor a device.",
                icon = Icons.Filled.Notifications,
            )
            InfoCard(
                title = "Alerts are not connected",
                message = "Emergency alerts will appear here only after a caregiver account and device are linked. Nothing is being monitored right now.",
                icon = Icons.Filled.Info,
            )
        }
    }
}

@Composable
fun LocationSharingScreen(
    consentGranted: Boolean,
    onConsentChange: (Boolean) -> Unit,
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
            ScreenHeader(title = "Location Sharing", onBack = onBack)

            Surface(
                shape = RoundedCornerShape(26.dp),
                color = MaterialTheme.colorScheme.surface,
                shadowElevation = 2.dp,
                tonalElevation = 1.dp,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(
                    modifier = Modifier.padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Surface(
                        shape = CircleShape,
                        color = MaterialTheme.colorScheme.primaryContainer,
                        modifier = Modifier.size(64.dp),
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Icon(
                                Icons.Filled.LocationOn,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.size(32.dp),
                            )
                        }
                    }
                    Text(
                        if (consentGranted) "Consent recorded for this session" else "Sharing is off",
                        style = MaterialTheme.typography.titleLarge,
                        color = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier.semantics { heading() },
                    )
                    Text(
                        "No location permission is requested, no coordinates are read, and no location is shared.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            SettingToggleCard(
                label = "I consent to location sharing when it is implemented",
                description = "Session-only preference. Nothing is collected today.",
                checked = consentGranted,
                onCheckedChange = onConsentChange,
                icon = Icons.Filled.LocationOn,
            )
            PrimaryActionButton(
                label = "Location sharing unavailable",
                onClick = {},
                enabled = false,
            )
            HonestNote(
                "Location sharing requires an integrated service and your explicit consent.",
            )
        }
    }
}

@Composable
fun EmergencyContactsScreen(
    contacts: List<EmergencyContact>,
    onAddContact: (String, String) -> Boolean,
    onBack: () -> Unit,
) {
    var name by remember { mutableStateOf("") }
    var number by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }

    RaahSaathiBackground {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            ScreenHeader(title = "Emergency Contacts", onBack = onBack)
            Text(
                "Contacts are kept only in memory for this session. No contact is called or notified automatically.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            RaahSaathiTextField(
                value = name,
                onValueChange = { name = it; error = null },
                label = "Contact name",
                placeholder = "Enter a name",
            )
            RaahSaathiTextField(
                value = number,
                onValueChange = { number = it; error = null },
                label = "Phone number",
                placeholder = "Enter a phone number",
                keyboardType = KeyboardType.Phone,
            )
            PrimaryActionButton(
                label = "Add contact for this session",
                onClick = {
                    if (onAddContact(name, number)) {
                        name = ""
                        number = ""
                        error = null
                    } else {
                        error = "Enter a name and a phone number with at least three characters."
                    }
                },
            )
            error?.let {
                Text(
                    it,
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Assertive },
                )
            }
            if (contacts.isEmpty()) {
                EmptyStateCard(
                    title = "No contacts added",
                    message = "Add a contact above. The list will be cleared when this app session ends.",
                    icon = Icons.Filled.Phone,
                )
            } else {
                contacts.forEach { contact ->
                    InfoCard(contact.name, contact.phoneNumber, icon = Icons.Filled.Person)
                }
            }
            HonestNote("Contacts are stored in memory only and are cleared when the app closes.")
        }
    }
}
