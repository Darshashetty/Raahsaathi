"""Stage 1 real-model validation + benchmark for Member 1 YOLO-seg.

Runs the REAL PerceptionPipeline (YoloBackend) on a real photo and
measures load time, warm-up, latency (avg/p50/p95), sustained FPS
(10 s loop), and peak RSS. Also exercises blank-image, invalid
input, missing-weights, and the Member 3 backend integration via
the adapter (metric distances below are explicitly MOCK Member 2
values supplied by this script -- perception itself never invents
distance).

Usage (from repo root):
    .\\venv\\Scripts\\python.exe tools\\validate_yolo.py
    .\\venv\\Scripts\\python.exe tools\\validate_yolo.py --iters 50 --seconds 10

Requires: ultralytics + torch in the venv and
models/yolo11n-seg.pt + models/sample_bus.jpg (see README plan).
"""

import argparse
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from perception import PerceptionConfig, PerceptionPipeline, to_member3_frame_payload  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "models" / "yolo11n-seg.pt"
SAMPLE = ROOT / "models" / "sample_bus.jpg"


def percentile(values, pct):
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(pct / 100 * (len(ordered) - 1)))))
    return ordered[index]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--iters", type=int, default=50)
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()

    process = psutil.Process()
    print(f"RSS at start: {process.memory_info().rss / 1e6:.0f} MB")
    print(f"CPU threads (logical): {psutil.cpu_count(logical=True)}")

    config = PerceptionConfig(
        model_path=str(MODEL), device="cpu", confidence=0.25,
        image_size=args.imgsz, enable_segmentation=True,
    )
    pipe = PerceptionPipeline(config=config)

    # --- Load + first inference (includes weights load if cold) ---
    image = cv2.imread(str(SAMPLE))
    if image is None:
        print(f"ERROR: sample image not readable: {SAMPLE}")
        return 1
    print(f"image: {SAMPLE.name} shape={image.shape}")

    t0 = time.perf_counter()
    first = pipe.process(image)
    load_and_first_ms = (time.perf_counter() - t0) * 1000
    print(f"load + first inference: {load_and_first_ms:.1f} ms")
    print(f"detections ({len(first.detections)}):")
    for det in first.detections:
        print(f"  {det.class_name:12s} conf={det.confidence:.3f} "
              f"bbox=({det.bbox.x_min:.0f},{det.bbox.y_min:.0f},"
              f"{det.bbox.x_max:.0f},{det.bbox.y_max:.0f}) "
              f"mask_area_px={det.mask_area_px}")

    # --- Warm-up + steady-state latency ---
    for _ in range(5):
        pipe.process(image)
    latencies = []
    for _ in range(args.iters):
        start = time.perf_counter()
        pipe.process(image)
        latencies.append((time.perf_counter() - start) * 1000)
    print(f"latency ms: avg={statistics.mean(latencies):.1f} "
          f"p50={percentile(latencies, 50):.1f} p95={percentile(latencies, 95):.1f} "
          f"max={max(latencies):.1f} (n={len(latencies)}, imgsz={args.imgsz})")

    # --- Sustained FPS for N seconds ---
    frames = 0
    end = time.perf_counter() + args.seconds
    cpu_start = process.cpu_times()
    while time.perf_counter() < end:
        pipe.process(image)
        frames += 1
    cpu_used = (process.cpu_times().user + process.cpu_times().system) - \
        (cpu_start.user + cpu_start.system)
    print(f"sustained: {frames} frames in {args.seconds:.0f}s = "
          f"{frames / args.seconds:.1f} FPS; cpu_time={cpu_used:.1f}s "
          f"(~{cpu_used / args.seconds * 100:.0f}% of one wall-clock core-second/s)")
    print(f"RSS at end: {process.memory_info().rss / 1e6:.0f} MB "
          f"(peak tracked by OS may exceed this snapshot)")

    # --- Blank scene + invalid input must be honest ---
    blank = np.full_like(image, 128)
    blank_result = pipe.process(blank)
    print(f"blank image detections: {len(blank_result.detections)}")
    for bad, label in [(None, "None"), (np.array([]), "empty array")]:
        try:
            pipe.process(bad)
            print(f"invalid [{label}]: NO ERROR (unexpected!)")
        except Exception as exc:
            print(f"invalid [{label}]: raised {type(exc).__name__}: {exc}")

    # --- Missing weights must fail honestly, never fabricate ---
    bad_pipe = PerceptionPipeline(config=PerceptionConfig(
        model_path=str(ROOT / "models" / "missing-weights.pt"), device="cpu"))
    try:
        bad_pipe.process(image)
        print("missing weights: NO ERROR (unexpected!)")
    except Exception as exc:
        print(f"missing weights: raised {type(exc).__name__}: {str(exc)[:160]}")

    # --- Member 3 integration (mock Member 2 distances, clearly labelled) ---
    from backend.main import app
    from fastapi.testclient import TestClient

    mock_distances = {}
    for idx, det in enumerate(first.detections):
        if det.class_name == "bus":
            mock_distances[idx] = (6.0, "estimated")   # MOCK Member 2 value
        elif det.class_name == "person":
            mock_distances[idx] = (3.0, "sensor")      # MOCK Member 2 value
    payload = to_member3_frame_payload(
        first, frame_id="validate-bus-001", timestamp=100.0,
        tracking_ids=list(range(1, len(first.detections) + 1)),
        metric_distances=mock_distances,
    )
    with TestClient(app) as client:
        response = client.post("/analyze-frame", json=payload)
    print(f"Member 3 /analyze-frame: HTTP {response.status_code}")
    if response.status_code == 200:
        for item in response.json()["processed_detections"]:
            print(f"  {item['object']:12s} risk={item['risk_level']:8s} "
                  f"measured={item['distance_is_measured']} path={item['path_status']}")
    else:
        print("  body:", response.text[:300])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
