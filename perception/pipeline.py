"""Perception pipeline (Member 1): image in -> PerceptionResult out.

Optional stages degrade honestly: segmentation off/unavailable ->
mask_area_px stays None; depth off/unavailable -> depth fields stay
None with depth_source="unknown". Detection failures (backend
unavailable, invalid image) raise -- detections are never invented.
Depth or segmentation work never blocks detection results: they are
attached only when their inputs succeeded for this frame.
"""

import time
from typing import Optional

import numpy as np

from perception.config import PerceptionConfig
from perception.contracts import Detection, PerceptionResult, WalkabilitySummary
from perception.depth import DepthEstimator, depth_stats
from perception.detector import DetectorBackend, PerceptionUnavailableError, YoloBackend
from perception.scheduler import InferenceScheduler
from perception.walkable import (
    SemanticSegmentationBackend,
    analyze_walkability,
    create_walkable_estimator,
    overlap_fraction,
    walkability_allows_overlap,
)


def _validate_image(image: np.ndarray) -> None:
    if image is None or not isinstance(image, np.ndarray):
        raise ValueError(f"image must be a numpy array, got {type(image).__name__}")
    if image.size == 0 or image.ndim < 2:
        raise ValueError(f"image must be a non-empty 2D/3D array, got shape {image.shape}")


class PerceptionPipeline:
    def __init__(
        self,
        config: Optional[PerceptionConfig] = None,
        detector: Optional[DetectorBackend] = None,
        depth_estimator: Optional[DepthEstimator] = None,
        walkable_estimator: Optional[SemanticSegmentationBackend] = None,
        scheduler: Optional[InferenceScheduler] = None,
    ):
        self.config = config or PerceptionConfig()
        self._detector = detector or YoloBackend(self.config)
        self._depth = depth_estimator  # None = depth disabled
        if walkable_estimator is not None:
            self._walkable = walkable_estimator
        elif self.config.enable_walkable:
            # Model selected by config/registry -- switching models
            # (e.g. to a future Apache-2.0 adapter) needs no pipeline
            # or backend change. Construction is lazy (no load yet);
            # an unknown model name raises ValueError here.
            self._walkable = create_walkable_estimator(
                self.config.walkable_model,
                model_id=self.config.semantic_model_id,
            )
        else:
            self._walkable = None  # walkability disabled/unavailable
        self._scheduler = scheduler  # None = run enabled stages every call
        self._last_result: Optional[PerceptionResult] = None

    def process(
        self,
        image: np.ndarray,
        frame_index: int = 0,
        *,
        need_path: bool = False,
        need_depth: bool = False,
    ) -> PerceptionResult:
        _validate_image(image)
        started = time.perf_counter()

        decision = None
        if self._scheduler is not None:
            decision = self._scheduler.decide(
                frame_index, path_needed=need_path, has_relevant_objects=need_depth
            )
            if not decision.run_detection and self._last_result is not None:
                # Detection not due this frame: reuse the last result
                # (Member 2 tracking propagates it); never recompute.
                return self._last_result

        detect_started = time.perf_counter()
        raw_detections = self._detector.detect(image)
        if self._scheduler is not None:
            self._scheduler.record_latency(
                "detection", (time.perf_counter() - detect_started) * 1000.0
            )

        depth_map = None
        depth_available = False
        depth_due = decision.run_depth if decision else True
        if self._depth is not None and depth_due:
            depth_started = time.perf_counter()
            try:
                depth_map = self._depth.estimate(image)
                depth_available = depth_map is not None
            except PerceptionUnavailableError:
                depth_map = None  # optional stage: degrade to unknown
            if self._scheduler is not None:
                self._scheduler.record_latency(
                    "depth", (time.perf_counter() - depth_started) * 1000.0
                )

        walkability = WalkabilitySummary()
        walkable_masks = None
        seg_due = decision.run_segmentation if decision else True
        if self.config.enable_walkable and self._walkable is not None and seg_due:
            seg_started = time.perf_counter()
            try:
                confidence_map = None
                if hasattr(self._walkable, "segment_with_confidence"):
                    label_map, confidence_map = self._walkable.segment_with_confidence(image)
                else:
                    label_map = self._walkable.segment(image)
                walkability, walkable_masks = analyze_walkability(
                    label_map,
                    image.shape,
                    backend=getattr(self._walkable, "name", "semantic"),
                    confidence_map=confidence_map,
                )
            except (PerceptionUnavailableError, ValueError):
                # Optional stage failed/invalid: detection continues,
                # walkability stays explicitly unavailable/unknown.
                walkability, walkable_masks = WalkabilitySummary(), None
            if self._scheduler is not None:
                self._scheduler.record_latency(
                    "segmentation", (time.perf_counter() - seg_started) * 1000.0
                )

        detections: list[Detection] = []
        for raw in raw_detections:
            if raw.confidence < self.config.confidence:
                continue
            mask_area_px = None
            if self.config.enable_segmentation and raw.mask is not None:
                mask_area_px = int(np.count_nonzero(raw.mask))
            median, minimum = depth_stats(
                depth_map,
                image.shape,
                mask=raw.mask if self.config.enable_segmentation else None,
                bbox_xyxy=(
                    raw.bbox.x_min, raw.bbox.y_min, raw.bbox.x_max, raw.bbox.y_max
                ),
            )
            path_overlap = None
            # Reliability gate (Stage 2 hardening): when walkability
            # is unavailable or low-reliability (mostly unknown), do
            # NOT report overlap from surviving walkable pixels --
            # None (unknown) propagates to the backend instead of a
            # fabricated 0.0/outside-path or clear-path claim. The
            # summary fractions are still reported honestly.
            if walkable_masks is not None and walkability_allows_overlap(walkability):
                path_overlap = overlap_fraction(
                    raw.mask if self.config.enable_segmentation else None,
                    (raw.bbox.x_min, raw.bbox.y_min, raw.bbox.x_max, raw.bbox.y_max),
                    walkable_masks["walkable"],
                )
            detections.append(
                Detection(
                    class_name=raw.class_name,
                    confidence=float(raw.confidence),
                    bbox=raw.bbox,
                    class_id=raw.class_id,
                    mask_area_px=mask_area_px,
                    depth_relative_median=median,
                    depth_relative_min=minimum,
                    depth_source="relative_depth" if median is not None else "unknown",
                    path_overlap_fraction=path_overlap,
                )
            )

        result = PerceptionResult(
            detections=detections,
            image_width=int(image.shape[1]),
            image_height=int(image.shape[0]),
            backend=getattr(self._detector, "name", type(self._detector).__name__),
            segmentation_enabled=self.config.enable_segmentation,
            depth_available=depth_available,
            walkability=walkability,
            inference_ms=(time.perf_counter() - started) * 1000.0,
        )
        if self._scheduler is not None:
            self._scheduler.record_latency("pipeline", result.inference_ms)
        self._last_result = result
        return result
