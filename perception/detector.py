"""Object detection / instance-segmentation backend (Member 1).

The real backend wraps Ultralytics YOLO behind a small protocol so
tests (and future ONNX/TFLite backends) can substitute fakes. The
model is loaded lazily, once per weights path, behind a lock --
never reloaded per frame. If ultralytics is not installed, calls
raise PerceptionUnavailableError: the pipeline must NEVER invent
detections when inference is unavailable.
"""

import threading
from dataclasses import dataclass
from typing import Optional, Protocol

import numpy as np

from perception.contracts import BoundingBoxXYXY


class PerceptionUnavailableError(RuntimeError):
    """Raised when a perception backend/dependency is unavailable."""


@dataclass
class RawDetection:
    """One backend-native detection, before pipeline filtering."""

    class_name: str
    confidence: float
    bbox: BoundingBoxXYXY
    class_id: Optional[int] = None
    mask: Optional[np.ndarray] = None  # bool array, image-shaped


class DetectorBackend(Protocol):
    name: str

    def detect(self, image: np.ndarray) -> list[RawDetection]:
        ...


# --- Model cache: one loaded model per weights path, thread-safe ----------

_MODEL_CACHE: dict[str, object] = {}
_MODEL_CACHE_LOCK = threading.Lock()


def _default_model_loader(model_path: str):
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise PerceptionUnavailableError(
            "ultralytics is not installed. Install it in the project "
            "venv to enable YOLO perception (pip install ultralytics); "
            "no detections will be fabricated in the meantime."
        ) from exc
    return YOLO(model_path)


def _get_model(model_path: str, loader=None):
    """Return the cached model for `model_path`, loading once."""
    if model_path in _MODEL_CACHE:
        return _MODEL_CACHE[model_path]
    with _MODEL_CACHE_LOCK:
        if model_path not in _MODEL_CACHE:
            _MODEL_CACHE[model_path] = (loader or _default_model_loader)(model_path)
    return _MODEL_CACHE[model_path]


def _resolve_device(requested: str) -> str:
    """CPU fallback: a requested GPU that is not usable falls back."""
    if not requested or requested == "cpu":
        return "cpu"
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"


class YoloBackend:
    """Ultralytics YOLO detection (+segmentation when weights support it)."""

    name = "yolo"

    def __init__(self, config, model_loader=None):
        self._config = config
        self._loader = model_loader

    def detect(self, image: np.ndarray) -> list[RawDetection]:
        config = self._config
        model = _get_model(config.model_path, self._loader)
        device = _resolve_device(config.device)
        results = model.predict(
            image,
            conf=config.confidence,
            imgsz=config.image_size,
            device=device,
            verbose=False,
        )
        result = results[0]
        names = result.names or {}
        boxes = result.boxes

        # Vectorised extraction: convert the box tensors to numpy
        # once (one transfer) instead of per-coordinate .item()
        # syncs, and threshold all masks in a single pass (resulting
        # per-detection masks are views, not copies).
        try:
            xyxy = boxes.xyxy.detach().cpu().numpy()
            cls_ids = boxes.cls.detach().cpu().numpy()
            confidences = boxes.conf.detach().cpu().numpy()
        except Exception:
            xyxy = cls_ids = confidences = None  # fall back to .item() below

        masks_bool = None
        if getattr(result, "masks", None) is not None:
            masks_array = np.asarray(result.masks.data)
            if masks_array.ndim == 3 and masks_array.shape[1:] == image.shape[:2]:
                masks_bool = masks_array > 0.5

        raw: list[RawDetection] = []
        for index in range(len(boxes)):
            if xyxy is not None:
                class_id = int(cls_ids[index])
                confidence = float(confidences[index])
                x_min, y_min, x_max, y_max = (float(v) for v in xyxy[index])
            else:
                class_id = int(boxes.cls[index].item())
                confidence = float(boxes.conf[index].item())
                x_min, y_min, x_max, y_max = (
                    float(boxes.xyxy[index][0].item()),
                    float(boxes.xyxy[index][1].item()),
                    float(boxes.xyxy[index][2].item()),
                    float(boxes.xyxy[index][3].item()),
                )
            raw.append(
                RawDetection(
                    class_name=str(names.get(class_id, class_id)),
                    confidence=confidence,
                    bbox=BoundingBoxXYXY(
                        x_min=x_min, y_min=y_min, x_max=x_max, y_max=y_max
                    ),
                    class_id=class_id,
                    mask=masks_bool[index] if masks_bool is not None else None,
                )
            )
        return raw
