from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import numpy as np

from .models import BoundingBox, Detection

ClassNames = Mapping[int | str, str] | Sequence[str]


def _to_numpy(value: Any) -> np.ndarray:
    if value is None:
        return np.empty((0,))
    if hasattr(value, "detach"):
        value = value.detach()
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "numpy"):
        value = value.numpy()
    return np.asarray(value)


def _resolve_class_name(
    class_value: Any,
    class_names: ClassNames | None,
) -> str | None:
    if isinstance(class_value, str):
        stripped = class_value.strip()
        return stripped or None
    try:
        class_id = int(class_value)
    except (TypeError, ValueError):
        return None
    if class_names is None:
        return f"class_{class_id}"
    if isinstance(class_names, Mapping):
        name = class_names.get(class_id)
        if name is None:
            name = class_names.get(str(class_id))
        return None if name is None else str(name)
    if 0 <= class_id < len(class_names):
        return str(class_names[class_id])
    return None


def _make_detection(
    bbox_values: Sequence[Any] | Mapping[str, Any],
    confidence: Any,
    class_value: Any,
    class_names: ClassNames | None,
    detection_id: str | None = None,
) -> Detection | None:
    class_name = _resolve_class_name(class_value, class_names)
    if class_name is None:
        return None
    try:
        if isinstance(bbox_values, Mapping):
            bbox = BoundingBox.from_mapping(bbox_values)
        else:
            bbox = BoundingBox(
                float(bbox_values[0]),
                float(bbox_values[1]),
                float(bbox_values[2]),
                float(bbox_values[3]),
            )
        confidence_value = float(confidence)
        return Detection(
            bbox=bbox,
            confidence=confidence_value,
            object_class=class_name,
            detection_id=detection_id,
        )
    except (IndexError, KeyError, TypeError, ValueError):
        return None


class YoloDetectionAdapter:
    @staticmethod
    def from_rows(
        rows: Iterable[Sequence[Any] | Mapping[str, Any]],
        class_names: ClassNames | None = None,
    ) -> list[Detection]:
        detections: list[Detection] = []
        for row in rows:
            if isinstance(row, Mapping):
                if "bbox" in row:
                    raw_bbox = row["bbox"]
                else:
                    raw_bbox = [row.get("x1"), row.get("y1"), row.get("x2"), row.get("y2")]
                class_value: Any = row.get("class_name") or row.get("object_class")
                if class_value is None:
                    class_value = row.get("class_id", row.get("cls"))
                detection = _make_detection(
                    raw_bbox,
                    row.get("confidence", row.get("conf")),
                    class_value,
                    class_names,
                    None if row.get("detection_id") is None else str(row["detection_id"]),
                )
            else:
                if len(row) < 6:
                    continue
                detection = _make_detection(row[:4], row[4], row[5], class_names)
            if detection is not None:
                detections.append(detection)
        return detections

    @staticmethod
    def from_ultralytics(
        results: Any,
        class_names: ClassNames | None = None,
    ) -> list[Detection]:
        boxes = getattr(results, "boxes", None)
        if boxes is None:
            return []
        xyxy = _to_numpy(getattr(boxes, "xyxy", None))
        confidence = _to_numpy(getattr(boxes, "conf", None))
        class_ids = _to_numpy(getattr(boxes, "cls", None))
        if xyxy.size == 0:
            return []
        xyxy = np.asarray(xyxy, dtype=float).reshape(-1, 4)
        confidence = np.asarray(confidence, dtype=float).reshape(-1)
        class_ids = np.asarray(class_ids).reshape(-1)
        names = class_names
        if names is None:
            names = getattr(results, "names", None)

        limit = min(len(xyxy), len(confidence), len(class_ids))
        detections: list[Detection] = []
        for index in range(limit):
            detection = _make_detection(
                xyxy[index],
                confidence[index],
                class_ids[index],
                names,
            )
            if detection is not None:
                detections.append(detection)
        return detections

    @staticmethod
    def from_frame_detector(
        detector: Any,
        frame: Any,
        frame_index: int,
        class_names: ClassNames | None = None,
    ) -> list[Detection]:
        if hasattr(detector, "predict"):
            results = detector.predict(frame, verbose=False)
            if isinstance(results, (list, tuple)):
                result = results[0] if results else None
            else:
                result = results
            return YoloDetectionAdapter.from_ultralytics(result, class_names)
        raw = detector(frame, frame_index)
        if raw is None:
            return []
        materialized = list(raw)
        if materialized and isinstance(materialized[0], Detection):
            return materialized
        return YoloDetectionAdapter.from_rows(materialized, class_names)
