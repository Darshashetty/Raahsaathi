"""Member 1 perception output contracts.

These dataclasses are the seam between perception (Member 1) and
every consumer (Member 2 tracking, Member 3 backend adapter).
Depth fields are RELATIVE monocular depth statistics -- they are
never metres and never a sensor measurement (see depth.py).
"""

import math
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class BoundingBoxXYXY:
    """Axis-aligned box in image coordinates (pixels)."""

    x_min: float
    y_min: float
    x_max: float
    y_max: float

    def __post_init__(self) -> None:
        for name in ("x_min", "y_min", "x_max", "y_max"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"bounding box {name} must be a number, got {value!r}")
            if not math.isfinite(value):
                raise ValueError(f"bounding box {name} must be finite, got {value!r}")
        if self.x_max <= self.x_min:
            raise ValueError("bounding box x_max must be greater than x_min")
        if self.y_max <= self.y_min:
            raise ValueError("bounding box y_max must be greater than y_min")

    def to_dict(self) -> dict:
        return {
            "x_min": float(self.x_min),
            "y_min": float(self.y_min),
            "x_max": float(self.x_max),
            "y_max": float(self.y_max),
        }


@dataclass
class Detection:
    """One detected object with optional segmentation/depth context."""

    class_name: str
    confidence: float
    bbox: BoundingBoxXYXY
    class_id: Optional[int] = None
    # Instance-segmentation context (same inference run as the box,
    # so box/mask/class/confidence are mutually consistent).
    mask_area_px: Optional[int] = None
    # Relative depth statistics (unitless, larger = nearer for the
    # supported estimators). NEVER metres, NEVER sensor-measured.
    depth_relative_median: Optional[float] = None
    depth_relative_min: Optional[float] = None
    # "relative_depth" when depth stats exist, else "unknown".
    depth_source: str = "unknown"
    # Fraction of this object's bbox/mask overlapping potentially
    # walkable ground (0..1), or None when walkability is unavailable
    # (unknown -- never assumed outside-path or safe).
    path_overlap_fraction: Optional[float] = None

    def __post_init__(self) -> None:
        if not isinstance(self.class_name, str) or not self.class_name.strip():
            raise ValueError(f"class_name must be a non-empty string, got {self.class_name!r}")
        self.class_name = self.class_name.strip()
        if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
            raise ValueError(f"confidence must be a finite number in [0, 1], got {self.confidence!r}")
        if not math.isfinite(self.confidence) or not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"confidence must be a finite number in [0, 1], got {self.confidence!r}")
        if self.mask_area_px is not None and self.mask_area_px < 0:
            raise ValueError(f"mask_area_px must be >= 0, got {self.mask_area_px!r}")
        if self.path_overlap_fraction is not None:
            overlap = self.path_overlap_fraction
            if isinstance(overlap, bool) or not isinstance(overlap, (int, float)) \
                    or not math.isfinite(overlap) or not 0.0 <= overlap <= 1.0:
                raise ValueError(
                    f"path_overlap_fraction must be finite in [0, 1], got {overlap!r}"
                )


@dataclass
class WalkabilitySummary:
    """Frame-level walkable-area understanding (Part 4).

    Fractions are pixel shares of the image (or None when the
    walkability model is unavailable). Road/sidewalk/walkable
    classification NEVER guarantees safety -- it only describes
    ground type; `reliability` drops as the unknown share grows.
    """

    available: bool = False
    backend: str = "unavailable"
    walkable_fraction: Optional[float] = None
    road_fraction: Optional[float] = None
    obstacle_fraction: Optional[float] = None
    unknown_fraction: Optional[float] = None
    reliability: str = "unknown"  # high | moderate | low | unknown


@dataclass
class PerceptionResult:
    """Everything one pipeline run produced for one image."""

    detections: list[Detection] = field(default_factory=list)
    image_width: int = 0
    image_height: int = 0
    backend: str = "unknown"
    segmentation_enabled: bool = False
    depth_available: bool = False
    walkability: WalkabilitySummary = field(default_factory=WalkabilitySummary)
    inference_ms: float = 0.0
