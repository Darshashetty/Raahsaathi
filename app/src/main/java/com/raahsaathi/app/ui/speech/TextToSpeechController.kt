package com.raahsaathi.app.ui.speech

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import com.raahsaathi.app.ui.viewmodel.AppLanguage
import java.util.Locale

class TextToSpeechController(
    context: Context,
    private val onReady: (Boolean) -> Unit,
) : TextToSpeech.OnInitListener {
    private val mainHandler = Handler(Looper.getMainLooper())
    private var engine: TextToSpeech? = TextToSpeech(context.applicationContext, this)
    private var ready = false

    override fun onInit(status: Int) {
        ready = status == TextToSpeech.SUCCESS
        onReady(ready)
    }

    fun speak(
        text: String,
        language: AppLanguage,
        onComplete: (Boolean) -> Unit,
    ) {
        val currentEngine = engine
        if (!ready || currentEngine == null) {
            completeOnMain(onComplete, false)
            return
        }

        val locale = Locale.forLanguageTag(language.languageTag)
        val languageStatus = currentEngine.setLanguage(locale)
        if (languageStatus == TextToSpeech.LANG_MISSING_DATA ||
            languageStatus == TextToSpeech.LANG_NOT_SUPPORTED
        ) {
            completeOnMain(onComplete, false)
            return
        }

        currentEngine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(utteranceId: String?) = Unit

            override fun onDone(utteranceId: String?) {
                completeOnMain(onComplete, true)
            }

            @Deprecated("Deprecated by the Android TTS API")
            override fun onError(utteranceId: String?) {
                completeOnMain(onComplete, false)
            }
        })
        val result = currentEngine.speak(
            text,
            TextToSpeech.QUEUE_FLUSH,
            null,
            "raahsaathi-response",
        )
        if (result == TextToSpeech.ERROR) completeOnMain(onComplete, false)
    }

    fun stop() {
        engine?.stop()
    }

    fun close() {
        engine?.shutdown()
        engine = null
    }

    private fun completeOnMain(callback: (Boolean) -> Unit, success: Boolean) {
        mainHandler.post { callback(success) }
    }
}
