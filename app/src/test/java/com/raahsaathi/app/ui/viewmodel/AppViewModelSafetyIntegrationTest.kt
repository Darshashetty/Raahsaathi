package com.raahsaathi.app.ui.viewmodel

import com.raahsaathi.app.domain.alerting.AlertBurdenLevel
import com.raahsaathi.app.domain.alerting.AlertCoordinator
import com.raahsaathi.app.domain.alerting.AlertPriority
import com.raahsaathi.app.domain.alerting.SceneComplexityLevel
import com.raahsaathi.app.domain.contracts.DetectionResult
import com.raahsaathi.app.domain.contracts.ProximityBand
import com.raahsaathi.app.domain.contracts.RelativeDirection
import com.raahsaathi.app.domain.contracts.RiskClassification
import com.raahsaathi.app.domain.contracts.RiskResult
import com.raahsaathi.app.domain.contracts.TrackResult
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AppViewModelSafetyIntegrationTest {
    private fun track(
        id: String = "t1",
        objectClass: String = "vehicle",
        proximity: ProximityBand = ProximityBand.NEAR,
    ) = TrackResult(
        trackId = id,
        objectClass = objectClass,
        direction = RelativeDirection.AHEAD,
        proximity = proximity,
    )

    private fun risk(
        id: String = "t1",
        classification: RiskClassification = RiskClassification.HIGH,
    ) = RiskResult(
        trackId = id,
        riskClassification = classification,
        dangerScore = if (classification == RiskClassification.HIGH) 95.0 else 55.0,
    )

    @Test
    fun processingAValidFrameUpdatesMonitoringStateAndLastAlert() {
        val viewModel = AppViewModel(alertCoordinator = AlertCoordinator(clock = { 1_000L }))

        val plan = viewModel.processSafetyFrame(
            detections = listOf(DetectionResult(objectClass = "vehicle", confidence = 0.9)),
            tracks = listOf(track()),
            risks = listOf(risk()),
        )

        val safety = viewModel.state.value.safetyMonitoring
        assertTrue(safety.hasReceivedFrame)
        assertEquals(1, safety.deliveredAlertCount)
        assertNotNull(safety.lastDeliveredAlert)
        assertEquals(plan.sceneComplexity, safety.sceneComplexity)
        assertEquals(plan.alertBurden, safety.alertBurden)
        assertEquals(AlertPriority.CRITICAL, safety.lastDeliveredAlert!!.priority)
    }

    @Test
    fun duplicateRoutineAlertsAreSuppressedInAppState() {
        var now = 1_000L
        val viewModel = AppViewModel(alertCoordinator = AlertCoordinator(clock = { now }))
        val tracks = listOf(track())
        val risks = listOf(risk(classification = RiskClassification.MEDIUM))

        val first = viewModel.processSafetyFrame(emptyList(), tracks, risks)
        now += 500
        val second = viewModel.processSafetyFrame(emptyList(), tracks, risks)

        assertEquals(1, first.delivered.size)
        assertTrue(second.delivered.isEmpty())
        assertEquals(1, viewModel.state.value.safetyMonitoring.deliveredAlertCount)
        assertTrue(second.decisions.single().suppressed)
    }

    @Test
    fun criticalAlertsIgnoreDisabledPreferencesAndStillUpdateState() {
        val viewModel = AppViewModel(alertCoordinator = AlertCoordinator(clock = { 1_000L }))
        viewModel.setAudioAlertsEnabled(false)
        viewModel.setVibrationEnabled(false)

        val plan = viewModel.processSafetyFrame(
            detections = emptyList(),
            tracks = listOf(track()),
            risks = listOf(risk()),
        )

        val alert = plan.delivered.single()
        assertTrue(alert.immediate)
        assertTrue(alert.vibrate)
        assertTrue(alert.playShortSound)
        assertEquals(AlertPriority.CRITICAL, alert.priority)
        assertEquals(1, viewModel.state.value.safetyMonitoring.deliveredAlertCount)
    }

    @Test
    fun sceneComplexityAndBurdenAreExposedWhenInputsArrive() {
        val viewModel = AppViewModel(alertCoordinator = AlertCoordinator(clock = { 1_000L }))
        val tracks = listOf(
            track("t1", "vehicle", ProximityBand.NEAR),
            track("t2", "person", ProximityBand.NEAR),
            track("t3", "auto-rickshaw", ProximityBand.NEAR),
            track("t4", "animal", ProximityBand.NEAR),
        )

        viewModel.processSafetyFrame(
            detections = emptyList(),
            tracks = tracks,
            risks = listOf(risk("t1", RiskClassification.MEDIUM)),
            environment = com.raahsaathi.app.domain.contracts.EnvironmentSignals(
                ambientNoise = 0.8,
                motionHesitation = 0.7,
            ),
        )

        val safety = viewModel.state.value.safetyMonitoring
        assertTrue(safety.sceneComplexity.score > 0.0)
        assertTrue(safety.sceneComplexity.score <= 1.0)
        assertTrue(safety.alertBurden.score > 0.0)
        assertTrue(safety.hasReceivedFrame)
        assertEquals(SceneComplexityLevel.BUSY, safety.sceneComplexity.level)
        assertTrue(safety.alertBurden.level != AlertBurdenLevel.LOW)
    }

    @Test
    fun resetClearsMonitoringStateAndSuppressionHistory() {
        var now = 1_000L
        val viewModel = AppViewModel(alertCoordinator = AlertCoordinator(clock = { now }))
        val tracks = listOf(track())
        val risks = listOf(risk(classification = RiskClassification.MEDIUM))

        viewModel.processSafetyFrame(emptyList(), tracks, risks)
        viewModel.resetSafetyMonitoring()
        assertFalse(viewModel.state.value.safetyMonitoring.hasReceivedFrame)
        assertEquals(0, viewModel.state.value.safetyMonitoring.deliveredAlertCount)
        val afterReset = viewModel.processSafetyFrame(emptyList(), tracks, risks)

        assertTrue(viewModel.state.value.safetyMonitoring.hasReceivedFrame)
        assertEquals(1, afterReset.delivered.size)
    }
}
