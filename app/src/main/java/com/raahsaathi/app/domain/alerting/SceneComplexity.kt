package com.raahsaathi.app.domain.alerting

import com.raahsaathi.app.domain.contracts.DetectionResult
import com.raahsaathi.app.domain.contracts.ProximityBand
import com.raahsaathi.app.domain.contracts.RelativeDirection
import com.raahsaathi.app.domain.contracts.TrackResult

enum class SceneComplexityLevel {
    CALM,
    MODERATE,
    BUSY,
}

data class SceneComplexityEstimate(
    val score: Double,
    val level: SceneComplexityLevel,
    val objectCount: Int,
    val classCount: Int,
)

class SceneComplexityEstimator(
    private val minimumDetectionConfidence: Double = DEFAULT_MIN_CONFIDENCE,
) {
    fun estimate(
        detections: List<DetectionResult>,
        tracks: List<TrackResult>,
    ): SceneComplexityEstimate {
        val validDetections = detections.filter { detection ->
            detection.objectClass.isNotBlank() &&
                detection.confidence.coerceIn(0.0, 1.0) >= minimumDetectionConfidence
        }
        val uniqueTracks = tracks
            .filter { it.trackId.isNotBlank() }
            .distinctBy { it.trackId }

        val objectCount = if (uniqueTracks.isNotEmpty()) {
            uniqueTracks.size
        } else {
            validDetections.size
        }
        val classNames = if (uniqueTracks.isNotEmpty()) {
            uniqueTracks.map { it.objectClass }
        } else {
            validDetections.map { it.objectClass }
        }
        val classCount = classNames.map { it.trim().lowercase() }
            .filter { it.isNotEmpty() }
            .distinct()
            .size

        val densityBasis = if (uniqueTracks.isNotEmpty()) {
            uniqueTracks.size.toDouble()
        } else {
            validDetections.sumOf { it.confidence.coerceIn(0.0, 1.0) }
        }
        val density = (densityBasis / MAX_SCENE_OBJECTS).coerceIn(0.0, 1.0)
        val diversity = (classCount / MAX_SCENE_CLASSES).coerceIn(0.0, 1.0)
        val nearPressure = if (uniqueTracks.isEmpty()) {
            0.0
        } else {
            uniqueTracks.count { it.proximity == ProximityBand.NEAR }.toDouble() /
                uniqueTracks.size
        }
        val directionSpread = if (uniqueTracks.isEmpty()) {
            0.0
        } else {
            uniqueTracks.mapNotNull { track ->
                track.direction.takeIf { it != RelativeDirection.UNKNOWN }
            }.distinct().size / MAX_DIRECTIONS.toDouble()
        }

        val score = (
            DENSITY_WEIGHT * density +
                DIVERSITY_WEIGHT * diversity +
                NEAR_PRESSURE_WEIGHT * nearPressure +
                DIRECTION_SPREAD_WEIGHT * directionSpread.coerceIn(0.0, 1.0)
            ).coerceIn(0.0, 1.0)

        val level = when {
            score >= BUSY_THRESHOLD -> SceneComplexityLevel.BUSY
            score >= MODERATE_THRESHOLD -> SceneComplexityLevel.MODERATE
            else -> SceneComplexityLevel.CALM
        }

        return SceneComplexityEstimate(
            score = score,
            level = level,
            objectCount = objectCount,
            classCount = classCount,
        )
    }

    companion object {
        private const val DEFAULT_MIN_CONFIDENCE = 0.25
        private const val MAX_SCENE_OBJECTS = 8.0
        private const val MAX_SCENE_CLASSES = 4.0
        private const val MAX_DIRECTIONS = 3.0
        private const val DENSITY_WEIGHT = 0.35
        private const val DIVERSITY_WEIGHT = 0.20
        private const val NEAR_PRESSURE_WEIGHT = 0.25
        private const val DIRECTION_SPREAD_WEIGHT = 0.20
        private const val MODERATE_THRESHOLD = 0.34
        private const val BUSY_THRESHOLD = 0.67
    }
}
