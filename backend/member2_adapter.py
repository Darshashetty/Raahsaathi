"""Adapter: Member 2 FrameTrackingResult -> Member 3 /analyze-frame payload.

Stage 3B-2 integration seam. Member 2's `FrameTrackingResult.to_dict()`
shape (frame_index / tracks[].{track_id, object_class, bbox{x1..},
distance_meters, distance_is_estimate, ...}) does NOT match the
Member 3 request schema, so this adapter converts field-by-field.
It is deliberately duck-typed (attribute/dict access only) and does
NOT import member2_tracking or supervision: the backend service must
stay runnable without Member 2's heavy stack installed.

Distance provenance (safety-critical):
- Member 2 distance estimates (pinhole height-prior) are labelled
  `is_estimate=True` -> mapped to distance_source="estimated".
  NEVER "sensor": Member 2's models carry no physical-sensor
  provenance field, so this adapter cannot prove a measurement and
  therefore never emits "sensor" from Member 2 data.
- An estimate flagged is_estimate=False still has no sensor
  provenance in this contract -> mapped to "unknown" (echoed but
  untrusted; backend scores UNKNOWN). Provenance must be upgraded
  in the Member 2 model itself before "sensor" can ever be emitted.
- No distance -> distance_m=None, distance_source="unknown".
- Relative monocular depth (Member 1) is never consulted here and
  never converted to metres.

Malformed inputs (non-finite/bool/string numerics, blank classes,
reversed boxes, negative timestamps, wrong types) raise
TypeError/ValueError with context -- nothing is silently corrected,
dropped, or invented. Member 3's own Pydantic validation remains
the final gate.
"""

import math
from typing import Any, Optional


def _get(obj: Any, name: str, context: str):
    """Read attribute-or-key `name` from a model object or dict."""
    if isinstance(obj, dict):
        if name in obj:
            return obj[name]
        raise TypeError(f"{context}: missing required field {name!r}")
    if hasattr(obj, name):
        return getattr(obj, name)
    raise TypeError(
        f"{context}: expected object/dict with {name!r}, got {type(obj).__name__}"
    )


def _finite_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number, got {value!r}")
    if not math.isfinite(value):
        raise ValueError(f"{field} must be finite, got {value!r}")
    return float(value)


def _validate_timestamp(value: Any, field: str) -> Optional[float]:
    if value is None:
        return None
    ts = _finite_number(value, field)
    if ts < 0:
        raise ValueError(f"{field} must be >= 0, got {value!r}")
    return ts


