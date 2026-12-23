package com.raahsaathi.app.domain.alerting

import com.raahsaathi.app.domain.contracts.RiskClassification
import com.raahsaathi.app.domain.contracts.RiskResult
import org.junit.Assert.assertEquals
import org.junit.Test

class AlertBurdenEstimatorTest {
    private val estimator = AlertBurdenEstimator()

    @Test
    fun emptySignalsProduceLowBurden() {
        val estimate = estimator.estimate(AlertBurdenSignals())

        assertEquals(0.0, estimate.score, 0.0001)
        assertEquals(AlertBurdenLevel.LOW, estimate.level)
    }

    @Test
    fun allSignalsAtMaximumProduceHighBurden() {
        val estimate = estimator.estimate(
            AlertBurdenSignals(
                sceneComplexity = 1.0,
                ambientNoise = 1.0,
                motionHesitation = 1.0,
                recentAlertLoad = 1.0,
                nearbyHazardPressure = 1.0,
            ),
        )

        assertEquals(1.0, estimate.score, 0.0001)
        assertEquals(AlertBurdenLevel.HIGH, estimate.level)
    }

    @Test
    fun mixedSignalsMatchWeightedSumAndModerateLevel() {
        val estimate = estimator.estimate(
            AlertBurdenSignals(
                sceneComplexity = 0.5,
                ambientNoise = 0.5,
                motionHesitation = 0.5,
                recentAlertLoad = 0.5,
                nearbyHazardPressure = 0.5,
            ),
        )

        assertEquals(0.5, estimate.score, 0.0001)
        assertEquals(AlertBurdenLevel.MODERATE, estimate.level)
    }

    @Test
    fun hazardPressureCombinesRiskClassDensityAndDangerScore() {
        val pressure = estimator.hazardPressureFor(
            listOf(
                RiskResult("t1", RiskClassification.HIGH, 95.0),
                RiskResult("t2", RiskClassification.MEDIUM, 50.0),
            ),
        )

        assertEquals(0.50 + 0.20 * 0.5 + 0.30 * 0.95, pressure, 0.0001)
    }

    @Test
    fun hazardPressureFallsBackToClassificationWhenScoreIsMissing() {
        val pressure = estimator.hazardPressureFor(
            listOf(RiskResult("t1", RiskClassification.HIGH, null)),
        )

        assertEquals(0.50 + 0.20 * 0.25 + 0.30, pressure, 0.0001)
    }

    @Test
    fun unknownRisksDoNotCreateHazardPressure() {
        val pressure = estimator.hazardPressureFor(
            listOf(
                RiskResult("t1", RiskClassification.UNKNOWN, null),
                RiskResult("t2", RiskClassification.UNKNOWN, 90.0),
            ),
        )

        assertEquals(0.0, pressure, 0.0001)
    }
}
