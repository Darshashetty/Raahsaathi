"""Stage 3B complete software end-to-end integration suite.

Chain under test (all real code, no fabricated inference):
  image -> Member 1 PerceptionPipeline (YOLO)
        -> perception.member2_adapter (3B-1)
        -> Member 2 ObjectTracker/ByteTrack
        -> backend.member2_adapter (3B-2)
        -> POST /analyze-frame (live FastAPI TestClient)
        -> Member 4-shaped risk representation (contract mirror)

Components are labelled per test:
- FAKE backend: always-on unit E2E with a counting fake detector
  (also proves exactly one inference per frame across the chain).
- REAL (gated): actual YOLO11n-seg weights on a synthetic
  translated-photo sequence (NOT camera validation).
- Member 4 representation is a Python mirror of the Kotlin
  SafetyContracts.RiskResult fields (trackId String, enum vocab) --
  the Kotlin mapper itself is covered by BackendRiskMapperTest.

Run: .\\venv\\Scripts\\python.exe -m pytest tests\\test_e2e_pipeline.py -q
"""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("supervision", reason="member2_tracking requires supervision")

from fastapi.testclient import TestClient  # noqa: E402

import backend.main as main_module  # noqa: E402
from backend.main import app  # noqa: E402
from backend.member2_adapter import frame_tracking_to_member3_payload  # noqa: E402
from member2_tracking.geometry import CameraCalibration  # noqa: E402
from member2_tracking.tracker import ObjectTracker, TrackerConfig  # noqa: E402
from perception import PerceptionConfig, PerceptionPipeline  # noqa: E402
from perception.contracts import BoundingBoxXYXY  # noqa: E402
from perception.detector import RawDetection  # noqa: E402
from perception.member2_adapter import to_member2_detections  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WEIGHTS = ROOT / "models" / "yolo11n-seg.pt"
SAMPLE = ROOT / "models" / "sample_bus.jpg"
client = TestClient(app)

# Member 4 Kotlin RiskClassification vocabulary (SafetyContracts.kt).
MEMBER4_RISK_VOCAB = {"HIGH", "MEDIUM", "LOW", "UNKNOWN"}


@pytest.fixture(autouse=True)
def _reset_history():
    main_module.reset_danger_history()
    yield
    main_module.reset_danger_history()


def to_member4_shape(processed: list[dict]) -> list[dict]:
    """Mirror of the Kotlin RiskResult mapping (3B-4 implements it
    natively): int tracking_id -> String trackId, risk_level ->
    riskClassification enum vocab, object name carried through.
    Unknown backend strings must degrade to UNKNOWN, never LOW."""
    mapped = []
    for index, item in enumerate(processed):
        classification = item["risk_level"].upper()
        if classification not in MEMBER4_RISK_VOCAB:
            classification = "UNKNOWN"
        mapped.append({
            "trackId": str(item["tracking_id"]) if item.get("tracking_id") is not None
                       else f"untracked-{item['object']}-{index}",
            "riskClassification": classification,
            "objectClass": item["object"],
            "dangerScore": None,  # backend emits no numeric danger score
        })
    return mapped


class CountingFakeDetector:
    name = "e2e-fake"

    def __init__(self):
        self.calls = 0

    def detect(self, image):
        self.calls += 1
        return [
            RawDetection("car", 0.9, BoundingBoxXYXY(20, 10, 60, 30), class_id=2),
            RawDetection("person", 0.85, BoundingBoxXYXY(70, 20, 95, 70), class_id=0),
        ]


def fake_tracker():
    return ObjectTracker(TrackerConfig(calibration=CameraCalibration(
        focal_length_px=800.0,
        object_heights_m={"car": 1.5, "person": 1.7, "bus": 3.0},
    )))


def test_e2e_fake_pipeline_single_inference_stable_ids_and_provenance():
    detector = CountingFakeDetector()
    pipe = PerceptionPipeline(detector=detector)
    tracker = fake_tracker()
    image = np.full((120, 200, 3), 128, dtype=np.uint8)

    last_body = None
    for step in range(3):
        result = pipe.process(image, frame_index=step)      # 1 inference/frame
        detections = to_member2_detections(result)          # 3B-1 adapter
        tracked = tracker.update(detections, frame_width=200,
                                 frame_height=120, timestamp_s=float(step))
        payload = frame_tracking_to_member3_payload(
            tracked, frame_id=f"e2e-fake-{step}")           # 3B-2 adapter
        response = client.post("/analyze-frame", json=payload)
        assert response.status_code == 200, response.text
        last_body = response.json()

    # Exactly one inference per frame across the whole chain.
    assert detector.calls == 3

    processed = last_body["processed_detections"]
    assert {d["object"] for d in processed} == {"car", "person"}
    # ByteTrack IDs survived perception -> tracking -> backend.
    assert all(d["tracking_id"] is not None for d in processed)
    # Member 2 pinhole distances are estimates: backend must never
    # call them measured/sensor.
    for item in processed:
        if item["distance_m"] is not None:
            assert item["distance_source"] == "estimated"
            assert item["distance_is_measured"] is False
    # Trends: same IDs seen before -> persistent (not new) on frame 3.
    trends = last_body["risk_trend"]["trends"]
    assert trends and all(v == "persistent" for v in trends.values())

    # Member 4 representation: vocab + string trackIds, no invented score.
    m4 = to_member4_shape(processed)
    assert all(m["riskClassification"] in MEMBER4_RISK_VOCAB for m in m4)
    assert all(isinstance(m["trackId"], str) for m in m4)
    assert all(m["dangerScore"] is None for m in m4)


