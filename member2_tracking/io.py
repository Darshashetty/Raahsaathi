from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable

from .models import Detection, FrameDetections, FrameTrackingResult


def _optional_positive_int(value: object, field_name: str, line_number: int) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"Line {line_number}: {field_name} must be a positive integer or null.")
    return value


def _optional_timestamp(value: object, line_number: int) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Line {line_number}: timestamp_s must be finite or null.")
    return float(value)


def load_frame_detections_jsonl(path: str | Path) -> dict[int, FrameDetections]:
    frames: dict[int, FrameDetections] = {}
    source = Path(path)
    with source.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Line {line_number}: invalid JSON: {exc.msg}") from exc
            if not isinstance(payload, dict):
                raise ValueError(f"Line {line_number}: expected a JSON object.")

            frame_index = payload.get("frame_index")
            if isinstance(frame_index, bool) or not isinstance(frame_index, int) or frame_index < 0:
                raise ValueError(f"Line {line_number}: frame_index must be a non-negative integer.")
            if frame_index in frames:
                raise ValueError(f"Line {line_number}: duplicate frame_index {frame_index}.")

            raw_detections = payload.get("detections", [])
            if not isinstance(raw_detections, list):
                raise ValueError(f"Line {line_number}: detections must be a list.")
            detections: list[Detection] = []
            for detection_index, raw_detection in enumerate(raw_detections):
                if not isinstance(raw_detection, dict):
                    raise ValueError(
                        f"Line {line_number}: detection {detection_index} must be an object.",
                    )
                try:
                    detections.append(Detection.from_dict(raw_detection))
                except ValueError as exc:
                    raise ValueError(
                        f"Line {line_number}: detection {detection_index}: {exc}",
                    ) from exc

            frames[frame_index] = FrameDetections(
                detections=tuple(detections),
                frame_width=_optional_positive_int(
                    payload.get("frame_width"),
                    "frame_width",
                    line_number,
                ),
                frame_height=_optional_positive_int(
                    payload.get("frame_height"),
                    "frame_height",
                    line_number,
                ),
                timestamp_s=_optional_timestamp(payload.get("timestamp_s"), line_number),
            )
    return frames


def write_tracking_jsonl(
    path: str | Path,
    results: Iterable[FrameTrackingResult],
) -> int:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with destination.open("w", encoding="utf-8") as handle:
        for result in results:
            handle.write(result.to_json())
            handle.write("\n")
            count += 1
    return count
