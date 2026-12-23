package com.raahsaathi.app.domain.alerting

import com.raahsaathi.app.domain.contracts.RelativeDirection
import com.raahsaathi.app.domain.contracts.RiskClassification

enum class AlertPriority {
    CRITICAL,
    ROUTINE,
}

enum class SuppressionReason {
    DUPLICATE,
    LOWER_PRIORITY,
}

data class AlertPreferences(
    val audioEnabled: Boolean = true,
    val vibrationEnabled: Boolean = true,
)

data class AlertCandidate(
    val trackId: String,
    val objectClass: String,
    val riskClassification: RiskClassification,
    val dangerScore: Double?,
    val priority: AlertPriority,
    val spokenText: String?,
    val speakFullSentence: Boolean,
    val playShortSound: Boolean,
    val vibrate: Boolean,
    val immediate: Boolean,
    val neverSuppress: Boolean,
)

data class AlertDecision(
    val trackId: String,
    val objectClass: String,
    val riskClassification: RiskClassification,
    val priority: AlertPriority,
    val spokenText: String?,
    val speakFullSentence: Boolean,
    val playShortSound: Boolean,
    val vibrate: Boolean,
    val immediate: Boolean,
    val suppressed: Boolean = false,
    val suppressionReason: SuppressionReason? = null,
)

class AdaptiveAlertPolicy {
    fun decide(
        trackId: String,
        objectClass: String,
        direction: RelativeDirection,
        riskClassification: RiskClassification,
        dangerScore: Double?,
        burden: AlertBurdenEstimate,
        preferences: AlertPreferences,
    ): AlertCandidate? {
        if (riskClassification == RiskClassification.LOW ||
            riskClassification == RiskClassification.UNKNOWN
        ) {
            return null
        }

        val cleanClass = objectClass.trim().ifEmpty { "hazard" }.lowercase()
        val fullText = "Caution: $cleanClass ${direction.fullPhrase()}."
        val shortText = "${cleanClass.replaceFirstChar { it.uppercase() }} ${direction.shortPhrase()}"

        if (riskClassification == RiskClassification.HIGH) {
            return AlertCandidate(
                trackId = trackId,
                objectClass = cleanClass,
                riskClassification = riskClassification,
                dangerScore = dangerScore,
                priority = AlertPriority.CRITICAL,
                spokenText = null,
                speakFullSentence = false,
                playShortSound = true,
                vibrate = true,
                immediate = true,
                neverSuppress = true,
            )
        }

        return when (burden.level) {
            AlertBurdenLevel.LOW -> routine(
                trackId = trackId,
                cleanClass = cleanClass,
                riskClassification = riskClassification,
                dangerScore = dangerScore,
                spokenText = fullText,
                speakFullSentence = true,
                fallbackVibration = true,
                preferences = preferences,
            )

            AlertBurdenLevel.MODERATE -> routine(
                trackId = trackId,
                cleanClass = cleanClass,
                riskClassification = riskClassification,
                dangerScore = dangerScore,
                spokenText = shortText,
                speakFullSentence = false,
                fallbackVibration = true,
                preferences = preferences,
            )

            AlertBurdenLevel.HIGH -> {
                if (!preferences.audioEnabled && !preferences.vibrationEnabled) {
                    null
                } else {
                    AlertCandidate(
                        trackId = trackId,
                        objectClass = cleanClass,
                        riskClassification = riskClassification,
                        dangerScore = dangerScore,
                        priority = AlertPriority.ROUTINE,
                        spokenText = null,
                        speakFullSentence = false,
                        playShortSound = preferences.audioEnabled,
                        vibrate = preferences.vibrationEnabled,
                        immediate = false,
                        neverSuppress = false,
                    )
                }
            }
        }
    }

    private fun routine(
        trackId: String,
        cleanClass: String,
        riskClassification: RiskClassification,
        dangerScore: Double?,
        spokenText: String,
        speakFullSentence: Boolean,
        fallbackVibration: Boolean,
        preferences: AlertPreferences,
    ): AlertCandidate? {
        if (preferences.audioEnabled) {
            return AlertCandidate(
                trackId = trackId,
                objectClass = cleanClass,
                riskClassification = riskClassification,
                dangerScore = dangerScore,
                priority = AlertPriority.ROUTINE,
                spokenText = spokenText,
                speakFullSentence = speakFullSentence,
                playShortSound = false,
                vibrate = false,
                immediate = false,
                neverSuppress = false,
            )
        }
        if (fallbackVibration && preferences.vibrationEnabled) {
            return AlertCandidate(
                trackId = trackId,
                objectClass = cleanClass,
                riskClassification = riskClassification,
                dangerScore = dangerScore,
                priority = AlertPriority.ROUTINE,
                spokenText = null,
                speakFullSentence = false,
                playShortSound = false,
                vibrate = true,
                immediate = false,
                neverSuppress = false,
            )
        }
        return null
    }

    private fun RelativeDirection.fullPhrase(): String = when (this) {
        RelativeDirection.AHEAD -> "ahead"
        RelativeDirection.LEFT -> "on your left"
        RelativeDirection.RIGHT -> "on your right"
        RelativeDirection.UNKNOWN -> "nearby"
    }

    private fun RelativeDirection.shortPhrase(): String = when (this) {
        RelativeDirection.AHEAD -> "ahead"
        RelativeDirection.LEFT -> "left"
        RelativeDirection.RIGHT -> "right"
        RelativeDirection.UNKNOWN -> "nearby"
    }
}
