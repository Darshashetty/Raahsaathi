package com.raahsaathi.app.data

data class AssistantReply(
    val text: String,
    val navigationRoute: String? = null,
)

class MockAssistantRepository {
    fun answerFor(request: String): AssistantReply {
        val normalized = request.trim().lowercase()
        val target = when {
            "glasses" in normalized -> "smart-glasses" to "Opening smart glasses. No glasses are connected."
            "safety" in normalized -> "safety-monitoring" to "Opening safety monitoring. Live detection is not active."
            "read text" in normalized || "ocr" in normalized -> "ocr" to "Opening text reading. OCR is not integrated."
            "emergency" in normalized || "sos" in normalized -> "emergency-sos" to "Opening emergency help. No call or alert will be sent automatically."
            "language" in normalized -> "language-selection" to "Opening language selection."
            "settings" in normalized -> "accessible-settings" to "Opening settings."
            "home" in normalized -> "accessible-home" to "Opening accessible home."
            else -> null
        }
        return if (target == null) {
            AssistantReply(
                "Your request was received. Live scene understanding and the assistant service are not connected yet.",
            )
        } else {
            AssistantReply(
                text = target.second,
                navigationRoute = target.first,
            )
        }
    }
}
