package com.raahsaathi.app.domain.contracts

enum class RelativeDirection {
    AHEAD,
    LEFT,
    RIGHT,
    UNKNOWN,
}

enum class ProximityBand {
    NEAR,
    MEDIUM,
    FAR,
    UNKNOWN,
}

enum class MovementState {
    APPROACHING,
    STATIONARY,
    RECEDING,
    UNKNOWN,
}

enum class RiskClassification {
    HIGH,
    MEDIUM,
    LOW,
    UNKNOWN,
}

data class DetectionResult(
    val detectionId: String? = null,
    val objectClass: String,
    val confidence: Double,
)

data class TrackResult(
    val trackId: String,
    val objectClass: String,
    val direction: RelativeDirection = RelativeDirection.UNKNOWN,
    val proximity: ProximityBand = ProximityBand.UNKNOWN,
    val movement: MovementState = MovementState.UNKNOWN,
    val distanceMeters: Double? = null,
)

data class RiskResult(
    val trackId: String,
    val riskClassification: RiskClassification,
    val dangerScore: Double? = null,
    val objectClass: String? = null,
)

interface DetectionInput {
    suspend fun latestDetections(): List<DetectionResult>
}

interface TrackingInput {
    suspend fun latestTracks(): List<TrackResult>
}

interface RiskInput {
    suspend fun latestRisks(): List<RiskResult>
}

interface EnvironmentInput {
    suspend fun latestEnvironment(): EnvironmentSignals
}

data class EnvironmentSignals(
    val ambientNoise: Double = 0.0,
    val motionHesitation: Double = 0.0,
)

data class SafetyFrame(
    val detections: List<DetectionResult> = emptyList(),
    val tracks: List<TrackResult> = emptyList(),
    val risks: List<RiskResult> = emptyList(),
    val environment: EnvironmentSignals = EnvironmentSignals(),
)

class SafetyFrameGateway(
    private val detectionInput: DetectionInput,
    private val trackingInput: TrackingInput,
    private val riskInput: RiskInput,
    private val environmentInput: EnvironmentInput? = null,
) {
    suspend fun snapshot(): SafetyFrame = SafetyFrame(
        detections = detectionInput.latestDetections(),
        tracks = trackingInput.latestTracks(),
        risks = riskInput.latestRisks(),
        environment = environmentInput?.latestEnvironment() ?: EnvironmentSignals(),
    )
}
