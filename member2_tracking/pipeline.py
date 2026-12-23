from __future__ import annotations

from typing import Iterable

from .models import FrameDetections, FrameTrackingResult
from .tracker import ObjectTracker


def process_detection_sequence(
    frames: Iterable[FrameDetections],
    tracker: ObjectTracker | None = None,
) -> list[FrameTrackingResult]:
    active_tracker = tracker or ObjectTracker()
    return [
        active_tracker.update(
            frame.detections,
            frame_width=frame.frame_width,
            frame_height=frame.frame_height,
            timestamp_s=frame.timestamp_s,
        )
        for frame in frames
    ]
