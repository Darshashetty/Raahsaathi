package com.raahsaathi.app.ui.viewmodel

import androidx.lifecycle.ViewModel
import com.raahsaathi.app.data.MockAssistantRepository
import com.raahsaathi.app.domain.alerting.AlertBurdenEstimate
import com.raahsaathi.app.domain.alerting.AlertBurdenLevel
import com.raahsaathi.app.domain.alerting.AlertCoordinator
import com.raahsaathi.app.domain.alerting.AlertDecision
import com.raahsaathi.app.domain.alerting.AlertPlan
import com.raahsaathi.app.domain.alerting.AlertPreferences
import com.raahsaathi.app.domain.alerting.SceneComplexityEstimate
import com.raahsaathi.app.domain.alerting.SceneComplexityLevel
import com.raahsaathi.app.domain.contracts.DetectionResult
import com.raahsaathi.app.domain.contracts.EnvironmentSignals
import com.raahsaathi.app.domain.contracts.RiskInput
import com.raahsaathi.app.domain.contracts.RiskResult
import com.raahsaathi.app.domain.contracts.SafetyFrame
import com.raahsaathi.app.domain.contracts.TrackResult
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow

enum class AssistantPhase {
    IDLE,
    LISTENING,
    PROCESSING,
    SPEAKING,
    ERROR,
}

enum class AppLanguage(
    val label: String,
    val languageTag: String,
) {
    ENGLISH("English", "en"),
    HINDI("Hindi", "hi"),
    KANNADA("Kannada", "kn"),
    MARATHI("Marathi", "mr"),
}

enum class CameraSource(val label: String) {
    SMART_GLASSES("Smart glasses camera"),
    PHONE("Phone camera"),
}

data class EmergencyContact(
    val name: String,
    val phoneNumber: String,
)

data class SafetyMonitoringState(
    val hasReceivedFrame: Boolean = false,
    val sceneComplexity: SceneComplexityEstimate = SceneComplexityEstimate(
        score = 0.0,
        level = SceneComplexityLevel.CALM,
        objectCount = 0,
        classCount = 0,
    ),
    val alertBurden: AlertBurdenEstimate = AlertBurdenEstimate(
        score = 0.0,
        level = AlertBurdenLevel.LOW,
    ),
    val lastDeliveredAlert: AlertDecision? = null,
    val deliveredAlertCount: Int = 0,
)

data class AppUiState(
    val language: AppLanguage = AppLanguage.ENGLISH,
    val audioAlertsEnabled: Boolean = true,
    val vibrationEnabled: Boolean = true,
    val cameraSource: CameraSource = CameraSource.SMART_GLASSES,
    val assistantPhase: AssistantPhase = AssistantPhase.IDLE,
    val assistantRequest: String = "",
    val assistantResponse: String = "",
    val assistantNavigationRoute: String? = null,
    val assistantError: String? = null,
    val locationConsentGranted: Boolean = false,
    val companionOnboardingAcknowledged: Boolean = false,
    val emergencyContacts: List<EmergencyContact> = emptyList(),
    val safetyMonitoring: SafetyMonitoringState = SafetyMonitoringState(),
)

