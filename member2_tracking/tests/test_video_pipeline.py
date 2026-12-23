from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from member2_tracking.cli import main
from member2_tracking.io import load_frame_detections_jsonl
from member2_tracking.models import BoundingBox, Detection, FrameDetections, FrameTrackingResult
from member2_tracking.tracker import ObjectTracker
from member2_tracking.video import process_video


def _write_test_video(path: Path, frame_count: int = 8, width: int = 320, height: int = 240) -> None:
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"MJPG"),
        10.0,
        (width, height),
    )
    assert writer.isOpened()
    for frame_index in range(frame_count):
        frame = np.full((height, width, 3), 24, dtype=np.uint8)
        x1 = 20 + frame_index * 8
        cv2.rectangle(frame, (x1, 60), (x1 + 50, 160), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()


def _frame_count(path: Path) -> int:
    capture = cv2.VideoCapture(str(path))
    assert capture.isOpened()
    count = 0
    try:
        while True:
            ok, _ = capture.read()
            if not ok:
                break
            count += 1
    finally:
        capture.release()
    return count


def test_process_video_with_detector_callback(tmp_path) -> None:
    input_path = tmp_path / "input.avi"
    output_path = tmp_path / "annotated.mp4"
    _write_test_video(input_path)

    def detector(frame: np.ndarray, frame_index: int) -> list[Detection]:
        assert frame.shape[:2] == (240, 320)
        x1 = 20 + frame_index * 8
        return [
            Detection(
                bbox=BoundingBox(x1, 60, x1 + 50, 160),
                confidence=0.9,
                object_class="person",
            ),
        ]

    results: list[FrameTrackingResult] = []
    summary = process_video(
        input_path=input_path,
        output_path=output_path,
        detector=detector,
        tracker=ObjectTracker(),
        on_result=results.append,
    )

    assert summary.frames_read == 8
    assert summary.frames_written == 8
    assert len(summary.unique_track_ids) == 1
    assert output_path.exists()
    assert _frame_count(output_path) == 8
    assert [result.frame_index for result in results] == list(range(8))
    assert all(len(result.tracks) == 1 for result in results)
    assert all(result.tracks[0].track_id == summary.unique_track_ids[0] for result in results)
    assert results[-1].tracks[0].frames_seen == 8
    assert results[1].timestamp_s == pytest.approx(0.1)


def test_process_video_with_precomputed_detections_and_validation(tmp_path) -> None:
    input_path = tmp_path / "input.avi"
    output_path = tmp_path / "annotated.mp4"
    _write_test_video(input_path)
    frames = {}
    for frame_index in range(8):
        x1 = 20 + frame_index * 8
        frames[frame_index] = FrameDetections(
            detections=(
                Detection(BoundingBox(x1, 60, x1 + 50, 160), 0.9, "person"),
                Detection(BoundingBox(200 - frame_index * 3, 120, 230 - frame_index * 3, 220), 0.8, "car"),
            ),
            frame_width=320,
            frame_height=240,
        )

    summary = process_video(
        input_path=input_path,
        output_path=output_path,
        precomputed=frames,
        tracker=ObjectTracker(),
        draw=False,
    )

    assert summary.frames_read == 8
    assert summary.frames_written == 8
    assert len(summary.unique_track_ids) == 2
    assert output_path.exists()

    with pytest.raises(ValueError, match="either detector or precomputed"):
        process_video(
            input_path=input_path,
            detector=lambda frame, frame_index: [],
            precomputed=frames,
        )
    with pytest.raises(ValueError, match="Provide a detector callback or precomputed"):
        process_video(input_path=input_path)
    with pytest.raises(ValueError, match="Could not open video input"):
        process_video(
            input_path=tmp_path / "missing.mp4",
            detector=lambda frame, frame_index: [],
        )


def test_cli_offline_video_with_detections_jsonl(tmp_path, capsys) -> None:
    input_path = tmp_path / "input.avi"
    output_path = tmp_path / "annotated.mp4"
    detections_path = tmp_path / "detections.jsonl"
    tracking_path = tmp_path / "tracks.jsonl"
    calibration_path = tmp_path / "calibration.json"
    _write_test_video(input_path)

    lines = []
    for frame_index in range(8):
        x1 = 20 + frame_index * 8
        lines.append(
            {
                "frame_index": frame_index,
                "frame_width": 320,
                "frame_height": 240,
                "timestamp_s": frame_index / 10.0,
                "detections": [
                    {
                        "bbox": [x1, 60, x1 + 50, 160],
                        "confidence": 0.9,
                        "class_name": "person",
                    },
                ],
            },
        )
    detections_path.write_text(
        "\n".join(json.dumps(line) for line in lines),
        encoding="utf-8",
    )
    calibration_path.write_text(
        json.dumps(
            {
                "focal_length_px": 500.0,
                "object_heights_m": {"person": 1.7},
                "proximity_thresholds": {"near_max_m": 3.0, "medium_max_m": 8.0},
            },
        ),
        encoding="utf-8",
    )

    exit_code = main(
        [
            "video",
            "--input",
            str(input_path),
            "--output",
            str(output_path),
            "--detections-jsonl",
            str(detections_path),
            "--jsonl-output",
            str(tracking_path),
            "--calibration-json",
            str(calibration_path),
            "--frame-rate",
            "10",
        ],
    )

    assert exit_code == 0
    assert output_path.exists()
    assert tracking_path.exists()
    output_lines = [
        json.loads(line)
        for line in tracking_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(output_lines) == 8
    assert output_lines[-1]["tracks"][0]["track_id"] == 1
    assert output_lines[-1]["tracks"][0]["distance_meters"] == pytest.approx(8.5)
    assert output_lines[-1]["tracks"][0]["proximity"] == "FAR"
    printed = json.loads(capsys.readouterr().out)
    assert printed["frames_read"] == 8
    assert printed["frames_written"] == 8
    assert printed["unique_track_ids"] == [1]
