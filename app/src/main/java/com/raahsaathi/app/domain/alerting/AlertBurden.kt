package com.raahsaathi.app.domain.alerting

import com.raahsaathi.app.domain.contracts.RiskClassification
import com.raahsaathi.app.domain.contracts.RiskResult

enum class AlertBurdenLevel {
    LOW,
    MODERATE,
    HIGH,
}

data class AlertBurdenEstimate(
    val score: Double,
    val level: AlertBurdenLevel,
)

data class AlertBurdenSignals(
    val sceneComplexity: Double = 0.0,
    val ambientNoise: Double = 0.0,
    val motionHesitation: Double = 0.0,
    val recentAlertLoad: Double = 0.0,
    val nearbyHazardPressure: Double = 0.0,
)

class AlertBurdenEstimator(
    private val sceneComplexityWeight: Double = 0.25,
    private val ambientNoiseWeight: Double = 0.20,
    private val motionHesitationWeight: Double = 0.15,
    private val recentAlertWeight: Double = 0.20,
    private val hazardPressureWeight: Double = 0.20,
) {
    fun estimate(signals: AlertBurdenSignals): AlertBurdenEstimate {
        val score = (
            sceneComplexityWeight * signals.sceneComplexity.coerceIn(0.0, 1.0) +
                ambientNoiseWeight * signals.ambientNoise.coerceIn(0.0, 1.0) +
                motionHesitationWeight * signals.motionHesitation.coerceIn(0.0, 1.0) +
                recentAlertWeight * signals.recentAlertLoad.coerceIn(0.0, 1.0) +
                hazardPressureWeight * signals.nearbyHazardPressure.coerceIn(0.0, 1.0)
            ).coerceIn(0.0, 1.0)

        val level = when {
            score >= HIGH_THRESHOLD -> AlertBurdenLevel.HIGH
            score >= MODERATE_THRESHOLD -> AlertBurdenLevel.MODERATE
            else -> AlertBurdenLevel.LOW
        }
        return AlertBurdenEstimate(score = score, level = level)
    }

    fun hazardPressureFor(risks: List<RiskResult>): Double {
        val knownRisks = risks.filter { it.riskClassification != RiskClassification.UNKNOWN }
        if (knownRisks.isEmpty()) return 0.0
        val maxClassificationWeight = knownRisks.maxOf {
            classificationWeight(it.riskClassification)
        }
        val density = (knownRisks.size / MAX_HAZARDS_FOR_PRESSURE).coerceIn(0.0, 1.0)
        val highestDangerScore = knownRisks.mapNotNull { risk ->
            risk.dangerScore?.takeIf { it.isFinite() }?.coerceIn(0.0, 100.0)
        }.maxOrNull()
        val scorePressure = highestDangerScore?.div(100.0) ?: maxClassificationWeight
        return (
            CLASSIFICATION_SHARE * maxClassificationWeight +
                DENSITY_SHARE * density +
                SCORE_SHARE * scorePressure
            ).coerceIn(0.0, 1.0)
    }

    private fun classificationWeight(risk: RiskClassification): Double = when (risk) {
        RiskClassification.HIGH -> 1.0
        RiskClassification.MEDIUM -> 0.55
        RiskClassification.LOW -> 0.20
        RiskClassification.UNKNOWN -> 0.0
    }

    companion object {
        private const val MAX_HAZARDS_FOR_PRESSURE = 4.0
        private const val CLASSIFICATION_SHARE = 0.50
        private const val DENSITY_SHARE = 0.20
        private const val SCORE_SHARE = 0.30
        private const val MODERATE_THRESHOLD = 0.40
        private const val HIGH_THRESHOLD = 0.70
    }
}
