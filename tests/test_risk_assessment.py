"""Unit tests for backend.risk_assessment (Phase 2) -- pytest style.

Run from project root (Raahsaathi folder):
    .\\venv\\Scripts\\python.exe -m pytest tests\\ -v

pytest style vs unittest: plain test_* functions, plain `assert`,
and @pytest.mark.parametrize to run one test body over many inputs.
These tests verify the CONFIGURABLE PROTOTYPE rules -- they are not
validated safety limits.
"""

import pytest

from backend.risk_assessment import RiskLevel, assess_risk


# --- Distance bands: one test body, many cases (parametrize) ----------------

@pytest.mark.parametrize(
    "distance_m,expected",
    [
        (0.0, RiskLevel.HIGH),
        (1.0, RiskLevel.HIGH),     # boundary: <= 1.0 is HIGH
        (1.1, RiskLevel.MEDIUM),
        (2.5, RiskLevel.MEDIUM),   # boundary: <= 2.5 is MEDIUM
        (2.6, RiskLevel.LOW),
        (10.0, RiskLevel.LOW),
    ],
)
def test_distance_bands_for_static_object(distance_m, expected):
    result = assess_risk("chair", 0.9, distance_m)
    assert result.risk_level == expected
    assert result.category == "static_obstacle"


# --- Missing / unreliable data -> UNKNOWN ------------------------------------

def test_missing_distance_is_unknown():
    result = assess_risk("person", 0.9, None)
    assert result.risk_level == RiskLevel.UNKNOWN
    assert result.distance_m is None


def test_low_confidence_is_unknown():
    result = assess_risk("person", 0.49, 0.5)
    assert result.risk_level == RiskLevel.UNKNOWN


def test_confidence_exactly_at_threshold_is_trusted():
    # 0.5 is NOT < 0.5, so normal distance rules must apply.
    result = assess_risk("person", 0.5, 0.8)
    assert result.risk_level == RiskLevel.HIGH


# --- Category: moving vehicles upgrade, others do not (prototype) ------------

@pytest.mark.parametrize(
    "object_name,distance_m,expected",
    [
        ("car", 2.0, RiskLevel.HIGH),     # was MEDIUM by distance; vehicle -> HIGH
        ("car", 4.0, RiskLevel.MEDIUM),   # was LOW by distance; vehicle -> MEDIUM
        ("car", 6.0, RiskLevel.LOW),      # too far for any upgrade
        ("bus", 2.5, RiskLevel.HIGH),     # boundary of vehicle-HIGH band
        ("bicycle", 4.9, RiskLevel.MEDIUM),
        ("chair", 2.0, RiskLevel.MEDIUM), # static: NO upgrade (contrast with car)
        ("person", 2.0, RiskLevel.MEDIUM),# person: no upgrade in this prototype
        ("dog", 4.0, RiskLevel.LOW),      # animal: no upgrade in this prototype
    ],
)
def test_category_upgrades_moving_vehicles_only(object_name, distance_m, expected):
    result = assess_risk(object_name, 0.9, distance_m)
    assert result.risk_level == expected


@pytest.mark.parametrize(
    "object_name,expected_category",
    [
        ("car", "moving_vehicle"),
        ("Motorcycle", "moving_vehicle"),  # case-insensitive
        ("  bus  ", "moving_vehicle"),     # whitespace-insensitive
        ("person", "person"),
        ("dog", "animal"),
        ("chair", "static_obstacle"),
        ("umbrella", "general"),           # unknown label -> general, honestly
    ],
)
def test_category_classification(object_name, expected_category):
    result = assess_risk(object_name, 0.9, 3.0)
    assert result.category == expected_category


def test_vehicle_upgrade_never_happens_when_data_unreliable():
    # Category must not override missing-distance / low-confidence UNKNOWN.
    assert assess_risk("car", 0.9, None).risk_level == RiskLevel.UNKNOWN
    assert assess_risk("car", 0.3, 2.0).risk_level == RiskLevel.UNKNOWN


# --- Structured result ---------------------------------------------------------

