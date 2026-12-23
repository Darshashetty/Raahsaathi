"""End-to-end mock integration tests (Member 3, independent of M1/M2).

Posts every scenario in mock_data/scenarios.json through the real
FastAPI app: mock detection/tracking JSON -> API validation ->
risk assessment -> structured JSON. These are MOCK inputs simulating
future Member 1/2 output; no real YOLO/tracking exists yet.

Run from project root:
    .\\venv\\Scripts\\python.exe -m pytest tests\\test_mock_scenarios.py -v
"""

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from mock_data import get_scenario, load_scenarios

client = TestClient(app)

# Scenarios that must always exist (task coverage checklist).
REQUIRED_SCENARIOS = {
    "person_nearby",
    "vehicle_detected",
    "static_obstacle",
    "moving_obstacle_with_tracking_id",
    "missing_distance",
    "estimated_distance",
    "sensor_measured_distance",
    "low_confidence_detection",
    "stale_detection",
    "empty_frame",
    "multiple_detections",
    "unknown_distance_source",
    "duplicate_tracking_id_rejected",
    "invalid_bounding_box_rejected",
    "confidence_out_of_range_rejected",
}


def test_all_required_mock_scenarios_exist():
    names = {s["name"] for s in load_scenarios()}
    assert REQUIRED_SCENARIOS <= names


@pytest.mark.parametrize(
    "scenario", load_scenarios(), ids=lambda s: s["name"]
)
def test_mock_scenario_end_to_end(scenario):
    response = client.post(scenario["endpoint"], json=scenario["payload"])
    assert response.status_code == scenario["expected_status"], response.text
    if response.status_code != 200:
        return

    body = response.json()
    processed = body["processed_detections"]
    expected = scenario.get("expected", [])
    assert len(processed) == len(expected)
    for got, want in zip(processed, expected):
        for key, value in want.items():
            assert got[key] == value, (
                f"{scenario['name']}: {key}={got[key]!r}, want {value!r}"
            )
    for key, value in scenario.get("expected_frame", {}).items():
        assert body[key] == value


def test_single_detection_endpoint_flow():
    # POST /detections (no frame): same engine, same reliability rules.
    response = client.post("/detections", json={
        "object_name": "person", "confidence": 0.91, "distance_m": 0.8,
        "distance_source": "estimated",
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["risk_level"] == "HIGH"
    assert body["distance_source"] == "estimated"
    assert body["distance_is_measured"] is False  # estimated != measured


def test_road_safety_endpoint_with_mock_frame():
    # Road endpoint consumes the same detection shape (+ signal_state).
    response = client.post("/road-safety", json={
        "frame_id": "mock-road-001",
        "timestamp": 80.0,
        "detections": [
            {"object_name": "traffic light", "confidence": 0.9,
             "distance_m": 10.0, "distance_source": "sensor",
             "signal_state": "red", "timestamp": 79.9},
            {"object_name": "car", "confidence": 0.92, "distance_m": 0.8,
             "distance_source": "estimated", "tracking_id": 4,
             "timestamp": 79.8},
        ],
    })
    assert response.status_code == 200, response.text
    road = response.json()["road_safety"]
    assert road["traffic_light_summary"] == "red"
    assert road["highest_risk_level"] == "HIGH"


# --- Request limits & documented lenient behaviours ----------------------------

def test_more_than_100_detections_is_422():
    detections = [
        {"object_name": "person", "confidence": 0.9, "distance_m": 1.0,
         "tracking_id": i}
        for i in range(101)
    ]
    response = client.post("/analyze-frame", json={
        "frame_id": "too-many", "detections": detections,
    })
    assert response.status_code == 422


def test_exactly_100_detections_accepted():
    detections = [
        {"object_name": "person", "confidence": 0.9, "distance_m": 1.0}
        for _ in range(100)
    ]
    response = client.post("/analyze-frame", json={
        "frame_id": "exactly-100", "detections": detections,
    })
    assert response.status_code == 200, response.text
    assert response.json()["detection_count"] == 100


def test_oversized_object_name_and_frame_id_are_422():
    long_name = client.post("/analyze-frame", json={
        "frame_id": "f1",
        "detections": [{"object_name": "x" * 129, "confidence": 0.9}],
    })
    assert long_name.status_code == 422
    long_frame = client.post("/analyze-frame", json={
        "frame_id": "f" * 129, "detections": [],
    })
    assert long_frame.status_code == 422


def test_json_body_over_1mb_is_413():
    # Padding via many detections is capped at 100/422; the body-size
    # middleware must reject on Content-Length before schema checks.
    big = {"frame_id": "big", "detections": [], "padding": "x" * (2 * 1024 * 1024)}
    response = client.post("/analyze-frame", json=big)
    assert response.status_code == 413, response.text


def test_unknown_extra_fields_are_ignored_documented_behaviour():
    # Forward-compatibility policy (see contract doc): unknown fields
    # are ignored rather than rejected; a typo'd distance field thus
    # degrades safely to missing-distance UNKNOWN, never a guess.
    response = client.post("/analyze-frame", json={
        "frame_id": "extra-fields",
        "detections": [{"object_name": "car", "confidence": 0.9,
                        "distnace_m": 0.5, "future_field": 123}],
    })
    assert response.status_code == 200, response.text
    det = response.json()["processed_detections"][0]
    assert det["distance_m"] is None
    assert det["risk_level"] == "UNKNOWN"


def test_scenario_loader_round_trip():
    scenario = get_scenario("person_nearby")
    assert scenario["payload"]["detections"][0]["object_name"] == "person"
    with pytest.raises(KeyError):
        get_scenario("does_not_exist")
