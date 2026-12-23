from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
import supervision as sv

from .models import BoundingBox, Detection


@dataclass(frozen=True)
class TrackerUpdate:
    track_id: int
    object_class: str
    bbox: BoundingBox
    confidence: float


class ByteTrackBackend:
    def __init__(
        self,
        track_activation_threshold: float = 0.25,
        lost_track_buffer: int = 30,
        minimum_matching_threshold: float = 0.8,
        frame_rate: int = 30,
        minimum_consecutive_frames: int = 1,
    ) -> None:
        self.track_activation_threshold = float(track_activation_threshold)
        self.lost_track_buffer = int(lost_track_buffer)
        self.minimum_matching_threshold = float(minimum_matching_threshold)
        self.frame_rate = int(frame_rate)
        self.minimum_consecutive_frames = int(minimum_consecutive_frames)
        self._class_to_id: dict[str, int] = {}
        self._id_to_class: dict[int, str] = {}
        self._byte_track = self._create_byte_track()

    def _create_byte_track(self) -> sv.ByteTrack:
        return sv.ByteTrack(
            track_activation_threshold=self.track_activation_threshold,
            lost_track_buffer=self.lost_track_buffer,
            minimum_matching_threshold=self.minimum_matching_threshold,
            frame_rate=self.frame_rate,
            minimum_consecutive_frames=self.minimum_consecutive_frames,
        )

    def reset(self) -> None:
        self._class_to_id.clear()
        self._id_to_class.clear()
        self._byte_track = self._create_byte_track()

    def _class_id_for(self, object_class: str) -> int:
        normalized = object_class.strip().lower()
        class_id = self._class_to_id.get(normalized)
        if class_id is None:
            class_id = len(self._class_to_id)
            self._class_to_id[normalized] = class_id
            self._id_to_class[class_id] = normalized
        return class_id

    def update(self, detections: Sequence[Detection]) -> list[TrackerUpdate]:
        if not detections:
            tracked = self._byte_track.update_with_detections(sv.Detections.empty())
        else:
            xyxy = []
            confidence = []
            class_ids = []
            for detection in detections:
                xyxy.append(detection.bbox.to_list())
                confidence.append(detection.confidence)
                class_ids.append(self._class_id_for(detection.object_class))
            sv_detections = sv.Detections(
                xyxy=np.asarray(xyxy, dtype=np.float32).reshape(-1, 4),
                confidence=np.asarray(confidence, dtype=np.float32).reshape(-1),
                class_id=np.asarray(class_ids, dtype=int).reshape(-1),
            )
            tracked = self._byte_track.update_with_detections(sv_detections)

        if tracked is None or len(tracked) == 0 or tracked.tracker_id is None:
            return []

        updates_by_id: dict[int, TrackerUpdate] = {}
        for index in range(len(tracked)):
            track_id = int(tracked.tracker_id[index])
            if track_id < 0:
                continue
            class_id = int(tracked.class_id[index]) if tracked.class_id is not None else -1
            object_class = self._id_to_class.get(class_id, f"class_{class_id}")
            raw_bbox = tracked.xyxy[index]
            bbox = BoundingBox(
                float(raw_bbox[0]),
                float(raw_bbox[1]),
                float(raw_bbox[2]),
                float(raw_bbox[3]),
            )
            confidence = 0.0 if tracked.confidence is None else float(tracked.confidence[index])
            update = TrackerUpdate(
                track_id=track_id,
                object_class=object_class,
                bbox=bbox,
                confidence=max(0.0, min(1.0, confidence)),
            )
            existing = updates_by_id.get(track_id)
            if existing is None or update.confidence > existing.confidence:
                updates_by_id[track_id] = update

        return [updates_by_id[track_id] for track_id in sorted(updates_by_id)]
