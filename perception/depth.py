"""Monocular depth estimation (Member 1) -- RELATIVE depth only.

Supported estimators (MiDaS / Depth Anything family) produce a
relative depth map: larger value = nearer (inverse-depth
convention). Values are unitless and scale-free. They must NEVER
be presented as calibrated metres or as sensor measurements --
consumers get per-object relative statistics tagged
depth_source="relative_depth", or "unknown" when unavailable.
"""

from typing import Optional, Protocol

import numpy as np

from perception.detector import PerceptionUnavailableError


class DepthEstimator(Protocol):
    """estimate(image) -> 2D float array, larger = nearer."""

    def estimate(self, image: np.ndarray) -> np.ndarray:
        ...


class UnavailableDepthEstimator:
    """Explicit no-depth backend: always unavailable, never guesses."""

    def estimate(self, image: np.ndarray) -> np.ndarray:
        raise PerceptionUnavailableError("depth estimation is disabled")


class DepthAnythingEstimator:
    """Lazy HuggingFace depth backend (transformers + torch).

    Imports happen on first use; missing packages raise
    PerceptionUnavailableError instead of crashing the pipeline.
    Output is resized to the input image shape.
    """

    def __init__(self, model_id: str = "depth-anything/Depth-Anything-V2-Small-hf"):
        self._model_id = model_id
        self._pipe = None

    def estimate(self, image: np.ndarray) -> np.ndarray:
        if self._pipe is None:
            try:
                from transformers import pipeline
            except ImportError as exc:
                raise PerceptionUnavailableError(
                    "transformers/torch are not installed for depth estimation"
                ) from exc
            self._pipe = pipeline("depth-estimation", model=self._model_id)
        try:
            from PIL import Image
        except ImportError as exc:
            raise PerceptionUnavailableError("Pillow is not installed") from exc
        pil_image = Image.fromarray(image)
        output = self._pipe(pil_image)["depth"]  # PIL float image
        depth = np.asarray(output, dtype=np.float64)
        if depth.shape != image.shape[:2]:
            import cv2

            depth = cv2.resize(
                depth, (image.shape[1], image.shape[0]),
                interpolation=cv2.INTER_LINEAR,
            )
        return depth


def depth_stats(
    depth_map: Optional[np.ndarray],
    image_shape: tuple[int, ...],
    mask: Optional[np.ndarray] = None,
    bbox_xyxy: Optional[tuple[float, float, float, float]] = None,
) -> tuple[Optional[float], Optional[float]]:
    """(relative_median, relative_min) over a mask or bbox region.

    Returns (None, None) -- unknown, never invented -- when the map
    is missing, misshapen, empty, or contains no finite values in
    the region. Min is the smallest relative-depth value in the
    region (farthest surface); median summarises the object.
    """
    if depth_map is None:
        return None, None
    # NOTE: deliberately no whole-map dtype conversion -- converting
    # an (H, W) float32 map to float64 per detection cost ~4 ms/call
    # at 810x1080. Only the selected region values are converted.
    depth = np.asarray(depth_map)
    if depth.ndim != 2 or depth.shape != image_shape[:2]:
        return None, None
    if mask is not None and np.asarray(mask).shape == depth.shape:
        values = depth[np.asarray(mask, dtype=bool)]
    elif bbox_xyxy is not None:
        height, width = depth.shape
        x_min = max(0, int(bbox_xyxy[0]))
        y_min = max(0, int(bbox_xyxy[1]))
        x_max = min(width, int(round(bbox_xyxy[2])))
        y_max = min(height, int(round(bbox_xyxy[3])))
        if x_max <= x_min or y_max <= y_min:
            return None, None
        values = depth[y_min:y_max, x_min:x_max].ravel()
    else:
        return None, None
    values = values.astype(np.float64, copy=False)
    values = values[np.isfinite(values)]
    if values.size == 0:
        return None, None
    return float(np.median(values)), float(np.min(values))
