"""Tests for Phase 5 frame analysis: schemas + POST /analyze-frame.

Run from project root:
    .\\venv\\Scripts\\python.exe -m pytest tests\\ -v

API tests use FastAPI's TestClient with MOCK detection JSON only --
no camera, no video, no YOLO/OpenCV involved at this stage.
TestClient needs httpx (listed under Testing in requirements.txt).
"""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.main import app
from backend.schemas import BoundingBox, FrameAnalysisRequest

client = TestClient(app)



# --- Schema unit tests ----------------------------------------------------------

def test_frame_request_parses_minimal_detection():
    req = FrameAnalysisRequest(
        frame_id="frame-1",
        detections=[{"object_name": "person", "confidence": 0.9}],
    )
    det = req.detections[0]
    assert det.distance_m is None          # omitted -> None, not invented
    assert det.tracking_id is None
    assert det.bounding_box is None
    assert det.timestamp is None


def test_frame_request_allows_empty_detections():
    req = FrameAnalysisRequest(frame_id="frame-empty", detections=[])
    assert req.detections == []


def test_frame_request_defaults_to_empty_detections():
    req = FrameAnalysisRequest(frame_id="frame-empty-2")
    assert req.detections == []


def test_bounding_box_accepts_valid_corners():
    box = BoundingBox(x_min=10, y_min=20, x_max=110, y_max=220)
    assert box.x_max == 110


def test_bounding_box_rejects_reversed_corners():
    with pytest.raises(ValidationError):
        BoundingBox(x_min=100, y_min=0, x_max=50, y_max=10)
    with pytest.raises(ValidationError):
        BoundingBox(x_min=0, y_min=100, x_max=10, y_max=50)


def test_blank_frame_id_rejected():
    with pytest.raises(ValidationError):
        FrameAnalysisRequest(frame_id="   ", detections=[])


def test_invalid_confidence_inside_frame_rejected():
    with pytest.raises(ValidationError):
        FrameAnalysisRequest(
            frame_id="f1",
            detections=[{"object_name": "dog", "confidence": 1.5}],
        )


# --- API tests (mock detection JSON) ----------------------------------------------

MOCK_FRAME = {
    "frame_id": "frame-001",
    "detections": [
        {
            "object_name": "person",
            "confidence": 0.92,
            "distance_m": 0.8,
            "tracking_id": 7,
            "bounding_box": {"x_min": 100, "y_min": 50, "x_max": 200, "y_max": 300},
            "timestamp": 12.5,
        },
        {
            "object_name": "dog",
            "confidence": 0.88,
            "distance_m": None,   # no reliable distance -> must stay None
            "tracking_id": 9,
        },
        {
            "object_name": "chair",
            "confidence": 0.9,
            "distance_m": 5.0,
        },
    ],
}


def test_analyze_frame_happy_path():
    response = client.post("/analyze-frame", json=MOCK_FRAME)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["frame_id"] == "frame-001"
    assert body["detection_count"] == 3

    # Processed detections keep input order and carry risk + AI fields.
    processed = body["processed_detections"]
    assert [d["object"] for d in processed] == ["person", "dog", "chair"]
    assert [d["risk_level"] for d in processed] == ["HIGH", "UNKNOWN", "LOW"]
    assert processed[0]["tracking_id"] == 7
    assert processed[0]["bounding_box"]["x_max"] == 200
    assert processed[0]["timestamp"] == 12.5

    # Missing distance was NOT invented from confidence.
    assert processed[1]["distance_m"] is None

    # Member 3 response: danger-scoring results only (alerts/complexity
    # belong to Member 4 and were removed from this branch).
    assert processed[0]["reason"]
    assert "alerts" not in body
    assert "scene_complexity" not in body


def test_analyze_frame_empty_detections():
    response = client.post(
        "/analyze-frame", json={"frame_id": "frame-empty", "detections": []}
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["processed_detections"] == []
    assert body["detection_count"] == 0


def test_analyze_frame_invalid_confidence_is_422():
    response = client.post(
        "/analyze-frame",
        json={
            "frame_id": "bad-1",
            "detections": [{"object_name": "dog", "confidence": 1.5}],
        },
    )
    assert response.status_code == 422


def test_analyze_frame_blank_frame_id_is_422():
    response = client.post(
        "/analyze-frame", json={"frame_id": "   ", "detections": []}
    )
    assert response.status_code == 422


def test_analyze_frame_reversed_bounding_box_is_422():
    response = client.post(
        "/analyze-frame",
        json={
            "frame_id": "bad-2",
            "detections": [
                {
                    "object_name": "car",
                    "confidence": 0.9,
                    "bounding_box": {
                        "x_min": 100, "y_min": 0, "x_max": 10, "y_max": 10,
                    },
                }
            ],
        },
    )
    assert response.status_code == 422


def test_existing_routes_still_work():
    # Regression: Phase 5 must not break earlier endpoints.
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200

    resp = client.post(
        "/detections",
        json={"object_name": "car", "confidence": 0.9, "distance_m": 4.0},
    )
    assert resp.status_code == 200
    assert resp.json()["risk_level"] == "MEDIUM"
