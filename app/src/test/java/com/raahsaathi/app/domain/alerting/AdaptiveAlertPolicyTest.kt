package com.raahsaathi.app.domain.alerting

import com.raahsaathi.app.domain.contracts.RelativeDirection
import com.raahsaathi.app.domain.contracts.RiskClassification
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AdaptiveAlertPolicyTest {
    private val policy = AdaptiveAlertPolicy()

    @Test
    fun lowAndUnknownRiskStaySilent() {
        val low = policy.decide(
            trackId = "t1",
            objectClass = "vehicle",
            direction = RelativeDirection.AHEAD,
            riskClassification = RiskClassification.LOW,
            dangerScore = 10.0,
            burden = AlertBurdenEstimate(0.1, AlertBurdenLevel.LOW),
            preferences = AlertPreferences(),
        )
        val unknown = policy.decide(
            trackId = "t2",
            objectClass = "vehicle",
            direction = RelativeDirection.AHEAD,
            riskClassification = RiskClassification.UNKNOWN,
            dangerScore = null,
            burden = AlertBurdenEstimate(0.1, AlertBurdenLevel.LOW),
            preferences = AlertPreferences(),
        )

        assertNull(low)
        assertNull(unknown)
    }

    @Test
    fun highRiskIsCriticalImmediateVibrationAndShortSoundEvenWhenHighBurden() {
        val decision = policy.decide(
            trackId = "t1",
            objectClass = "Vehicle",
            direction = RelativeDirection.LEFT,
            riskClassification = RiskClassification.HIGH,
            dangerScore = 95.0,
            burden = AlertBurdenEstimate(0.95, AlertBurdenLevel.HIGH),
            preferences = AlertPreferences(audioEnabled = false, vibrationEnabled = false),
        )

        assertNotNull(decision)
        assertTrue(decision!!.immediate)
        assertTrue(decision.neverSuppress)
        assertTrue(decision.vibrate)
        assertTrue(decision.playShortSound)
        assertEquals(AlertPriority.CRITICAL, decision.priority)
    }

    @Test
    fun mediumRiskUsesFullSpeechAtLowBurden() {
        val decision = policy.decide(
            trackId = "t1",
            objectClass = "Auto",
            direction = RelativeDirection.RIGHT,
            riskClassification = RiskClassification.MEDIUM,
            dangerScore = 60.0,
            burden = AlertBurdenEstimate(0.2, AlertBurdenLevel.LOW),
            preferences = AlertPreferences(),
        )!!

        assertTrue(decision.speakFullSentence)
        assertEquals("Caution: auto on your right.", decision.spokenText)
        assertFalse(decision.vibrate)
        assertFalse(decision.playShortSound)
    }

    @Test
    fun mediumRiskUsesShortSpeechAtModerateBurden() {
        val decision = policy.decide(
            trackId = "t1",
            objectClass = "auto",
            direction = RelativeDirection.LEFT,
            riskClassification = RiskClassification.MEDIUM,
            dangerScore = 60.0,
            burden = AlertBurdenEstimate(0.55, AlertBurdenLevel.MODERATE),
            preferences = AlertPreferences(),
        )!!

        assertFalse(decision.speakFullSentence)
        assertEquals("Auto left", decision.spokenText)
        assertFalse(decision.vibrate)
    }

    @Test
    fun mediumRiskUsesShortSoundAndVibrationAtHighBurden() {
        val decision = policy.decide(
            trackId = "t1",
            objectClass = "auto",
            direction = RelativeDirection.AHEAD,
            riskClassification = RiskClassification.MEDIUM,
            dangerScore = 60.0,
            burden = AlertBurdenEstimate(0.85, AlertBurdenLevel.HIGH),
            preferences = AlertPreferences(),
        )!!

        assertNull(decision.spokenText)
        assertFalse(decision.speakFullSentence)
        assertTrue(decision.playShortSound)
        assertTrue(decision.vibrate)
    }

    @Test
    fun audioDisabledFallsBackToVibrationForRoutineAlerts() {
        val decision = policy.decide(
            trackId = "t1",
            objectClass = "person",
            direction = RelativeDirection.AHEAD,
            riskClassification = RiskClassification.MEDIUM,
            dangerScore = 60.0,
            burden = AlertBurdenEstimate(0.2, AlertBurdenLevel.LOW),
            preferences = AlertPreferences(audioEnabled = false, vibrationEnabled = true),
        )!!

        assertNull(decision.spokenText)
        assertFalse(decision.speakFullSentence)
        assertFalse(decision.playShortSound)
        assertTrue(decision.vibrate)
    }

    @Test
    fun bothAudioAndVibrationDisabledSuppressesRoutineAlerts() {
        val preferences = AlertPreferences(audioEnabled = false, vibrationEnabled = false)
        AlertBurdenLevel.entries.forEach { burdenLevel ->
            val decision = policy.decide(
                trackId = "t1",
                objectClass = "person",
                direction = RelativeDirection.AHEAD,
                riskClassification = RiskClassification.MEDIUM,
                dangerScore = 60.0,
                burden = AlertBurdenEstimate(0.5, burdenLevel),
                preferences = preferences,
            )
            assertNull(decision)
        }
    }

    @Test
    fun highBurdenUsesOnlyVibrationWhenAudioIsDisabled() {
        val decision = policy.decide(
            trackId = "t1",
            objectClass = "vehicle",
            direction = RelativeDirection.AHEAD,
            riskClassification = RiskClassification.MEDIUM,
            dangerScore = 60.0,
            burden = AlertBurdenEstimate(0.85, AlertBurdenLevel.HIGH),
            preferences = AlertPreferences(audioEnabled = false, vibrationEnabled = true),
        )!!

        assertFalse(decision.playShortSound)
        assertTrue(decision.vibrate)
    }

    @Test
    fun spokenAlertWordingNeverSaysItIsSafeToCross() {
        RelativeDirection.entries.forEach { direction ->
            val decision = policy.decide(
                trackId = "t1",
                objectClass = "vehicle",
                direction = direction,
                riskClassification = RiskClassification.MEDIUM,
                dangerScore = 60.0,
                burden = AlertBurdenEstimate(0.2, AlertBurdenLevel.LOW),
                preferences = AlertPreferences(),
            )
            val text = decision?.spokenText.orEmpty().lowercase()
            assertFalse(text.contains("safe"))
            assertFalse(text.contains("clear to cross"))
        }
    }
}
