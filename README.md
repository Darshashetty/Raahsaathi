# RaahSaathi — Member 3: Backend & Danger Scoring

Branch: `feature/danger-scoring` · Python 3.12.3 · FastAPI · Pydantic

Member 3 owns the Python backend and the danger/risk scoring engine:
receiving structured detections (Member 1) and tracking/distance data
(Member 2), validating them, classifying risk
(**HIGH / MEDIUM / LOW / UNKNOWN**), explaining every result, and
returning structured risk JSON for Member 4 (cognitive alerts) and
the Android app.

> Safety note: risk thresholds in `backend/risk_assessment.py` are
> configurable **prototype rules**, not validated safety thresholds.
> Missing/unreliable distance always yields `UNKNOWN` — distance is
> never invented, and confidence is never treated as distance.

## Member 3 endpoints

| Route | Purpose |
|---|---|
| `GET /` | Service info |
| `GET /health` | Health check |
| `POST /detections` | Score one detection → risk + explanation |
| `POST /analyze-frame` | Score one frame of detections (incl. `tracking_id`, `bounding_box`, `timestamp` passthrough) → per-detection risk results |
| `POST /ocr` | Manual text reading: OCR one uploaded still image → trusted text + confidence (HTTP 503 with `status: "unavailable"` when no OCR engine is installed; text is never invented) |
| `POST /road-safety` | Road interpretation of one frame of already-assessed detections → hazards with uncertainty flags (never instructs crossing) |

Frame reliability on `/analyze-frame` and `/road-safety`: duplicate
`tracking_id`s within a frame are rejected (HTTP 422), and detections
whose timestamps are stale relative to the frame are forced to
`UNKNOWN` risk instead of being treated as current.

Member 4's alert manager and cognitive-load estimator are not part
of this branch (removed after a full backup; see team notes) and
remain available to Member 4 from that backup. The Android app-side
package lives separately under `android-integration/` and is not
part of this backend branch.

## Run & test (Windows PowerShell)

```powershell
cd C:\Users\hmegh\Raahsaathi
.\venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --reload --port 8001
python -m pytest tests\ -q
```

Swagger UI: <http://127.0.0.1:8001/docs>

## Layout

```
backend/
    main.py             FastAPI app + endpoints (HTTP layer only)
    schemas.py          Pydantic request contracts (detection/tracking data in)
    risk_assessment.py  Danger-scoring engine (HIGH/MEDIUM/LOW/UNKNOWN)
    ocr.py              Manual OCR text reading (lazy EasyOCR engine)
    road_safety.py      Road-scene interpretation over assessed detections
tests/                  pytest suites (risk engine, frame/API, OCR, road safety)
tools/                  Mock ESP32-CAM server for pre-hardware testing
docs/                   OCR evaluation, road-safety notes, hardware guide
requirements.txt
```
