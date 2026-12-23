# Member 2 Integration: Object Tracking, Direction, Movement and Proximity

This document describes the Member 2 implementation in `member2_tracking/`. It
covers ByteTrack integration with Member 1 YOLO detection output, stable track
IDs, direction/movement/proximity models, interfaces for Member 3 and Member 4,
offline video processing, tests, and limitations.

## Repository inspection

Before this work, the repository contained the Android application and the
Member 4 safety-alerting layer (`feature/member-4-safety-alerts`), but no Python
tracking package and no Member 1 YOLO detection module or Member 3 backend module
on the remote branches inspected (`main` and `feature/member-4-safety-alerts`).
There was no existing Member 2 code to overwrite or duplicate.

The Member 4 Android contract that Member 2 must match is in
`app/src/main/java/com/raahsaathi/app/domain/contracts/SafetyContracts.kt`.
Member 4 expects:

- `trackId: String`
- `objectClass: String`
- `direction`: `LEFT`, `AHEAD`, `RIGHT`, `UNKNOWN`
- `proximity`: `NEAR`, `MEDIUM`, `FAR`, `UNKNOWN`
- `movement`: `APPROACHING`, `STATIONARY`, `RECEDING`, `UNKNOWN`
- `distanceMeters`: nullable `Double`

Member 2 uses the requested Python vocabulary `LEFT / CENTER / RIGHT` and
`APPROACHING / MOVING_AWAY / STATIONARY / UNKNOWN`, with explicit serialization
mapping for Member 4 described below.

This branch is `feature/member-2-object-tracking`. Existing Android and Member 4
files were not modified.

## Architecture

```text
Member 1 YOLO output
  (rows / ultralytics-like result / Detection list)
                    │
                    ▼
          YoloDetectionAdapter
                    │  Detection(bbox, confidence, object_class, id?)
                    ▼
             ObjectTracker
              ├── duplicate-detection suppression (same class, IoU threshold)
              ├── ByteTrackBackend -> supervision.ByteTrack
              ├── per-track observation history
              ├── DirectionEstimator (LEFT / CENTER / RIGHT)
              ├── MovementEstimator (bbox scale over a frame window)
              └── DistanceEstimator (optional calibrated pinhole estimate)
                    │
                    ▼
          FrameTrackingResult
          ├── Track.to_dict() / to_member3_payload() -> Member 3
          └── Track.to_member4_dict() -> Member 4 TrackResult mapping
```

### Files

| Path | Purpose |
| --- | --- |
| `member2_tracking/models.py` | Bounding box, detection, track, distance, frame result models and Member 3/4 serializers. |
| `member2_tracking/geometry.py` | Direction, movement, distance, proximity and calibration logic. |
| `member2_tracking/bytetrack_backend.py` | Thin adapter around `supervision.ByteTrack`; maps detections in and tracker updates out. |
| `member2_tracking/tracker.py` | `ObjectTracker`, `TrackerConfig`, duplicate suppression, per-track history, and public update API. |
| `member2_tracking/yolo_adapter.py` | Normalizes Member 1 YOLO rows and ultralytics-style results into `Detection` objects. |
| `member2_tracking/interfaces.py` | `FrameDetector` and `TrackingResultSink` protocols for Member 1 and downstream consumers. |
| `member2_tracking/io.py` | JSONL detection sequence loader and tracking JSONL writer. |
| `member2_tracking/pipeline.py` | `process_detection_sequence` helper for sample/offline sequences. |
| `member2_tracking/video.py` | OpenCV offline video processing, optional overlay rendering, result callback. |
| `member2_tracking/cli.py` | Offline CLI for processing video with precomputed YOLO detections JSONL. |
| `member2_tracking/tests/` | Unit and synthetic-video tests. |

## Install and run

```powershell
python -m pip install -r member2_tracking/requirements.txt
python -m pytest member2_tracking/tests -q
```

`supervision==0.27.0` is pinned because it exposes `sv.ByteTrack`; newer
`supervision` releases inspected during development no longer expose that class.
OpenCV, NumPy and pytest are also required.

