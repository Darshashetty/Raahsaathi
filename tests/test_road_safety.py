"""Tests for backend.road_safety + POST /road-safety (Phase 9).

Run from project root:
    .\\venv\\Scripts\\python.exe -m pytest tests\\ -v

All inputs are MOCK structured detections (no images, no YOLO):
each helper runs the real Phase 2 assess_risk() first, exactly as
the endpoint does, so road logic is tested on genuine RiskResults.
"""

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.road_safety import AssessedRoadDetection, assess_road_scene
from backend.risk_assessment import assess_risk

client = TestClient(app)

# Phrases that must NEVER appear as instructions in any road message.
BANNED_PHRASES = ["you can cross", "safe to cross now", "cross now", "go now"]


def item(name, confidence=0.9, distance_m=5.0, signal_state=None):
    """Build one AssessedRoadDetection the way the endpoint does."""
    return AssessedRoadDetection(
        object_name=name,
        confidence=confidence,
        distance_m=distance_m,
        signal_state=signal_state,
        risk=assess_risk(name, confidence, distance_m),
    )


def assess(items, frame_id="test-frame"):
    return assess_road_scene(frame_id, items)



# --- Traffic lights: the safety-critical rules --------------------------------

def test_red_light_says_wait_and_reports_uncertainty():
    result = assess([item("traffic light", distance_m=8.0, signal_state="red")])
    hazard = result.hazards[0]

    assert hazard.category == "traffic_light"
    assert "Red traffic light" in hazard.message
    assert "Do not cross" in hazard.message
    assert hazard.uncertainty is True
    assert result.traffic_light_summary == "red"


def test_green_light_never_claims_crossing_is_safe():
    result = assess([item("traffic light", distance_m=8.0, signal_state="green")])
    hazard = result.hazards[0]

    assert "appears green" in hazard.message
    assert "does not confirm" in hazard.message
    assert hazard.uncertainty is True
    assert result.traffic_light_summary == "green"


def test_unknown_light_colour_is_reported_as_uncertain():
    result = assess([item("traffic light", distance_m=8.0, signal_state=None)])
    hazard = result.hazards[0]

    assert "could not be confirmed" in hazard.message
    assert hazard.uncertainty is True
    assert result.traffic_light_summary == "unknown"


def test_conflicting_signal_colours_report_conflict_not_green():
    result = assess([
        item("traffic light", distance_m=8.0, signal_state="red"),
        item("traffic light", distance_m=9.0, signal_state="green"),
    ])
    assert result.traffic_light_summary == "conflicting"
    assert any("unknown" in note for note in result.uncertainty_notes)


def test_no_message_ever_instructs_crossing():
    scenes = [
        [item("traffic light", distance_m=1.0, signal_state="green")],
        [item("traffic light", distance_m=0.5, signal_state="red")],
        [item("pedestrian crossing", distance_m=0.8)],
        [item("car", distance_m=0.5)],
    ]
    for scene in scenes:
        for hazard in assess(scene).hazards:
            lowered = hazard.message.lower()
            for phrase in BANNED_PHRASES:
                assert phrase not in lowered, (phrase, hazard.message)


# --- Crossing, signs, vehicles, pedestrians, obstacles ---------------------------

def test_pedestrian_crossing_detected_without_safety_claim():
    result = assess([item("pedestrian crossing", distance_m=6.0)])
    hazard = result.hazards[0]

    assert hazard.category == "pedestrian_crossing"
    assert result.pedestrian_crossing_present is True
    assert "does not confirm" in hazard.message
    assert hazard.uncertainty is True


def test_traffic_sign_is_silent_information():
    result = assess([item("stop sign", distance_m=6.0)])
    hazard = result.hazards[0]

    assert hazard.category == "traffic_sign"
    assert "Stop Sign" in hazard.message
    assert hazard.speak is False
    assert hazard.vibrate is False


def test_close_vehicle_warns_with_speech_and_vibration():
    result = assess([item("car", distance_m=0.8)])
    hazard = result.hazards[0]

    assert hazard.category == "vehicle"
    assert hazard.risk_level.value == "HIGH"
    assert "Vehicle very close" in hazard.message
    assert hazard.speak is True
    assert hazard.vibrate is True
    assert result.vehicle_count == 1


