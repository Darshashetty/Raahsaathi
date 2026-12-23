"""Advanced danger intelligence (Member 3, Part 6).

Additive intelligence layer ON TOP of the unchanged Phase 2 risk
engine (backend/risk_assessment.py owns HIGH/MEDIUM/LOW/UNKNOWN).
This module consumes risk results plus Member 1/2 context
(path overlap, tracking IDs, metric distances, timestamps) and
produces, for Member 4:

- path-centric classification (outside path / partial / blocking /
  unknown) + warning priority + uncertainty flag
- risk trends across frames (new / persistent / increasing /
  decreasing / disappeared / stale) -- consumes Member 2 tracking
  IDs, never creates its own
- predictive hazard estimates (velocity / time-to-collision) ONLY
  when two reliable observations make the arithmetic justified;
  otherwise an explicit UNKNOWN prediction with a reason
- scene-complexity metadata (raw counts Member 4's cognitive-load
  work can consume; no cognitive/alert logic lives here)
"""

import math
import threading
from dataclasses import dataclass, field
from typing import Optional

from backend.schemas import (
    FRAME_DETECTION_STALENESS_LIMIT_SECONDS,
    detection_is_stale,
)

# --- Path-overlap thresholds (prototype values, not safety limits) -------------
PATH_PARTIAL_OVERLAP = 0.25    # >= -> partially obstructing the path
PATH_BLOCKING_OVERLAP = 0.5    # >= -> blocking the potential path

RISK_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}  # UNKNOWN has no rank
WARNING_PRIORITY_BY_RISK = {"HIGH": 1, "MEDIUM": 2, "LOW": 3, "UNKNOWN": 4}


def effective_path_overlap(
    overlap: Optional[float], walkability_reliability: Optional[str]
) -> Optional[float]:
    """Gate producer-supplied overlap on segmentation reliability.

    Defence in depth at the Member 3 boundary: even if a producer
    computed an overlap fraction from unreliable segmentation, a
    `low`/`unavailable`/`unknown` reliability discards it to None
    (unknown path relation) -- never trusting surviving pixels and
    never fabricating 0.0. Adequate reliability (high/moderate) and
    legacy payloads without the field (None) preserve behaviour.
    """
    reliability = (walkability_reliability or "").strip().lower()
    if reliability in ("low", "unavailable", "unknown"):
        return None
    return overlap


def classify_path_overlap(overlap: Optional[float]) -> str:
    """Map a path-overlap fraction to a path status.

    None/invalid -> "unknown" (never assumed outside-path or safe).
    """
    if overlap is None or isinstance(overlap, bool) \
            or not isinstance(overlap, (int, float)) \
            or not math.isfinite(overlap) or not 0.0 <= overlap <= 1.0:
        return "unknown"
    if overlap >= PATH_BLOCKING_OVERLAP:
        return "blocking"
    if overlap >= PATH_PARTIAL_OVERLAP:
        return "partial"
    return "outside_path"


def warning_priority(risk_level: str, path_status: str) -> int:
    """Priority 1 (act first) .. 4 (least urgent) for Member 4.

    Base comes from risk level; a blocking path obstruction is
    promoted: HIGH/MEDIUM risk -> priority 1 (act first), while
    LOW/UNKNOWN blocking items -> priority 2 (they need attention
    precisely because they obstruct the path despite far/unreliable
    risk data).
    """
    priority = WARNING_PRIORITY_BY_RISK.get(risk_level, 4)
    if path_status == "blocking":
        priority = 1 if risk_level in ("HIGH", "MEDIUM") else 2
    return priority


# --- Observations, prediction, trends -------------------------------------------

@dataclass
class Observation:
    """One detection as seen by the trend/prediction layer."""

    tracking_id: Optional[int]
    risk_level: str
    distance_m: Optional[float]
    distance_source: Optional[str]
    timestamp: Optional[float]


@dataclass
class Prediction:
    """Motion prediction for one tracked object.

    status: approaching | receding | stationary | unknown.
    velocity/TTC are None unless two observations with reliable
    metric distances and monotonic timestamps justify them.
    """

    status: str = "unknown"
    velocity_mps: Optional[float] = None
    time_to_collision_s: Optional[float] = None
    reliability: str = "insufficient"  # sensor | estimated | insufficient
    reason: str = "insufficient data"

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "velocity_mps": self.velocity_mps,
            "time_to_collision_s": self.time_to_collision_s,
            "reliability": self.reliability,
            "reason": self.reason,
        }


def _finite_distance(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value)


