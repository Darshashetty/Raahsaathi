"""RaahSaathi risk-assessment engine (Phase 2).

Pure logic only: no FastAPI, no HTTP, no camera. It receives plain
values and returns a RiskResult, so it can be unit-tested without a
server and reused by the API / AI / Android teams.

SAFETY NOTE: every threshold below is a CONFIGURABLE PROTOTYPE value
for demonstration. None of them is a validated safety rule. A camera
system must never present these bands as exact measurements, and this
module must never be used to tell a user it is safe to cross a road.
To tune behaviour, change the constants here -- nowhere else.
"""

import math
from dataclasses import dataclass
from enum import Enum
from typing import Optional


# --- CONFIGURABLE PROTOTYPE VALUES (not validated safety thresholds) -------
MIN_CONFIDENCE = 0.5              # below this, detection is unreliable -> UNKNOWN
HIGH_RISK_MAX_DISTANCE_M = 1.0    # <= 1.0 m  -> HIGH   (all categories)
MEDIUM_RISK_MAX_DISTANCE_M = 2.5  # <= 2.5 m  -> MEDIUM (all categories)

# Moving-vehicle upgrades (category may only RAISE risk, never lower it):
VEHICLE_HIGH_MAX_DISTANCE_M = 2.5    # vehicle <= 2.5 m -> HIGH
VEHICLE_MEDIUM_MAX_DISTANCE_M = 5.0  # vehicle <= 5.0 m -> at least MEDIUM

# Object categories (labels are lower-cased before lookup).
MOVING_VEHICLE_OBJECTS = {
    "car", "truck", "bus", "van", "motorcycle", "motorbike", "scooter",
    "bicycle", "bike", "train", "auto", "rickshaw",
}
PERSON_OBJECTS = {"person", "man", "woman", "child", "people"}
ANIMAL_OBJECTS = {"dog", "cat", "cow", "horse", "bird"}
STATIC_OBSTACLE_OBJECTS = {
    "chair", "table", "bench", "sofa", "bed", "cone", "pole", "tree",
    "plant", "box", "bag", "bottle", "door", "wall", "stairs", "pillar",
}


