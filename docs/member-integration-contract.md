# Member 1/2 → Member 3 Integration Contract

Frozen contract for the future detection (Member 1) and tracking /
distance (Member 2) producers feeding the Member 3 danger-scoring
backend. Written so Members 1/2 can connect their modules **without
changing danger-scoring logic**. Living examples:
`mock_data/scenarios.json` (tested end-to-end by
`tests/test_mock_scenarios.py`).

## POST /analyze-frame — primary input

```json
{
  "frame_id": "frame-001",
  "timestamp": 100.0,
  "detections": [
    {
      "object_name": "person",
      "confidence": 0.92,
      "distance_m": 0.8,
      "distance_source": "sensor",
      "tracking_id": 7,
      "bounding_box": {"x_min": 100, "y_min": 50, "x_max": 200, "y_max": 300},
      "timestamp": 99.9
    }
  ]
}
```

| Field | Type | Rules (producer MUST) |
|---|---|---|
| `frame_id` | string, 1–128 chars, non-blank | Unique per frame |
| `timestamp` | float ≥ 0, finite (optional) | Frame capture time on the **same clock** as detection timestamps |
| `detections` | list, max 100, may be empty | Empty = valid "nothing detected" frame |
| `detections[].object_name` | string, 1–128 chars, non-blank | Detector label, e.g. `person`, `car`, `bicycle` (case-insensitive backend-side) |
| `detections[].confidence` | float in [0, 1], finite | Detector confidence; never convert to distance |
| `detections[].distance_m` | float ≥ 0, finite, **or null** | Null means "no reliable distance" — **never guess/fabricate** |
| `detections[].distance_source` | `sensor` \| `estimated` \| `unknown` (optional) | `sensor` = measured; `estimated` = model estimate (never labelled measured downstream); `unknown` = untrusted (backend forces UNKNOWN risk). Omit only for legacy clients |
| `detections[].tracking_id` | int ≥ 0 (optional) | One tracker ID per object; **must be unique within a frame** (duplicates → HTTP 422). Omit/null if no tracking yet |
| `detections[].bounding_box` | object (optional) | Finite coords ≥ 0, `x_max > x_min`, `y_max > y_min`. Pixels **or** normalized 0–1 — pick one convention and document it; backend does not rescale |
| `detections[].timestamp` | float ≥ 0, finite (optional) | Seconds on the frame's clock. Stale (>5 s from frame reference) detections are returned UNKNOWN + `is_stale: true`, not scored as current |
| `detections[].path_overlap_fraction` | float in [0,1], finite (optional) | Share of the object overlapping potentially walkable ground (Member 1 segmentation). Absent = path relation unknown — backend never assumes outside-path/safe |
| `perception_processing_ms` (frame) | float ≥ 0 (optional) | Member 1 per-frame processing time, echoed into scene metadata |
| `walkability_reliability` (frame) | `high`\|`moderate`\|`low`\|`unavailable`\|`unknown` (optional) | Segmentation reliability gate: `low`/`unavailable`/`unknown` discards producer `path_overlap_fraction` to unknown at the backend (defence in depth). Omit only for legacy clients |

Unknown extra fields are currently ignored (forward-compatible),
so producers must not rely on typos being caught — validate
producer-side against this contract.

## Response (200)

```json
{
  "frame_id": "frame-001",
  "timestamp": 100.0,
  "detection_count": 1,
  "stale_detection_count": 0,
  "processed_detections": [
    {"object": "person", "confidence": 0.92, "distance_m": 0.8,
     "distance_source": "sensor", "distance_is_measured": true,
     "category": "person", "risk_level": "HIGH",
     "reason": "Object within 1.0 m (prototype rule).",
     "tracking_id": 7, "bounding_box": {...}, "timestamp": 99.9,
     "is_stale": false}
  ]
}
```

- `risk_level`: `HIGH` / `MEDIUM` / `LOW` / `UNKNOWN`. **`UNKNOWN` never means safe** — it means the data could not support a judgement (missing/unreliable distance, low confidence, stale). `LOW` likewise only means "beyond the prototype distance bands."
- Response order matches request order. Fields are additive-only by policy: new fields may appear; existing fields/types will not change silently.
- `distance_is_measured` is true **only** for `distance_source="sensor"`.
- Per-detection Part 6 fields: `path_status` (`blocking` ≥0.5 overlap, `partial` ≥0.25, `outside_path`, `unknown`), `warning_priority` (1 = act first … 4; blocking HIGH/MEDIUM → 1, blocking LOW/UNKNOWN → 2, else by risk), `uncertainty` (true whenever risk is UNKNOWN/stale).
- Frame-level Part 6 fields for Member 4: `scene_metadata` (object/path-obstruction/unknown/stale/untracked counts, average confidence, path-unknown fraction, perception time), `risk_trend` (per-tracking-id `new/persistent/increasing/decreasing`, `disappeared`, `stale_observations`, `untracked_count` — the backend **consumes** Member 2 tracking IDs, never creates them), `predictions` (per-tracking-id velocity/TTC **only** when two metric observations with reliable timestamps justify them; otherwise explicit `unknown` with reason — never fabricated).

## Errors
| Status | Meaning |
|---|---|
| 200 | Scored (per-detection UNKNOWNs are still 200 with reasons) |
| 413 | Body > 1 MB JSON limit (6 MB for `/ocr`) |
| 422 | Validation failure (details list the offending field) — whole frame rejected, nothing scored |
| 500 | Unexpected server error, structured `{detail}` body (bug — please report) |
| 503 | `/ocr` only: OCR dependencies/engine unavailable (empty text, never fabricated) |

## Producer guidance
- **Member 1 (detection):** emit labels from a stable vocabulary; confidence must be a calibrated score in [0,1]; send detections once per frame with the frame's clock.
- **Member 2 (tracking/distance):** keep `tracking_id` stable per object and unique per frame; same clock for frame + detection timestamps; `distance_m: null` + `distance_source: "unknown"` is the honest output when distance is unavailable — the backend handles it safely.
- **Neither module is implemented yet** — until they land, `mock_data/scenarios.json` is the executable reference for both sides.
- **Member 1 perception (`perception/`, implemented):** YOLO detection + instance segmentation (single consistent run, lazily loaded singleton, CPU fallback), optional **relative** monocular depth (unitless statistics attached per object — never converted to `distance_m` by the adapter; metric distance remains Member 2's job with its source labelled), walkable-area semantic segmentation kept independent of YOLO (`path_overlap_fraction` + walkability fractions/reliability; unknown regions never count as safe; road/sidewalk labels never guarantee safety), and a tiered inference scheduler (detection segmentation/depth intervals, OCR user-requested only, bounded frame queue with stale-dropping, per-module latency metrics).
- **Member 4 seam:** consume `scene_metadata`, `risk_trend`, `predictions`, `warning_priority`, and `uncertainty` — cognitive-load estimation and adaptive alerting remain Member 4's algorithms; Member 3 supplies the raw, honest inputs.