def test_result_is_structured_with_reason():
    result = assess_risk("car", 0.9, 2.0)
    assert result.object_name == "car"
    assert result.confidence == 0.9
    assert result.distance_m == 2.0
    assert result.category == "moving_vehicle"
    assert result.risk_level == RiskLevel.HIGH
    assert "vehicle" in result.reason.lower()


# --- Defensive validation for direct callers -----------------------------------

@pytest.mark.parametrize(
    "object_name,confidence,distance_m",
    [
        ("person", 1.5, 1.0),    # confidence > 1
        ("person", -0.1, 1.0),   # confidence < 0
        ("person", 0.9, -1.0),   # negative distance
        ("", 0.9, 1.0),          # empty object name
        ("   ", 0.9, 1.0),       # whitespace-only object name
    ],
)
def test_invalid_input_raises_value_error(object_name, confidence, distance_m):
    with pytest.raises(ValueError):
        assess_risk(object_name, confidence, distance_m)


# --- API schema validation: blank names must be rejected (422), not 500 -------

def test_schema_rejects_blank_object_name():
    from pydantic import ValidationError

    from backend.schemas import DetectionInput

    with pytest.raises(ValidationError):
        DetectionInput(object_name="   ", confidence=0.9, distance_m=1.0)


def test_schema_strips_object_name():
    from backend.schemas import DetectionInput

    parsed = DetectionInput(object_name="  car  ", confidence=0.9, distance_m=1.0)
    assert parsed.object_name == "car"


# --- Priority 1 safety fix: finite-number validation for direct callers ---------
# Invalid/NaN/infinite/boolean/malformed numerics must raise ValueError
# (clear explanation) -- never silently classify as LOW (or anything).

@pytest.mark.parametrize("bad_distance", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_distance_raises_value_error(bad_distance):
    with pytest.raises(ValueError, match="finite"):
        assess_risk("car", 0.9, bad_distance)


@pytest.mark.parametrize("bad_confidence", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_confidence_raises_value_error(bad_confidence):
    with pytest.raises(ValueError, match="finite"):
        assess_risk("car", bad_confidence, 1.0)


@pytest.mark.parametrize("bad_confidence", [True, False])
def test_boolean_confidence_raises_value_error(bad_confidence):
    # bool is a subclass of int (True == 1.0): must not be accepted as a score.
    with pytest.raises(ValueError, match="boolean"):
        assess_risk("car", bad_confidence, 0.5)


@pytest.mark.parametrize("bad_distance", [True, False])
def test_boolean_distance_raises_value_error(bad_distance):
    # False == 0.0 would otherwise score HIGH: must be rejected outright.
    with pytest.raises(ValueError, match="boolean"):
        assess_risk("car", 0.9, bad_distance)


@pytest.mark.parametrize("bad_confidence", ["0.9", None, [0.9], {"score": 0.9}])
def test_malformed_confidence_raises_value_error(bad_confidence):
    with pytest.raises(ValueError, match="finite"):
        assess_risk("car", bad_confidence, 1.0)


@pytest.mark.parametrize("bad_distance", ["1.0", [1.0], {"metres": 1.0}])
def test_malformed_distance_raises_value_error(bad_distance):
    with pytest.raises(ValueError, match="finite"):
        assess_risk("car", 0.9, bad_distance)


def test_valid_int_numerics_still_accepted():
    # Plain ints are finite numbers: behaviour for valid inputs unchanged.
    result = assess_risk("car", 1, 2)
    assert result.risk_level == RiskLevel.HIGH  # vehicle within 2.5 m upgrade


def test_missing_distance_still_unknown_not_an_error():
    # None is the documented "unknown distance" case, distinct from malformed.
    result = assess_risk("car", 0.9, None)
    assert result.risk_level == RiskLevel.UNKNOWN
    assert result.distance_m is None


def test_estimated_semantics_preserved_after_finite_fix():
    result = assess_risk("person", 0.9, 0.5, distance_source="estimated")
    assert result.risk_level == RiskLevel.HIGH
    assert result.distance_source == "estimated"
