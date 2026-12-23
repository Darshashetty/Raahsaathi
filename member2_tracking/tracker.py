from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Sequence

from .bytetrack_backend import ByteTrackBackend
from .geometry import (
    CameraCalibration,
    DirectionEstimator,
    DistanceEstimator,
    MovementEstimator,
    ProximityThresholds,
    TrackObservation,
)
from .models import Detection, FrameTrackingResult, Track


@dataclass(frozen=True)
class TrackerConfig:
    track_activation_threshold: float = 0.25
    lost_track_buffer: int = 30
    minimum_matching_threshold: float = 0.8
    frame_rate: int = 30
    minimum_consecutive_frames: int = 1
    duplicate_iou_threshold: float = 0.85
    movement_window_frames: int = 8
    movement_min_scale_change: float = 0.05
    history_ttl_frames: int = 180
    left_boundary: float = 1.0 / 3.0
    right_boundary: float = 2.0 / 3.0
    calibration: CameraCalibration | None = None
    proximity_thresholds: ProximityThresholds = field(default_factory=ProximityThresholds)

    def __post_init__(self) -> None:
        if not 0.0 <= self.track_activation_threshold <= 1.0:
            raise ValueError("track_activation_threshold must be between 0.0 and 1.0.")
        if self.lost_track_buffer < 1:
            raise ValueError("lost_track_buffer must be at least 1.")
        if not 0.0 <= self.minimum_matching_threshold <= 1.0:
            raise ValueError("minimum_matching_threshold must be between 0.0 and 1.0.")
        if self.frame_rate < 1:
            raise ValueError("frame_rate must be at least 1.")
        if self.minimum_consecutive_frames < 1:
            raise ValueError("minimum_consecutive_frames must be at least 1.")
        if not 0.0 < self.duplicate_iou_threshold <= 1.0:
            raise ValueError("duplicate_iou_threshold must be in (0.0, 1.0].")
        if self.history_ttl_frames < 1:
            raise ValueError("history_ttl_frames must be at least 1.")
        if self.movement_window_frames < 1:
            raise ValueError("movement_window_frames must be at least 1.")
        if not 0.0 <= self.movement_min_scale_change < 1.0:
            raise ValueError("movement_min_scale_change must be in [0.0, 1.0).")


@dataclass
class _TrackHistory:
    observations: deque[TrackObservation]
    frames_seen: int = 0
    last_seen_frame: int = 0


class ObjectTracker:
    def __init__(self, config: TrackerConfig | None = None) -> None:
        self.config = config or TrackerConfig()
        self._direction_estimator = DirectionEstimator(
            left_boundary=self.config.left_boundary,
            right_boundary=self.config.right_boundary,
        )
        self._movement_estimator = MovementEstimator(
            window_frames=self.config.movement_window_frames,
            min_scale_change=self.config.movement_min_scale_change,
        )
        self._distance_estimator = DistanceEstimator(
            calibration=self.config.calibration,
            thresholds=self.config.proximity_thresholds,
        )
        self._backend = ByteTrackBackend(
            track_activation_threshold=self.config.track_activation_threshold,
            lost_track_buffer=self.config.lost_track_buffer,
            minimum_matching_threshold=self.config.minimum_matching_threshold,
            frame_rate=self.config.frame_rate,
            minimum_consecutive_frames=self.config.minimum_consecutive_frames,
        )
        self._histories: dict[int, _TrackHistory] = {}
        self._history_ttl_frames = max(
            self.config.history_ttl_frames,
            self.config.lost_track_buffer,
        )
        self._next_frame_index = 0

    def update(
        self,
        detections: Sequence[Detection],
        frame_width: int | None = None,
        frame_height: int | None = None,
        timestamp_s: float | None = None,
    ) -> FrameTrackingResult:
        current_frame_index = self._next_frame_index
        self._next_frame_index += 1
        normalized_width = frame_width if frame_width is not None and frame_width > 0 else None
        normalized_height = frame_height if frame_height is not None and frame_height > 0 else None

        self._prune_histories(current_frame_index)
        unique_detections = self._suppress_duplicate_detections(list(detections))
        updates = self._backend.update(unique_detections)

        tracks: list[Track] = []
        for update in updates:
            history = self._histories.get(update.track_id)
            if history is None:
                history = _TrackHistory(
                    observations=deque(maxlen=max(64, self.config.movement_window_frames * 8)),
                )
                self._histories[update.track_id] = history

            observation = TrackObservation(frame_index=current_frame_index, bbox=update.bbox)
            history.observations.append(observation)
            history.frames_seen += 1
            history.last_seen_frame = current_frame_index

            direction = self._direction_estimator.estimate(update.bbox, normalized_width)
            movement = self._movement_estimator.estimate(list(history.observations))
            distance, proximity = self._distance_estimator.estimate(
                update.object_class,
                update.bbox,
            )

            tracks.append(
                Track(
                    track_id=update.track_id,
                    object_class=update.object_class,
                    bbox=update.bbox,
                    confidence=update.confidence,
                    direction=direction,
                    movement=movement,
                    distance=distance,
                    proximity=proximity,
                    frames_seen=history.frames_seen,
                ),
            )

        return FrameTrackingResult(
            frame_index=current_frame_index,
            tracks=tuple(sorted(tracks, key=lambda track: track.track_id)),
            frame_width=normalized_width,
            frame_height=normalized_height,
            timestamp_s=timestamp_s,
        )

    def reset(self) -> None:
        self._backend.reset()
        self._histories.clear()
        self._next_frame_index = 0

    def _prune_histories(self, current_frame_index: int) -> None:
        stale_ids = [
            track_id
            for track_id, history in self._histories.items()
            if current_frame_index - history.last_seen_frame > self._history_ttl_frames
        ]
        for track_id in stale_ids:
            del self._histories[track_id]

    def _suppress_duplicate_detections(self, detections: list[Detection]) -> list[Detection]:
        if len(detections) < 2:
            return detections
        ordered = sorted(detections, key=lambda detection: detection.confidence, reverse=True)
        kept: list[Detection] = []
        for detection in ordered:
            class_key = detection.object_class.strip().lower()
            is_duplicate = any(
                other.object_class.strip().lower() == class_key
                and detection.bbox.iou(other.bbox) >= self.config.duplicate_iou_threshold
                for other in kept
            )
            if not is_duplicate:
                kept.append(detection)
        return kept
