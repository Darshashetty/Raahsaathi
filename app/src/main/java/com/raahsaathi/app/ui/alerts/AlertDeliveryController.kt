package com.raahsaathi.app.ui.alerts

import android.content.Context
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import com.raahsaathi.app.domain.alerting.AlertDecision
import com.raahsaathi.app.domain.alerting.AlertPriority
import com.raahsaathi.app.ui.speech.TextToSpeechController
import com.raahsaathi.app.ui.viewmodel.AppLanguage

class AlertDeliveryController(context: Context) {
    private val appContext = context.applicationContext
    private val toneGeneratorDelegate = lazy(LazyThreadSafetyMode.SYNCHRONIZED) {
        runCatching {
            ToneGenerator(AudioManager.STREAM_ALARM, TONE_VOLUME)
        }.getOrNull()
    }
    private val toneGenerator: ToneGenerator?
        get() = toneGeneratorDelegate.value
    @Volatile
    private var closed = false

    fun deliver(
        decision: AlertDecision,
        language: AppLanguage,
        ttsController: TextToSpeechController,
    ) {
        if (closed) return
        if (decision.playShortSound) {
            playTone()
        }
        if (decision.vibrate) {
            vibrate(critical = decision.priority == AlertPriority.CRITICAL)
        }
        val spoken = decision.spokenText?.takeIf { it.isNotBlank() }
        if (spoken != null) {
            ttsController.speak(spoken, language) { success ->
                if (!success) playTone()
            }
        }
    }

    fun close() {
        closed = true
        if (toneGeneratorDelegate.isInitialized()) {
            runCatching { toneGeneratorDelegate.value?.release() }
        }
    }

    private fun playTone() {
        if (closed) return
        runCatching {
            toneGenerator?.startTone(
                ToneGenerator.TONE_PROP_BEEP2,
                SHORT_TONE_DURATION_MS,
            )
        }
    }

    private fun vibrate(critical: Boolean) {
        val vibrator = resolveVibrator() ?: return
        if (!vibrator.hasVibrator()) return
        runCatching {
            val effect = if (critical) {
                VibrationEffect.createWaveform(CRITICAL_PATTERN, -1)
            } else {
                VibrationEffect.createOneShot(ROUTINE_VIBRATION_MS, VibrationEffect.DEFAULT_AMPLITUDE)
            }
            vibrator.vibrate(effect)
        }
    }

    private fun resolveVibrator(): Vibrator? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val manager = appContext.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager
            manager?.defaultVibrator
        } else {
            @Suppress("DEPRECATION")
            appContext.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
        }

    companion object {
        private const val TONE_VOLUME = 100
        private const val SHORT_TONE_DURATION_MS = 250
        private const val ROUTINE_VIBRATION_MS = 180L
        private val CRITICAL_PATTERN = longArrayOf(0L, 300L, 150L, 300L)
    }
}