## Member 1 YOLO integration

Member 1's detector code/model is not present in this repository, so no YOLO
detection is implemented here. `YoloDetectionAdapter` accepts the common output
shapes that Member 1 can provide.

### Standard YOLO rows

`[x1, y1, x2, y2, confidence, class_id]` (or a string class in column 6):

```python
from member2_tracking.yolo_adapter import YoloDetectionAdapter

detections = YoloDetectionAdapter.from_rows(
    yolo_rows,
    class_names=["person", "car", "bicycle"],  # Member 1 model names
)
```

Mapping rows with `bbox`, `confidence` and `class_name` / `object_class` /
`class_id` are also accepted. Invalid boxes, missing class names, and
out-of-range confidences are skipped.

### Ultralytics-style results

```python
from member2_tracking.yolo_adapter import YoloDetectionAdapter

def detect(frame, frame_index):
    results = member_one_model.predict(frame, verbose=False)
    return YoloDetectionAdapter.from_ultralytics(results[0])
```

`from_ultralytics` reads `.boxes.xyxy`, `.boxes.conf`, `.boxes.cls` and
`.names`; tensor-like values with `.cpu().numpy()` or `.numpy()` are supported.
`YoloDetectionAdapter.from_frame_detector(model, frame, frame_index)` also
supports a `.predict(frame, verbose=False)` model or a callable detector.

### Feeding the tracker

Call `update` once per video frame, including empty frames so ByteTrack can age
lost tracks correctly:

```python
import cv2
from member2_tracking import FrameDetections, ObjectTracker, process_detection_sequence

frames = [
    FrameDetections(
        detections=detections_for_frame,
        frame_width=640,
        frame_height=480,
        timestamp_s=frame_index / fps,
    )
    for frame_index, detections_for_frame in enumerate(detections_by_frame)
]

results = process_detection_sequence(frames, ObjectTracker())
```

Or directly:

```python
tracker = ObjectTracker()
for frame_index, frame in enumerate(video_frames):
    detections = detect(frame, frame_index)
    result = tracker.update(
        detections,
        frame_width=frame.shape[1],
        frame_height=frame.shape[0],
        timestamp_s=frame_index / fps,
    )
```

If `frame_width` is missing, direction is `UNKNOWN`. Pass the real frame width
for direction estimation.

## ByteTrack configuration and ID stability

`TrackerConfig` defaults:

| Parameter | Default | Meaning |
| --- | --- | --- |
| `track_activation_threshold` | `0.25` | ByteTrack high-confidence association/activation threshold. |
| `lost_track_buffer` | `30` | Frames a lost track is retained for re-association. |
| `minimum_matching_threshold` | `0.8` | IoU cost threshold for matching. |
| `frame_rate` | `30` | Used by ByteTrack to scale the lost buffer. |
| `minimum_consecutive_frames` | `1` | Raise (for example to `2` or `3`) to reject transient tracks at the cost of extra-frame delay. |
| `duplicate_iou_threshold` | `0.85` | Same-class overlapping detections above this IoU are pre-filtered, keeping the highest confidence. |
| `movement_window_frames` | `8` | Number of frames back used as the movement reference. |
| `movement_min_scale_change` | `0.05` | Minimum relative bbox-height change needed to report movement. |
| `history_ttl_frames` | `180` | Observation history retention; raised to at least `lost_track_buffer` internally. |

ID stability comes from ByteTrack's Kalman prediction, two-stage association
(high- and low-confidence detections), lost-track re-association, and duplicate
track cleanup. `ObjectTracker` adds same-class duplicate detection suppression
before ByteTrack and de-duplicates repeated tracker IDs defensively.

Temporary disappearance/reappearance is handled by ByteTrack within
`lost_track_buffer`; the tracker also retains per-track history so `frames_seen`
and movement calculations continue after a short gap. Re-identification after a
long absence is not guaranteed because no appearance embedding model is used;
ByteTrack will eventually expire the track and assign a new ID.

## Direction, movement and distance

### Direction

`DirectionEstimator` classifies the bbox center x position as a fraction of frame
width:

