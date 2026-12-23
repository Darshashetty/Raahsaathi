from __future__ import annotations

from .bytetrack_backend import ByteTrackBackend, TrackerUpdate
from .geometry import (
    CameraCalibration,
    DirectionEstimator,
    DistanceEstimator,
    MovementEstimator,
    ProximityThresholds,
    TrackObservation,
)
from .interfaces import FrameDetector, TrackingResultSink
from .io import load_frame_detections_jsonl, write_tracking_jsonl
from .models import (
    BoundingBox,
    Detection,
    Direction,
    DistanceEstimate,
    FrameDetections,
    FrameTrackingResult,
    MEMBER4_DIRECTION,
    MEMBER4_MOVEMENT,
    Movement,
    Proximity,
    Track,
)
from .pipeline import process_detection_sequence
from .tracker import ObjectTracker, TrackerConfig
from .video import VideoTrackingSummary, draw_track_overlay, process_video
from .yolo_adapter import YoloDetectionAdapter

__all__ = [
    "BoundingBox",
    "ByteTrackBackend",
    "CameraCalibration",
    "Detection",
    "Direction",
    "DirectionEstimator",
    "DistanceEstimate",
    "DistanceEstimator",
    "FrameDetections",
    "FrameDetector",
    "FrameTrackingResult",
    "MEMBER4_DIRECTION",
    "MEMBER4_MOVEMENT",
    "Movement",
    "MovementEstimator",
    "ObjectTracker",
    "Proximity",
    "ProximityThresholds",
    "Track",
    "TrackObservation",
    "TrackerConfig",
    "TrackerUpdate",
    "TrackingResultSink",
    "VideoTrackingSummary",
    "YoloDetectionAdapter",
    "draw_track_overlay",
    "load_frame_detections_jsonl",
    "process_detection_sequence",
    "process_video",
    "write_tracking_jsonl",
]