def test_e2e_empty_frame_creates_no_fabricated_detections():
    class EmptyDetector:
        name = "empty"

        def detect(self, image):
            return []

    pipe = PerceptionPipeline(detector=EmptyDetector())
    result = pipe.process(np.full((60, 80, 3), 128, dtype=np.uint8))
    tracked = ObjectTracker().update(to_member2_detections(result),
                                     frame_width=80, frame_height=60,
                                     timestamp_s=0.0)
    payload = frame_tracking_to_member3_payload(tracked, frame_id="e2e-empty")
    response = client.post("/analyze-frame", json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["detection_count"] == 0
    assert response.json()["processed_detections"] == []


def test_e2e_malformed_downstream_payload_rejected_not_corrected():
    payload = frame_tracking_to_member3_payload(
        fake_tracker().update([], frame_width=80, frame_height=60),
        frame_id="e2e-bad")
    payload["detections"] = [
        {"object_name": "car", "confidence": 1.4, "distance_m": 1.0}
    ]
    assert client.post("/analyze-frame", json=payload).status_code == 422


def test_e2e_stale_frame_stays_unknown_through_chain():
    # Tracker result timestamped at t=80, but delivered to the
    # backend as part of a t=100 frame (delayed): backend must flag
    # stale -> UNKNOWN rather than scoring it current.
    detector = CountingFakeDetector()
    pipe = PerceptionPipeline(detector=detector)
    result = pipe.process(np.full((120, 200, 3), 128, dtype=np.uint8))
    tracked = ObjectTracker().update(to_member2_detections(result),
                                     frame_width=200, frame_height=120,
                                     timestamp_s=80.0)
    payload = frame_tracking_to_member3_payload(tracked, frame_id="e2e-stale")
    payload["timestamp"] = 100.0  # late arrival at the backend
    response = client.post("/analyze-frame", json=payload)
    assert response.status_code == 200, response.text
    processed = response.json()["processed_detections"]
    assert processed and all(d["is_stale"] for d in processed)
    assert all(d["risk_level"] == "UNKNOWN" for d in processed)
    assert all(m["riskClassification"] == "UNKNOWN"
               for m in to_member4_shape(processed))


@pytest.mark.skipif(
    importlib.util.find_spec("ultralytics") is None or not WEIGHTS.exists(),
    reason="real YOLO weights/ultralytics not present",
)
def test_e2e_real_yolo_synthetic_sequence_to_member4_shape():
    import cv2

    if not SAMPLE.exists():
        pytest.skip("sample_bus.jpg not present in models/")
    pipe = PerceptionPipeline(config=PerceptionConfig(
        model_path=str(WEIGHTS), device="cpu"))
    tracker = ObjectTracker(TrackerConfig(calibration=CameraCalibration(
        focal_length_px=800.0, object_heights_m={"bus": 3.0, "person": 1.7})))
    image = cv2.imread(str(SAMPLE))
    assert image is not None

    body = None
    bus_ids = []
    for step in range(2):
        # Synthetic sequence: translated copies of one real photo.
        shifted = cv2.warpAffine(image, np.float32([[1, 0, step * 4], [0, 1, 0]]),
                                 (image.shape[1], image.shape[0]))
        result = pipe.process(shifted)                     # real inference
        detections = to_member2_detections(result)         # 3B-1
        tracked = tracker.update(detections, frame_width=image.shape[1],
                                 frame_height=image.shape[0],
                                 timestamp_s=float(step))
        payload = frame_tracking_to_member3_payload(       # 3B-2
            tracked, frame_id=f"e2e-real-{step}")
        response = client.post("/analyze-frame", json=payload)
        assert response.status_code == 200, response.text
        body = response.json()
        bus = [d for d in body["processed_detections"] if d["object"] == "bus"]
        assert len(bus) == 1 and bus[0]["tracking_id"] is not None
        bus_ids.append(bus[0]["tracking_id"])

    assert len(set(bus_ids)) == 1  # same ByteTrack ID survived the full chain
    m4_bus = [m for m in to_member4_shape(body["processed_detections"])
              if m["objectClass"] == "bus"][0]
    assert m4_bus["trackId"] == str(bus_ids[0])
    assert m4_bus["riskClassification"] in MEMBER4_RISK_VOCAB
    bus_item = next(d for d in body["processed_detections"] if d["object"] == "bus")
    assert bus_item["distance_source"] == "estimated"
    assert bus_item["distance_is_measured"] is False
