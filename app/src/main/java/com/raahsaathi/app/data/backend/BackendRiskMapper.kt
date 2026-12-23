package com.raahsaathi.app.data.backend

import com.raahsaathi.app.domain.contracts.DetectionResult
import com.raahsaathi.app.domain.contracts.RiskClassification
import com.raahsaathi.app.domain.contracts.RiskResult
import com.raahsaathi.app.domain.contracts.TrackResult

/**
 * Pure mapping between Member 4 domain contracts and Member 3
 * backend DTOs. Member 4 CONSUMES Member 3 risk output here --
 * danger is never recalculated in Android, thresholds are never
 * duplicated, and no numeric danger score is invented (the
 * backend emits none, so `dangerScore` is always null).
 */
object BackendRiskMapper {

    /**
     * Backend detections -> Member 4 risks.
     *
     * - tracking_id (Int) becomes trackId (String) for the Kotlin
     *   contract; untracked detections get a deterministic per-frame
     *   synthetic key (alert-dedup only -- NOT a tracking identity).
     * - risk_level maps STRICTLY: HIGH/MEDIUM/LOW pass through,
     *   anything else (incl. UNKNOWN and unrecognised values)
     *   becomes UNKNOWN -- never downgraded to LOW/safe.
     * - Stale backend detections already arrive as UNKNOWN, so the
     *   classification itself carries the uncertainty.
     */
    fun toRiskResults(processed: List<BackendProcessedDetection>): List<RiskResult> =
        processed.mapIndexed { index, detection ->
            RiskResult(
                trackId = detection.trackingId?.toString()
                    ?: "untracked-${detection.objectName}-$index",
                riskClassification = when (detection.riskLevel.uppercase()) {
                    "HIGH" -> RiskClassification.HIGH
                    "MEDIUM" -> RiskClassification.MEDIUM
                    "LOW" -> RiskClassification.LOW
                    else -> RiskClassification.UNKNOWN
                },
                dangerScore = null,
                objectClass = detection.objectName.ifBlank { "hazard" },
            )
        }

    /**
     * Detection/tracking inputs -> backend frame request.
     *
     * Tracks are matched by detectionId when present, else by
     * class in order (each track used once). The Kotlin
     * TrackResult contract carries no distance provenance, so an
     * app-side distance is NEVER labelled "sensor": present ->
     * "estimated", absent -> null + "unknown" (backend scores
     * UNKNOWN rather than treating it as measured).
     */
    fun buildRequest(
        frameId: String,
        detections: List<DetectionResult>,
        tracks: List<TrackResult>,
    ): BackendFrameRequest {
        val tracksById = tracks.associateBy { it.trackId }
        val usedTrackIds = mutableSetOf<String>()
        val entries = detections.map { detection ->
            val track = detection.detectionId
                ?.let { tracksById[it] }
                ?.also { usedTrackIds.add(it.trackId) }
                ?: tracks.firstOrNull {
                    it.objectClass == detection.objectClass && it.trackId !in usedTrackIds
                }?.also { usedTrackIds.add(it.trackId) }
            BackendDetectionRequest(
                objectName = detection.objectClass,
                confidence = detection.confidence,
                distanceM = track?.distanceMeters,
                distanceSource = if (track?.distanceMeters != null) "estimated" else "unknown",
                trackingId = track?.trackId?.toIntOrNull(),
            )
        }
        return BackendFrameRequest(frameId = frameId, detections = entries)
    }
}
