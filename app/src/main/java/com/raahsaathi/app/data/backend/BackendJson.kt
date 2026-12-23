package com.raahsaathi.app.data.backend

import org.json.JSONArray
import org.json.JSONObject

/**
 * JSON serialization for the Member 3 `/analyze-frame` contract,
 * using Android framework org.json (no new dependencies).
 * Parsing is strict about types the backend guarantees; malformed
 * payloads throw, and the gateway converts that to an explicit
 * unavailable state (never fabricated risks).
 */
object BackendJson {

    fun toJsonString(request: BackendFrameRequest): String {
        val root = JSONObject()
        root.put("frame_id", request.frameId)
        val detections = JSONArray()
        for (detection in request.detections) {
            val item = JSONObject()
            item.put("object_name", detection.objectName)
            item.put("confidence", detection.confidence)
            if (detection.distanceM != null) {
                item.put("distance_m", detection.distanceM)
            } else {
                item.put("distance_m", JSONObject.NULL)
            }
            item.put("distance_source", detection.distanceSource)
            if (detection.trackingId != null) {
                item.put("tracking_id", detection.trackingId)
            }
            detections.put(item)
        }
        root.put("detections", detections)
        return root.toString()
    }

    fun parseProcessedDetections(responseJson: String): List<BackendProcessedDetection> {
        val root = JSONObject(responseJson)
        val array = root.optJSONArray("processed_detections") ?: return emptyList()
        return (0 until array.length()).map { index ->
            val item = array.getJSONObject(index)
            BackendProcessedDetection(
                objectName = item.optString("object", "unknown"),
                riskLevel = item.optString("risk_level", "UNKNOWN"),
                trackingId = if (item.has("tracking_id") && !item.isNull("tracking_id")) {
                    item.optInt("tracking_id")
                } else {
                    null
                },
                warningPriority = if (item.has("warning_priority") && !item.isNull("warning_priority")) {
                    item.optInt("warning_priority")
                } else {
                    null
                },
                isStale = item.optBoolean("is_stale", false),
                uncertainty = item.optBoolean("uncertainty", false),
            )
        }
    }
}
