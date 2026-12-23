"""Member 1 AI perception package (RaahSaathi).

Modular computer-vision pipeline: YOLO detection (+instance
segmentation from the same run), optional relative monocular
depth, and an adapter producing Member 3 backend payloads.
Backends are pluggable; anything unavailable raises
PerceptionUnavailableError instead of fabricating output.
Nothing here loads a model at import time.
"""

from perception.adapter import to_member3_frame_payload
from perception.config import PerceptionConfig
from perception.contracts import (
    BoundingBoxXYXY,
    Detection,
    PerceptionResult,
    WalkabilitySummary,
)
from perception.depth import DepthAnythingEstimator, UnavailableDepthEstimator
from perception.detector import (
    PerceptionUnavailableError,
    RawDetection,
    YoloBackend,
)
from perception.pipeline import PerceptionPipeline
from perception.scheduler import (
    BoundedFrameQueue,
    InferenceScheduler,
    QueuedFrame,
    SchedulerConfig,
)
from perception.walkable import (
    DEFAULT_WALKABLE_MODEL,
    LOW_CONFIDENCE_THRESHOLD,
    WALKABLE_MODEL_REGISTRY,
    HuggingFaceWalkableEstimator,
    SemanticSegmentationBackend,
    UnavailableWalkableEstimator,
    WalkabilityModelSpec,
    analyze_walkability,
    create_walkable_estimator,
    overlap_fraction,
    walkability_allows_overlap,
)

__all__ = [
    "DEFAULT_WALKABLE_MODEL",
    "LOW_CONFIDENCE_THRESHOLD",
    "WALKABLE_MODEL_REGISTRY",
    "BoundedFrameQueue",
    "BoundingBoxXYXY",
    "Detection",
    "DepthAnythingEstimator",
    "HuggingFaceWalkableEstimator",
    "InferenceScheduler",
    "PerceptionConfig",
    "PerceptionPipeline",
    "PerceptionResult",
    "PerceptionUnavailableError",
    "QueuedFrame",
    "RawDetection",
    "SchedulerConfig",
    "SemanticSegmentationBackend",
    "UnavailableDepthEstimator",
    "UnavailableWalkableEstimator",
    "WalkabilityModelSpec",
    "WalkabilitySummary",
    "YoloBackend",
    "analyze_walkability",
    "create_walkable_estimator",
    "walkability_allows_overlap",
    "overlap_fraction",
    "to_member3_frame_payload",
]
