"""Adapter: Member 1 PerceptionResult -> Member 2 tracking inputs.

Stage 3B-1 integration seam. Member 2 (`member2_tracking`) consumes
its own `Detection`/`FrameDetections` models -- NOT Member 1's
dataclasses -- so this adapter converts field-by-field:

    perception.Detection.class_name   -> member2.Detection.object_class
    perception.Detection.confidence   -> member2.Detection.confidence
    perception.BoundingBoxXYXY        -> member2.BoundingBox(x1,y1,x2,y2)
    PerceptionResult.image_width/height -> FrameDetections frame dims

Deliberately NOT mapped (no fabrication):
- tracking IDs: never generated here; Member 2's tracker owns them
- detection_id: Member 2's per-detection id stays None (Member 1's
  class_id is a model class index, not a detection identity, and
  Member 2 has no class_id field -- class_name is the canonical key)
- metric distance: not a perception output; Member 2 estimates it
  itself from calibration, or leaves it UNKNOWN

The Member 2 import is lazy (inside functions) and wrapped: if
`member2_tracking` (or its supervision dependency) is unavailable,
callers get PerceptionUnavailableError -- perception itself never
breaks because tracking is absent. One pipeline run feeds the
tracker directly; no second YOLO inference is ever triggered here.
"""

import math
from typing import Optional

from perception.contracts import PerceptionResult
from perception.detector import PerceptionUnavailableError


def _member2_models():
    """Import member2_tracking.models lazily with a clear error."""
    try:
        from member2_tracking import models as member2_models

        return member2_models
    except ImportError as exc:
        raise PerceptionUnavailableError(
            f"member2_tracking is unavailable ({exc}); "
            "install it (member2_tracking/requirements.txt) to enable tracking input"
        ) from exc


def _finite_number(value, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number, got {value!r}")
    if not math.isfinite(value):
        raise ValueError(f"{field} must be finite, got {value!r}")
    return float(value)


def to_member2_detections(result: PerceptionResult):
    """Convert a PerceptionResult to a list of Member 2 Detections.

    Coordinates and confidences are preserved exactly (validated
    finite, bbox must have positive area -- the Member 2 model's own
    constructors re-validate). Empty input -> empty list. Malformed
    results/detections raise TypeError/ValueError with context;
    nothing is silently dropped or invented.
    """
    if result is None or not hasattr(result, "detections"):
        raise TypeError(
            f"expected a PerceptionResult with .detections, got {type(result).__name__}"
        )
    models = _member2_models()
    converted = []
    for index, det in enumerate(result.detections):
        try:
            bbox = det.bbox
            x_min = _finite_number(bbox.x_min, f"detections[{index}].bbox.x_min")
            y_min = _finite_number(bbox.y_min, f"detections[{index}].bbox.y_min")
            x_max = _finite_number(bbox.x_max, f"detections[{index}].bbox.x_max")
            y_max = _finite_number(bbox.y_max, f"detections[{index}].bbox.y_max")
            confidence = _finite_number(det.confidence, f"detections[{index}].confidence")
            class_name = det.class_name
            if not isinstance(class_name, str) or not class_name.strip():
                raise ValueError(
                    f"detections[{index}].class_name must be a non-empty string, "
                    f"got {class_name!r}"
                )
            converted.append(
                models.Detection(
                    bbox=models.BoundingBox(x1=x_min, y1=y_min, x2=x_max, y2=y_max),
                    confidence=confidence,
                    object_class=class_name.strip(),
                    # detection_id stays None: class_id is a model
                    # class index, not a detection identity, and
                    # tracking IDs are Member 2's responsibility.
                    detection_id=None,
                )
            )
        except AttributeError as exc:
            raise TypeError(
                f"detections[{index}] is missing required perception fields: {exc}"
            ) from exc
        except ValueError as exc:
            raise ValueError(f"invalid detection at index {index}: {exc}") from exc
    return converted


def to_member2_frame_detections(
    result: PerceptionResult, timestamp_s: Optional[float] = None
):
    """Convert a PerceptionResult to Member 2 FrameDetections.

    Carries frame dimensions from the perception run and an optional
    producer timestamp (seconds, same clock the caller fed the
    pipeline) -- validated finite by the Member 2 model.
    """
    if result is None or not hasattr(result, "detections"):
        raise TypeError(
            f"expected a PerceptionResult with .detections, got {type(result).__name__}"
        )
    models = _member2_models()
    width = getattr(result, "image_width", None)
    height = getattr(result, "image_height", None)
    return models.FrameDetections(
        detections=tuple(to_member2_detections(result)),
        frame_width=width if isinstance(width, int) and width > 0 else None,
        frame_height=height if isinstance(height, int) and height > 0 else None,
        timestamp_s=timestamp_s,
    )


class PerceptionFrameDetector:
    """Member 2 FrameDetector protocol built on the Member 1 pipeline.

    Callable as `detector(frame, frame_index) -> list[member2 Detection]`
    for Member 2's pipeline/video helpers. Each call runs the
    perception pipeline exactly once on that frame -- the tracker
    consumes the same detections, no second YOLO inference occurs.
    """

    def __init__(self, pipeline):
        self._pipeline = pipeline

    def __call__(self, frame, frame_index: int):
        result = self._pipeline.process(frame, frame_index=frame_index)
        return to_member2_detections(result)
