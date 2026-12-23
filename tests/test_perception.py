"""Tests for Member 1 perception pipeline (perception/).

All backends are fakes injected into PerceptionPipeline -- no real
YOLO model, weights download, or ultralytics install is involved.
The real YoloBackend's unavailable path is tested explicitly.

Run from project root:
    .\\venv\\Scripts\\python.exe -m pytest tests\\test_perception.py -v
"""

import importlib.util

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.schemas import FrameAnalysisRequest
from perception import (
    PerceptionConfig,
    PerceptionPipeline,
    PerceptionUnavailableError,
    YoloBackend,
    to_member3_frame_payload,
)
from perception.contracts import BoundingBoxXYXY, Detection
from perception.depth import depth_stats
from perception.detector import RawDetection, _get_model

client = TestClient(app)


def sample_image(width=120, height=80):
    return np.full((height, width, 3), 128, dtype=np.uint8)


def car_mask(height=80, width=120):
    mask = np.zeros((height, width), dtype=bool)
    mask[10:30, 20:60] = True  # 20 x 40 = 800 px
    return mask


class FakeDetector:
    name = "fake"

    def __init__(self, detections):
        self._detections = detections

    def detect(self, image):
        return list(self._detections)


def fake_detections():
    return [
        RawDetection(
            class_name="car", confidence=0.9, class_id=2,
            bbox=BoundingBoxXYXY(20, 10, 60, 30), mask=car_mask(),
        ),
        RawDetection(
            class_name="person", confidence=0.8, class_id=0,
            bbox=BoundingBoxXYXY(70, 20, 95, 70), mask=None,
        ),
        RawDetection(  # below default 0.25? no: below custom threshold in tests
            class_name="dog", confidence=0.2, class_id=16,
            bbox=BoundingBoxXYXY(5, 5, 15, 15), mask=None,
        ),
    ]


class FakeDepth:
    """Relative depth: 0.7 inside the car mask region, 0.1 elsewhere."""

    def estimate(self, image):
        depth = np.full(image.shape[:2], 0.1, dtype=np.float64)
        depth[10:30, 20:60] = 0.7
        return depth


class UnavailableDepth:
    def estimate(self, image):
        raise PerceptionUnavailableError("no depth model")


def pipeline_with(**kwargs):
    kwargs.setdefault("detector", FakeDetector(fake_detections()))
    return PerceptionPipeline(**kwargs)


# --- Pipeline: detection filtering, segmentation, depth ---------------------------

def test_process_returns_detections_above_confidence_threshold():
    result = pipeline_with().process(sample_image())
    # dog at 0.2 < default 0.25 is filtered; car/person remain.
    assert [d.class_name for d in result.detections] == ["car", "person"]
    assert result.image_width == 120 and result.image_height == 80
    assert result.backend == "fake"
    assert result.inference_ms >= 0.0


def test_custom_confidence_threshold_filters_more():
    config = PerceptionConfig(confidence=0.85)
    result = pipeline_with(config=config).process(sample_image())
    assert [d.class_name for d in result.detections] == ["car"]


def test_segmentation_mask_area_from_same_run():
    result = pipeline_with().process(sample_image())
    car = result.detections[0]
    assert car.mask_area_px == 800  # exact mask pixel count
    person = result.detections[1]
    assert person.mask_area_px is None  # backend produced no mask


def test_segmentation_can_be_disabled():
    config = PerceptionConfig(enable_segmentation=False)
    result = pipeline_with(config=config).process(sample_image())
    assert result.segmentation_enabled is False
    assert result.detections[0].mask_area_px is None


def test_relative_depth_stats_associated_from_mask():
    result = pipeline_with(depth_estimator=FakeDepth()).process(sample_image())
    car = result.detections[0]
    assert car.depth_source == "relative_depth"
    assert car.depth_relative_median == pytest.approx(0.7)
    assert car.depth_relative_min == pytest.approx(0.7)
    assert result.depth_available is True


def test_depth_unavailable_degrades_to_unknown_not_invented():
    result = pipeline_with(depth_estimator=UnavailableDepth()).process(sample_image())
    assert result.depth_available is False
    for det in result.detections:
        assert det.depth_relative_median is None
        assert det.depth_source == "unknown"


def test_no_depth_estimator_means_unknown_depth():
    result = pipeline_with().process(sample_image())
    assert result.depth_available is False
    assert all(d.depth_source == "unknown" for d in result.detections)


