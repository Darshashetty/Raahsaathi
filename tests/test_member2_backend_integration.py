"""Stage 3B-2 integration tests: Member 2 tracking -> Member 3 backend.

FrameTrackingResult -> backend.member2_adapter -> Pydantic schema
-> live POST /analyze-frame. Real Member 2 model objects are used
(supervision installed by Stage 3). The E2E YOLO test is gated on
local weights and uses a synthetic translated-photo sequence --
not camera validation.

Run: .\\venv\\Scripts\\python.exe -m pytest tests\\test_member2_backend_integration.py -q
"""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("supervision", reason="member2_tracking requires supervision")

from fastapi.testclient import TestClient  # noqa: E402

import backend.main as main_module  # noqa: E402
from backend.main import app  # noqa: E402
from backend.member2_adapter import (  # noqa: E402
    frame_tracking_to_member3_payload,
    track_to_member3_detection,
)
from backend.schemas import FrameAnalysisRequest  # noqa: E402
from member2_tracking.models import (  # noqa: E402
    BoundingBox,
    Detection as M2Detection,
    DistanceEstimate,
    FrameTrackingResult,
    Track,
)

client = TestClient(app)
ROOT = Path(__file__).resolve().parent.parent
WEIGHTS = ROOT / "models" / "yolo11n-seg.pt"
SAMPLE = ROOT / "models" / "sample_bus.jpg"


@pytest.fixture(autouse=True)
def _reset_history():
    main_module.reset_danger_history()
    yield
    main_module.reset_danger_history()


def make_track(track_id=7, cls="bus", confidence=0.9, distance=None,
               bbox=(20.0, 230.0, 802.0, 744.0)):
    return Track(
        track_id=track_id, object_class=cls,
        bbox=BoundingBox(*bbox), confidence=confidence, distance=distance,
    )


def estimated(meters=4.5):
    return DistanceEstimate(meters=meters, method="pinhole_height_prior",
                            is_estimate=True)


def frame_result(tracks, timestamp_s=50.0, frame_index=3):
    return FrameTrackingResult(frame_index=frame_index, tracks=tuple(tracks),
                               frame_width=810, frame_height=1080,
                               timestamp_s=timestamp_s)


# --- Mapping exactness -----------------------------------------------------------------

def test_multiple_tracks_exact_mapping_and_schema_valid():
    result = frame_result([
        make_track(7, "bus", 0.9, estimated(4.5)),
        make_track(9, "person", 0.85, estimated(0.8), bbox=(70.0, 20.0, 95.0, 70.0)),
    ])
    payload = frame_tracking_to_member3_payload(result, frame_id="m2-frame-3")
    FrameAnalysisRequest.model_validate(payload)  # exact backend schema

    assert payload["frame_id"] == "m2-frame-3"
    assert payload["timestamp"] == 50.0
    bus, person = payload["detections"]
    assert bus["object_name"] == "bus" and bus["tracking_id"] == 7
    assert bus["confidence"] == pytest.approx(0.9)
    assert bus["bounding_box"] == {"x_min": 20.0, "y_min": 230.0,
                                   "x_max": 802.0, "y_max": 744.0}
    assert bus["distance_m"] == pytest.approx(4.5)
    assert bus["timestamp"] == 50.0
    assert person["tracking_id"] == 9 and person["object_name"] == "person"


def test_default_frame_id_derived_from_index():
    payload = frame_tracking_to_member3_payload(frame_result([], frame_index=12))
    assert payload["frame_id"] == "member2-12"
    assert payload["detections"] == []