class AppViewModel(
    private val assistantRepository: MockAssistantRepository = MockAssistantRepository(),
    private val alertCoordinator: AlertCoordinator = AlertCoordinator(),
    private val riskInput: RiskInput? = null,
) : ViewModel() {
    private val _state = MutableStateFlow(AppUiState())
    val state: StateFlow<AppUiState> = _state.asStateFlow()

    private val _alertEvents = MutableSharedFlow<AlertDecision>(extraBufferCapacity = 16)
    val alertEvents: SharedFlow<AlertDecision> = _alertEvents.asSharedFlow()

    fun selectLanguage(language: AppLanguage) {
        update { copy(language = language) }
    }

    fun setAudioAlertsEnabled(enabled: Boolean) {
        update { copy(audioAlertsEnabled = enabled) }
    }

    fun setVibrationEnabled(enabled: Boolean) {
        update { copy(vibrationEnabled = enabled) }
    }

    fun selectCameraSource(source: CameraSource) {
        update { copy(cameraSource = source) }
    }

    fun startListening() {
        update {
            copy(
                assistantPhase = AssistantPhase.LISTENING,
                assistantError = null,
                assistantNavigationRoute = null,
            )
        }
    }

    fun acceptRecognizedRequest(request: String) {
        if (request.isBlank()) {
            update {
                copy(
                    assistantPhase = AssistantPhase.ERROR,
                    assistantError = "No speech was recognized. Please try again.",
                )
            }
            return
        }

        val reply = assistantRepository.answerFor(request)
        update {
            copy(
                assistantPhase = AssistantPhase.PROCESSING,
                assistantRequest = request.trim(),
                assistantResponse = reply.text,
                assistantNavigationRoute = reply.navigationRoute,
                assistantError = null,
            )
        }
    }

    fun beginSpeaking() {
        if (_state.value.assistantPhase == AssistantPhase.PROCESSING) {
            update { copy(assistantPhase = AssistantPhase.SPEAKING) }
        }
    }

    fun finishSpeaking() {
        if (_state.value.assistantPhase == AssistantPhase.SPEAKING) {
            update { copy(assistantPhase = AssistantPhase.IDLE) }
        }
    }

    fun clearAssistantNavigationRoute() {
        update { copy(assistantNavigationRoute = null) }
    }

    fun stopAssistant() {
        update {
            copy(
                assistantPhase = AssistantPhase.IDLE,
                assistantError = null,
            )
        }
    }

    fun failAssistant(message: String) {
        update {
            copy(
                assistantPhase = AssistantPhase.ERROR,
                assistantError = message,
            )
        }
    }

    fun setLocationConsent(granted: Boolean) {
        update { copy(locationConsentGranted = granted) }
    }

    fun acknowledgeCompanionNotice() {
        update { copy(companionOnboardingAcknowledged = true) }
    }

    fun addEmergencyContact(name: String, phoneNumber: String): Boolean {
        val cleanName = name.trim()
        val cleanNumber = phoneNumber.trim()
        if (cleanName.isEmpty() || cleanNumber.length < 3) return false

        update {
            copy(
                emergencyContacts = emergencyContacts + EmergencyContact(
                    name = cleanName,
                    phoneNumber = cleanNumber,
                ),
            )
        }
        return true
    }

    fun processSafetyFrame(
        detections: List<DetectionResult>,
        tracks: List<TrackResult>,
        risks: List<RiskResult>,
        environment: EnvironmentSignals = EnvironmentSignals(),
    ): AlertPlan {
        val current = _state.value
        val plan = alertCoordinator.evaluateFrame(
            detections = detections,
            tracks = tracks,
            risks = risks,
            environment = environment,
            preferences = AlertPreferences(
                audioEnabled = current.audioAlertsEnabled,
                vibrationEnabled = current.vibrationEnabled,
            ),
        )
        val previous = current.safetyMonitoring
        val deliveredCount = previous.deliveredAlertCount + plan.delivered.size
        update {
            copy(
                safetyMonitoring = SafetyMonitoringState(
                    hasReceivedFrame = true,
                    sceneComplexity = plan.sceneComplexity,
                    alertBurden = plan.alertBurden,
                    lastDeliveredAlert = plan.primary ?: previous.lastDeliveredAlert,
                    deliveredAlertCount = deliveredCount,
                ),
            )
        }
        plan.delivered.forEach { _alertEvents.tryEmit(it) }
        return plan
    }

    fun processSafetyFrame(frame: SafetyFrame): AlertPlan =
        processSafetyFrame(
            detections = frame.detections,
            tracks = frame.tracks,
            risks = frame.risks,
            environment = frame.environment,
        )

    /**
     * Production path: fetch Member 3 risks via the injected
     * [RiskInput] (e.g. BackendRiskGateway) and evaluate them with
     * the existing coordinator (dedup/burden logic unchanged).
     * With no backend configured, risks are empty -- the honest
     * no-inputs state, NEVER a fabricated LOW/safe result.
     * Call from a coroutine scope; the gateway itself performs
     * network IO on Dispatchers.IO, never the main thread.
     */
    suspend fun evaluateBackendFrame(
        detections: List<DetectionResult>,
        tracks: List<TrackResult>,
        environment: EnvironmentSignals = EnvironmentSignals(),
    ): AlertPlan {
        val risks = riskInput?.latestRisks() ?: emptyList()
        return processSafetyFrame(
            detections = detections,
            tracks = tracks,
            risks = risks,
            environment = environment,
        )
    }

    fun resetSafetyMonitoring() {
        alertCoordinator.reset()
        update {
            copy(safetyMonitoring = SafetyMonitoringState())
        }
    }

    private inline fun update(transform: AppUiState.() -> AppUiState) {
        _state.value = _state.value.transform()
    }
}