def assess_prediction(previous: Optional[Observation],
                      current: Observation) -> Prediction:
    """Two-point motion estimate -- only when mathematically justified.

    Requires: same tracking history, both timestamps present with
    0 < dt <= staleness limit, both distances finite metric values
    with a stated source other than "unknown". Anything missing
    yields UNKNOWN with the reason -- velocity/direction/distance
    are never fabricated. TTC assumes linear motion (documented in
    `reason`); it is an estimate for Member 4, not a guarantee.
    """
    if previous is None:
        return Prediction(reason="no previous observation for this tracking_id")
    if current.timestamp is None or previous.timestamp is None:
        return Prediction(reason="timestamps missing; velocity cannot be estimated reliably")
    dt = current.timestamp - previous.timestamp
    # Reuse the frame staleness limit as the max plausible sampling gap.
    if dt <= 0 or dt > FRAME_DETECTION_STALENESS_LIMIT_SECONDS:
        return Prediction(reason=f"timestamps not usable for motion (dt={dt:.3g}s)")
    if not _finite_distance(current.distance_m) or not _finite_distance(previous.distance_m):
        return Prediction(reason="metric distance missing on one/both observations")
    sources = {previous.distance_source, current.distance_source}
    if sources & {"unknown", None}:
        return Prediction(reason="distance source unreliable/unspecified; motion not estimated")
    reliability = "sensor" if sources == {"sensor"} else "estimated"

    velocity = (current.distance_m - previous.distance_m) / dt
    if abs(velocity) < 1e-6:
        status, ttc = "stationary", None
    elif velocity < 0:
        status = "approaching"
        ttc = current.distance_m / abs(velocity)
    else:
        status, ttc = "receding", None
    return Prediction(
        status=status,
        velocity_mps=float(velocity),
        time_to_collision_s=float(ttc) if ttc is not None else None,
        reliability=reliability,
        reason=(
            f"two-point velocity over {dt:.3g}s from {reliability} distances; "
            "time-to-collision assumes linear motion"
        ),
    )


class FrameHistory:
    """Thread-safe per-tracking-id history for trend analysis.

    Consumes Member 2 tracking IDs only. State is intentionally
    minimal (last observation per id + previous frame's id set).
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._last_by_id: dict[int, Observation] = {}
        self._previous_frame_ids: set[int] = set()

    def reset(self) -> None:
        with self._lock:
            self._last_by_id.clear()
            self._previous_frame_ids.clear()

    def record_frame(
        self,
        frame_timestamp: Optional[float],
        observations: list[Observation],
    ) -> dict:
        """Fold one frame in; return the trend/prediction report."""
        trends: dict[str, str] = {}
        predictions: dict[str, dict] = {}
        stale_observations: list[int] = []
        untracked_count = 0
        current_ids: set[int] = set()

        with self._lock:
            for obs in observations:
                if obs.tracking_id is None:
                    untracked_count += 1
                    continue
                tid = obs.tracking_id
                current_ids.add(tid)
                if detection_is_stale(frame_timestamp, obs.timestamp):
                    stale_observations.append(tid)
                previous = self._last_by_id.get(tid)
                if previous is None:
                    trends[str(tid)] = "new"
                else:
                    prev_rank = RISK_RANK.get(previous.risk_level)
                    curr_rank = RISK_RANK.get(obs.risk_level)
                    if prev_rank is not None and curr_rank is not None \
                            and curr_rank > prev_rank:
                        trends[str(tid)] = "increasing"
                    elif prev_rank is not None and curr_rank is not None \
                            and curr_rank < prev_rank:
                        trends[str(tid)] = "decreasing"
                    else:
                        trends[str(tid)] = "persistent"
                predictions[str(tid)] = assess_prediction(previous, obs).to_dict()
                self._last_by_id[tid] = obs

            disappeared = sorted(self._previous_frame_ids - current_ids)
            self._previous_frame_ids = current_ids

        return {
            "trends": trends,
            "disappeared": disappeared,
            "stale_observations": sorted(stale_observations),
            "untracked_count": untracked_count,
            "predictions": predictions,
        }


def summarize_scene(
    detections_info: list[dict],
    perception_processing_ms: Optional[float] = None,
) -> dict:
    """Scene-complexity metadata for Member 4 (raw counts only).

    detections_info items: dicts with risk_level, path_status,
    confidence, is_stale, tracking_id, path_overlap_fraction.
    """
    count = len(detections_info)
    confidences = [d["confidence"] for d in detections_info
                   if isinstance(d.get("confidence"), (int, float))]
    path_known = [d for d in detections_info if d.get("path_status") != "unknown"]
    return {
        "object_count": count,
        "path_obstruction_count": sum(
            1 for d in detections_info if d.get("path_status") in ("blocking", "partial")
        ),
        "unknown_risk_count": sum(
            1 for d in detections_info if d.get("risk_level") == "UNKNOWN"
        ),
        "stale_detection_count": sum(
            1 for d in detections_info if d.get("is_stale")
        ),
        "untracked_count": sum(
            1 for d in detections_info if d.get("tracking_id") is None
        ),
        "average_confidence": (
            float(sum(confidences) / len(confidences)) if confidences else None
        ),
        "path_unknown_fraction": (
            float(len(detections_info) - len(path_known)) / count if count else None
        ),
        "perception_processing_ms": perception_processing_ms,
    }
