"""Stage 3B-1 integration tests: Member 1 perception -> Member 2 tracking.

Flow under test: one pipeline run -> adapter -> member2 Detection
objects -> ObjectTracker (ByteTrack). Fake detector backends for
unit cases; the real YOLO11n-seg weights (when present locally) for
the gated real-model test. The frame-sequence test uses SYNTHETIC
translated copies of the sample photo -- it is not camera validation.

Run: .\\venv\\Scripts\\python.exe -m pytest tests\\test_perception_member2_integration.py -q
"""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("supervision", reason="member2_tracking requires supervision")

from member2_tracking import ObjectTracker  # noqa: E402
from member2_tracking.models import BoundingBox as M2Box  # noqa: E402
from member2_tracking.models import Detection as M2Detection  # noqa: E402

from perception import PerceptionConfig, PerceptionPipeline  # noqa: E402
from perception.contracts import BoundingBoxXYXY, Detection, PerceptionResult  # noqa: E402
from perception.detector import RawDetection  # noqa: E402
from perception.member2_adapter import (  # noqa: E402
    PerceptionFrameDetector,
    to_member2_detections,
    to_member2_frame_detections,
)

ROOT = Path(__file__).resolve().parent.parent
WEIGHTS = ROOT / "models" / "yolo11n-seg.pt"
SAMPLE = ROOT / "models" / "sample_bus.jpg"


def sample_image(width=200, height=120):
    return np.full((height, width, 3), 128, dtype=np.uint8)


class CountingDetector:
    """Fake backend counting invocations (duplicate-inference guard)."""

    name = "counting-fake"

    def __init__(self, detections):
        self._detections = detections
        self.calls = 0

    def detect(self, image):
        self.calls += 1
        return list(self._detections)


def fake_result(detections=None, width=200, height=120):
    if detections is None:
        detections = [
            Detection("car", 0.9, BoundingBoxXYXY(20, 10, 60, 30), class_id=2),
            Detection("person", 0.85, BoundingBoxXYXY(70, 20, 95, 70), class_id=0),
        ]
    return PerceptionResult(detections=detections, image_width=width,
                            image_height=height, backend="fake")


def fake_pipeline():
    raw = [
        RawDetection("car", 0.9, BoundingBoxXYXY(20, 10, 60, 30), class_id=2),
        RawDetection("person", 0.85, BoundingBoxXYXY(70, 20, 95, 70), class_id=0),
    ]
    detector = CountingDetector(raw)
    return PerceptionPipeline(detector=detector), detector


# --- Adapter mapping ---------------------------------------------------------------

def test_adapter_maps_multiple_detections_exactly():
    converted = to_member2_detections(fake_result())
    assert len(converted) == 2
    assert all(isinstance(d, M2Detection) for d in converted)

    car = converted[0]
    assert car.object_class == "car"
    assert car.confidence == pytest.approx(0.9)
    assert (car.bbox.x1, car.bbox.y1, car.bbox.x2, car.bbox.y2) == (20, 10, 60, 30)
    assert car.detection_id is None  # adapter never mints identities

    person = converted[1]
    assert person.object_class == "person"
    assert person.confidence == pytest.approx(0.85)
    assert (person.bbox.x1, person.bbox.y1, person.bbox.x2, person.bbox.y2) == \
        (70, 20, 95, 70)


def test_adapter_empty_detections():
    assert to_member2_detections(fake_result(detections=[])) == []
    frame = to_member2_frame_detections(fake_result(detections=[]), timestamp_s=1.5)
    assert frame.detections == ()
    assert frame.frame_width == 200 and frame.frame_height == 120
    assert frame.timestamp_s == 1.5


def test_adapter_rejects_wrong_input_types():
    with pytest.raises(TypeError):
        to_member2_detections(None)
    with pytest.raises(TypeError):
        to_member2_detections("not-a-result")
    with pytest.raises(TypeError):
        to_member2_detections(SimpleNamespace(detections=[object()]))


def test_adapter_rejects_nonfinite_and_malformed_values():
    bad_conf = fake_result([Detection("car", 0.9, BoundingBoxXYXY(0, 0, 10, 10))])
    bad_conf.detections[0].confidence = float("nan")  # tamper past constructor
    with pytest.raises(ValueError, match="index 0"):
        to_member2_detections(bad_conf)

    bad_bbox = fake_result([Detection("car", 0.9, BoundingBoxXYXY(0, 0, 10, 10))])
    bad_bbox.detections[0].bbox.x_max = float("inf")
    with pytest.raises(ValueError, match="finite"):
        to_member2_detections(bad_bbox)

    bad_class = fake_result([Detection("car", 0.9, BoundingBoxXYXY(0, 0, 10, 10))])
    bad_class.detections[0].class_name = "   "
    with pytest.raises(ValueError, match="index 0"):
        to_member2_detections(bad_class)


