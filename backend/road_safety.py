"""RaahSaathi road-safety module (Phase 9).

Sits ON TOP of the existing pipeline -- it contains no detection
code of its own (YOLO lives with the AI team and delivers structured
JSON). Inputs are detections already assessed by Phase 2
(risk_assessment.assess_risk); this module only re-interprets them
through road-specific categories and messages.

SAFETY RULES (non-negotiable, see docs/road-safety.md):
  * NEVER tell the user to cross the road.
  * A green-appearing light in one camera frame is NEVER presented
    as "safe to cross" -- states change, lights can be occluded,
    and one frame may show a different direction's signal.
  * Uncertainty (unknown colour, low confidence, conflicting
    signals) is reported as uncertainty, never hidden.
  * This prototype replaces neither a white cane, a guide dog,
    nor mobility training. Risk thresholds are the experimental
    Phase 2 prototype values, not safety-certified limits.
"""

from dataclasses import dataclass
from typing import Optional

from backend.risk_assessment import (
    MOVING_VEHICLE_OBJECTS,
    PERSON_OBJECTS,
    STATIC_OBSTACLE_OBJECTS,
    RiskLevel,
    RiskResult,
)

# Priority numbers copied from Member 4's alert manager (removed from
# the Member 3 branch, preserved in backup): lower = more urgent.
# Kept locally so road safety does not depend on Member 4 code.
PRIORITY_BY_RISK_LEVEL = {
    RiskLevel.HIGH: 1,
    RiskLevel.MEDIUM: 2,
    RiskLevel.LOW: 3,
    RiskLevel.UNKNOWN: 4,
}


# --- Road vocabulary (configurable prototype labels) ---------------------------
# Labels are matched case-insensitively after stripping spaces. The AI
# team must emit labels in these terms (or extend these sets in exactly
# one place -- here -- when their model's label set is finalised).
TRAFFIC_LIGHT_OBJECTS = {"traffic light", "traffic signal", "signal light"}
PEDESTRIAN_CROSSING_OBJECTS = {
    "pedestrian crossing", "zebra crossing", "crosswalk",
}
TRAFFIC_SIGN_OBJECTS = {
    "traffic sign", "road sign", "stop sign", "yield sign",
    "speed limit sign", "warning sign", "direction sign",
    "signboard", "sign board",
}
EXTRA_ROAD_OBSTACLES = {
    "pothole", "debris", "rock", "barrier", "barricade",
    "speed bump", "speed breaker", "roadblock", "fallen object",
}


@dataclass
class AssessedRoadDetection:
    """One detection plus its Phase 2 risk result (the module input)."""

    object_name: str
    confidence: float
    distance_m: Optional[float]
    signal_state: Optional[str]  # red|amber|green|off|unknown|None
    risk: RiskResult


@dataclass
class RoadHazard:
    """One road-relevant item with Android-ready instructions."""

    object_name: str
    category: str  # traffic_light|traffic_sign|pedestrian_crossing|vehicle|pedestrian|road_obstacle
    risk_level: RiskLevel
    confidence: float
    distance_m: Optional[float]
    signal_state: Optional[str]
    message: str
    speak: bool
    vibrate: bool
    vibration_pattern: str
    uncertainty: bool
    uncertainty_reason: Optional[str] = None
    # Reliability of distance_m, echoed from the Phase 2 risk result:
    # sensor (measured) | estimated | unknown | None (not reported).
    # An estimated distance is never relabelled as measured.
    distance_source: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "object": self.object_name,
            "category": self.category,
            "risk_level": self.risk_level.value,
            "confidence": round(self.confidence, 4),
            "distance_m": self.distance_m,
            "distance_source": self.distance_source,
            "signal_state": self.signal_state,
            "message": self.message,
            "speak": self.speak,
            "vibrate": self.vibrate,
            "vibration_pattern": self.vibration_pattern,
            "uncertainty": self.uncertainty,
            "uncertainty_reason": self.uncertainty_reason,
        }


@dataclass
class RoadSafetyResult:
    """Structured road-safety assessment of one frame."""

    frame_id: str
    hazards: list[RoadHazard]
    category_counts: dict[str, int]
    vehicle_count: int
    pedestrian_count: int
    pedestrian_crossing_present: bool
    traffic_light_summary: str  # red|amber|green|conflicting|unknown|none
    highest_risk_level: Optional[str]
    summary: str
    uncertainty_notes: list[str]
    # Additive frame-reliability fields (defaulted: direct callers and
    # older tests constructing/checking results are unaffected).
    timestamp: Optional[float] = None
    stale_detection_count: int = 0

    def to_dict(self) -> dict:
        return {
            "frame_id": self.frame_id,
            "hazards": [h.to_dict() for h in self.hazards],
            "category_counts": self.category_counts,
            "vehicle_count": self.vehicle_count,
            "pedestrian_count": self.pedestrian_count,
            "pedestrian_crossing_present": self.pedestrian_crossing_present,
            "traffic_light_summary": self.traffic_light_summary,
            "highest_risk_level": self.highest_risk_level,
            "summary": self.summary,
            "uncertainty_notes": self.uncertainty_notes,
            "timestamp": self.timestamp,
            "stale_detection_count": self.stale_detection_count,
        }