- `< left_boundary` (default `1/3`): `LEFT`
- `> right_boundary` (default `2/3`): `RIGHT`
- otherwise: `CENTER`
- missing/invalid frame width: `UNKNOWN`

This is an image-plane direction, not a full 3D bearing. Camera mounting and
horizontal field-of-view are not calibrated here.

### Movement

`MovementEstimator` compares the current bbox height with a reference
observation up to `movement_window_frames` frames back:

- `current_height / reference_height >= 1 + min_scale_change`: `APPROACHING`
- `current_height / reference_height <= 1 - min_scale_change`: `MOVING_AWAY`
- otherwise: `STATIONARY`
- fewer than two observations: `UNKNOWN`

This is an apparent-size heuristic. It assumes a mostly stationary camera and
does not distinguish lateral motion, camera zoom, or partial occlusion/clipping.
A person walking closer generally has a growing box; walking away has a shrinking
box. It is not a metric motion measurement.

### Distance and proximity

By default, `ObjectTracker()` has **no calibration**, so every track returns:

- `distance_meters = None`
- `proximity = UNKNOWN`

No distance is invented from an uncalibrated camera.

When optional calibration is supplied, `DistanceEstimator` uses a pinhole
height-prior estimate:

```text
distance_meters ≈ focal_length_px * assumed_object_height_m / bbox_height_px
```

```python
from member2_tracking import CameraCalibration, ObjectTracker, TrackerConfig
from member2_tracking.geometry import ProximityThresholds

tracker = ObjectTracker(
    TrackerConfig(
        calibration=CameraCalibration(
            focal_length_px=800.0,
            object_heights_m={"person": 1.7, "car": 1.5},
        ),
        proximity_thresholds=ProximityThresholds(
            near_max_m=3.0,
            medium_max_m=8.0,
        ),
    ),
)
```

Results are explicitly labelled `DistanceEstimate(method="pinhole_height_prior",
is_estimate=True)`. Proximity is classified from the estimated distance using
`near_max_m` and `medium_max_m`. Without a calibrated focal length and
validated object-height priors, distance and proximity remain `None` /
`UNKNOWN`. The example values are configuration examples, not claims of
real-world accuracy; calibration and field validation are required before using
metres operationally.

## Member 3 interface

`FrameTrackingResult.to_dict()` / `to_member3_payload()` returns snake_case JSON
with `frame_index`, frame metadata, and tracks:

```json
{
  "frame_index": 2,
  "timestamp_s": 0.066,
  "frame_width": 640,
  "frame_height": 360,
  "tracks": [
    {
      "track_id": 1,
      "object_class": "person",
      "bbox": {"x1": 300, "y1": 60, "x2": 340, "y2": 200},
      "confidence": 0.9,
      "direction": "CENTER",
      "movement": "MOVING_AWAY",
      "distance_meters": null,
      "distance_is_estimate": null,
      "distance_method": null,
      "proximity": "UNKNOWN",
      "frames_seen": 2
    }
  ]
}
```

Member 3 should use `track_id` as the stable key linking risk output
(`RiskResult.trackId`) back to these tracks. Member 2 does not calculate danger
scores or risk classes.

## Member 4 interface

`Track.to_member4_dict()` and `FrameTrackingResult.to_member4_payload()` map to
the Android contract vocabulary:

| Member 2 | Member 4 |
| --- | --- |
| `CENTER` | `AHEAD` |
| `LEFT` / `RIGHT` / `UNKNOWN` | `LEFT` / `RIGHT` / `UNKNOWN` |
| `MOVING_AWAY` | `RECEDING` |
| `APPROACHING` / `STATIONARY` / `UNKNOWN` | same |
| `track_id: int` | `trackId: str(track_id)` |
| `distance_meters: float | None` | `distanceMeters: float | null` |

Example Member 4 payload:

```json
{
  "frameIndex": 2,
  "timestampSeconds": 0.066,
  "tracks": [
    {
      "trackId": "1",
      "objectClass": "person",
      "direction": "AHEAD",
      "proximity": "UNKNOWN",
      "movement": "RECEDING",
      "distanceMeters": null
    }
  ]
}
```

