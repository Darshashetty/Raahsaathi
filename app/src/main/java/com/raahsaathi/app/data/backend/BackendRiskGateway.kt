package com.raahsaathi.app.data.backend

import com.raahsaathi.app.domain.contracts.DetectionInput
import com.raahsaathi.app.domain.contracts.RiskInput
import com.raahsaathi.app.domain.contracts.RiskResult
import com.raahsaathi.app.domain.contracts.TrackingInput
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** Raised for non-2xx backend responses; caught by the gateway. */
class BackendUnavailableException(message: String, cause: Throwable? = null) :
    Exception(message, cause)

/**
 * Backend endpoint configuration. The base URL is always supplied
 * explicitly by the caller -- there is deliberately NO localhost
 * default: on a physical device 127.0.0.1 is the phone itself.
 * Development backends are LAN-only cleartext HTTP; never expose
 * this prototype backend to the public internet. No credentials
 * or secrets are involved (LAN prototype, no auth).
 */
data class BackendConfig(val baseUrl: String) {
    init {
        require(baseUrl.isNotBlank()) { "backend baseUrl must not be blank" }
    }

    fun analyzeFrameUrl(): String = baseUrl.trimEnd('/') + "/analyze-frame"

    companion object {
        /** Android emulator: 10.0.2.2 aliases the host machine. */
        fun emulator(): BackendConfig = BackendConfig("http://10.0.2.2:8001")

        /** Physical device on the same Wi-Fi: pass the PC's LAN IP/host. */
        fun physicalDevice(lanHost: String): BackendConfig {
            require(lanHost.isNotBlank()) {
                "lanHost required: on a physical device 127.0.0.1 is the phone itself, use the PC LAN IP"
            }
            return BackendConfig("http://${lanHost.trim()}:8001")
        }
    }
}

/**
 * Production [RiskInput] backed by the Member 3 FastAPI service.
 *
 * Builds an `/analyze-frame` request from the current detection +
 * tracking inputs, posts it on Dispatchers.IO (the main thread is
 * never blocked), and maps the response to Member 4 [RiskResult]s
 * via [BackendRiskMapper]. Member 4's coordinator then deduplicates
 * and prioritises alerts -- repeated polling of the same tracked
 * hazard is suppressed there, not here.
 *
 * Failure contract: any transport/HTTP/parse failure returns an
 * EMPTY risk list and records [lastError]. Empty-never-means-safe:
 * the UI/coordinator remain in their honest "not receiving inputs"
 * state; a fabricated LOW result is never produced.
 */
class BackendRiskGateway(
    private val config: BackendConfig,
    private val detectionInput: DetectionInput,
    private val trackingInput: TrackingInput,
    private val frameIdProvider: () -> String = { "android-" + System.currentTimeMillis() },
    private val timeoutMs: Int = 5_000,
) : RiskInput {

    @Volatile
    var lastError: String? = null
        private set

    override suspend fun latestRisks(): List<RiskResult> = withContext(Dispatchers.IO) {
        try {
            val detections = detectionInput.latestDetections()
            val tracks = trackingInput.latestTracks()
            val request = BackendRiskMapper.buildRequest(
                frameId = frameIdProvider(),
                detections = detections,
                tracks = tracks,
            )
            val responseJson = postJson(
                url = config.analyzeFrameUrl(),
                body = BackendJson.toJsonString(request),
            )
            val risks = BackendRiskMapper.toRiskResults(
                BackendJson.parseProcessedDetections(responseJson)
            )
            lastError = null
            risks
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            lastError = e.message ?: e.javaClass.simpleName
            emptyList()
        }
    }

    private fun postJson(url: String, body: String): String {
        val connection = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = timeoutMs
            readTimeout = timeoutMs
            doOutput = true
            setRequestProperty("Content-Type", "application/json")
            setRequestProperty("Accept", "application/json")
        }
        try {
            connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            val code = connection.responseCode
            val text = (if (code in 200..299) connection.inputStream else connection.errorStream)
                ?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
            if (code !in 200..299) {
                throw BackendUnavailableException("backend HTTP $code: ${text.take(200)}")
            }
            return text
        } catch (e: BackendUnavailableException) {
            throw e
        } catch (e: IOException) {
            throw BackendUnavailableException("backend unreachable at $url: ${e.message}", e)
        } finally {
            connection.disconnect()
        }
    }
}