def road_category(object_name: str) -> str:
    """Classify a detector label into a road category (or 'other').

    Vehicle/person/static-obstacle sets are REUSED from
    risk_assessment by import -- there is one definition of those
    vocabularies in the codebase, here and in Phase 2.
    """
    label = object_name.strip().lower()
    if label in TRAFFIC_LIGHT_OBJECTS:
        return "traffic_light"
    if label in PEDESTRIAN_CROSSING_OBJECTS:
        return "pedestrian_crossing"
    if label in TRAFFIC_SIGN_OBJECTS:
        return "traffic_sign"
    if label in MOVING_VEHICLE_OBJECTS:
        return "vehicle"
    if label in PERSON_OBJECTS:
        return "pedestrian"
    if label in STATIC_OBSTACLE_OBJECTS or label in EXTRA_ROAD_OBSTACLES:
        return "road_obstacle"
    return "other"


def _vibration(level: RiskLevel) -> tuple[bool, str]:
    """Same pattern vocabulary as the alert manager (Android maps it)."""
    if level == RiskLevel.HIGH:
        return True, "long_repeated"
    if level == RiskLevel.MEDIUM:
        return True, "short_double"
    return False, "none"


def _hazard_for(item: AssessedRoadDetection, category: str) -> Optional[RoadHazard]:
    """Build the road hazard/message for one item, or None for 'other'."""
    if category == "other":
        return None  # generic objects are handled by /analyze-frame alerts

    level = item.risk.risk_level
    name = item.object_name.strip()
    state = (item.signal_state or "unknown").strip().lower()

    def make(message, speak, vibrate, pattern, uncertainty=False, reason=None):
        return RoadHazard(
            object_name=name,
            category=category,
            risk_level=level,
            confidence=item.confidence,
            distance_m=item.distance_m,
            distance_source=item.risk.distance_source,
            signal_state=item.signal_state,
            message=message,
            speak=speak,
            vibrate=vibrate,
            vibration_pattern=pattern,
            uncertainty=uncertainty,
            uncertainty_reason=reason,
        )

    # UNKNOWN risk covers missing distance and low confidence: report
    # uncertainty for every road category, with no safety claim.
    if level == RiskLevel.UNKNOWN:
        return make(
            f"Unable to assess {name} on the road.",
            speak=False, vibrate=False, pattern="none",
            uncertainty=True, reason=item.risk.reason,
        )

    vibrate, pattern = _vibration(level)

    if category == "traffic_light":
        single_frame = "Signal state from a single camera frame; signals change and may be occluded."
        if state == "red":
            return make("Red traffic light ahead. Do not cross.",
                        True, vibrate, pattern, True, single_frame)
        if state == "amber":
            return make("Amber traffic light ahead. Wait.",
                        True, vibrate, pattern, True, single_frame)
        if state == "green":
            # NEVER a crossing instruction -- green is informational,
            # unverified for the user's direction, and may change.
            return make(
                "Traffic light ahead appears green. Camera detection "
                "alone does not confirm crossing is safe.",
                True, False, "none", True, single_frame,
            )
        return make(
            "Traffic light detected, but its colour could not be confirmed.",
            True, False, "none", True,
            "No reliable signal colour reported (unknown/off/missing).",
        )

    if category == "pedestrian_crossing":
        return make(
            "Pedestrian crossing detected ahead. Camera detection "
            "alone does not confirm crossing is safe.",
            True, False, "none", True,
            "A crossing marking does not show current traffic conditions.",
        )

    if category == "traffic_sign":
        return make(f"{name.title()} detected ahead.",
                    False, False, "none")

    if category == "vehicle":
        if level == RiskLevel.HIGH:
            return make("Warning! Vehicle very close.", True, True, "long_repeated")
        if level == RiskLevel.MEDIUM:
            return make("Caution! Vehicle ahead.", True, True, "short_double")
        return make("Vehicle nearby.", False, False, "none")

    if category == "pedestrian":
        if level == RiskLevel.HIGH:
            return make("Warning! Person very close.", True, True, "long_repeated")
        if level == RiskLevel.MEDIUM:
            return make("Caution! Person ahead.", True, True, "short_double")
        return make("Person nearby.", False, False, "none")

    # road_obstacle -- wording mirrors the Phase 3 alert messages.
    if level == RiskLevel.HIGH:
        return make("Warning! Obstacle very close.", True, True, "long_repeated")
    if level == RiskLevel.MEDIUM:
        return make("Caution! Object ahead.", True, True, "short_double")
    return make(f"{name} nearby.", False, False, "none")


