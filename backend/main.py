
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from backend.schemas import (
    DetectionInput,
    DetectionRiskResponse,
    FrameAnalysisRequest,
    FrameAnalysisResponse,
    OcrResponse,
    RoadSafetyFrameResponse,
    RoadSafetyRequest,
    detection_is_stale,
    detection_timestamp_delta,
)
from backend.risk_assessment import RiskLevel, assess_risk

app = FastAPI(
    title="RaahSaathi API",
    description="Backend for the RaahSaathi assistive navigation system",
    version="1.0"
)


@app.get("/")
def home():
    return {
        "project": "RaahSaathi",
        "message": "Welcome to RaahSaathi!",
        "status": "Backend is running"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


def _frame_reference_timestamp(frame_timestamp, detections):
    """Staleness reference: explicit frame timestamp wins; otherwise
    the newest detection timestamp. None when no timestamps exist
    (staleness then cannot be judged -- never guessed)."""
    if frame_timestamp is not None:
        return frame_timestamp
    known = [d.timestamp for d in detections if d.timestamp is not None]
    return max(known) if known else None


def _assess_detection(detection, reference_timestamp):
    """Run the Phase 2 engine for one detection, applying staleness.

    Danger scoring itself lives ONLY in backend.risk_assessment; this
    helper adds the frame-reliability layer on top: a stale/future
    detection is forced to UNKNOWN with an explanatory reason instead
    of being presented as current. Returns (result, is_stale).
    Minor clock differences within the configured limit stay current.
    """
    from dataclasses import replace as dataclass_replace

    result = assess_risk(
        detection.object_name,
        detection.confidence,
        detection.distance_m,
        detection.distance_source,
    )
    is_stale = detection_is_stale(reference_timestamp, detection.timestamp)
    if is_stale:
        delta = detection_timestamp_delta(
            reference_timestamp, detection.timestamp
        )
        if delta is not None and delta >= 0:
            reason = (
                f"Detection timestamp is stale ({delta:.1f} s older than "
                "the frame); treated as UNKNOWN, not as current."
            )
        else:
            reason = (
                "Detection timestamp is ahead of the frame timestamp "
                f"({abs(delta):.1f} s); treated as UNKNOWN, not as current."
            )
        result = dataclass_replace(
            result, risk_level=RiskLevel.UNKNOWN, reason=reason
        )
    return result, is_stale


@app.post("/detections", response_model=DetectionRiskResponse)
def receive_detection(data: DetectionInput):
    # HTTP layer only: validate (Pydantic, above), delegate logic
    # to the risk engine, then shape the JSON response.
    result = assess_risk(
        data.object_name, data.confidence, data.distance_m, data.distance_source
    )

    return {
        "object": result.object_name,
        "confidence": result.confidence,
        "distance_m": result.distance_m,
        "category": result.category,
        "risk_level": result.risk_level.value,
        "reason": result.reason,
        "distance_source": result.distance_source,
        # Only a sensor distance counts as measured; "estimated" is
        # preserved as estimated, never relabelled as measured.
        "distance_is_measured": result.distance_source == "sensor",
    }


@app.post("/analyze-frame", response_model=FrameAnalysisResponse)
def analyze_frame(data: FrameAnalysisRequest):
    """Process one frame of structured detections (Member 3 danger scoring).

    Receives detection JSON only -- no video frames/images. Pipeline:
    FrameDetectionInput list -> risk_assessment -> structured risk
    results for Member 4 (alerts) / Android to consume downstream.

    Empty detections are valid: processed_detections is empty.

    Reliability: a detection whose timestamp is too far from the
    frame reference (frame timestamp if sent, else the newest
    detection timestamp) is NOT treated as current -- its risk is
    forced to UNKNOWN with an explanatory reason and `is_stale: true`,
    while fresh detections in the same frame are still assessed.
    Staleness is judged within the frame only (same producer clock),
    never against wall-clock time.
    """
    reference_timestamp = _frame_reference_timestamp(
        data.timestamp, data.detections
    )

    processed = []
    stale_count = 0
    for detection in data.detections:
        # Risk first, in input order (shared helper: Phase 2 scoring
        # plus the staleness override). distance_m is passed through
        # exactly as supplied (None stays None -- confidence is never
        # converted into a distance).
        result, is_stale = _assess_detection(detection, reference_timestamp)
        if is_stale:
            stale_count += 1

        # tracking_id / bounding_box / timestamp travel alongside the
        # risk fields the AI and Android teams need (and are the
        # inputs a future trajectory assessment would build on).
        processed.append(
            {
                "object": result.object_name,
                "confidence": result.confidence,
                "distance_m": result.distance_m,
                "category": result.category,
                "risk_level": result.risk_level.value,
                "reason": result.reason,
                "distance_source": result.distance_source,
                "distance_is_measured": result.distance_source == "sensor",
                "tracking_id": detection.tracking_id,
                "bounding_box": (
                    detection.bounding_box.model_dump()
                    if detection.bounding_box is not None
                    else None
                ),
                "timestamp": detection.timestamp,
                "is_stale": is_stale,
            }
        )

    return {
        "frame_id": data.frame_id,
        "detection_count": len(processed),
        "processed_detections": processed,
        "timestamp": data.timestamp,
        "stale_detection_count": stale_count,
    }


# --- Phase 8: OCR (POST /ocr) -------------------------------------------------
# Manual text reading only (user-initiated still photo, never per-frame).
# backend.ocr is imported lazily inside the helpers below so the
# danger-scoring routes keep working even where OpenCV/EasyOCR are
# absent; EasyOCR itself is imported lazily by backend.ocr too.

def get_ocr_engine():
    """Engine factory for POST /ocr (tests monkeypatch this seam)."""
    from backend.ocr import EasyOcrEngine

    return EasyOcrEngine()


@app.post("/ocr", response_model=OcrResponse)
async def recognize_uploaded_image(file: UploadFile = File(...)):
    """OCR one uploaded still image -> structured, honest JSON.

    Validation: non-image uploads and undecodable bytes -> HTTP 422;
    oversized uploads -> HTTP 413. If no OCR engine is usable the
    endpoint returns HTTP 503 with status "unavailable" and empty
    text -- recognised text is never invented.
    """
    from backend.ocr import MAX_IMAGE_BYTES, decode_image, recognize_text

    content_type = (file.content_type or "").lower()
    if content_type and not content_type.startswith("image/"):
        raise HTTPException(status_code=422, detail="Uploaded file is not an image.")

    image_bytes = await file.read()
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Image exceeds the {MAX_IMAGE_BYTES}-byte upload limit.",
        )

    image = decode_image(image_bytes)
    if image is None:
        raise HTTPException(
            status_code=422, detail="Uploaded file could not be decoded as an image."
        )

    try:
        result = recognize_text(image, engine=get_ocr_engine())
    except Exception as exc:  # engine failure: never fake text, never 500
        return JSONResponse(
            status_code=503,
            content={
                "status": "unavailable",
                "recognized_text": "",
                "confidence": 0.0,
                "words": [],
                "low_confidence_words": [],
                "should_read_aloud": False,
                "message": f"OCR engine unavailable: {exc}",
            },
        )

    if result.status == "unavailable":
        return JSONResponse(status_code=503, content=result.to_dict())
    return result.to_dict()


