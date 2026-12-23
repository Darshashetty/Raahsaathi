package com.raahsaathi.app.ui.viewmodel

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CompanionSafetyTest {
    @Test
    fun locationSharingRequiresAnExplicitSessionConsentAndNeverStartsAutomatically() {
        val viewModel = AppViewModel()
        assertFalse(viewModel.state.value.locationConsentGranted)

        viewModel.setLocationConsent(true)
        assertTrue(viewModel.state.value.locationConsentGranted)

        viewModel.setLocationConsent(false)
        assertFalse(viewModel.state.value.locationConsentGranted)
    }

    @Test
    fun contactsRejectInvalidInputAndKeepValidContactsInSessionState() {
        val viewModel = AppViewModel()

        assertFalse(viewModel.addEmergencyContact(" ", "123"))
        assertTrue(viewModel.addEmergencyContact(" Caregiver ", "+91 12345 "))
        assertEquals(
            EmergencyContact("Caregiver", "+91 12345"),
            viewModel.state.value.emergencyContacts.single(),
        )
    }
}