def track_to_member3_detection(track: Any, timestamp_s: Optional[float] = None) -> dict:
    """Convert one Member 2 Track (object or dict) to a backend detection dict."""
    context = "track"
    track_id_raw = _get(track, "track_id", context)
    if isinstance(track_id_raw, bool) or not isinstance(track_id_raw, int):
        raise ValueError(f"track.track_id must be an int, got {track_id_raw!r}")
    if track_id_raw < 0:
        raise ValueError(f"track.track_id must be >= 0, got {track_id_raw!r}")

    object_class = _get(track, "object_class", context)
    if not isinstance(object_class, str) or not object_class.strip():
        raise ValueError(f"track.object_class must be a non-empty string, got {object_class!r}")

    confidence = _finite_number(_get(track, "confidence", context), "track.confidence")
    if not 0.0 <= confidence <= 1.0:
        raise ValueError(f"track.confidence must be in [0, 1], got {confidence!r}")

    bbox = _get(track, "bbox", context)
    x_min = _finite_number(_get(bbox, "x1", "track.bbox"), "track.bbox.x1") \
        if not isinstance(bbox, dict) else _finite_number(bbox.get("x1"), "track.bbox.x1")
    y_min = _finite_number(_get(bbox, "y1", "track.bbox"), "track.bbox.y1") \
        if not isinstance(bbox, dict) else _finite_number(bbox.get("y1"), "track.bbox.y1")
    x_max = _finite_number(_get(bbox, "x2", "track.bbox"), "track.bbox.x2") \
        if not isinstance(bbox, dict) else _finite_number(bbox.get("x2"), "track.bbox.x2")
    y_max = _finite_number(_get(bbox, "y2", "track.bbox"), "track.bbox.y2") \
        if not isinstance(bbox, dict) else _finite_number(bbox.get("y2"), "track.bbox.y2")
    if x_max <= x_min or y_max <= y_min:
        raise ValueError(
            f"track.bbox must have positive width/height, got x1={x_min} y1={y_min} x2={x_max} y2={y_max}"
        )

    # --- Distance provenance (see module docstring) ---
    distance_m: Optional[float] = None
    distance_source = "unknown"
    distance = track.get("distance") if isinstance(track, dict) else getattr(track, "distance", None)
    # Dict tracks from Track.to_dict() carry flattened fields instead.
    if distance is None and isinstance(track, dict) and track.get("distance_meters") is not None:
        distance = {
            "meters": track.get("distance_meters"),
            "is_estimate": track.get("distance_is_estimate"),
        }
    if distance is not None:
        meters = _finite_number(_get(distance, "meters", "track.distance"),
                                  "track.distance.meters")
        if meters < 0:
            raise ValueError(f"track.distance.meters must be >= 0, got {meters!r}")
        is_estimate = _get(distance, "is_estimate", "track.distance") \
            if not isinstance(distance, dict) else distance.get("is_estimate")
        distance_m = meters
        # Member 2 has no sensor-provenance field: NEVER emit "sensor".
        # is_estimate=True -> "estimated"; anything else is unproven
        # provenance -> "unknown" (echoed, untrusted).
        distance_source = "estimated" if is_estimate is True else "unknown"

    entry: dict[str, Any] = {
        "object_name": object_class.strip(),
        "confidence": confidence,
        "distance_m": distance_m,
        "distance_source": distance_source,
        "tracking_id": track_id_raw,
        "bounding_box": {"x_min": x_min, "y_min": y_min, "x_max": x_max, "y_max": y_max},
    }
    validated_ts = _validate_timestamp(timestamp_s, "timestamp")
    if validated_ts is not None:
        entry["timestamp"] = validated_ts
    return entry


def frame_tracking_to_member3_payload(
    result: Any, frame_id: Optional[str] = None
) -> dict:
    """Convert a Member 2 FrameTrackingResult to a /analyze-frame payload.

    `frame_id` is producer identity the Member 2 model does not
    carry; when omitted it is derived deterministically from the
    frame index (`member2-<index>`) -- a label, not a measurement.
    Empty tracks yield a valid empty-detections payload. The frame
    timestamp (result.timestamp_s) is validated (>= 0, finite) and
    applied to the frame and every detection (one capture instant).
    """
    if result is None:
        raise TypeError("expected a FrameTrackingResult, got None")
    context = "frame_tracking_result"
    tracks = _get(result, "tracks", context)
    if tracks is None or isinstance(tracks, (str, bytes)) or not hasattr(tracks, "__iter__"):
        raise TypeError(f"frame_tracking_result.tracks must be a sequence, got {type(tracks).__name__}")
    frame_index = _get(result, "frame_index", context)
    if isinstance(frame_index, bool) or not isinstance(frame_index, int) or frame_index < 0:
        raise ValueError(f"frame_index must be a non-negative int, got {frame_index!r}")
    timestamp_raw = _get(result, "timestamp_s", context) \
        if (isinstance(result, dict) and "timestamp_s" in result) or hasattr(result, "timestamp_s") else None
    frame_timestamp = _validate_timestamp(timestamp_raw, "timestamp_s")

    if frame_id is None:
        frame_id = f"member2-{frame_index}"
    elif not isinstance(frame_id, str) or not frame_id.strip():
        raise ValueError(f"frame_id must be a non-empty string, got {frame_id!r}")

    detections = []
    for index, track in enumerate(tracks):
        try:
            detections.append(track_to_member3_detection(track, frame_timestamp))
        except (TypeError, ValueError) as exc:
            raise type(exc)(f"tracks[{index}]: {exc}") from exc

    payload: dict[str, Any] = {"frame_id": frame_id, "detections": detections}
    if frame_timestamp is not None:
        payload["timestamp"] = frame_timestamp
    return payload