def test_depth_stats_bbox_fallback_and_unknown_cases():
    depth = np.full((80, 120), 0.5)
    median, minimum = depth_stats(depth, (80, 120, 3), bbox_xyxy=(0, 0, 10, 10))
    assert (median, minimum) == (0.5, 0.5)
    # Misshapen / missing maps are unknown, never guessed.
    assert depth_stats(None, (80, 120, 3)) == (None, None)
    assert depth_stats(np.zeros((5, 5)), (80, 120, 3)) == (None, None)
    assert depth_stats(np.full((80, 120), np.nan), (80, 120, 3),
                       bbox_xyxy=(0, 0, 10, 10)) == (None, None)


# --- Input validation & contracts ---------------------------------------------------

@pytest.mark.parametrize("bad_image", [None, "not-an-image", np.array([]),
                                       np.zeros((5,), dtype=np.uint8)])
def test_invalid_image_rejected(bad_image):
    with pytest.raises(ValueError):
        pipeline_with().process(bad_image)


def test_detection_contract_rejects_bad_confidence_and_bbox():
    with pytest.raises(ValueError):
        Detection(class_name="car", confidence=1.5,
                  bbox=BoundingBoxXYXY(0, 0, 10, 10))
    with pytest.raises(ValueError):
        Detection(class_name="car", confidence=True,
                  bbox=BoundingBoxXYXY(0, 0, 10, 10))
    with pytest.raises(ValueError):
        BoundingBoxXYXY(10, 0, 5, 10)  # reversed x
    with pytest.raises(ValueError):
        BoundingBoxXYXY(0, 0, float("inf"), 10)


# --- Real YOLO backend: unavailable path + model singleton ---------------------------

def test_yolo_backend_unavailable_without_ultralytics():
    if importlib.util.find_spec("ultralytics") is not None:
        pytest.skip("ultralytics installed; unavailable-path does not apply")
    backend = YoloBackend(PerceptionConfig(model_path="nonexistent-test.pt"))
    with pytest.raises(PerceptionUnavailableError, match="ultralytics"):
        backend.detect(sample_image())


def test_model_cache_loads_once_per_path(monkeypatch):
    import perception.detector as detector_module

    loads = []

    def fake_loader(path):
        loads.append(path)
        return object()

    monkeypatch.setattr(detector_module, "_MODEL_CACHE", {})
    first = _get_model("fake-a.pt", loader=fake_loader)
    second = _get_model("fake-a.pt", loader=fake_loader)
    _get_model("fake-b.pt", loader=fake_loader)
    assert first is second
    assert loads == ["fake-a.pt", "fake-b.pt"]  # once per path, no reloads


def test_detector_failure_never_fabricates_detections():
    class BrokenDetector:
        name = "broken"

        def detect(self, image):
            raise PerceptionUnavailableError("backend down")

    pipe = PerceptionPipeline(detector=BrokenDetector())
    with pytest.raises(PerceptionUnavailableError):
        pipe.process(sample_image())


# --- Adapter -> Member 3 backend (full flow, mock Member 2 data) ---------------------

def test_adapter_payload_validates_and_scores_through_api():
    result = pipeline_with(depth_estimator=FakeDepth()).process(sample_image())
    # Mock Member 2 supplies metric distances: person measured 0.8 m.
    payload = to_member3_frame_payload(
        result,
        frame_id="perc-001",
        timestamp=50.0,
        tracking_ids=[11, 12],
        metric_distances={1: (0.8, "sensor")},
    )
    # Car has NO metric distance from Member 2: stays null (relative
    # depth must not be converted into metres).
    assert payload["detections"][0]["distance_m"] is None
    FrameAnalysisRequest.model_validate(payload)  # contract-valid

    response = client.post("/analyze-frame", json=payload)
    assert response.status_code == 200, response.text
    processed = response.json()["processed_detections"]
    assert processed[0]["risk_level"] == "UNKNOWN"   # car: no metric distance
    assert processed[1]["risk_level"] == "HIGH"      # person: sensor 0.8 m
    assert processed[1]["tracking_id"] == 12
    assert processed[1]["distance_is_measured"] is True


def test_adapter_without_member2_data_is_all_unknown_not_invented():
    result = pipeline_with(depth_estimator=FakeDepth()).process(sample_image())
    payload = to_member3_frame_payload(result, frame_id="perc-002")
    response = client.post("/analyze-frame", json=payload)
    assert response.status_code == 200, response.text
    levels = [d["risk_level"] for d in response.json()["processed_detections"]]
    assert levels == ["UNKNOWN", "UNKNOWN"]