def test_adapter_preserves_member2_model_validation():
    # Reversed box cannot be constructed in Member 1 either; adapter
    # must still refuse via Member 2's own validation if tampered.
    result = fake_result([Detection("car", 0.9, BoundingBoxXYXY(0, 0, 10, 10))])
    result.detections[0].bbox.x_max = -5  # now x_max < x_min
    with pytest.raises(ValueError):
        to_member2_detections(result)


# --- Pipeline -> adapter -> tracker (single inference) ------------------------------

def test_pipeline_adapter_tracker_single_inference():
    pipe, detector = fake_pipeline()
    result = pipe.process(sample_image())
    detections = to_member2_detections(result)
    assert detector.calls == 1  # exactly one inference for this frame

    tracked = ObjectTracker().update(
        detections, frame_width=result.image_width,
        frame_height=result.image_height, timestamp_s=0.0,
    )
    assert detector.calls == 1  # adapter/tracker added no inference
    assert {t.object_class for t in tracked.tracks} == {"car", "person"}
    assert all(isinstance(t.track_id, int) and t.track_id >= 0
               for t in tracked.tracks)
    car = next(t for t in tracked.tracks if t.object_class == "car")
    assert (car.bbox.x1, car.bbox.y1, car.bbox.x2, car.bbox.y2) == (20, 10, 60, 30)


def test_frame_detector_callable_matches_member2_protocol():
    pipe, detector = fake_pipeline()
    frame_detector = PerceptionFrameDetector(pipe)
    detections = frame_detector(sample_image(), frame_index=0)
    assert detector.calls == 1
    assert [d.object_class for d in detections] == ["car", "person"]
    assert all(isinstance(d, M2Detection) for d in detections)


def test_frame_to_frame_tracking_id_persistence():
    # Synthetic sequence: same fake objects, bbox shifted +4px/frame.
    tracker = ObjectTracker()
    ids_per_frame = []
    for step in range(3):
        shift = step * 4
        result = fake_result([
            Detection("car", 0.9, BoundingBoxXYXY(20 + shift, 10, 60 + shift, 30),
                      class_id=2),
        ])
        tracked = tracker.update(to_member2_detections(result),
                                 frame_width=200, frame_height=120,
                                 timestamp_s=float(step))
        assert len(tracked.tracks) == 1
        ids_per_frame.append(tracked.tracks[0].track_id)
        assert tracked.tracks[0].frames_seen == step + 1
    assert len(set(ids_per_frame)) == 1  # same ByteTrack ID persists


def test_empty_frame_through_tracker():
    pipe, detector = fake_pipeline()
    empty_pipe = PerceptionPipeline(detector=CountingDetector([]))
    result = empty_pipe.process(sample_image())
    tracked = ObjectTracker().update(to_member2_detections(result),
                                     frame_width=200, frame_height=120)
    assert tracked.tracks == ()
    assert detector.calls == 0  # unrelated fake untouched


# --- Real YOLO (gated): actual perception -> tracking connection ----------------------

@pytest.mark.skipif(
    importlib.util.find_spec("ultralytics") is None or not WEIGHTS.exists(),
    reason="real YOLO weights/ultralytics not present",
)
def test_real_yolo_to_tracker_on_sample_photo():
    cv2 = pytest.importorskip("cv2")
    if not SAMPLE.exists():
        pytest.skip("sample_bus.jpg not present in models/")
    config = PerceptionConfig(model_path=str(WEIGHTS), device="cpu")
    pipe = PerceptionPipeline(config=config)
    image = cv2.imread(str(SAMPLE))
    assert image is not None

    # Synthetic sequence (translated copies) -- NOT camera validation.
    tracker = ObjectTracker()
    bus_ids = []
    for step in range(3):
        shifted = cv2.warpAffine(image, np.float32([[1, 0, step * 4], [0, 1, 0]]),
                                 (image.shape[1], image.shape[0]))
        result = pipe.process(shifted)
        frame_dets = to_member2_frame_detections(result, timestamp_s=float(step))
        tracked = tracker.update(frame_dets.detections,
                                 frame_width=frame_dets.frame_width,
                                 frame_height=frame_dets.frame_height,
                                 timestamp_s=frame_dets.timestamp_s)
        bus_tracks = [t for t in tracked.tracks if t.object_class == "bus"]
        assert len(bus_tracks) == 1, f"frame {step}: {tracked.tracks}"
        bus_ids.append(bus_tracks[0].track_id)
        assert bus_tracks[0].confidence > 0.8
        assert bus_tracks[0].bbox.x1 >= 0
    assert len(set(bus_ids)) == 1  # bus keeps one ByteTrack ID across frames