class RiskLevel(str, Enum):
    """Fixed set of risk levels. Inherits str so it serialises as JSON text."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNKNOWN = "UNKNOWN"


# Where a distance value came from (supplied by Member 2 / the AI
# pipeline). "unknown" means unreliable: the engine must not trust
# the number. None (not reported) keeps legacy behaviour for old
# clients that send only object/confidence/distance.
ALLOWED_DISTANCE_SOURCES = {"sensor", "estimated", "unknown"}


@dataclass
class RiskResult:
    """Structured outcome of one risk assessment."""

    object_name: str
    confidence: float
    distance_m: Optional[float]
    category: str        # moving_vehicle | person | animal | static_obstacle | general
    risk_level: RiskLevel
    reason: str          # human-readable explanation, useful for debugging/tests
    distance_source: Optional[str] = None  # sensor | estimated | unknown | None


def _category_of(object_name: str) -> str:
    """Return the prototype category for a detector label.

    The leading underscore means "internal helper": other code should
    call assess_risk(), not this directly. Matching is case- and
    whitespace-insensitive (" Car " -> "moving_vehicle").
    """
    label = object_name.strip().lower()
    if label in MOVING_VEHICLE_OBJECTS:
        return "moving_vehicle"
    if label in PERSON_OBJECTS:
        return "person"
    if label in ANIMAL_OBJECTS:
        return "animal"
    if label in STATIC_OBSTACLE_OBJECTS:
        return "static_obstacle"
    return "general"  # unknown label: classify honestly, invent nothing


def assess_risk(
    object_name: str,
    confidence: float,
    distance_m: Optional[float],
    distance_source: Optional[str] = None,
) -> RiskResult:
    """Assess risk for one detected object.

    Args:
        object_name: label from the detector, e.g. "person".
            Must be a non-empty string.
        confidence: detector confidence, must be in [0, 1].
        distance_m: estimated distance in metres, or None if unknown.
            None is a normal, expected case (no sensor / no estimate) --
            it is handled, never guessed.
        distance_source: where distance_m came from -- "sensor",
            "estimated", or "unknown" (unreliable: the value is not
            trusted and the result is UNKNOWN). None = not reported
            (legacy clients); behaviour is then as before.

    Returns:
        RiskResult: object, confidence, distance, category,
        risk level and a short explanation.

    Raises:
        ValueError: empty object_name, confidence outside [0, 1],
            distance_m < 0, or any non-finite / boolean / non-numeric
            confidence or distance value. (Via the API, Pydantic
            rejects bad confidence/distance first with HTTP 422; this
            guard protects direct/internal callers. Invalid numerics
            must never fall through to a LOW/"looks safe" result --
            e.g. NaN comparisons are all False, which would otherwise
            land in the LOW band.)
    """
    # --- Input validation (defence in depth) --------------------------------
    if not isinstance(object_name, str) or not object_name.strip():
        raise ValueError(f"object_name must be a non-empty string, got {object_name!r}")
    object_name = object_name.strip()
    # bool is a subclass of int (True == 1.0), so reject it explicitly
    # before any numeric check; then require a real, finite number.
    if isinstance(confidence, bool):
        raise ValueError(
            f"confidence must be a finite number in [0, 1], not a boolean, got {confidence!r}"
        )
    if not isinstance(confidence, (int, float)) or not math.isfinite(confidence):
        raise ValueError(
            f"confidence must be a finite number in [0, 1], got {confidence!r}"
        )
    if not 0.0 <= confidence <= 1.0:
        raise ValueError(f"confidence must be in [0, 1], got {confidence}")
    if distance_m is not None:
        if isinstance(distance_m, bool):
            raise ValueError(
                f"distance_m must be a finite number >= 0 or None, not a boolean, got {distance_m!r}"
            )
        if not isinstance(distance_m, (int, float)) or not math.isfinite(distance_m):
            raise ValueError(
                f"distance_m must be a finite number >= 0 or None, got {distance_m!r}"
            )
        if distance_m < 0:
            raise ValueError(f"distance_m must be >= 0 or None, got {distance_m}")
    if distance_source is not None:
        if not isinstance(distance_source, str):
            raise ValueError(f"distance_source must be a string or None, got {distance_source!r}")
        distance_source = distance_source.strip().lower()
        if distance_source not in ALLOWED_DISTANCE_SOURCES:
            raise ValueError(
                f"distance_source must be one of {sorted(ALLOWED_DISTANCE_SOURCES)} "
                f"or None, got {distance_source!r}"
            )

    category = _category_of(object_name)

    # --- Risk rules (order matters: first match wins) -----------------------
    # 1) Unreliable distance source: a number labelled "unknown" must
    #    not be trusted, even when present. Echo it, assess nothing.
    if distance_source == "unknown":
        return RiskResult(
            object_name, confidence, distance_m, category, RiskLevel.UNKNOWN,
            "Distance source is 'unknown' (unreliable); "
            "risk cannot be assessed from this distance.",
            distance_source=distance_source,
        )

    # 2) Missing distance: we cannot judge closeness, so we do not guess.
    if distance_m is None:
        return RiskResult(
            object_name, confidence, distance_m, category, RiskLevel.UNKNOWN,
            "Distance not available; risk cannot be assessed.",
            distance_source=distance_source,
        )

    # 3) Low-confidence detection is too unreliable to act on.
    if confidence < MIN_CONFIDENCE:
        return RiskResult(
            object_name, confidence, distance_m, category, RiskLevel.UNKNOWN,
            f"Confidence {confidence:.2f} is below {MIN_CONFIDENCE}; "
            "detection is unreliable.",
            distance_source=distance_source,
        )

    # 4) Base level from distance alone (prototype bands).
    if distance_m <= HIGH_RISK_MAX_DISTANCE_M:
        level = RiskLevel.HIGH
        reason = f"Object within {HIGH_RISK_MAX_DISTANCE_M} m (prototype rule)."
    elif distance_m <= MEDIUM_RISK_MAX_DISTANCE_M:
        level = RiskLevel.MEDIUM
        reason = f"Object within {MEDIUM_RISK_MAX_DISTANCE_M} m (prototype rule)."
    else:
        level = RiskLevel.LOW
        reason = f"Object beyond {MEDIUM_RISK_MAX_DISTANCE_M} m (prototype rule)."

    # 5) Category upgrade: a moving vehicle close to the user is more
    #    urgent than a static object at the same distance. This can only
    #    raise the level -- it never lowers the distance-based level.
    if category == "moving_vehicle":
        if distance_m <= VEHICLE_HIGH_MAX_DISTANCE_M and level != RiskLevel.HIGH:
            level = RiskLevel.HIGH
            reason = (
                f"Moving vehicle within {VEHICLE_HIGH_MAX_DISTANCE_M} m; "
                "category upgraded to HIGH (prototype rule)."
            )
        elif distance_m <= VEHICLE_MEDIUM_MAX_DISTANCE_M and level == RiskLevel.LOW:
            level = RiskLevel.MEDIUM
            reason = (
                f"Moving vehicle within {VEHICLE_MEDIUM_MAX_DISTANCE_M} m; "
                "category upgraded to at least MEDIUM (prototype rule)."
            )

    return RiskResult(
        object_name, confidence, distance_m, category, level, reason,
        distance_source=distance_source,
    )
