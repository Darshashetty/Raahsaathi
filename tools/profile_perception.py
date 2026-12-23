"""Repeatable performance profile for Member 1 perception + Member 3 backend.

Measures (real YOLO11n-seg weights in models/, CPU):
  - detector-only inference latency (avg/p50/p95)
  - full pipeline latency (detector + relative-depth stats)
  - isolated microbenchmarks: walkability categorization (512x512),
    bbox path-overlap (1000 calls), depth stats over masks (1000 calls)
  - backend /analyze-frame latency via in-process TestClient
  - process RSS before/after

Usage: .\\venv\\Scripts\\python.exe tools\\profile_perception.py
"""

import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ROOT = Path(__file__).resolve().parent.parent


def stats_ms(values):
    ordered = sorted(values)
    def pct(p):
        return ordered[min(len(ordered) - 1, int(round(p / 100 * (len(ordered) - 1))))]
    return (f"avg={statistics.mean(values):.2f}ms p50={pct(50):.2f}ms "
            f"p95={pct(95):.2f}ms n={len(values)}")


def timed(fn, iters):
    samples = []
    for _ in range(iters):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return samples


def main() -> int:
    proc = psutil.Process()
    print(f"RSS start: {proc.memory_info().rss / 1e6:.0f} MB; "
          f"logical CPUs: {psutil.cpu_count(logical=True)}")

    from perception import PerceptionConfig, PerceptionPipeline
    from perception.detector import YoloBackend

    image = cv2.imread(str(ROOT / "models" / "sample_bus.jpg"))
    if image is None:
        print("sample_bus.jpg missing - cannot profile")
        return 1
    config = PerceptionConfig(model_path=str(ROOT / "models" / "yolo11n-seg.pt"),
                              device="cpu", image_size=640)

    backend = YoloBackend(config)
    backend.detect(image)  # warm-up incl. model load
    print("detector-only:", stats_ms(timed(lambda: backend.detect(image), 30)))

    pipe = PerceptionPipeline(config=config, detector=backend)
    pipe.process(image)  # warm-up
    print("pipeline (detector only):", stats_ms(timed(lambda: pipe.process(image), 30)))

    # --- isolated microbenchmarks (pure functions, deterministic inputs) ---
    from perception.depth import depth_stats
    from perception.walkable import categorize_labels, overlap_fraction

    rng = np.random.default_rng(42)
    labels = rng.choice(
        np.array(["sidewalk", "road", "car", "unknown", "tree"], dtype=object),
        size=(512, 512))
    print("categorize_labels 512x512:",
          stats_ms(timed(lambda: categorize_labels(labels), 20)))

    walkable = rng.random((1080, 810)) < 0.5
    bbox = (100, 100, 500, 600)
    print("overlap_fraction bbox-only 810x1080:",
          stats_ms(timed(lambda: overlap_fraction(None, bbox, walkable), 200)))

    depth = rng.random((1080, 810)).astype(np.float32)
    mask = np.zeros((1080, 810), dtype=bool)
    mask[100:400, 100:500] = True
    print("depth_stats mask 810x1080 (float32 map):",
          stats_ms(timed(lambda: depth_stats(depth, (1080, 810, 3), mask=mask), 200)))

    # --- backend /analyze-frame latency (in-process, mock payload) ---
    from fastapi.testclient import TestClient

    from backend.main import app, reset_danger_history

    payload = {
        "frame_id": "profile-001", "timestamp": 100.0,
        "detections": [
            {"object_name": "car", "confidence": 0.9, "distance_m": 4.0,
             "distance_source": "estimated", "tracking_id": i,
             "bounding_box": {"x_min": 10, "y_min": 10, "x_max": 200, "y_max": 200},
             "timestamp": 99.9, "path_overlap_fraction": 0.4}
            for i in range(20)
        ],
    }
    with TestClient(app) as client:
        def call_backend():
            reset_danger_history()
            return client.post("/analyze-frame", json=payload)
        status = call_backend().status_code
        print("backend /analyze-frame (20 dets):",
              stats_ms(timed(call_backend, 50)), f"status={status}")

    print(f"RSS end: {proc.memory_info().rss / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
