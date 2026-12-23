"""Adapter: PerceptionResult -> Member 3 /analyze-frame payload.

Member 2 seam: tracking IDs and metric distances are supplied by
the caller (future tracking/distance module); perception alone
never fabricates them. Relative depth stats are NOT mapped to
distance_m -- monocular depth is not a measurement in metres.
When no metric distance is supplied, distance_m stays None and
distance_source is omitted/unknown, which the backend scores
UNKNOWN rather than guessing.
"""

from typing import Optional

from perception.contracts import PerceptionResult


def to_member3_frame_payload(
    result: PerceptionResult,
    frame_id: str,
    timestamp: Optional[float] = None,
    tracking_ids: Optional[list[Optional[int]]] = None,
    metric_distances: Optional[dict[int, tuple[float, str]]] = None,
) -> dict:
    """Build a POST /analyze-frame JSON payload from a perception run.

    tracking_ids: parallel to result.detections (Member 2 output).
    metric_distances: {detection_index: (distance_m, distance_source)}
    from Member 2 / a real sensor -- the ONLY source of distance_m.
    """
    detections = []
    for index, det in enumerate(result.detections):
        entry: dict = {
            "object_name": det.class_name,
            "confidence": det.confidence,
            "bounding_box": det.bbox.to_dict(),
        }
        if det.path_overlap_fraction is not None:
            entry["path_overlap_fraction"] = det.path_overlap_fraction
        if metric_distances and index in metric_distances:
            distance_m, distance_source = metric_distances[index]
            entry["distance_m"] = distance_m
            entry["distance_source"] = distance_source
        else:
            entry["distance_m"] = None
        if tracking_ids is not None and index < len(tracking_ids):
            entry["tracking_id"] = tracking_ids[index]
        detections.append(entry)

    payload: dict = {
        "frame_id": frame_id,
        "detections": detections,
        "perception_processing_ms": result.inference_ms,
        # Segmentation reliability gate for the backend: "unavailable"
        # when no walkability summary exists, else its reliability
        # (pipeline already suppresses overlap for low reliability;
        # the backend re-checks as defence in depth).
        "walkability_reliability": (
            result.walkability.reliability
            if result.walkability.available
            else "unavailable"
        ),
    }
    if timestamp is not None:
        payload["timestamp"] = timestamp
    return payload
