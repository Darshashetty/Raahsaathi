"""Tests for frame validation & reliability (duplicate tracking IDs,
stale timestamps, bounding boxes, missing/unknown distance, empty
frames).

Run from project root:
    .\\venv\\Scripts\\python.exe -m pytest tests\\ -v

All inputs are MOCK structured detection JSON (Members 1/2 contract):
no camera, no YOLO, no tracking module involved. Timestamps use a
small relative clock shared within each frame (e.g. frame at 100.0s),
matching the existing contract where staleness is judged WITHIN a
frame, never against wall-clock time.
"""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.main import app
from backend.schemas import BoundingBox, FrameAnalysisRequest

client = TestClient(app)


def det(name="car", confidence=0.9, distance_m=0.5, **extra):
    """One minimal valid detection; distance defaults to a HIGH-risk 0.5 m."""
    payload = {"object_name": name, "confidence": confidence,
               "distance_m": distance_m}
    payload.update(extra)
    return payload


def analyze(detections, frame_id="frame-rel", timestamp=None):
    body = {"frame_id": frame_id, "detections": detections}
    if timestamp is not None:
        body["timestamp"] = timestamp
    return client.post("/analyze-frame", json=body)


# --- Duplicate / negative tracking IDs ------------------------------------------

def test_duplicate_tracking_id_in_frame_is_422():
    response = analyze([det(tracking_id=7), det(name="truck", tracking_id=7)])
    assert response.status_code == 422, response.text
    assert "duplicate tracking_id" in response.text


def test_duplicate_tracking_id_rejected_at_schema_level():
    with pytest.raises(ValidationError):
        FrameAnalysisRequest(
            frame_id="f-dup",
            detections=[det(tracking_id=3), det(tracking_id=3)],
        )


def test_same_tracking_id_in_different_frames_is_fine():
    assert analyze([det(tracking_id=7)], frame_id="fa").status_code == 200
    assert analyze([det(tracking_id=7)], frame_id="fb").status_code == 200


def test_missing_tracking_ids_do_not_crash_or_collide():
    response = analyze([det(), det(name="person")])  # both tracking_id=None
    assert response.status_code == 200, response.text
    processed = response.json()["processed_detections"]
    assert [d["tracking_id"] for d in processed] == [None, None]


def test_negative_tracking_id_is_422():
    assert analyze([det(tracking_id=-1)]).status_code == 422


def test_duplicate_tracking_id_in_road_safety_frame_is_422():
    response = client.post("/road-safety", json={
        "frame_id": "road-dup",
        "detections": [det(tracking_id=4), det(tracking_id=4)],
    })
    assert response.status_code == 422, response.text


# --- Stale / future timestamps -----------------------------------------------------
# Limit is FRAME_DETECTION_STALENESS_LIMIT_SECONDS = 5.0 (schemas.py).

