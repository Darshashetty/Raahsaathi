package com.raahsaathi.app.navigation

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class AppDestinationTest {
    @Test
    fun everyScreenHasAnUniqueRouteAndInvalidRoutesReturnToWelcome() {
        val routes = AppDestination.entries.map { it.route }

        assertEquals(routes.size, routes.toSet().size)
        assertEquals(AppDestination.Welcome, AppDestination.fromRoute(null))
        assertEquals(AppDestination.Welcome, AppDestination.fromRoute("missing"))
    }

    @Test
    fun accessibleAndCaregiverDestinationsStayInTheirOwnNavigationSections() {
        assertTrue(AppDestination.AccessibleHome.isAccessibleDestination)
        assertTrue(AppDestination.SafetyMonitoring.isAccessibleDestination)
        assertFalse(AppDestination.LanguageSelection.isAccessibleDestination)
        assertNotEquals(
            AppDestination.CompanionDashboard,
            AppDestination.CompanionDashboard.bottomBarDestination,
        )
        assertEquals(
            AppDestination.VoiceAssistant,
            AppDestination.Processing.bottomBarDestination,
        )
        assertEquals(
            AppDestination.EmergencyAlerts,
            AppDestination.EmergencyAlerts.companionBottomBarDestination,
        )
        assertEquals(
            AppDestination.CompanionSettings,
            AppDestination.EmergencyContacts.companionBottomBarDestination,
        )
        assertFalse(AppDestination.Login.isAccessibleDestination)
        assertFalse(AppDestination.CreateAccount.isCompanionDestination)
    }

    @Test
    fun accountFormsHaveUniqueNavigableRoutes() {
        assertEquals(AppDestination.Login, AppDestination.fromRoute("login"))
        assertEquals(AppDestination.CreateAccount, AppDestination.fromRoute("create-account"))
    }
}
