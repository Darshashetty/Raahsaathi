package com.raahsaathi.app.data.backend

import com.raahsaathi.app.domain.contracts.DetectionResult
import com.raahsaathi.app.domain.contracts.ProximityBand
import com.raahsaathi.app.domain.contracts.RelativeDirection
import com.raahsaathi.app.domain.contracts.RiskClassification
import com.raahsaathi.app.domain.contracts.TrackResult
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Pure mapper tests (no Android framework classes touched, run on
 * the JVM). JSON wire parsing (BackendJson) uses org.json and is
 * covered by device/instrumented runs, not here.
 */
class BackendRiskMapperTest {

    private fun processed(
        riskLevel: String,
        trackingId: Int? = 7,
        objectName: String = "bus",
    ) = BackendProcessedDetection(
        objectName = objectName,
        riskLevel = riskLevel,
        trackingId = trackingId,
    )

    @Test
    fun knownRiskLevelsMapThroughExactly() {
        val risks = BackendRiskMapper.toRiskResults(
            listOf(
                processed("HIGH"),
                processed("MEDIUM"),
                processed("LOW"),
                processed("UNKNOWN"),
            )
        )
        assertEquals(
            listOf(
                RiskClassification.HIGH,
                RiskClassification.MEDIUM,
                RiskClassification.LOW,
                RiskClassification.UNKNOWN,
            ),
            risks.map { it.riskClassification },
        )
    }

    @Test
    fun unrecognizedRiskNeverBecomesLow() {
        val risks = BackendRiskMapper.toRiskResults(
            listOf(processed("BOGUS"), processed(""), processed("high"))
        )
        // "high" lower-case still maps (case-insensitive), junk -> UNKNOWN.
        assertEquals(RiskClassification.UNKNOWN, risks[0].riskClassification)
        assertEquals(RiskClassification.UNKNOWN, risks[1].riskClassification)
        assertEquals(RiskClassification.HIGH, risks[2].riskClassification)
    }

    @Test
    fun trackingIdStringifiedAndUntrackedGetsDeterministicKey() {
        val risks = BackendRiskMapper.toRiskResults(
            listOf(
                processed("HIGH", trackingId = 42),
                processed("LOW", trackingId = null, objectName = "car"),
            )
        )
        assertEquals("42", risks[0].trackId)
        assertTrue(risks[1].trackId.startsWith("untracked-car-"))
        assertEquals("car", risks[1].objectClass)
    }

    @Test
    fun dangerScoreIsNeverInvented() {
        val risks = BackendRiskMapper.toRiskResults(listOf(processed("HIGH")))
        assertNull(risks[0].dangerScore)
    }

    @Test
    fun buildRequestMapsTrackDistanceAsEstimatedNeverSensor() {
        val detections = listOf(DetectionResult("d1", "bus", 0.9))
        val tracks = listOf(
            TrackResult(
                trackId = "12",
                objectClass = "bus",
                direction = RelativeDirection.AHEAD,
                proximity = ProximityBand.MEDIUM,
                distanceMeters = 4.5,
            )
        )
        val request = BackendRiskMapper.buildRequest("f1", detections, tracks)
        val entry = request.detections.single()
        assertEquals("bus", entry.objectName)
        assertEquals(4.5, entry.distanceM!!, 0.0)
        assertEquals("estimated", entry.distanceSource)
        assertEquals(12, entry.trackingId)
    }

    @Test
    fun buildRequestWithoutTrackDistanceIsUnknownNotSensor() {
        val detections = listOf(DetectionResult("d1", "person", 0.8))
        val tracks = listOf(
            TrackResult(
                trackId = "not-a-number",
                objectClass = "person",
                distanceMeters = null,
            )
        )
        val request = BackendRiskMapper.buildRequest("f1", detections, tracks)
        val entry = request.detections.single()
        assertNull(entry.distanceM)
        assertEquals("unknown", entry.distanceSource)
        // Non-numeric track ids cannot become backend int ids.
        assertNull(entry.trackingId)
    }
}
