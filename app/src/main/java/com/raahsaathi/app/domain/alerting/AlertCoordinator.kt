package com.raahsaathi.app.domain.alerting

import com.raahsaathi.app.domain.contracts.DetectionResult
import com.raahsaathi.app.domain.contracts.EnvironmentSignals
import com.raahsaathi.app.domain.contracts.ProximityBand
import com.raahsaathi.app.domain.contracts.RelativeDirection
import com.raahsaathi.app.domain.contracts.RiskClassification
import com.raahsaathi.app.domain.contracts.RiskResult
import com.raahsaathi.app.domain.contracts.TrackResult

data class AlertPlan(
    val sceneComplexity: SceneComplexityEstimate,
    val alertBurden: AlertBurdenEstimate,
    val decisions: List<AlertDecision>,
    val delivered: List<AlertDecision>,
) {
    val primary: AlertDecision?
        get() = delivered.firstOrNull()

    val hasCritical: Boolean
        get() = delivered.any { it.priority == AlertPriority.CRITICAL }
}

class AlertCoordinator(
    private val sceneComplexityEstimator: SceneComplexityEstimator = SceneComplexityEstimator(),
    private val alertBurdenEstimator: AlertBurdenEstimator = AlertBurdenEstimator(),
    private val alertPolicy: AdaptiveAlertPolicy = AdaptiveAlertPolicy(),
    private val duplicateWindowMs: Long = DEFAULT_DUPLICATE_WINDOW_MS,
    private val alertHistoryWindowMs: Long = DEFAULT_ALERT_HISTORY_WINDOW_MS,
    private val clock: () -> Long = { System.nanoTime() / 1_000_000 },
) {
    private val duplicateHistory = mutableMapOf<String, Long>()
    private val deliveredAlertTimes = ArrayDeque<Long>()

    @Synchronized
    fun evaluateFrame(
        detections: List<DetectionResult>,
        tracks: List<TrackResult>,
        risks: List<RiskResult>,
        environment: EnvironmentSignals = EnvironmentSignals(),
        preferences: AlertPreferences = AlertPreferences(),
    ): AlertPlan {
        val now = clock()
        pruneHistory(now)

        val sceneComplexity = sceneComplexityEstimator.estimate(detections, tracks)
        val hazardPressure = alertBurdenEstimator.hazardPressureFor(risks)
        val burden = alertBurdenEstimator.estimate(
            AlertBurdenSignals(
                sceneComplexity = sceneComplexity.score,
                ambientNoise = environment.ambientNoise,
                motionHesitation = environment.motionHesitation,
                recentAlertLoad = recentAlertLoad(now),
                nearbyHazardPressure = hazardPressure,
            ),
        )

        val tracksById = tracks.associateBy { it.trackId }
        val uniqueRisks = risks.groupBy { it.trackId }.map { (trackId, values) ->
            val highest = values.minBy { riskRank(it.riskClassification) }
            val strongestScore = values.mapNotNull { it.dangerScore }.maxOrNull()
            val bestClass = values.mapNotNull { value ->
                value.objectClass?.takeIf { it.isNotBlank() }
            }.firstOrNull()
            highest.copy(
                trackId = trackId,
                dangerScore = strongestScore,
                objectClass = highest.objectClass ?: bestClass,
            )
        }

        val candidates = uniqueRisks.mapNotNull { risk ->
            val track = tracksById[risk.trackId]
            alertPolicy.decide(
                trackId = risk.trackId,
                objectClass = track?.objectClass ?: risk.objectClass ?: "hazard",
                direction = track?.direction ?: RelativeDirection.UNKNOWN,
                riskClassification = risk.riskClassification,
                dangerScore = risk.dangerScore,
                burden = burden,
                preferences = preferences,
            )
        }.sortedWith(
            compareBy<AlertCandidate> { candidatePriorityRank(it) }
                .thenBy { riskRank(it.riskClassification) }
                .thenByDescending { it.dangerScore ?: -1.0 }
                .thenBy { proximityRank(tracksById[it.trackId]?.proximity) }
                .thenBy { it.trackId },
        )

        val hasCritical = candidates.any { it.priority == AlertPriority.CRITICAL }
        var routineDelivered = false
        val decisions = mutableListOf<AlertDecision>()
        val delivered = mutableListOf<AlertDecision>()

        candidates.forEach { candidate ->
            if (candidate.priority == AlertPriority.CRITICAL) {
                val decision = candidate.toDecision()
                decisions += decision
                delivered += decision
                recordDelivery(now, duplicateKey(candidate))
                return@forEach
            }

            when {
                hasCritical -> decisions += candidate.toDecision(
                    suppressed = true,
                    reason = SuppressionReason.LOWER_PRIORITY,
                )

                isDuplicate(candidate, now) -> decisions += candidate.toDecision(
                    suppressed = true,
                    reason = SuppressionReason.DUPLICATE,
                )

                routineDelivered -> decisions += candidate.toDecision(
                    suppressed = true,
                    reason = SuppressionReason.LOWER_PRIORITY,
                )

                else -> {
                    val decision = candidate.toDecision()
                    decisions += decision
                    delivered += decision
                    routineDelivered = true
                    recordDelivery(now, duplicateKey(candidate))
                }
            }
        }

        return AlertPlan(
            sceneComplexity = sceneComplexity,
            alertBurden = burden,
            decisions = decisions,
            delivered = delivered,
        )
    }

    @Synchronized
    fun reset() {
        duplicateHistory.clear()
        deliveredAlertTimes.clear()
    }

    private fun pruneHistory(now: Long) {
        while (deliveredAlertTimes.isNotEmpty() && now - deliveredAlertTimes.first() > alertHistoryWindowMs) {
            deliveredAlertTimes.removeFirst()
        }
        duplicateHistory.entries.removeAll { (_, deliveredAt) ->
            now - deliveredAt > duplicateWindowMs
        }
    }

    private fun recentAlertLoad(now: Long): Double {
        val weighted = deliveredAlertTimes.sumOf { deliveredAt ->
            val age = (now - deliveredAt).coerceAtLeast(0L)
            val remaining = (alertHistoryWindowMs - age).coerceIn(0L, alertHistoryWindowMs)
            remaining.toDouble() / alertHistoryWindowMs.toDouble()
        }
        return (weighted / MAX_RECENT_ALERT_EQUIVALENTS).coerceIn(0.0, 1.0)
    }

    private fun isDuplicate(candidate: AlertCandidate, now: Long): Boolean {
        val last = duplicateHistory[duplicateKey(candidate)] ?: return false
        return now - last <= duplicateWindowMs
    }

    private fun recordDelivery(now: Long, key: String) {
        duplicateHistory[key] = now
        deliveredAlertTimes.addLast(now)
    }

    private fun duplicateKey(candidate: AlertCandidate): String =
        "${candidate.trackId}:${candidate.riskClassification.name}"

    private fun AlertCandidate.toDecision(
        suppressed: Boolean = false,
        reason: SuppressionReason? = null,
    ): AlertDecision = AlertDecision(
        trackId = trackId,
        objectClass = objectClass,
        riskClassification = riskClassification,
        priority = priority,
        spokenText = spokenText,
        speakFullSentence = speakFullSentence,
        playShortSound = playShortSound,
        vibrate = vibrate,
        immediate = immediate,
        suppressed = suppressed,
        suppressionReason = reason,
    )

    private fun candidatePriorityRank(candidate: AlertCandidate): Int = when (candidate.priority) {
        AlertPriority.CRITICAL -> 0
        AlertPriority.ROUTINE -> 1
    }

    private fun riskRank(risk: RiskClassification): Int = when (risk) {
        RiskClassification.HIGH -> 0
        RiskClassification.MEDIUM -> 1
        RiskClassification.LOW -> 2
        RiskClassification.UNKNOWN -> 3
    }

    private fun proximityRank(proximity: ProximityBand?): Int = when (proximity) {
        ProximityBand.NEAR -> 0
        ProximityBand.MEDIUM -> 1
        ProximityBand.FAR -> 2
        ProximityBand.UNKNOWN, null -> 3
    }

    companion object {
        const val DEFAULT_DUPLICATE_WINDOW_MS = 5_000L
        const val DEFAULT_ALERT_HISTORY_WINDOW_MS = 10_000L
        private const val MAX_RECENT_ALERT_EQUIVALENTS = 4.0
    }
}
