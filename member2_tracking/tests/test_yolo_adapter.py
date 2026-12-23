from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from member2_tracking.models import BoundingBox
from member2_tracking.yolo_adapter import YoloDetectionAdapter


class _TensorLike:
    def __init__(self, values: np.ndarray) -> None:
        self._values = values

    def detach(self) -> "_TensorLike":
        return self

    def cpu(self) -> "_TensorLike":
        return self

    def numpy(self) -> np.ndarray:
        return self._values


def _ultralytics_like_result() -> SimpleNamespace:
    boxes = SimpleNamespace(
        xyxy=_TensorLike(np.array([[10, 20, 60, 120], [100, 50, 140, 130]], dtype=float)),
        conf=_TensorLike(np.array([0.9, 0.75], dtype=float)),
        cls=_TensorLike(np.array([0, 1], dtype=float)),
    )
    return SimpleNamespace(boxes=boxes, names={0: "person", 1: "car"})


def test_from_rows_accepts_standard_yolo_rows_and_filters_invalid() -> None:
    detections = YoloDetectionAdapter.from_rows(
        [
            [10, 20, 60, 120, 0.9, 0],
            [100, 50, 140, 130, 0.75, 1],
            [0, 0, 10, 10, 1.5, 0],
            [0, 0, 10, 10, 0.8, 99],
            [0, 0, 10],
            [20, 20, 80, 100, 0.6, "bicycle"],
        ],
        class_names=["person", "car"],
    )

    assert len(detections) == 3
    assert detections[0].bbox == BoundingBox(10, 20, 60, 120)
    assert detections[0].confidence == 0.9
    assert detections[0].object_class == "person"
    assert detections[1].object_class == "car"
    assert detections[2].object_class == "bicycle"


def test_from_rows_accepts_mapping_rows() -> None:
    detections = YoloDetectionAdapter.from_rows(
        [
            {
                "bbox": [10, 20, 60, 120],
                "confidence": 0.85,
                "class_id": 0,
                "detection_id": "d-1",
            },
            {
                "bbox": {"x1": 100, "y1": 50, "x2": 140, "y2": 130},
                "confidence": 0.7,
                "class_name": "car",
            },
            {
                "bbox": [180, 60, 220, 140],
                "confidence": 0.65,
                "class_name": None,
                "class_id": 1,
            },
        ],
        class_names={0: "person", 1: "car"},
    )

    assert len(detections) == 3
    assert detections[0].object_class == "person"
    assert detections[0].detection_id == "d-1"
    assert detections[1].bbox == BoundingBox(100, 50, 140, 130)
    assert detections[1].object_class == "car"
    assert detections[2].object_class == "car"


def test_from_ultralytics_reads_tensor_like_boxes_and_names() -> None:
    detections = YoloDetectionAdapter.from_ultralytics(_ultralytics_like_result())

    assert len(detections) == 2
    assert detections[0].bbox == BoundingBox(10, 20, 60, 120)
    assert detections[0].confidence == 0.9
    assert detections[0].object_class == "person"
    assert detections[1].object_class == "car"


def test_from_frame_detector_supports_ultralytics_predict_and_callable() -> None:
    class _FakeModel:
        def predict(self, frame: np.ndarray, verbose: bool = False) -> list[object]:
            return [_ultralytics_like_result()]

    model_detections = YoloDetectionAdapter.from_frame_detector(
        _FakeModel(),
        np.zeros((10, 10, 3), dtype=np.uint8),
        frame_index=0,
    )
    assert [detection.object_class for detection in model_detections] == ["person", "car"]

    def detector(frame: np.ndarray, frame_index: int) -> list[list[float]]:
        return [[10, 20, 60, 120, 0.8, 0]]

    callback_detections = YoloDetectionAdapter.from_frame_detector(
        detector,
        np.zeros((10, 10, 3), dtype=np.uint8),
        frame_index=0,
        class_names=["person"],
    )
    assert len(callback_detections) == 1
    assert callback_detections[0].bbox == BoundingBox(10, 20, 60, 120)


def test_from_ultralytics_handles_empty_or_missing_boxes() -> None:
    assert YoloDetectionAdapter.from_ultralytics(SimpleNamespace(boxes=None)) == []
    empty_boxes = SimpleNamespace(
        xyxy=_TensorLike(np.empty((0, 4))),
        conf=_TensorLike(np.empty((0,))),
        cls=_TensorLike(np.empty((0,))),
    )
    assert YoloDetectionAdapter.from_ultralytics(SimpleNamespace(boxes=empty_boxes)) == []
