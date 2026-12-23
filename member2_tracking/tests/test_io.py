from __future__ import annotations

import json

import pytest

from member2_tracking.io import load_frame_detections_jsonl, write_tracking_jsonl
from member2_tracking.models import FrameDetections
from member2_tracking.tracker import ObjectTracker


def test_load_frame_detections_jsonl(tmp_path) -> None:
    path = tmp_path / "detections.jsonl"
    lines = [
        {
            "frame_index": 0,
            "frame_width": 640,
            "frame_height": 360,
            "timestamp_s": 0.0,
            "detections": [
                {
                    "bbox": [10, 20, 60, 120],
                    "confidence": 0.9,
                    "class_name": "person",
                    "detection_id": "d0",
                },
                {
                    "bbox": {"x1": 200, "y1": 50, "x2": 260, "y2": 150},
                    "confidence": 0.8,
                    "object_class": "car",
                },
            ],
        },
        {
            "frame_index": 2,
            "detections": [],
        },
    ]
    path.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")

    frames = load_frame_detections_jsonl(path)

    assert set(frames) == {0, 2}
    assert frames[0].frame_width == 640
    assert frames[0].frame_height == 360
    assert frames[0].timestamp_s == 0.0
    assert len(frames[0].detections) == 2
    assert frames[0].detections[0].detection_id == "d0"
    assert frames[0].detections[1].object_class == "car"
    assert frames[2] == FrameDetections()


def test_load_frame_detections_rejects_invalid_records(tmp_path) -> None:
    duplicate = tmp_path / "duplicate.jsonl"
    duplicate.write_text(
        "\n".join(
            [
                json.dumps({"frame_index": 0, "detections": []}),
                json.dumps({"frame_index": 0, "detections": []}),
            ],
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate frame_index"):
        load_frame_detections_jsonl(duplicate)

    bad_detection = tmp_path / "bad.jsonl"
    bad_detection.write_text(
        json.dumps(
            {
                "frame_index": 0,
                "detections": [
                    {"bbox": [0, 0, 10, 10], "confidence": 2.0, "class_name": "person"},
                ],
            },
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="detection 0"):
        load_frame_detections_jsonl(bad_detection)


def test_write_tracking_jsonl_roundtrip(tmp_path) -> None:
    tracker = ObjectTracker()
    result = tracker.update((), frame_width=640, frame_height=360)
    output = tmp_path / "tracks.jsonl"

    count = write_tracking_jsonl(output, [result])

    assert count == 1
    payload = json.loads(output.read_text(encoding="utf-8").strip())
    assert payload["frame_index"] == 0
    assert payload["tracks"] == []
