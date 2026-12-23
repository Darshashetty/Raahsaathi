from __future__ import annotations

import json
import math
from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence


class Direction(str, Enum):
    LEFT = "LEFT"
    CENTER = "CENTER"
    RIGHT = "RIGHT"
    UNKNOWN = "UNKNOWN"


class Movement(str, Enum):
    APPROACHING = "APPROACHING"
    MOVING_AWAY = "MOVING_AWAY"
    STATIONARY = "STATIONARY"
    UNKNOWN = "UNKNOWN"


class Proximity(str, Enum):
    NEAR = "NEAR"
    MEDIUM = "MEDIUM"
    FAR = "FAR"
    UNKNOWN = "UNKNOWN"


MEMBER4_DIRECTION = {
    Direction.LEFT: "LEFT",
    Direction.CENTER: "AHEAD",
    Direction.RIGHT: "RIGHT",
    Direction.UNKNOWN: "UNKNOWN",
}

MEMBER4_MOVEMENT = {
    Movement.APPROACHING: "APPROACHING",
    Movement.MOVING_AWAY: "RECEDING",
    Movement.STATIONARY: "STATIONARY",
    Movement.UNKNOWN: "UNKNOWN",
}


@dataclass(frozen=True)
class BoundingBox:
    x1: float
    y1: float
    x2: float
    y2: float

    def __post_init__(self) -> None:
        values = (self.x1, self.y1, self.x2, self.y2)
        if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in values):
            raise ValueError("Bounding box coordinates must be finite numbers.")
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("Bounding box must have positive width and height.")
        object.__setattr__(self, "x1", float(self.x1))
        object.__setattr__(self, "y1", float(self.y1))
        object.__setattr__(self, "x2", float(self.x2))
        object.__setattr__(self, "y2", float(self.y2))

    @property
    def width(self) -> float:
        return self.x2 - self.x1

    @property
    def height(self) -> float:
        return self.y2 - self.y1

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center_x(self) -> float:
        return (self.x1 + self.x2) / 2.0

    @property
    def center_y(self) -> float:
        return (self.y1 + self.y2) / 2.0

    def iou(self, other: "BoundingBox") -> float:
        inter_x1 = max(self.x1, other.x1)
        inter_y1 = max(self.y1, other.y1)
        inter_x2 = min(self.x2, other.x2)
        inter_y2 = min(self.y2, other.y2)
        inter_width = max(0.0, inter_x2 - inter_x1)
        inter_height = max(0.0, inter_y2 - inter_y1)
        intersection = inter_width * inter_height
        if intersection <= 0.0:
            return 0.0
        union = self.area + other.area - intersection
        return intersection / union if union > 0.0 else 0.0

    def to_list(self) -> list[float]:
        return [self.x1, self.y1, self.x2, self.y2]

    def to_dict(self) -> dict[str, float]:
        return {"x1": self.x1, "y1": self.y1, "x2": self.x2, "y2": self.y2}

    @classmethod
    def from_sequence(cls, values: Sequence[float]) -> "BoundingBox":
        if len(values) < 4:
            raise ValueError("Bounding box requires four coordinates: x1, y1, x2, y2.")
        return cls(values[0], values[1], values[2], values[3])

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "BoundingBox":
        try:
            return cls(
                float(value["x1"]),
                float(value["y1"]),
                float(value["x2"]),
                float(value["y2"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Bounding box mapping must contain x1, y1, x2, y2.") from exc


@dataclass(frozen=True)
class Detection:
    bbox: BoundingBox
    confidence: float
    object_class: str
    detection_id: str | None = None

    def __post_init__(self) -> None:
        if not self.object_class or not self.object_class.strip():
            raise ValueError("Detection object_class must not be blank.")
        if not isinstance(self.confidence, (int, float)) or not math.isfinite(self.confidence):
            raise ValueError("Detection confidence must be finite.")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("Detection confidence must be between 0.0 and 1.0.")
        object.__setattr__(self, "confidence", float(self.confidence))
        object.__setattr__(self, "object_class", self.object_class.strip())
        if self.detection_id is not None:
            object.__setattr__(self, "detection_id", str(self.detection_id))

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Detection":
        if "bbox" in payload:
            raw_bbox = payload["bbox"]
            if isinstance(raw_bbox, Mapping):
                bbox = BoundingBox.from_mapping(raw_bbox)
            elif isinstance(raw_bbox, Sequence) and not isinstance(raw_bbox, (str, bytes)):
                bbox = BoundingBox.from_sequence(raw_bbox)
            else:
                raise ValueError("Detection bbox must be a mapping or four-item sequence.")
        else:
            bbox = BoundingBox.from_mapping(payload)

        object_class = (
            payload.get("object_class")
            or payload.get("class_name")
            or payload.get("label")
        )
        if not isinstance(object_class, str) or not object_class.strip():
            raise ValueError("Detection requires object_class or class_name.")

        try:
            confidence = float(payload["confidence"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Detection requires a numeric confidence.") from exc

        detection_id = payload.get("detection_id") or payload.get("detectionId")
        return cls(
            bbox=bbox,
            confidence=confidence,
            object_class=object_class,
            detection_id=None if detection_id is None else str(detection_id),
        )


@dataclass(frozen=True)
class DistanceEstimate:
    meters: float
    method: str = "pinhole_height_prior"
    is_estimate: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.meters, (int, float)) or not math.isfinite(self.meters):
            raise ValueError("Distance estimate must be a finite number.")
        if self.meters <= 0.0:
            raise ValueError("Distance estimate must be greater than zero.")
        if not self.method or not self.method.strip():
            raise ValueError("Distance estimate method must not be blank.")
        object.__setattr__(self, "meters", float(self.meters))
        object.__setattr__(self, "method", self.method.strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "meters": self.meters,
            "method": self.method,
            "is_estimate": self.is_estimate,
        }


@dataclass(frozen=True)
class Track:
    track_id: int
    object_class: str
    bbox: BoundingBox
    confidence: float
    direction: Direction = Direction.UNKNOWN
    movement: Movement = Movement.UNKNOWN
    distance: DistanceEstimate | None = None
    proximity: Proximity = Proximity.UNKNOWN
    frames_seen: int = 1

    def __post_init__(self) -> None:
        if self.track_id < 0:
            raise ValueError("track_id must be non-negative.")
        if not self.object_class or not self.object_class.strip():
            raise ValueError("Track object_class must not be blank.")
        if not math.isfinite(self.confidence) or not 0.0 <= self.confidence <= 1.0:
            raise ValueError("Track confidence must be finite and between 0.0 and 1.0.")
        if self.frames_seen < 1:
            raise ValueError("frames_seen must be at least 1.")
        object.__setattr__(self, "object_class", self.object_class.strip())

    @property
    def distance_meters(self) -> float | None:
        return self.distance.meters if self.distance is not None else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "track_id": self.track_id,
            "object_class": self.object_class,
            "bbox": self.bbox.to_dict(),
            "confidence": self.confidence,
            "direction": self.direction.value,
            "movement": self.movement.value,
            "distance_meters": self.distance_meters,
            "distance_is_estimate": self.distance.is_estimate if self.distance is not None else None,
            "distance_method": self.distance.method if self.distance is not None else None,
            "proximity": self.proximity.value,
            "frames_seen": self.frames_seen,
        }

    def to_member4_dict(self) -> dict[str, Any]:
        return {
            "trackId": str(self.track_id),
            "objectClass": self.object_class,
            "direction": MEMBER4_DIRECTION[self.direction],
            "proximity": self.proximity.value,
            "movement": MEMBER4_MOVEMENT[self.movement],
            "distanceMeters": self.distance_meters,
        }


@dataclass(frozen=True)
class FrameDetections:
    detections: tuple[Detection, ...] = ()
    frame_width: int | None = None
    frame_height: int | None = None
    timestamp_s: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "detections", tuple(self.detections))
        for name in ("frame_width", "frame_height"):
            value = getattr(self, name)
            if value is not None:
                if not isinstance(value, int) or value <= 0:
                    raise ValueError(f"{name} must be a positive integer or None.")
        if self.timestamp_s is not None:
            if not isinstance(self.timestamp_s, (int, float)) or not math.isfinite(self.timestamp_s):
                raise ValueError("timestamp_s must be finite or None.")
            object.__setattr__(self, "timestamp_s", float(self.timestamp_s))


@dataclass(frozen=True)
class FrameTrackingResult:
    frame_index: int
    tracks: tuple[Track, ...]
    frame_width: int | None = None
    frame_height: int | None = None
    timestamp_s: float | None = None

    def __post_init__(self) -> None:
        if self.frame_index < 0:
            raise ValueError("frame_index must be non-negative.")
        for name in ("frame_width", "frame_height"):
            value = getattr(self, name)
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                    raise ValueError(f"{name} must be a positive integer or None.")
        if self.timestamp_s is not None:
            if (
                isinstance(self.timestamp_s, bool)
                or not isinstance(self.timestamp_s, (int, float))
                or not math.isfinite(self.timestamp_s)
            ):
                raise ValueError("timestamp_s must be finite or None.")
            object.__setattr__(self, "timestamp_s", float(self.timestamp_s))
        object.__setattr__(self, "tracks", tuple(self.tracks))

    def to_dict(self) -> dict[str, Any]:
        return {
            "frame_index": self.frame_index,
            "timestamp_s": self.timestamp_s,
            "frame_width": self.frame_width,
            "frame_height": self.frame_height,
            "tracks": [track.to_dict() for track in self.tracks],
        }

    def to_member3_payload(self) -> dict[str, Any]:
        return self.to_dict()

    def to_member4_payload(self) -> dict[str, Any]:
        return {
            "frameIndex": self.frame_index,
            "timestampSeconds": self.timestamp_s,
            "tracks": [track.to_member4_dict() for track in self.tracks],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, separators=(",", ":"))
