from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import cv2
import numpy as np

from .interfaces import FrameDetector, TrackingResultSink
from .models import FrameDetections, FrameTrackingResult
from .tracker import ObjectTracker


@dataclass(frozen=True)
class VideoTrackingSummary:
    frames_read: int
    frames_written: int
    unique_track_ids: tuple[int, ...]
    output_path: str | None = None


def draw_track_overlay(frame: np.ndarray, result: FrameTrackingResult) -> np.ndarray:
    annotated = frame.copy()
    for track in result.tracks:
        x1 = int(round(track.bbox.x1))
        y1 = int(round(track.bbox.y1))
        x2 = int(round(track.bbox.x2))
        y2 = int(round(track.bbox.y2))
        cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 220, 0), 2)
        distance_label = (
            f" ~{track.distance.meters:.1f}m"
            if track.distance is not None
            else ""
        )
        label = (
            f"#{track.track_id} {track.object_class} "
            f"{track.direction.value} {track.movement.value} "
            f"{track.proximity.value}{distance_label}"
        )
        text_y = max(18, y1 - 6)
        cv2.putText(
            annotated,
            label,
            (max(0, x1), text_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (0, 0, 0),
            3,
            cv2.LINE_AA,
        )
        cv2.putText(
            annotated,
            label,
            (max(0, x1), text_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
    return annotated


def process_video(
    input_path: str | Path,
    output_path: str | Path | None = None,
    detector: FrameDetector | None = None,
    precomputed: Mapping[int, FrameDetections] | None = None,
    tracker: ObjectTracker | None = None,
    draw: bool = True,
    on_result: TrackingResultSink | None = None,
) -> VideoTrackingSummary:
    if detector is not None and precomputed is not None:
        raise ValueError("Provide either detector or precomputed detections, not both.")
    if detector is None and precomputed is None:
        raise ValueError("Provide a detector callback or precomputed detections.")

    source = Path(input_path)
    destination = Path(output_path) if output_path is not None else None
    active_tracker = tracker or ObjectTracker()

    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise ValueError(f"Could not open video input: {source}")

    fps = float(capture.get(cv2.CAP_PROP_FPS))
    if not math.isfinite(fps) or fps <= 0.0:
        fps = 30.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))

    writer: cv2.VideoWriter | None = None
    if destination is not None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(destination), fourcc, fps, (width, height))
        if not writer.isOpened():
            capture.release()
            raise ValueError(f"Could not open video output: {destination}")

    frames_read = 0
    frames_written = 0
    track_ids: set[int] = set()
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            frame_height, frame_width = frame.shape[:2]
            timestamp_s = frames_read / fps if fps > 0.0 else None

            if precomputed is not None:
                frame_input = precomputed.get(frames_read)
                detections = frame_input.detections if frame_input is not None else ()
            else:
                detections = detector(frame, frames_read)

            result = active_tracker.update(
                detections=detections,
                frame_width=frame_width,
                frame_height=frame_height,
                timestamp_s=timestamp_s,
            )
            frames_read += 1
            track_ids.update(track.track_id for track in result.tracks)
            if on_result is not None:
                on_result(result)
            if writer is not None:
                output_frame = draw_track_overlay(frame, result) if draw else frame
                writer.write(output_frame)
                frames_written += 1
    finally:
        capture.release()
        if writer is not None:
            writer.release()

    return VideoTrackingSummary(
        frames_read=frames_read,
        frames_written=frames_written,
        unique_track_ids=tuple(sorted(track_ids)),
        output_path=None if destination is None else str(destination),
    )
