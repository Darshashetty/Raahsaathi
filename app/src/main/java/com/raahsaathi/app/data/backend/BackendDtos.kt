package com.raahsaathi.app.data.backend

/**
 * Wire DTOs for the Member 3 backend `/analyze-frame` contract
 * (see docs/member-integration-contract.md). Plain data classes so
 * mapping logic stays unit-testable on the JVM without Android
 * framework JSON classes; see BackendJson for serialization.
 */
data class BackendDetectionRequest(
    val objectName: String,
    val confidence: Double,
    val distanceM: Double? = null,
    val distanceSource: String = "unknown",
    val trackingId: Int? = null,
)

data class BackendFrameRequest(
    val frameId: String,
    val detections: List<BackendDetectionRequest>,
)

data class BackendProcessedDetection(
    val objectName: String,
    val riskLevel: String,
    val trackingId: Int? = null,
    val warningPriority: Int? = null,
    val isStale: Boolean = false,
    val uncertainty: Boolean = false,
)