def test_empty_tracking_result_valid_empty_payload():
    payload = frame_tracking_to_member3_payload(frame_result([]))
    response = client.post("/analyze-frame", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["detection_count"] == 0
    assert body["processed_detections"] == []
    assert body["scene_metadata"]["object_count"] == 0


# --- Distance provenance (safety-critical) ----------------------------------------------

def test_estimated_distance_mapping_never_sensor():
    payload = frame_tracking_to_member3_payload(
        frame_result([make_track(1, "person", 0.9, estimated(0.8),
                                  bbox=(0.0, 0.0, 50.0, 100.0))]))
    det = payload["detections"][0]
    assert det["distance_m"] == pytest.approx(0.8)
    assert det["distance_source"] == "estimated"
    response = client.post("/analyze-frame", json=payload)
    processed = response.json()["processed_detections"][0]
    assert processed["risk_level"] == "HIGH"
    assert processed["distance_is_measured"] is False  # estimated != measured


def test_unproven_non_estimate_distance_is_never_labelled_sensor():
    # Member 2 models carry NO sensor-provenance field: even an
    # is_estimate=False claim cannot be upgraded to "sensor".
    unproven = DistanceEstimate(meters=0.5, method="lidar", is_estimate=False)
    payload = frame_tracking_to_member3_payload(
        frame_result([make_track(2, "person", 0.9, unproven,
                                  bbox=(0.0, 0.0, 50.0, 100.0))]))
    det = payload["detections"][0]
    assert det["distance_source"] == "unknown"  # echoed, untrusted
    assert det["distance_source"] != "sensor"
    response = client.post("/analyze-frame", json=payload)
    processed = response.json()["processed_detections"][0]
    assert processed["risk_level"] == "UNKNOWN"  # despite 0.5 m close distance
    assert processed["distance_is_measured"] is False


def test_missing_distance_stays_none_never_zero():
    payload = frame_tracking_to_member3_payload(
        frame_result([make_track(3, "dog", 0.9, None, bbox=(0.0, 0.0, 40.0, 40.0))]))
    det = payload["detections"][0]
    assert det["distance_m"] is None
    assert det["distance_source"] == "unknown"
    response = client.post("/analyze-frame", json=payload)
    processed = response.json()["processed_detections"][0]
    assert processed["distance_m"] is None  # not 0.0, not fabricated
    assert processed["risk_level"] == "UNKNOWN"


# --- Malformed input rejection -------------------------------------------------------------

def test_invalid_track_values_rejected():
    track = make_track(1, "car", 0.9, estimated(1.0))
    object.__setattr__(track, "confidence", float("nan"))  # tamper past dataclass
    with pytest.raises(ValueError, match="confidence"):
        track_to_member3_detection(track)

    track2 = make_track(1, "car", 0.9, estimated(1.0))
    object.__setattr__(track2.bbox, "x2", float("inf"))
    with pytest.raises(ValueError, match="finite"):
        track_to_member3_detection(track2)

    with pytest.raises((TypeError, ValueError)):
        track_to_member3_detection({"track_id": True, "object_class": "car",
                                    "confidence": 0.9,
                                    "bbox": {"x1": 0, "y1": 0, "x2": 10, "y2": 10},
                                    "distance": None})


def test_malformed_frame_results_rejected():
    with pytest.raises(TypeError):
        frame_tracking_to_member3_payload(None)
    with pytest.raises((TypeError, ValueError)):
        frame_tracking_to_member3_payload({"frame_index": 0, "tracks": "nope"})
    with pytest.raises(ValueError, match=">= 0"):
        # Member 2 allows negative timestamps; the adapter must not
        # silently pass them into Member 3's schema.
        frame_tracking_to_member3_payload(
            {"frame_index": 0, "timestamp_s": -5.0, "tracks": []})
    with pytest.raises(ValueError, match="finite"):
        frame_tracking_to_member3_payload(
            {"frame_index": 0, "timestamp_s": float("inf"), "tracks": []})


def test_dict_shaped_track_input_supported():
    # Track.to_dict() form (distance flattened) converts identically.
    track_dict = make_track(5, "bus", 0.88, estimated(4.5)).to_dict()
    det = track_to_member3_detection(track_dict, timestamp_s=9.0)
    assert det["object_name"] == "bus"
    assert det["distance_m"] == pytest.approx(4.5)
    assert det["distance_source"] == "estimated"
    assert det["bounding_box"]["x_min"] == pytest.approx(20.0)


# --- Stale + live endpoint -------------------------------------------------------------------

def test_stale_tracking_observation_propagates_to_backend():
    payload = frame_tracking_to_member3_payload(frame_result(
        [make_track(4, "car", 0.9, estimated(0.5))], timestamp_s=80.0))
    payload["timestamp"] = 100.0  # simulate delayed delivery to backend
    response = client.post("/analyze-frame", json=payload)
    assert response.status_code == 200, response.text
    det = response.json()["processed_detections"][0]
    assert det["is_stale"] is True
    assert det["risk_level"] == "UNKNOWN"
    assert det["uncertainty"] is True


def test_live_endpoint_multiple_tracks_risk_outcomes():
    payload = frame_tracking_to_member3_payload(frame_result([
        make_track(7, "bus", 0.9, estimated(4.5)),
        make_track(9, "person", 0.85, estimated(0.8), bbox=(70.0, 20.0, 95.0, 70.0)),
        make_track(11, "dog", 0.9, None, bbox=(0.0, 0.0, 40.0, 40.0)),
    ]))
    response = client.post("/analyze-frame", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    by_id = {d["tracking_id"]: d for d in body["processed_detections"]}
    assert by_id[7]["risk_level"] == "MEDIUM"   # bus estimate 4.5 m (vehicle band)
    assert by_id[9]["risk_level"] == "HIGH"     # person estimate 0.8 m
    assert by_id[7]["distance_is_measured"] is False
    assert by_id[11]["risk_level"] == "UNKNOWN"  # missing distance
    assert body["risk_trend"]["trends"] == {"7": "new", "9": "new", "11": "new"}


# --- End-to-end: real YOLO -> Member 2 tracker -> adapter -> backend (gated) ----------------

@pytest.mark.skipif(
    importlib.util.find_spec("ultralytics") is None or not WEIGHTS.exists(),
    reason="real YOLO weights/ultralytics not present",
)
def test_e2e_real_perception_through_tracker_to_backend():
    import cv2
    import numpy as np

    from member2_tracking.geometry import CameraCalibration
    from member2_tracking.tracker import ObjectTracker, TrackerConfig
    from perception import PerceptionConfig, PerceptionPipeline
    from perception.member2_adapter import to_member2_detections

    if not SAMPLE.exists():
        pytest.skip("sample_bus.jpg not present in models/")
    pipe = PerceptionPipeline(config=PerceptionConfig(
        model_path=str(WEIGHTS), device="cpu"))
    tracker = ObjectTracker(TrackerConfig(calibration=CameraCalibration(
        focal_length_px=800.0,
        object_heights_m={"bus": 3.0, "person": 1.7},
    )))
    image = cv2.imread(str(SAMPLE))
    assert image is not None

    # Synthetic sequence (translated copies) -- NOT camera validation.
    last_payload = None
    for step in range(2):
        shifted = cv2.warpAffine(image, np.float32([[1, 0, step * 4], [0, 1, 0]]),
                                 (image.shape[1], image.shape[0]))
        perception_result = pipe.process(shifted)          # ONE inference
        detections = to_member2_detections(perception_result)
        tracked = tracker.update(detections, frame_width=image.shape[1],
                                 frame_height=image.shape[0],
                                 timestamp_s=float(step))
        last_payload = frame_tracking_to_member3_payload(
            tracked, frame_id=f"e2e-{step}")

    response = client.post("/analyze-frame", json=last_payload)
    assert response.status_code == 200, response.text
    processed = response.json()["processed_detections"]
    by_name = {}
    for item in processed:
        by_name.setdefault(item["object"], []).append(item)
    assert "bus" in by_name
    bus = by_name["bus"][0]
    # Member 2 pinhole distance is an ESTIMATE: backend must show it
    # as estimated/never measured, with a real risk outcome.
    assert bus["distance_source"] == "estimated"
    assert bus["distance_is_measured"] is False
    assert bus["distance_m"] is not None and bus["distance_m"] > 0
    assert bus["risk_level"] in {"LOW", "MEDIUM", "HIGH"}
    assert bus["tracking_id"] is not None