# --- Phase 9: road safety (POST /road-safety) -----------------------------------
# Re-interprets detections through backend.road_safety.assess_road_scene
# after Phase 2 risk assessment. Structured detections only (no images).
# assess_road_scene never instructs crossing: a green-appearing light
# is reported as unverified information, always with uncertainty.

@app.post("/road-safety", response_model=RoadSafetyFrameResponse)
def analyze_road_scene(data: RoadSafetyRequest):
    from backend.road_safety import AssessedRoadDetection, assess_road_scene

    # Same frame-reliability rules as /analyze-frame: stale/future
    # detections get UNKNOWN risk (road logic then reports them as
    # uncertain) instead of being treated as current hazards.
    reference_timestamp = _frame_reference_timestamp(
        data.timestamp, data.detections
    )
    items = []
    stale_count = 0
    for d in data.detections:
        risk, is_stale = _assess_detection(d, reference_timestamp)
        if is_stale:
            stale_count += 1
        items.append(
            AssessedRoadDetection(
                object_name=d.object_name,
                confidence=d.confidence,
                distance_m=d.distance_m,
                signal_state=d.signal_state,
                risk=risk,
            )
        )
    result = assess_road_scene(
        data.frame_id,
        items,
        timestamp=data.timestamp,
        stale_detection_count=stale_count,
    )
    return {"road_safety": result.to_dict()}