def assess_road_scene(
    frame_id: str,
    items: list[AssessedRoadDetection],
    timestamp: Optional[float] = None,
    stale_detection_count: int = 0,
) -> RoadSafetyResult:
    """Assess one frame's road hazards from already-risk-assessed items.

    Empty input is valid (a frame with no road objects): hazards are
    empty, traffic_light_summary is 'none', and the summary says so.
    `timestamp`/`stale_detection_count` are frame-reliability facts
    computed by the API layer (same rules as /analyze-frame) and are
    echoed in the result; staleness itself is applied to each item's
    RiskResult by the caller before this function sees it.
    """
    hazards: list[RoadHazard] = []
    category_counts: dict[str, int] = {}
    # Traffic-light observations split by reliability. A light is
    # UNRELIABLE when its Phase 2 risk collapsed to UNKNOWN -- low
    # confidence, missing distance, unknown distance source, or a
    # stale detection (the API layer forces UNKNOWN for those; see
    # main._assess_detection). Unreliable colours must never surface
    # as an unqualified red/amber/green summary (audit finding H1).
    reliable_signals: list[str] = []
    traffic_light_count = 0
    unreliable_light_count = 0

    for item in items:
        category = road_category(item.object_name)
        category_counts[category] = category_counts.get(category, 0) + 1
        if category == "traffic_light":
            traffic_light_count += 1
            state = (item.signal_state or "unknown").strip().lower()
            if item.risk.risk_level == RiskLevel.UNKNOWN:
                unreliable_light_count += 1
            elif state in ("red", "amber", "green"):
                reliable_signals.append(state)
        hazard = _hazard_for(item, category)
        if hazard is not None:
            hazards.append(hazard)

    # Most urgent first, reusing the alert manager's priority numbers.
    hazards.sort(key=lambda h: PRIORITY_BY_RISK_LEVEL[h.risk_level])

    # Traffic-light summary derives ONLY from reliable observations:
    # conflicting reliable colours must NEVER resolve to a single
    # "go" interpretation, and lights whose reliability cannot be
    # established report "unknown", never a bare colour.
    known = set(reliable_signals)
    if traffic_light_count == 0:
        light_summary = "none"
    elif len(known) > 1:
        light_summary = "conflicting"
    elif known:
        light_summary = next(iter(known))
    else:
        light_summary = "unknown"

    uncertainty_notes: list[str] = []
    if traffic_light_count:
        uncertainty_notes.append(
            "Traffic light state comes from camera detection in a "
            "single frame; it may change, be occluded, or belong to "
            "a different direction. It never confirms crossing is safe."
        )
    if unreliable_light_count:
        uncertainty_notes.append(
            "Some traffic-light detections were unreliable (low "
            "confidence, stale, or missing/unknown-source distance) "
            "and were excluded from the signal summary; if no reliable "
            "colour is reported, treat the signal state as unknown."
        )
    if light_summary == "conflicting":
        uncertainty_notes.append(
            "Multiple signal colours were detected; treat the "
            "crossing situation as unknown."
        )
    if any(h.uncertainty for h in hazards):
        uncertainty_notes.append(
            "Some road items are uncertain (missing distance, low "
            "confidence, or unconfirmed state) and were not assessed."
        )

    highest = hazards[0].risk_level.value if hazards else None

    if not items:
        summary = "No road objects detected in this frame."
    elif hazards:
        summary = (
            f"{len(hazards)} road item(s) reported; "
            f"highest risk {highest}."
        )
    else:
        summary = "No road-specific hazards; generic objects only."

    return RoadSafetyResult(
        frame_id=frame_id,
        hazards=hazards,
        category_counts=category_counts,
        vehicle_count=category_counts.get("vehicle", 0),
        pedestrian_count=category_counts.get("pedestrian", 0),
        pedestrian_crossing_present=category_counts.get("pedestrian_crossing", 0) > 0,
        traffic_light_summary=light_summary,
        highest_risk_level=highest,
        summary=summary,
        uncertainty_notes=uncertainty_notes,
        timestamp=timestamp,
        stale_detection_count=stale_detection_count,
    )
