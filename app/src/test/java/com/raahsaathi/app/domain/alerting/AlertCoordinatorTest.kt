package com.raahsaathi.app.domain.alerting

import com.raahsaathi.app.domain.contracts.DetectionResult
import com.raahsaathi.app.domain.contracts.EnvironmentSignals
import com.raahsaathi.app.domain.contracts.ProximityBand
import com.raahsaathi.app.domain.contracts.RelativeDirection
import com.raahsaathi.app.domain.contracts.RiskClassification
import com.raahsaathi.app.domain.contracts.RiskResult
import com.raahsaathi.app.domain.contracts.TrackResult
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AlertCoordinatorTest {
    private fun track(
        id: String,
        objectClass: String = "vehicle",
        proximity: ProximityBand = ProximityBand.NEAR,
        direction: RelativeDirection = RelativeDirection.AHEAD,
    ) = TrackResult(
        trackId = id,
        objectClass = objectClass,
        direction = direction,
        proximity = proximity,
    )

    private fun risk(
        id: String,
        classification: RiskClassification,
        score: Double? = 80.0,
    ) = RiskResult(
        trackId = id,
        riskClassification = classification,
        dangerScore = score,
    )

    @Test
    fun highRiskProducesImmediateVibrationAndShortSoundEvenAtHighBurden() {
        val now = 1_000L
        val coordinator = AlertCoordinator(clock = { now })

        val plan = coordinator.evaluateFrame(
            detections = listOf(DetectionResult(objectClass = "vehicle", confidence = 0.9)),
            tracks = listOf(track("t1")),
            risks = listOf(risk("t1", RiskClassification.HIGH, 95.0)),
            environment = EnvironmentSignals(ambientNoise = 1.0, motionHesitation = 1.0),
            preferences = AlertPreferences(audioEnabled = false, vibrationEnabled = false),
        )

        val alert = plan.primary
        assertNotNull(alert)
        assertTrue(alert!!.immediate)
        assertTrue(alert.vibrate)
        assertTrue(alert.playShortSound)
        assertEquals(AlertPriority.CRITICAL, alert.priority)
        assertTrue(plan.hasCritical)
        assertFalse(alert.suppressed)
    }

    @Test
    fun criticalAlertsAreNeverSuppressedByDuplicatesOrLoad() {
        var now = 1_000L
        val coordinator = AlertCoordinator(clock = { now })
        val tracks = listOf(track("t1"))
        val risks = listOf(risk("t1", RiskClassification.HIGH, 90.0))

        val first = coordinator.evaluateFrame(emptyList(), tracks, risks)
        now += 100
        val second = coordinator.evaluateFrame(emptyList(), tracks, risks)

        assertTrue(first.delivered.single().immediate)
        assertTrue(second.delivered.single().immediate)
        assertTrue(second.decisions.none { it.suppressed })
    }

    @Test
    fun lowAndUnknownRiskDoNotGenerateAlerts() {
        val coordinator = AlertCoordinator(clock = { 1_000L })
        val plan = coordinator.evaluateFrame(
            detections = emptyList(),
            tracks = listOf(track("t1", objectClass = "pole")),
            risks = listOf(
                risk("t1", RiskClassification.LOW, 10.0),
                risk("t2", RiskClassification.UNKNOWN, null),
            ),
        )

        assertTrue(plan.decisions.isEmpty())
        assertTrue(plan.delivered.isEmpty())
        assertNull(plan.primary)
    }

    @Test
    fun duplicateMediumRiskAlertIsSuppressedWithinWindowAndAllowedAfterWindow() {
        var now = 1_000L
        val coordinator = AlertCoordinator(
            duplicateWindowMs = 5_000L,
            clock = { now },
        )
        val tracks = listOf(track("t1"))
        val risks = listOf(risk("t1", RiskClassification.MEDIUM, 60.0))

        val first = coordinator.evaluateFrame(emptyList(), tracks, risks)
        val firstAlert = first.delivered.single()
        assertTrue(firstAlert.speakFullSentence)

        now += 1_000
        val second = coordinator.evaluateFrame(emptyList(), tracks, risks)
        val suppressed = second.decisions.single()
        assertTrue(suppressed.suppressed)
        assertEquals(SuppressionReason.DUPLICATE, suppressed.suppressionReason)
        assertTrue(second.delivered.isEmpty())

        now += 5_000
        val third = coordinator.evaluateFrame(emptyList(), tracks, risks)
        assertEquals(1, third.delivered.size)
        assertFalse(third.delivered.single().suppressed)
    }

    @Test
    fun riskEscalationFromMediumToHighBypassesDuplicateWindow() {
        var now = 1_000L
        val coordinator = AlertCoordinator(clock = { now })
        val tracks = listOf(track("t1"))

        val medium = coordinator.evaluateFrame(
            emptyList(),
            tracks,
            listOf(risk("t1", RiskClassification.MEDIUM, 60.0)),
        )
        assertTrue(medium.delivered.single().speakFullSentence)

        now += 500
        val high = coordinator.evaluateFrame(
            emptyList(),
            tracks,
            listOf(risk("t1", RiskClassification.HIGH, 95.0)),
        )
        val critical = high.delivered.single()
        assertEquals(AlertPriority.CRITICAL, critical.priority)
        assertTrue(critical.immediate)
        assertFalse(critical.suppressed)
    }

    @Test
    fun riskEscalationFromLowToMediumProducesRoutineAlert() {
        var now = 1_000L
        val coordinator = AlertCoordinator(clock = { now })
        val tracks = listOf(track("t1"))

        val low = coordinator.evaluateFrame(
            emptyList(),
            tracks,
            listOf(risk("t1", RiskClassification.LOW, 30.0)),
        )
        assertTrue(low.delivered.isEmpty())

        now += 500
        val medium = coordinator.evaluateFrame(
            emptyList(),
            tracks,
            listOf(risk("t1", RiskClassification.MEDIUM, 60.0)),
        )
        assertEquals(1, medium.delivered.size)
        assertEquals(AlertPriority.ROUTINE, medium.delivered.single().priority)
    }

    @Test
    fun criticalAlertTakesPriorityAndSuppressesRoutineAlertInSameFrame() {
        val now = 1_000L
        val coordinator = AlertCoordinator(clock = { now })
        val tracks = listOf(
            track("t1", objectClass = "auto", proximity = ProximityBand.NEAR),
            track("t2", objectClass = "vehicle", proximity = ProximityBand.NEAR),
        )
        val plan = coordinator.evaluateFrame(
            emptyList(),
            tracks,
            listOf(
                risk("t1", RiskClassification.MEDIUM, 65.0),
                risk("t2", RiskClassification.HIGH, 92.0),
            ),
        )

        assertEquals(listOf("t2"), plan.delivered.map { it.trackId })
        val routine = plan.decisions.first { it.trackId == "t1" }
        assertTrue(routine.suppressed)
        assertEquals(SuppressionReason.LOWER_PRIORITY, routine.suppressionReason)
        assertTrue(plan.primary!!.immediate)
    }

    @Test
    fun onlyHighestPriorityRoutineAlertIsDeliveredPerFrame() {
        val now = 1_000L
        val coordinator = AlertCoordinator(clock = { now })
        val tracks = listOf(
            track("far", objectClass = "person", proximity = ProximityBand.FAR),
            track("near", objectClass = "vehicle", proximity = ProximityBand.NEAR),
        )
        val plan = coordinator.evaluateFrame(
            emptyList(),
            tracks,
            listOf(
                risk("far", RiskClassification.MEDIUM, 50.0),
                risk("near", RiskClassification.MEDIUM, 80.0),
            ),
        )

        assertEquals("near", plan.delivered.single().trackId)
        val suppressed = plan.decisions.first { it.trackId == "far" }
        assertTrue(suppressed.suppressed)
        assertEquals(SuppressionReason.LOWER_PRIORITY, suppressed.suppressionReason)
    }

    @Test
    fun duplicateHighPriorityRoutineDoesNotBlockNextUniqueRoutineAlert() {
        var now = 1_000L
        val coordinator = AlertCoordinator(clock = { now })
        val tracks = listOf(
            track("t1", objectClass = "vehicle"),
            track("t2", objectClass = "person"),
        )

        coordinator.evaluateFrame(emptyList(), tracks, listOf(risk("t1", RiskClassification.MEDIUM, 80.0)))
        now += 500
        val plan = coordinator.evaluateFrame(
            emptyList(),
            tracks,
            listOf(
                risk("t1", RiskClassification.MEDIUM, 80.0),
                risk("t2", RiskClassification.MEDIUM, 50.0),
            ),
        )

        assertEquals("t2", plan.delivered.single().trackId)
        val duplicate = plan.decisions.first { it.trackId == "t1" }
        assertEquals(SuppressionReason.DUPLICATE, duplicate.suppressionReason)
        assertTrue(duplicate.suppressed)
    }

    @Test
    fun recentDeliveredAlertsRaiseAlertBurdenAndShortenSpeech() {
        val now = 1_000L
        val coordinator = AlertCoordinator(clock = { now })
        val tracks = listOf(
            track("t1", objectClass = "vehicle"),
            track("t2", objectClass = "person"),
            track("t3", objectClass = "auto"),
            track("t4", objectClass = "two-wheeler"),
            track("t5", objectClass = "bus"),
        )

        coordinator.evaluateFrame(emptyList(), tracks, listOf(risk("t1", RiskClassification.MEDIUM, 55.0)))
        coordinator.evaluateFrame(emptyList(), tracks, listOf(risk("t2", RiskClassification.MEDIUM, 55.0)))
        coordinator.evaluateFrame(emptyList(), tracks, listOf(risk("t3", RiskClassification.MEDIUM, 55.0)))
        val plan = coordinator.evaluateFrame(emptyList(), tracks, listOf(risk("t4", RiskClassification.MEDIUM, 55.0)))

        assertTrue(plan.alertBurden.score > 0.0)
        assertEquals(AlertBurdenLevel.MODERATE, plan.alertBurden.level)
        val alert = plan.delivered.single()
        assertFalse(alert.speakFullSentence)
        assertEquals("Two-wheeler ahead", alert.spokenText)
    }

    @Test
    fun oldDeliveredAlertsContributeLessThanFreshAlerts() {
        var now = 0L
        val coordinator = AlertCoordinator(clock = { now })
        val tracks = listOf(track("t1"))
        val risks = listOf(risk("t1", RiskClassification.MEDIUM, 60.0))

        coordinator.evaluateFrame(emptyList(), tracks, risks)
        now = 1_000L
        val early = coordinator.evaluateFrame(emptyList(), tracks, risks)
        now = 9_000L
        val late = coordinator.evaluateFrame(emptyList(), tracks, risks)

        assertTrue(early.alertBurden.score > late.alertBurden.score)
    }

    @Test
    fun audioDisabledSuppressesRoutineAlertsWhenVibrationIsAlsoDisabled() {
        val now = 1_000L
        val coordinator = AlertCoordinator(clock = { now })
        val preferences = AlertPreferences(audioEnabled = false, vibrationEnabled = false)

        val routinePlan = coordinator.evaluateFrame(
            emptyList(),
            listOf(track("t1")),
            listOf(risk("t1", RiskClassification.MEDIUM, 60.0)),
            preferences = preferences,
        )
        assertTrue(routinePlan.decisions.isEmpty())
        assertTrue(routinePlan.delivered.isEmpty())

        val criticalPlan = coordinator.evaluateFrame(
            emptyList(),
            listOf(track("t2")),
            listOf(risk("t2", RiskClassification.HIGH, 95.0)),
            preferences = preferences,
        )
        val critical = criticalPlan.delivered.single()
        assertTrue(critical.playShortSound)
        assertTrue(critical.vibrate)
    }

    @Test
    fun audioDisabledFallsBackToVibrationRoutineAlert() {
        val now = 1_000L
        val coordinator = AlertCoordinator(clock = { now })

        val plan = coordinator.evaluateFrame(
            emptyList(),
            listOf(track("t1")),
            listOf(risk("t1", RiskClassification.MEDIUM, 60.0)),
            preferences = AlertPreferences(audioEnabled = false, vibrationEnabled = true),
        )

        val alert = plan.delivered.single()
        assertNull(alert.spokenText)
        assertFalse(alert.playShortSound)
        assertTrue(alert.vibrate)
        assertEquals(AlertPriority.ROUTINE, alert.priority)
    }

    @Test
    fun alertTextNeverClaimsItIsSafeToCross() {
        val coordinator = AlertCoordinator(clock = { 100L })
        RelativeDirection.entries.forEachIndexed { index, direction ->
            val plan = coordinator.evaluateFrame(
                emptyList(),
                listOf(track("t$index", direction = direction)),
                listOf(risk("t$index", RiskClassification.MEDIUM, 60.0)),
            )
            plan.decisions.forEach { decision ->
                val text = decision.spokenText.orEmpty().lowercase()
                assertFalse(text.contains("safe"))
                assertFalse(text.contains("clear to cross"))
            }
            coordinator.reset()
        }
    }
}
