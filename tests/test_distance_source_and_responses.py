"""Tests for step 9: distance_source reliability + response schemas.

Run from project root:
    .\\venv\\Scripts\\python.exe -m pytest tests\\ -v

Backward compatibility is part of the contract under test: payloads
without distance_source (all pre-step-9 clients) must behave exactly
as before.
"""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.main import app
from backend.risk_assessment import RiskLevel, assess_risk
from backend.schemas import (
    DetectionInput,
    DetectionRiskResponse,
    FrameAnalysisResponse,
)

client = TestClient(app)


# --- Engine: distance_source reliability -----------------------------------------

def test_unknown_source_forces_unknown_even_with_close_distance():
    result = assess_risk("person", 0.9, 0.5, distance_source="unknown")
    assert result.risk_level == RiskLevel.UNKNOWN
    assert "unknown" in result.reason.lower()
    assert result.distance_source == "unknown"
    assert result.distance_m == 0.5  # echoed for transparency, not trusted


def test_sensor_and_estimated_sources_use_distance_normally():
    assert assess_risk("person", 0.9, 0.5, "sensor").risk_level == RiskLevel.HIGH
    assert assess_risk("person", 0.9, 0.5, "estimated").risk_level == RiskLevel.HIGH


def test_legacy_no_source_behaves_as_before():
    result = assess_risk("person", 0.9, 0.5)
    assert result.risk_level == RiskLevel.HIGH
    assert result.distance_source is None


def test_engine_rejects_invalid_distance_source():
    with pytest.raises(ValueError):
        assess_risk("person", 0.9, 0.5, distance_source="guessed")


def test_engine_normalizes_distance_source_case_and_spaces():
    result = assess_risk("person", 0.9, 0.5, distance_source=" Sensor ")
    assert result.distance_source == "sensor"
    assert result.risk_level == RiskLevel.HIGH


# --- Schema: validation + normalization ----------------------------------------------

def test_schema_normalizes_distance_source():
    parsed = DetectionInput(
        object_name="car", confidence=0.9, distance_m=2.0,
        distance_source=" ESTIMATED ",
    )
    assert parsed.distance_source == "estimated"


def test_schema_defaults_distance_source_to_none_for_old_clients():
    parsed = DetectionInput(object_name="car", confidence=0.9, distance_m=2.0)
    assert parsed.distance_source is None


def test_schema_rejects_invalid_distance_source():
    with pytest.raises(ValidationError):
        DetectionInput(
            object_name="car", confidence=0.9, distance_m=2.0,
            distance_source="lidar-grade-trust-me",
        )


# --- Response schemas ------------------------------------------------------------------

def test_response_models_parse_endpoint_shaped_dicts():
    single = DetectionRiskResponse.model_validate({
        "object": "car", "confidence": 0.9, "distance_m": 2.0,
        "category": "moving_vehicle", "risk_level": "HIGH",
        "reason": "example", "distance_source": "sensor",
    })
    assert single.object == "car"
    assert single.risk_level == "HIGH"

    frame = FrameAnalysisResponse.model_validate({
        "frame_id": "f1", "detection_count": 1,
        "processed_detections": [{
            "object": "person", "confidence": 0.9, "distance_m": 0.8,
            "category": "person", "risk_level": "HIGH", "reason": "example",
            "distance_source": "estimated", "tracking_id": 3,
            "bounding_box": None, "timestamp": None,
        }],
    })
    assert frame.processed_detections[0].tracking_id == 3


def test_openapi_advertises_response_models():
    spec = client.get("/openapi.json").json()
    text = str(spec)
    assert "DetectionRiskResponse" in text
    assert "FrameAnalysisResponse" in text


# --- API: backward compatibility + new field --------------------------------------------

def test_detections_old_payload_without_source_still_works():
    response = client.post(
        "/detections",
        json={"object_name": "car", "confidence": 0.9, "distance_m": 2.0},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["risk_level"] == "HIGH"       # legacy behaviour preserved
    assert body["distance_source"] is None    # additive field, null for old clients


def test_detections_unknown_source_is_unknown_risk():
    response = client.post(
        "/detections",
        json={"object_name": "car", "confidence": 0.9, "distance_m": 0.5,
              "distance_source": "unknown"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["risk_level"] == "UNKNOWN"
    assert body["distance_source"] == "unknown"


def test_detections_invalid_source_is_422():
    response = client.post(
        "/detections",
        json={"object_name": "car", "confidence": 0.9, "distance_m": 0.5,
              "distance_source": "trust-me"},
    )
    assert response.status_code == 422


def test_analyze_frame_echoes_distance_source():
    response = client.post(
        "/analyze-frame",
        json={
            "frame_id": "f-src",
            "detections": [
                {"object_name": "person", "confidence": 0.9,
                 "distance_m": 0.8, "distance_source": "sensor"},
                {"object_name": "dog", "confidence": 0.9,
                 "distance_m": 0.4, "distance_source": "unknown"},
            ],
        },
    )
    assert response.status_code == 200, response.text
    processed = response.json()["processed_detections"]
    assert processed[0]["distance_source"] == "sensor"
    assert processed[0]["risk_level"] == "HIGH"
    assert processed[1]["distance_source"] == "unknown"
    assert processed[1]["risk_level"] == "UNKNOWN"  # unreliable despite 0.4 m
