
import logging

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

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
from backend.danger_intelligence import (
    FrameHistory,
    Observation,
    classify_path_overlap,
    effective_path_overlap,
    summarize_scene,
    warning_priority,
)
from backend.risk_assessment import RiskLevel, assess_risk

app = FastAPI(
    title="RaahSaathi API",
    description="Backend for the RaahSaathi assistive navigation system",
    version="1.0"
)

logger = logging.getLogger(__name__)

# --- Request hardening: body-size limits + structured 500s ---------------------
# JSON frame payloads are small (bounded further by
# MAX_DETECTIONS_PER_FRAME in schemas.py); /ocr allows its documented
# 5 MB file plus multipart overhead. Oversized bodies are rejected
# with 413 before parsing/scoring. Handlers for unexpected errors
# return structured JSON (no traceback leakage) and log the failure.
MAX_JSON_BODY_BYTES = 1 * 1024 * 1024
MAX_OCR_BODY_BYTES = 6 * 1024 * 1024


class RequestBodySizeLimitMiddleware:
    """Pure-ASGI guard: reject requests whose Content-Length exceeds
    the per-path limit with a structured 413, before body parsing."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http" and scope.get("method") in {
            "POST", "PUT", "PATCH",
        }:
            limit = (
                MAX_OCR_BODY_BYTES
                if scope.get("path") == "/ocr"
                else MAX_JSON_BODY_BYTES
            )
            for name, value in scope.get("headers", []):
                if name.lower() == b"content-length":
                    try:
                        size = int(value)
                    except (TypeError, ValueError):
                        size = 0
                    if size > limit:
                        response = JSONResponse(
                            status_code=413,
                            content={
                                "detail": f"Request body exceeds the {limit}-byte limit."
                            },
                        )
                        await response(scope, receive, send)
                        return
        await self.app(scope, receive, send)


app.add_middleware(RequestBodySizeLimitMiddleware)


async def _unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception(
        "Unhandled error on %s %s", request.method, request.url.path
    )
    return JSONResponse(
        status_code=500, content={"detail": "Internal server error"}
    )


app.add_exception_handler(Exception, _unhandled_exception_handler)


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


# Shared temporal state for trend/prediction analysis (Part 6).
# Thread-safe inside FrameHistory; resettable for tests.
_frame_history = FrameHistory()


def reset_danger_history() -> None:
    """Clear trend/prediction history (tests / session boundaries)."""
    _frame_history.reset()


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
    observations: list[Observation] = []
    scene_info: list[dict] = []
    stale_count = 0
    for detection in data.detections:
        # Risk first, in input order (shared helper: Phase 2 scoring
        # plus the staleness override). distance_m is passed through
        # exactly as supplied (None stays None -- confidence is never
        # converted into a distance).
        result, is_stale = _assess_detection(detection, reference_timestamp)
        if is_stale:
            stale_count += 1

        # Path-centric intelligence (Part 6.1): same risk level, plus
        # where the object sits relative to the potential path. The
        # reliability gate discards producer overlap computed from
        # low/unavailable segmentation to unknown (defence in depth).
        effective_overlap = effective_path_overlap(
            detection.path_overlap_fraction, data.walkability_reliability
        )
        path_status = classify_path_overlap(effective_overlap)
        priority = warning_priority(result.risk_level.value, path_status)
        uncertainty = result.risk_level == RiskLevel.UNKNOWN
        observations.append(
            Observation(
                tracking_id=detection.tracking_id,
                risk_level=result.risk_level.value,
                distance_m=detection.distance_m,
                distance_source=detection.distance_source,
                timestamp=detection.timestamp,
            )
        )
        scene_info.append(
            {
                "risk_level": result.risk_level.value,
                "path_status": path_status,
                "confidence": result.confidence,
                "is_stale": is_stale,
                "tracking_id": detection.tracking_id,
                "path_overlap_fraction": effective_overlap,
            }
        )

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
                "path_overlap_fraction": effective_overlap,
                "path_status": path_status,
                "warning_priority": priority,
                "uncertainty": uncertainty,
            }
        )

    # Trends/predictions consume Member 2 tracking IDs as-is (Part 6.2/6.3).
    trend_report = _frame_history.record_frame(reference_timestamp, observations)

    return {
        "frame_id": data.frame_id,
        "detection_count": len(processed),
        "processed_detections": processed,
        "timestamp": data.timestamp,
        "stale_detection_count": stale_count,
        "scene_metadata": summarize_scene(
            scene_info,
            perception_processing_ms=data.perception_processing_ms,
        ),
        "risk_trend": {
            "trends": trend_report["trends"],
            "disappeared": trend_report["disappeared"],
            "stale_observations": trend_report["stale_observations"],
            "untracked_count": trend_report["untracked_count"],
        },
        "predictions": trend_report["predictions"],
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


def _ocr_unavailable_response(message: str) -> JSONResponse:
    """Structured 503 body (same shape as OcrResponse): OCR is
    unavailable, text is empty -- never fabricated."""
    logger.warning("OCR unavailable: %s", message)
    return JSONResponse(
        status_code=503,
        content={
            "status": "unavailable",
            "recognized_text": "",
            "confidence": 0.0,
            "words": [],
            "low_confidence_words": [],
            "should_read_aloud": False,
            "message": message,
        },
    )


def _process_ocr_upload(image_bytes: bytes):
    """All blocking OCR work (decode + recognize), for the threadpool.

    Dependency failures (backend.ocr / OpenCV / EasyOCR missing) map
    to a structured 503. Oversized uploads/decoded images -> 413,
    undecodable bytes -> 422. Any OTHER exception (a programming
    error) deliberately propagates as HTTP 500 so bugs surface
    instead of being disguised as "engine unavailable".
    """
    try:
        from backend.ocr import (
            MAX_IMAGE_BYTES,
            ImageTooLargeError,
            decode_image,
            recognize_text,
        )
    except ImportError as exc:
        return _ocr_unavailable_response(
            f"OCR dependencies are unavailable: {exc}"
        )

    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Image exceeds the {MAX_IMAGE_BYTES}-byte upload limit.",
        )

    try:
        image = decode_image(image_bytes)
    except ImageTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    if image is None:
        raise HTTPException(
            status_code=422, detail="Uploaded file could not be decoded as an image."
        )

    # OcrUnavailableError is converted to a safe "unavailable" result
    # inside recognize_text; anything else propagates (see docstring).
    result = recognize_text(image, engine=get_ocr_engine())
    if result.status == "unavailable":
        return _ocr_unavailable_response(result.message)
    return result.to_dict()


@app.post("/ocr", response_model=OcrResponse)
async def recognize_uploaded_image(file: UploadFile = File(...)):
    """OCR one uploaded still image -> structured, honest JSON.

    Validation: non-image uploads and undecodable bytes -> HTTP 422;
    oversized uploads/decoded images -> HTTP 413. If OCR dependencies
    or the engine are unavailable the endpoint returns HTTP 503 with
    status "unavailable" and empty text -- recognised text is never
    invented. Decoding/OCR run in a threadpool so blocking work
    never stalls the event loop (and other requests) while processing.
    """
    content_type = (file.content_type or "").lower()
    if content_type and not content_type.startswith("image/"):
        raise HTTPException(status_code=422, detail="Uploaded file is not an image.")

    image_bytes = await file.read()
    return await run_in_threadpool(_process_ocr_upload, image_bytes)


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