def test_pedestrian_medium_and_far_vehicle_wording():
    result = assess([
        item("person", distance_m=2.0),   # MEDIUM pedestrian
        item("truck", distance_m=9.0),    # LOW vehicle
    ])
    by_category = {h.category: h for h in result.hazards}

    assert by_category["pedestrian"].speak is True
    assert "Person ahead" in by_category["pedestrian"].message
    assert by_category["vehicle"].speak is False
    assert result.pedestrian_count == 1
    assert result.vehicle_count == 1


def test_road_obstacle_reuses_alert_wording():
    result = assess([item("pothole", distance_m=0.9)])
    hazard = result.hazards[0]

    assert hazard.category == "road_obstacle"
    assert hazard.message == "Warning! Obstacle very close."


def test_generic_object_is_not_a_road_hazard():
    # A dog is handled by the generic /analyze-frame alerts, not here.
    result = assess([item("dog", distance_m=2.0)])
    assert result.hazards == []
    assert result.category_counts == {"other": 1}
    assert result.highest_risk_level is None


# --- Uncertainty / ordering / empty ----------------------------------------------

def test_missing_distance_vehicle_is_uncertain_and_silent():
    result = assess([item("car", distance_m=None)])
    hazard = result.hazards[0]

    assert hazard.risk_level.value == "UNKNOWN"
    assert hazard.uncertainty is True
    assert hazard.speak is False
    assert "Unable to assess" in hazard.message


def test_hazards_sorted_high_risk_first():
    result = assess([
        item("chair", distance_m=9.0),        # LOW obstacle
        item("person", distance_m=0.8),       # HIGH pedestrian
        item("dog", distance_m=2.0),          # other (ignored)
        item("traffic light", distance_m=8.0, signal_state="red"),
    ])
    levels = [h.risk_level.value for h in result.hazards]
    assert levels[0] == "HIGH"
    assert result.highest_risk_level == "HIGH"


def test_empty_scene_is_safe_and_empty():
    result = assess([])
    assert result.hazards == []
    assert result.traffic_light_summary == "none"
    assert result.pedestrian_crossing_present is False
    assert "No road objects" in result.summary


# --- API tests (mock detection JSON) ------------------------------------------------

