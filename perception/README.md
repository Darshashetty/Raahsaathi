# Member 1 — AI Perception (`perception/`)

Modular computer-vision pipeline producing structured detections for
Member 2 (tracking/distance) and Member 3 (danger scoring). This is
separate from `backend/` (Member 3) — perception emits data; the
backend assesses danger. Nothing here is a claim of real-world
accuracy: models must be benchmarked on target hardware first.

## Modules
- `contracts.py` — `Detection`, `BoundingBoxXYXY`, `PerceptionResult`
  (validated dataclasses; confidence must be finite in [0,1]).
- `config.py` — `PerceptionConfig` (model path, device, confidence
  threshold, image size, segmentation toggle, depth model).
- `detector.py` — `YoloBackend` (Ultralytics, lazy thread-safe model
  singleton per weights path, CPU fallback) behind the
  `DetectorBackend` protocol. One run returns boxes **and** masks
  when segmentation weights are used, keeping them consistent.
- `depth.py` — relative monocular depth (MiDaS/Depth-Anything via
  lazy transformers backend) + per-object relative statistics.
  **Relative depth is never metres and never sensor-measured.**
- `pipeline.py` — `PerceptionPipeline`: image validation → detection
  → confidence filtering → mask areas → optional relative-depth
  association. Optional stages degrade to "unknown", never invented.
- `adapter.py` — `to_member3_frame_payload(...)`: builds the
  `/analyze-frame` JSON. Metric `distance_m` comes **only** from
  Member 2 / a real sensor via `metric_distances`; relative depth
  is deliberately not converted into metres.
- `member2_adapter.py` — `to_member2_detections(...)`,
  `to_member2_frame_detections(...)`, `PerceptionFrameDetector`:
  converts a `PerceptionResult` into Member 2 `Detection` objects
  for ByteTrack, reusing the same single pipeline run (no second
  YOLO inference, no fabricated tracking IDs — Member 2 assigns
  those). Imported lazily; unavailable Member 2 raises
  `PerceptionUnavailableError`.
- `walkable.py` — independent semantic segmentation → walkability
  mask + fractions/reliability and per-object `path_overlap_fraction`.
  Unknown regions never count as safe; unavailable model → explicit
  unknown, never an invented mask. Model selection is registry-based
  (`WALKABLE_MODEL_REGISTRY` + `create_walkable_estimator`): the
  planned SegFormer-B0 ADE20K adapter (NVIDIA non-commercial
  research licence — see Stage 2A audit) is the default, the heavy
  UPerNet remains a registered option, and a future Apache-2.0 model
  plugs in by adding one registry spec + adapter class — no
  pipeline/backend changes. Adapters may also emit per-pixel
  confidence (`segment_with_confidence`); low-confidence pixels are
  bucketed unknown regardless of label.
- `scheduler.py` — tiered inference scheduling (configurable
  per-module frame intervals, OCR user-requested only), bounded
  frame queue with oldest/stale dropping, per-module latency stats.
  Optional stages never block detection.

## Models & dependencies
Weights are not bundled or downloaded automatically. To enable real
inference in the project venv when ready:
`pip install ultralytics` (pulls torch) and place weights such as
`yolo11n.pt` (detection) or `yolo11n-seg.pt` (detection+segmentation).
Without them `YoloBackend` raises `PerceptionUnavailableError` —
no detections are fabricated. Depth additionally needs
`transformers`/`torch` (lazy-imported).

## Tests
`.\venv\Scripts\python.exe -m pytest tests\test_perception.py -q`
uses injected fakes — no model downloads required.
