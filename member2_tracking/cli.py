from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from .geometry import CameraCalibration, ProximityThresholds
from .io import load_frame_detections_jsonl, write_tracking_jsonl
from .models import FrameTrackingResult
from .tracker import ObjectTracker, TrackerConfig
from .video import process_video


def _load_calibration(path: str | None) -> tuple[CameraCalibration | None, ProximityThresholds]:
    if path is None:
        return None, ProximityThresholds()
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Calibration JSON must contain an object.")
    calibration = CameraCalibration.from_dict(payload)
    raw_thresholds = payload.get("proximity_thresholds")
    thresholds = (
        ProximityThresholds.from_dict(raw_thresholds)
        if isinstance(raw_thresholds, dict)
        else ProximityThresholds()
    )
    return calibration, thresholds


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m member2_tracking",
        description="Offline Member 2 ByteTrack processing for precomputed YOLO detections.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    video = subparsers.add_parser(
        "video",
        help="Track objects in a video using a JSONL detection sequence.",
    )
    video.add_argument("--input", required=True, help="Input video path.")
    video.add_argument("--output", help="Optional annotated output video path.")
    video.add_argument(
        "--detections-jsonl",
        required=True,
        help="JSONL file with per-frame detections (frame_index, detections, frame metadata).",
    )
    video.add_argument("--jsonl-output", help="Optional path to write per-frame tracking JSONL.")
    video.add_argument("--calibration-json", help="Optional camera calibration and height-prior JSON.")
    video.add_argument("--no-draw", action="store_true", help="Disable annotation overlay.")
    video.add_argument("--frame-rate", type=int, default=30)
    video.add_argument("--lost-buffer", type=int, default=30)
    video.add_argument("--track-activation-threshold", type=float, default=0.25)
    video.add_argument("--minimum-matching-threshold", type=float, default=0.8)
    video.add_argument("--minimum-consecutive-frames", type=int, default=1)
    video.add_argument("--duplicate-iou-threshold", type=float, default=0.85)
    video.add_argument("--movement-window", type=int, default=8)
    video.add_argument("--movement-min-scale-change", type=float, default=0.05)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command != "video":
        parser.error("Unsupported command.")

    calibration, thresholds = _load_calibration(args.calibration_json)
    config = TrackerConfig(
        track_activation_threshold=args.track_activation_threshold,
        lost_track_buffer=args.lost_buffer,
        minimum_matching_threshold=args.minimum_matching_threshold,
        frame_rate=args.frame_rate,
        minimum_consecutive_frames=args.minimum_consecutive_frames,
        duplicate_iou_threshold=args.duplicate_iou_threshold,
        movement_window_frames=args.movement_window,
        movement_min_scale_change=args.movement_min_scale_change,
        calibration=calibration,
        proximity_thresholds=thresholds,
    )
    tracker = ObjectTracker(config)
    frames = load_frame_detections_jsonl(args.detections_jsonl)
    collected: list[FrameTrackingResult] = []

    def on_result(result: FrameTrackingResult) -> None:
        collected.append(result)

    summary = process_video(
        input_path=args.input,
        output_path=args.output,
        precomputed=frames,
        tracker=tracker,
        draw=not args.no_draw,
        on_result=on_result,
    )
    if args.jsonl_output:
        write_tracking_jsonl(args.jsonl_output, collected)

    print(
        json.dumps(
            {
                "frames_read": summary.frames_read,
                "frames_written": summary.frames_written,
                "unique_track_ids": list(summary.unique_track_ids),
                "output_path": summary.output_path,
                "jsonl_output": args.jsonl_output,
            },
        ),
    )
    return 0
