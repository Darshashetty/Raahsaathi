package com.raahsaathi.app.domain.contracts

import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Test

class SafetyFrameGatewayTest {
    @Test
    fun snapshotCollectsAllMemberOutputsThroughTheirContracts() = runBlocking {
        val detection = DetectionResult("d1", "vehicle", 0.91)
        val track = TrackResult("t1", "vehicle", RelativeDirection.LEFT, ProximityBand.NEAR)
        val risk = RiskResult("t1", RiskClassification.HIGH, 94.0)
        val environment = EnvironmentSignals(ambientNoise = 0.4, motionHesitation = 0.2)

        val gateway = SafetyFrameGateway(
            detectionInput = object : DetectionInput {
                override suspend fun latestDetections() = listOf(detection)
            },
            trackingInput = object : TrackingInput {
                override suspend fun latestTracks() = listOf(track)
            },
            riskInput = object : RiskInput {
                override suspend fun latestRisks() = listOf(risk)
            },
            environmentInput = object : EnvironmentInput {
                override suspend fun latestEnvironment() = environment
            },
        )

        val frame = gateway.snapshot()

        assertEquals(listOf(detection), frame.detections)
        assertEquals(listOf(track), frame.tracks)
        assertEquals(listOf(risk), frame.risks)
        assertEquals(environment, frame.environment)
    }

    @Test
    fun snapshotUsesDefaultEnvironmentWhenNoEnvironmentInputExists() = runBlocking {
        val gateway = SafetyFrameGateway(
            detectionInput = object : DetectionInput {
                override suspend fun latestDetections() = emptyList<DetectionResult>()
            },
            trackingInput = object : TrackingInput {
                override suspend fun latestTracks() = emptyList<TrackResult>()
            },
            riskInput = object : RiskInput {
                override suspend fun latestRisks() = emptyList<RiskResult>()
            },
        )

        val frame = gateway.snapshot()

        assertEquals(EnvironmentSignals(), frame.environment)
        assertEquals(emptyList<TrackResult>(), frame.tracks)
    }
}