`direction` is converted to `AHEAD` for Kotlin `RelativeDirection`; `MOVING_AWAY`
is converted to `RECEDING` for Kotlin `MovementState`. Member 4's input adapter
can map this payload directly into its `TrackResult` models. No Android alert
logic is implemented or changed in this package.

## Offline video processing

`process_video` uses OpenCV's `VideoCapture`/`VideoWriter` locally and makes no
network calls. It accepts either a `detector` callback or precomputed detections
keyed by frame index:

```python
from member2_tracking import ObjectTracker, process_video

summary = process_video(
    input_path="input.mp4",
    output_path="annotated.mp4",
    detector=detect,          # function(frame, frame_index) -> Sequence[Detection]
    tracker=ObjectTracker(),
    draw=True,
)
```

For offline processing with already-saved Member 1 detections, create a JSONL
file with one object per frame:

```json
{"frame_index": 0, "frame_width": 640, "frame_height": 360, "timestamp_s": 0.0, "detections": [{"bbox": [300, 60, 340, 200], "confidence": 0.9, "class_name": "person"}]}
```

Then run:

```powershell
python -m member2_tracking video `
  --input input.avi `
  --output annotated.mp4 `
  --detections-jsonl detections.jsonl `
  --jsonl-output tracks.jsonl `
  --calibration-json calibration.json
```

The CLI requires a detection JSONL because no Member 1 YOLO model/weights are
part of this repository. The annotated overlay shows track ID, class, direction,
movement and proximity; distance is prefixed with `~` when an estimate is
available. Output video codec support depends on the local OpenCV build.

## Tests run

Executed on Python 3.13.1 with OpenCV 4.12.0, NumPy 2.2.6, supervision 0.27.0
and pytest 9.0.0:

```text
python -m pytest member2_tracking/tests -q
36 passed
```

Coverage includes:

- Bounding-box/model validation and Member 3/4 serialization mappings.
- Direction zones and movement from approaching, moving-away, stationary and
  noisy bbox sequences.
- Uncalibrated distance/proximity (`UNKNOWN`) and calibrated pinhole estimates.
- Member 1 YOLO row, mapping-row, ultralytics-like and callable-detector adapters.
- Multi-object tracking with stable IDs across frames.
- Temporary disappearance and reappearance within the lost-track buffer.
- Duplicate same-class detection suppression and different-class preservation.
- Track reset, empty frames, calibrated Member 4 payload and enum mapping.
- JSONL loading/validation and writing.
- Real OpenCV video read/write with a deterministic test detector callback,
  precomputed detections, CLI processing and validation errors.

## Limitations and validation status

- **No Member 1 or Member 3 code was available in the repository.** Integration
  is through adapters/interfaces; real Member 1 YOLO weights and a real Member 3
  risk engine were not run end-to-end.
- **Real YOLO video was not tested.** Video tests use OpenCV-generated synthetic
  video and deterministic oracle boxes or precomputed detections to exercise the
  pipeline. Real-world footage, lighting, occlusion and detector noise still need
  testing with Member 1's model.
- **No real-world distance accuracy claim.** Without camera intrinsics and
  validated class heights, `distance_meters` is `None` and `proximity` is
  `UNKNOWN`. Calibrated pinhole values are estimates only and must be validated
  on the target camera/glasses mounting.
- **Camera motion and partial occlusion affect movement/direction.** Bbox scale
  is a monocular cue; a moving camera, zoom, bumping, or clipped boxes can change
  apparent size without real approach/recede motion.
- **ByteTrack association is class-agnostic.** No appearance re-identification
  embedding is used; long occlusions beyond `lost_track_buffer` can produce a new
  ID, and overlapping different-class objects can be associated conservatively.
- **Performance was not benchmarked on target hardware.** The package is offline
  CPU-oriented; frame rate and latency depend on Member 1 detection cost, frame
  size and device.
- **No danger-score or Android alert logic is included here**, by design.
