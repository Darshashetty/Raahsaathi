package com.raahsaathi.app.navigation

enum class AppDestination(
    val route: String,
    val title: String,
) {
    Welcome("welcome", "RaahSaathi"),
    ModeSelection("mode-selection", "Choose a mode"),
    Login("login", "Log in"),
    CreateAccount("create-account", "Create an account"),
    AccessibleHome("accessible-home", "RaahSaathi"),
    VoiceAssistant("voice-assistant", "Voice assistant"),
    Listening("voice-listening", "Listening"),
    Processing("voice-processing", "Processing"),
    Speaking("voice-speaking", "Speaking"),
    SmartGlasses("smart-glasses", "Smart glasses"),
    SafetyMonitoring("safety-monitoring", "Safety monitoring"),
    Ocr("ocr", "Read text"),
    EmergencySos("emergency-sos", "Emergency SOS"),
    LanguageSelection("language-selection", "Choose a language"),
    AccessibleSettings("accessible-settings", "Settings"),
    CompanionDashboard("companion-dashboard", "Companion mode"),
    EmergencyAlerts("emergency-alerts", "Emergency alerts"),
    LocationSharing("location-sharing", "Location sharing"),
    EmergencyContacts("emergency-contacts", "Emergency contacts"),
    PrivacyPermissions("privacy-permissions", "Privacy and permissions"),
    CompanionSettings("companion-settings", "Companion settings");

    val isAccessibleDestination: Boolean
        get() = this in setOf(
            AccessibleHome,
            VoiceAssistant,
            Listening,
            Processing,
            Speaking,
            SmartGlasses,
            SafetyMonitoring,
            Ocr,
            EmergencySos,
            AccessibleSettings,
        )

    val isCompanionDestination: Boolean
        get() = this in setOf(
            CompanionDashboard,
            EmergencyAlerts,
            LocationSharing,
            EmergencyContacts,
            PrivacyPermissions,
            CompanionSettings,
        )

    val bottomBarDestination: AppDestination
        get() = when (this) {
            VoiceAssistant, Listening, Processing, Speaking -> VoiceAssistant
            AccessibleSettings -> AccessibleSettings
            else -> AccessibleHome
        }

    val showsAccessibleBottomBar: Boolean
        get() = this in setOf(AccessibleHome, AccessibleSettings)

    val showsCompanionBottomBar: Boolean
        get() = this in setOf(CompanionDashboard, EmergencyAlerts, CompanionSettings)

    val companionBottomBarDestination: AppDestination
        get() = when (this) {
            EmergencyAlerts -> EmergencyAlerts
            CompanionSettings, EmergencyContacts, LocationSharing, PrivacyPermissions ->
                CompanionSettings
            else -> CompanionDashboard
        }

    companion object {
        fun fromRoute(route: String?): AppDestination =
            entries.firstOrNull { it.route == route } ?: Welcome
    }
}