def test_stale_detection_is_unknown_and_flagged_not_current():
    response = analyze(
        [
            det(name="car", timestamp=99.0),        # fresh, 1 s old
            det(name="person", timestamp=90.0),     # stale, 10 s old
        ],
        timestamp=100.0,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    fresh, stale = body["processed_detections"]

    assert fresh["risk_level"] == "HIGH"            # fresh close car unaffected
    assert fresh["is_stale"] is False
    assert stale["risk_level"] == "UNKNOWN"         # never presented as current
    assert stale["is_stale"] is True
    assert "stale" in stale["reason"]
    assert stale["distance_m"] == 0.5               # echoed, not trusted/invented
    assert body["stale_detection_count"] == 1
    assert body["timestamp"] == 100.0               # frame timestamp echoed


def test_detection_within_staleness_limit_stays_current():
    response = analyze([det(timestamp=97.0)], timestamp=100.0)  # 3 s old
    processed = response.json()["processed_detections"][0]
    assert processed["is_stale"] is False
    assert processed["risk_level"] == "HIGH"


def test_future_detection_timestamp_is_not_treated_as_current():
    response = analyze([det(timestamp=120.0)], timestamp=100.0)
    processed = response.json()["processed_detections"][0]
    assert processed["is_stale"] is True
    assert processed["risk_level"] == "UNKNOWN"
    assert "ahead of the frame" in processed["reason"]


def test_staleness_judged_against_newest_detection_without_frame_timestamp():
    # No frame timestamp (old client): newest detection is the reference.
    response = analyze([
        det(name="car", timestamp=50.0),
        det(name="person", timestamp=30.0),         # 20 s older than newest
    ])
    body = response.json()
    assert body["timestamp"] is None                # not invented
    assert body["stale_detection_count"] == 1
    assert body["processed_detections"][0]["is_stale"] is False
    assert body["processed_detections"][1]["risk_level"] == "UNKNOWN"


def test_missing_detection_timestamp_cannot_be_stale():
    response = analyze([det()], timestamp=100.0)    # no detection timestamp
    processed = response.json()["processed_detections"][0]
    assert processed["is_stale"] is False
    assert processed["risk_level"] == "HIGH"


def test_negative_or_nonfinite_timestamps_are_422():
    assert analyze([det(timestamp=-1.0)]).status_code == 422
    assert analyze([], timestamp=-5.0).status_code == 422
    with pytest.raises(ValidationError):
        FrameAnalysisRequest(
            frame_id="f-inf", timestamp=float("inf"), detections=[]
        )


# --- Bounding boxes -----------------------------------------------------------------

def test_reversed_y_bounding_box_is_422():
    bad = {"x_min": 0, "y_min": 50, "x_max": 10, "y_max": 10}
    assert analyze([det(bounding_box=bad)]).status_code == 422


def test_zero_area_bounding_box_is_422():
    with pytest.raises(ValidationError):
        BoundingBox(x_min=5, y_min=5, x_max=5, y_max=9)     # zero width
    with pytest.raises(ValidationError):
        BoundingBox(x_min=5, y_min=5, x_max=9, y_max=5)     # zero height
    point = {"x_min": 5, "y_min": 5, "x_max": 5, "y_max": 5}
    assert analyze([det(bounding_box=point)]).status_code == 422


def test_negative_bounding_box_coordinate_is_422():
    bad = {"x_min": -1, "y_min": 0, "x_max": 10, "y_max": 10}
    assert analyze([det(bounding_box=bad)]).status_code == 422


def test_nonfinite_bounding_box_coordinate_rejected():
    with pytest.raises(ValidationError):
        BoundingBox(x_min=0, y_min=0, x_max=float("inf"), y_max=10)
    with pytest.raises(ValidationError):
        BoundingBox(x_min=0, y_min=float("nan"), x_max=10, y_max=20)


def test_nonfinite_confidence_and_distance_rejected():
    with pytest.raises(ValidationError):
        FrameAnalysisRequest(frame_id="f-nan", detections=[
            {"object_name": "car", "confidence": float("nan"), "distance_m": 1.0},
        ])
    with pytest.raises(ValidationError):
        FrameAnalysisRequest(frame_id="f-inf2", detections=[
            {"object_name": "car", "confidence": 0.9, "distance_m": float("inf")},
        ])


# --- Missing / unknown distance, empty frames ----------------------------------------

def test_missing_distance_stays_unknown_and_none():
    response = analyze([det(distance_m=None)])
    processed = response.json()["processed_detections"][0]
    assert processed["risk_level"] == "UNKNOWN"
    assert processed["distance_m"] is None          # never invented


def test_unknown_distance_source_is_unknown_despite_close_distance():
    response = analyze([det(distance_m=0.4, distance_source="unknown")])
    processed = response.json()["processed_detections"][0]
    assert processed["risk_level"] == "UNKNOWN"
    assert processed["distance_source"] == "unknown"  # reliability preserved
    assert processed["distance_m"] == 0.4             # echoed, not trusted


def test_empty_frame_is_safe_with_reliability_fields():
    response = analyze([], frame_id="frame-empty-rel", timestamp=42.0)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["detection_count"] == 0
    assert body["processed_detections"] == []
    assert body["stale_detection_count"] == 0
    assert body["timestamp"] == 42.0


# --- Step 2: confidence bounds, whole-frame rejection, estimated vs measured -------

def test_confidence_outside_range_is_422_both_ends():
    assert analyze([det(confidence=-0.1)]).status_code == 422
    assert analyze([det(confidence=1.1)]).status_code == 422
    # Boundary values 0 and 1 are valid inputs (0 scores UNKNOWN in-engine).
    assert analyze([det(confidence=0.0)]).status_code == 200
    assert analyze([det(confidence=1.0)]).status_code == 200
    single = client.post("/detections", json={
        "object_name": "car", "confidence": 1.5, "distance_m": 1.0,
    })
    assert single.status_code == 422


def test_one_invalid_detection_rejects_whole_frame_not_partial_results():
    # A valid HIGH detection plus one invalid bbox: the API must
    # reject clearly (422), never silently return a partial frame
    # that could be mistaken for a complete safety picture.
    bad_box = {"x_min": 100, "y_min": 0, "x_max": 10, "y_max": 10}
    response = analyze([det(), det(name="person", bounding_box=bad_box)])
    assert response.status_code == 422, response.text
    assert "bounding_box" in response.text
    assert "processed_detections" not in response.json()


def test_estimated_distance_is_never_labelled_measured():
    response = analyze([
        det(name="person", distance_m=0.5, distance_source="sensor"),
        det(name="person", distance_m=0.5, distance_source="estimated"),
        det(name="person", distance_m=0.5, distance_source="unknown"),
        det(name="person", distance_m=0.5),  # legacy: source unspecified
    ])
    processed = response.json()["processed_detections"]
    assert [d["distance_is_measured"] for d in processed] == [
        True, False, False, False,
    ]
    assert [d["distance_source"] for d in processed] == [
        "sensor", "estimated", "unknown", None,
    ]
    # Scoring bands unchanged; only the reliability label differs.
    assert processed[0]["risk_level"] == "HIGH"
    assert processed[1]["risk_level"] == "HIGH"
    assert processed[2]["risk_level"] == "UNKNOWN"
    # Same distinction on the single-detection endpoint.
    single = client.post("/detections", json={
        "object_name": "car", "confidence": 0.9, "distance_m": 0.5,
        "distance_source": "estimated",
    }).json()
    assert single["distance_is_measured"] is False
    assert single["distance_source"] == "estimated"


def test_road_safety_stale_detection_is_uncertain_not_current():
    response = client.post("/road-safety", json={
        "frame_id": "road-stale",
        "timestamp": 100.0,
        "detections": [
            {"object_name": "car", "confidence": 0.9, "distance_m": 0.5,
             "timestamp": 99.0, "distance_source": "sensor"},
            {"object_name": "car", "confidence": 0.9, "distance_m": 0.5,
             "timestamp": 90.0, "distance_source": "estimated"},
        ],
    })
    assert response.status_code == 200, response.text
    road = response.json()["road_safety"]
    assert road["timestamp"] == 100.0
    assert road["stale_detection_count"] == 1

    fresh = [h for h in road["hazards"] if h["distance_source"] == "sensor"][0]
    stale = [h for h in road["hazards"] if h["distance_source"] == "estimated"][0]
    assert fresh["risk_level"] == "HIGH"
    # Stale close car must NOT warn as a current HIGH hazard.
    assert stale["risk_level"] == "UNKNOWN"
    assert stale["uncertainty"] is True
    assert "stale" in stale["uncertainty_reason"]


# --- Step 2 regression: Member 3 routes stay registered ------------------------------
# Member 4's /detections/alerts and /scene-complexity intentionally do
# NOT exist on this Member 3 branch (alert manager / cognitive load
# belong to Member 4, preserved in backup; existing tests assert
# "alerts"/"scene_complexity" stay out of /analyze-frame responses).
# This guard fails if a Member 3 route is accidentally dropped.

def test_member3_routes_remain_registered():
    paths = {route.path for route in app.routes}
    for expected in ("/", "/health", "/detections",
                     "/analyze-frame", "/ocr", "/road-safety"):
        assert expected in paths, f"missing Member 3 route: {expected}"


def test_existing_classifications_preserved():
    # HIGH / MEDIUM / LOW bands unchanged by reliability handling.
    response = analyze([
        det(name="person", distance_m=0.5, distance_source="sensor"),
        det(name="chair", distance_m=2.0, distance_source="estimated"),
        det(name="chair", distance_m=9.0),
    ])
    levels = [d["risk_level"] for d in response.json()["processed_detections"]]
    assert levels == ["HIGH", "MEDIUM", "LOW"]