def test_road_safety_endpoint_happy_path():
    response = client.post(
        "/road-safety",
        json={
            "frame_id": "road-001",
            "detections": [
                {"object_name": "traffic light", "confidence": 0.9,
                 "distance_m": 10.0, "signal_state": "red", "tracking_id": 3},
                {"object_name": "pedestrian crossing", "confidence": 0.85,
                 "distance_m": 7.0},
                {"object_name": "car", "confidence": 0.92, "distance_m": 0.8},
            ],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()

    road = body["road_safety"]
    assert road["frame_id"] == "road-001"
    assert road["traffic_light_summary"] == "red"
    assert road["pedestrian_crossing_present"] is True
    assert road["vehicle_count"] == 1
    assert road["highest_risk_level"] == "HIGH"
    assert road["hazards"][0]["category"] == "vehicle"  # HIGH sorts first

    # Member 4 alerts were removed from this branch (see backup);
    # road hazards carry their own speak/vibrate instructions.
    assert "alerts" not in body
    assert road["hazards"][0]["speak"] is True


def test_road_safety_endpoint_empty_frame():
    response = client.post(
        "/road-safety", json={"frame_id": "road-empty", "detections": []}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["road_safety"]["hazards"] == []
    assert body["road_safety"]["traffic_light_summary"] == "none"


def test_road_safety_endpoint_invalid_signal_state_is_422():
    response = client.post(
        "/road-safety",
        json={
            "frame_id": "bad-1",
            "detections": [
                {"object_name": "traffic light", "confidence": 0.9,
                 "signal_state": "purple"}
            ],
        },
    )
    assert response.status_code == 422


def test_road_safety_endpoint_missing_distance_stays_unknown():
    response = client.post(
        "/road-safety",
        json={
            "frame_id": "road-002",
            "detections": [
                {"object_name": "traffic light", "confidence": 0.9,
                 "signal_state": "green"}
            ],
        },
    )
    assert response.status_code == 200, response.text
    hazard = response.json()["road_safety"]["hazards"][0]
    assert hazard["risk_level"] == "UNKNOWN"
    assert hazard["distance_m"] is None
    assert hazard["uncertainty"] is True


# --- Priority 2 (H1): traffic_light_summary must only use RELIABLE signals -------
# Reliable = the Phase 2 risk did NOT collapse to UNKNOWN (low confidence,
# missing/unknown-source distance, and stale detections all land there).

def _item_with_source(distance_source, distance_m=8.0, signal_state="green"):
    return AssessedRoadDetection(
        object_name="traffic light",
        confidence=0.9,
        distance_m=distance_m,
        signal_state=signal_state,
        risk=assess_risk("traffic light", 0.9, distance_m,
                         distance_source=distance_source),
    )


def _stale_item(signal_state="green"):
    # Exactly what main._assess_detection produces for a stale detection.
    from dataclasses import replace as _replace

    from backend.risk_assessment import RiskLevel

    base = item("traffic light", distance_m=8.0, signal_state=signal_state)
    stale_risk = _replace(
        base.risk, risk_level=RiskLevel.UNKNOWN,
        reason="Detection timestamp is stale (20.0 s older than the frame); "
               "treated as UNKNOWN, not as current.",
    )
    return AssessedRoadDetection(
        object_name=base.object_name, confidence=base.confidence,
        distance_m=base.distance_m, signal_state=base.signal_state,
        risk=stale_risk,
    )


def test_low_confidence_green_summary_is_unknown_not_green():
    result = assess([item("traffic light", confidence=0.3, distance_m=8.0,
                          signal_state="green")])
    assert result.hazards[0].risk_level.value == "UNKNOWN"
    assert result.hazards[0].uncertainty is True
    assert result.traffic_light_summary == "unknown"
    assert any("unreliable" in note for note in result.uncertainty_notes)


def test_stale_green_summary_is_unknown_not_green():
    result = assess([_stale_item("green")])
    assert result.hazards[0].risk_level.value == "UNKNOWN"
    assert result.traffic_light_summary == "unknown"
    assert any("unreliable" in note for note in result.uncertainty_notes)


def test_unknown_distance_source_green_summary_is_unknown():
    result = assess([_item_with_source("unknown", signal_state="green")])
    assert result.hazards[0].risk_level.value == "UNKNOWN"
    assert result.traffic_light_summary == "unknown"


def test_missing_distance_green_summary_is_unknown():
    result = assess([item("traffic light", distance_m=None, signal_state="green")])
    assert result.traffic_light_summary == "unknown"


def test_reliable_green_red_amber_summaries_preserved():
    assert assess([item("traffic light", distance_m=8.0,
                        signal_state="green")]).traffic_light_summary == "green"
    assert assess([item("traffic light", distance_m=8.0,
                        signal_state="red")]).traffic_light_summary == "red"
    # "amber" is this system's yellow-signal vocabulary value.
    assert assess([item("traffic light", distance_m=8.0,
                        signal_state="amber")]).traffic_light_summary == "amber"


def test_mixed_reliability_summary_uses_only_reliable_light():
    result = assess([
        item("traffic light", distance_m=8.0, signal_state="red"),      # reliable
        item("traffic light", confidence=0.3, distance_m=8.0,
             signal_state="green"),                                     # unreliable
    ])
    assert result.traffic_light_summary == "red"  # not green, not conflicting
    assert any("unreliable" in note for note in result.uncertainty_notes)


def test_only_unreliable_lights_of_different_colours_is_unknown_not_conflicting():
    result = assess([
        item("traffic light", confidence=0.3, distance_m=8.0, signal_state="red"),
        _stale_item("green"),
    ])
    assert result.traffic_light_summary == "unknown"


def test_no_traffic_lights_summary_remains_none():
    result = assess([item("car", distance_m=0.8)])
    assert result.traffic_light_summary == "none"


def test_road_safety_endpoint_stale_green_summary_is_unknown():
    response = client.post("/road-safety", json={
        "frame_id": "road-stale-h1",
        "timestamp": 100.0,
        "detections": [
            {"object_name": "traffic light", "confidence": 0.9,
             "distance_m": 10.0, "distance_source": "sensor",
             "signal_state": "green", "timestamp": 80.0},
        ],
    })
    assert response.status_code == 200, response.text
    road = response.json()["road_safety"]
    assert road["stale_detection_count"] == 1
    assert road["hazards"][0]["risk_level"] == "UNKNOWN"
    assert road["traffic_light_summary"] == "unknown"
