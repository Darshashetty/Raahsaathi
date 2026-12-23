from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from .models import BoundingBox, Direction, DistanceEstimate, Movement, Proximity


@dataclass(frozen=True)
class TrackObservation:
    frame_index: int
    bbox: BoundingBox

    def __post_init__(self) -> None:
        if self.frame_index < 0:
            raise ValueError("frame_index must be non-negative.")


class DirectionEstimator:
    def __init__(self, left_boundary: float = 1.0 / 3.0, right_boundary: float = 2.0 / 3.0) -> None:
        if not (0.0 < left_boundary < right_boundary < 1.0):
            raise ValueError("Direction boundaries must satisfy 0 < left < right < 1.")
        self.left_boundary = float(left_boundary)
        self.right_boundary = float(right_boundary)

    def estimate(self, bbox: BoundingBox, frame_width: int | float | None) -> Direction:
        if frame_width is None or not math.isfinite(frame_width) or frame_width <= 0:
            return Direction.UNKNOWN
        normalized_center_x = bbox.center_x / frame_width
        if normalized_center_x < self.left_boundary:
            return Direction.LEFT
        if normalized_center_x > self.right_boundary:
            return Direction.RIGHT
        return Direction.CENTER


class MovementEstimator:
    def __init__(self, window_frames: int = 8, min_scale_change: float = 0.05) -> None:
        if window_frames < 1:
            raise ValueError("window_frames must be at least 1.")
        if not 0.0 <= min_scale_change < 1.0:
            raise ValueError("min_scale_change must be between 0.0 (inclusive) and 1.0 (exclusive).")
        self.window_frames = int(window_frames)
        self.min_scale_change = float(min_scale_change)

    def estimate(self, observations: Sequence[TrackObservation]) -> Movement:
        if len(observations) < 2:
            return Movement.UNKNOWN
        current = observations[-1]
        target_frame = current.frame_index - self.window_frames
        reference = observations[0]
        for observation in reversed(observations[:-1]):
            if observation.frame_index <= target_frame:
                reference = observation
                break

        reference_height = reference.bbox.height
        current_height = current.bbox.height
        if reference_height <= 0.0 or current_height <= 0.0:
            return Movement.UNKNOWN

        scale_ratio = current_height / reference_height
        if not math.isfinite(scale_ratio):
            return Movement.UNKNOWN
        if scale_ratio >= 1.0 + self.min_scale_change:
            return Movement.APPROACHING
        if scale_ratio <= 1.0 - self.min_scale_change:
            return Movement.MOVING_AWAY
        return Movement.STATIONARY


@dataclass(frozen=True)
class ProximityThresholds:
    near_max_m: float = 3.0
    medium_max_m: float = 8.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.near_max_m) or not math.isfinite(self.medium_max_m):
            raise ValueError("Proximity thresholds must be finite.")
        if not 0.0 < self.near_max_m < self.medium_max_m:
            raise ValueError("Proximity thresholds must satisfy 0 < near_max_m < medium_max_m.")
        object.__setattr__(self, "near_max_m", float(self.near_max_m))
        object.__setattr__(self, "medium_max_m", float(self.medium_max_m))

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProximityThresholds":
        return cls(
            near_max_m=float(payload.get("near_max_m", 3.0)),
            medium_max_m=float(payload.get("medium_max_m", 8.0)),
        )


@dataclass(frozen=True)
class CameraCalibration:
    focal_length_px: float
    object_heights_m: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.focal_length_px, (int, float)) or not math.isfinite(self.focal_length_px):
            raise ValueError("focal_length_px must be finite.")
        if self.focal_length_px <= 0.0:
            raise ValueError("focal_length_px must be greater than zero.")
        normalized_heights: dict[str, float] = {}
        for object_class, height in self.object_heights_m.items():
            if not isinstance(object_class, str) or not object_class.strip():
                raise ValueError("Calibration class names must not be blank.")
            if not isinstance(height, (int, float)) or not math.isfinite(height) or height <= 0.0:
                raise ValueError("Calibration object heights must be finite and greater than zero.")
            normalized_heights[object_class.strip().lower()] = float(height)
        object.__setattr__(self, "focal_length_px", float(self.focal_length_px))
        object.__setattr__(self, "object_heights_m", normalized_heights)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CameraCalibration":
        try:
            focal_length_px = float(payload["focal_length_px"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Calibration requires numeric focal_length_px.") from exc
        raw_heights = payload.get("object_heights_m", {})
        if not isinstance(raw_heights, Mapping):
            raise ValueError("object_heights_m must be a mapping of class name to height in metres.")
        heights: dict[str, float] = {}
        for object_class, height in raw_heights.items():
            heights[str(object_class)] = float(height)
        return cls(focal_length_px=focal_length_px, object_heights_m=heights)


class DistanceEstimator:
    def __init__(
        self,
        calibration: CameraCalibration | None = None,
        thresholds: ProximityThresholds | None = None,
    ) -> None:
        self.calibration = calibration
        self.thresholds = thresholds or ProximityThresholds()

    def estimate(self, object_class: str, bbox: BoundingBox) -> tuple[DistanceEstimate | None, Proximity]:
        if self.calibration is None:
            return None, Proximity.UNKNOWN
        height_m = self.calibration.object_heights_m.get(object_class.strip().lower())
        if height_m is None or bbox.height <= 0.0:
            return None, Proximity.UNKNOWN
        meters = self.calibration.focal_length_px * height_m / bbox.height
        if not math.isfinite(meters) or meters <= 0.0:
            return None, Proximity.UNKNOWN
        estimate = DistanceEstimate(
            meters=meters,
            method="pinhole_height_prior",
            is_estimate=True,
        )
        return estimate, self.proximity_for(meters)

    def proximity_for(self, meters: float) -> Proximity:
        if not math.isfinite(meters) or meters <= 0.0:
            return Proximity.UNKNOWN
        if meters <= self.thresholds.near_max_m:
            return Proximity.NEAR
        if meters <= self.thresholds.medium_max_m:
            return Proximity.MEDIUM
        return Proximity.FAR
