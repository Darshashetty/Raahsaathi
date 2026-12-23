# RaahSaathi

RaahSaathi is an Android application foundation for an AI-powered smart glasses
assistance system. It is built with Kotlin, Jetpack Compose, Material 3, and
Navigation Compose.

## Build

Open this repository in Android Studio and sync the Gradle project, or run:

```powershell
.\gradlew.bat :app:assembleDebug
.\gradlew.bat :app:testDebugUnitTest
```

The UI includes welcome and mode selection, login/create-account preview forms,
accessible and companion navigation, voice-assistant states, language and alert
preferences, emergency-contact entry, and disconnected/empty states. Language
choices include English, Hindi, Kannada, and Marathi. Android speech recognition
and TextToSpeech are used for voice interactions. Account forms are presentation
only; entered data is not sent or saved. Demo-only glasses and hazard previews
are clearly identified as simulated.

Camera OCR, object detection, Bluetooth glasses control, location collection
or sharing, caregiver authentication, backend calls, and automatic SOS
notifications are not integrated. The SOS flow only opens the phone dialer for
the user to place a call.

## Member 2 object tracking

`member2_tracking/` implements Member 2's Python tracking layer: YOLO detection
adapters, ByteTrack tracking with stable IDs, multi-object tracking, direction
(LEFT/CENTER/RIGHT), movement (APPROACHING/MOVING_AWAY/STATIONARY/UNKNOWN),
optional calibrated distance estimation, proximity bands, JSONL/video pipeline,
and interfaces for Member 3 and Member 4. Distance is `UNKNOWN` unless camera
calibration and class height priors are supplied; calibrated values are clearly
labelled estimates.

```powershell
python -m pip install -r member2_tracking/requirements.txt
python -m pytest member2_tracking/tests -q
```

See [docs/member2-integration.md](docs/member2-integration.md) for models,
YOLO/video integration, Member 3/4 payloads, test results and limitations.

## Member 4 safety integration

Member 4 adds the Android-side safety alerting layer: scene-complexity
estimation, estimated alert burden, adaptive speech/vibration policy, alert
prioritisation, duplicate suppression, and critical-alert delivery. It consumes
Member 1–3 data through Kotlin contracts and does not call invented endpoints or
generate fake detections. See
[docs/member4-integration.md](docs/member4-integration.md) for input contracts,
scoring details, and integration guidance.

Safety monitoring stays in an honest “not receiving inputs” state until a
Member 1/2/3 adapter supplies frames. `HIGH`-risk alerts are always delivered
immediately. Alert burden is an estimate of alert load, not a measurement of the
user's mental state. Tone, vibration, and TextToSpeech delivery use Android APIs;
physical delivery should be verified on a connected device.

## Member 1 perception & Member 3 backend

`perception/` is Member 1's AI perception layer (YOLO detection and instance
segmentation, optional relative monocular depth, independent walkable-area
segmentation, and adaptive inference scheduling — model loading is lazy and
optional throughout). The Python backend (`backend/`) is Member 3's danger
scoring service: it receives structured detections (Member 1) and
tracking/distance data (Member 2), validates them, classifies risk
(**HIGH / MEDIUM / LOW / UNKNOWN**), explains every result, and returns
structured risk JSON plus scene/trend/prediction metadata for Member 4
(alerting, above) and the Android app.

> Safety note: risk thresholds in `backend/risk_assessment.py` are
> configurable **prototype rules**, not validated safety thresholds.
> Missing/unreliable distance always yields `UNKNOWN` — distance is
> never invented, confidence is never treated as distance, estimated
> distance is never labelled sensor-measured, and `UNKNOWN` must
> never be treated as safe.

### Member 3 endpoints

| Route | Purpose |
|---|---|
| `GET /` | Service info |
| `GET /health` | Health check |
| `POST /detections` | Score one detection → risk + explanation |
| `POST /analyze-frame` | Score one frame of detections (incl. `tracking_id`, `bounding_box`, `timestamp`, `path_overlap_fraction` passthrough) → per-detection risk results with path status, warning priority, uncertainty, risk trends, predictions and scene metadata |
| `POST /ocr` | Manual text reading: OCR one uploaded still image → trusted text + confidence (HTTP 503 with `status: "unavailable"` when no OCR engine is installed; text is never invented) |
| `POST /road-safety` | Road interpretation of one frame of already-assessed detections → hazards with uncertainty flags (never instructs crossing) |

Frame reliability on `/analyze-frame` and `/road-safety`: duplicate
`tracking_id`s within a frame are rejected (HTTP 422), stale detections are
forced to `UNKNOWN` risk instead of being treated as current, and
path-overlap values from low/unavailable-reliability segmentation are
discarded to unknown. See
[docs/member-integration-contract.md](docs/member-integration-contract.md)
for the Member 1/2 producer contract and Member 4 consumption fields.

### Run & test the backend (Windows PowerShell)

```powershell
cd C:\Users\hmegh\Raahsaathi
.\venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --reload --port 8001
python -m pytest tests\ -q
```

Swagger UI: <http://127.0.0.1:8001/docs>

### Backend layout

```
backend/                Member 3 FastAPI app + danger engine + road safety + OCR
perception/             Member 1 detection/segmentation/depth/walkability/scheduler
member2_tracking/       Member 2 tracking (see Member 2 section above)
tests/                  pytest suites (backend, perception, danger intelligence, mocks)
mock_data/              Mock Member 1/2 JSON scenarios for integration testing
tools/                  Validation/benchmark scripts + mock ESP32-CAM server
docs/                   Integration contracts and design notes
requirements.txt        Backend dependencies (Member 3)
```
