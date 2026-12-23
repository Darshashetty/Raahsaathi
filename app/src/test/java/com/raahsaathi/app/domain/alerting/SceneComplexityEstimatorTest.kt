package com.raahsaathi.app.domain.alerting

import com.raahsaathi.app.domain.contracts.DetectionResult
import com.raahsaathi.app.domain.contracts.ProximityBand
import com.raahsaathi.app.domain.contracts.RelativeDirection
import com.raahsaathi.app.domain.contracts.TrackResult
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SceneComplexityEstimatorTest {
    private val estimator = SceneComplexityEstimator()

    @Test
    fun emptySceneIsCalm() {
        val estimate = estimator.estimate(emptyList(), emptyList())

        assertEquals(0.0, estimate.score, 0.0001)
        assertEquals(SceneComplexityLevel.CALM, estimate.level)
        assertEquals(0, estimate.objectCount)
        assertEquals(0, estimate.classCount)
    }

    @Test
    fun crowdedMixedClassMultiDirectionSceneIsBusy() {
        val tracks = listOf(
            TrackResult("t1", "vehicle", RelativeDirection.AHEAD, ProximityBand.NEAR),
            TrackResult("t2", "person", RelativeDirection.LEFT, ProximityBand.NEAR),
            TrackResult("t3", "auto-rickshaw", RelativeDirection.RIGHT, ProximityBand.NEAR),
            TrackResult("t4", "animal", RelativeDirection.AHEAD, ProximityBand.NEAR),
            TrackResult("t5", "vehicle", RelativeDirection.LEFT, ProximityBand.MEDIUM),
            TrackResult("t6", "person", RelativeDirection.RIGHT, ProximityBand.MEDIUM),
            TrackResult("t7", "pole", RelativeDirection.UNKNOWN, ProximityBand.NEAR),
            TrackResult("t8", "obstacle", RelativeDirection.UNKNOWN, ProximityBand.NEAR),
        )

        val estimate = estimator.estimate(emptyList(), tracks)

        assertEquals(0.35 + 0.20 + 0.25 * (6.0 / 8.0) + 0.20, estimate.score, 0.0001)
        assertEquals(SceneComplexityLevel.BUSY, estimate.level)
        assertEquals(8, estimate.objectCount)
        assertEquals(6, estimate.classCount)
    }

    @Test
    fun detectionsUseConfidenceWeightingAndIgnoreLowConfidenceNoise() {
        val detections = listOf(
            DetectionResult("d1", "vehicle", 0.9),
            DetectionResult("d2", "person", 0.8),
            DetectionResult("d3", "vehicle", 0.7),
            DetectionResult("d4", "pole", 0.6),
            DetectionResult("d5", "dog", 0.10),
        )

        val estimate = estimator.estimate(detections, emptyList())

        assertEquals(4, estimate.objectCount)
        assertEquals(3, estimate.classCount)
        assertEquals(0.35 * (3.0 / 8.0) + 0.20 * (3.0 / 4.0), estimate.score, 0.0001)
        assertEquals(SceneComplexityLevel.CALM, estimate.level)
        assertTrue(estimate.score > 0.0)
    }

    @Test
    fun duplicateTrackIdsAreCountedOnce() {
        val tracks = listOf(
            TrackResult("t1", "vehicle", RelativeDirection.AHEAD, ProximityBand.NEAR),
            TrackResult("t1", "vehicle", RelativeDirection.AHEAD, ProximityBand.NEAR),
        )

        val estimate = estimator.estimate(emptyList(), tracks)

        assertEquals(1, estimate.objectCount)
        assertEquals(1, estimate.classCount)
    }
}
