from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional

# Single source of truth lives in the risk engine; schemas reuse it
# so API validation and engine validation can never drift apart.
from backend.risk_assessment import ALLOWED_DISTANCE_SOURCES


# --- Request limits (Member 3 hardening) ---------------------------------------
# A single camera frame cannot credibly contain more detections than
# this; longer identifiers/names are producer bugs, not data. Requests
# exceeding these limits are rejected with HTTP 422 before scoring.
MAX_DETECTIONS_PER_FRAME = 100
MAX_FRAME_ID_LENGTH = 128
MAX_OBJECT_NAME_LENGTH = 128


class DetectionInput(BaseModel):
    object_name: str = Field(min_length=1, max_length=MAX_OBJECT_NAME_LENGTH)
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    distance_m: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    # Where distance_m came from: sensor | estimated | unknown.
    # Optional + defaults to None: old clients that send only
    # object/confidence/distance keep working unchanged.
    distance_source: Optional[str] = None

    @field_validator("distance_source")
    @classmethod
    def normalize_distance_source(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if cleaned not in ALLOWED_DISTANCE_SOURCES:
            raise ValueError(
                f"distance_source must be one of {sorted(ALLOWED_DISTANCE_SOURCES)}"
            )
        return cleaned

    @field_validator("object_name")
    @classmethod
    def strip_and_reject_blank(cls, value: str) -> str:
        """Trim surrounding spaces; reject names that are only spaces.

        Pydantic converts the ValueError into HTTP 422 at the API layer,
        so blank names never reach the risk engine as a 500 error.
        """
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("object_name must not be blank")
        return cleaned


# --- Phase 5: frame analysis (structured AI-team output, no video) ----------

class BoundingBox(BaseModel):
    """Axis-aligned box around one detected object, in image coordinates.

    Coordinates may be pixels or normalized 0..1 -- that choice belongs
    to the AI team producing detections. We enforce finite values >= 0
    and strictly positive area (max corners after min corners): a
    reversed or zero-area box cannot describe a detected object.
    """

    x_min: float = Field(ge=0, allow_inf_nan=False)
    y_min: float = Field(ge=0, allow_inf_nan=False)
    x_max: float = Field(ge=0, allow_inf_nan=False)
    y_max: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def check_corner_order(self):
        """Cross-field check: the box must have positive width and height."""
        if self.x_max <= self.x_min:
            raise ValueError("x_max must be greater than x_min")
        if self.y_max <= self.y_min:
            raise ValueError("y_max must be greater than y_min")
        return self


class FrameDetectionInput(DetectionInput):
    """One detection within a camera frame (Phase 5).

    Inherits object_name / confidence / distance_m validation from
    DetectionInput, then adds the frame-specific optional fields.
    `distance_m` stays optional/nullable: if the AI pipeline has no
    reliable distance for an object, it sends null -- never a guess,
    and never derived from YOLO confidence.
    """

    tracking_id: Optional[int] = Field(default=None, ge=0)  # e.g. ByteTrack id
    bounding_box: Optional[BoundingBox] = None
    # Fraction of this object overlapping potentially walkable ground
    # (Member 1 segmentation, Part 4/6). Optional: absent = path
    # relation unknown (never assumed outside-path or safe).
    path_overlap_fraction: Optional[float] = Field(
        default=None, ge=0, le=1, allow_inf_nan=False
    )
    # Seconds on the producing pipeline's clock (relative or epoch --
    # staleness is judged WITHIN a frame, never against wall-clock,
    # so the two producers must use the same clock). These fields
    # (tracking_id + timestamp + bounding_box) are also the inputs a
    # future trajectory/time-to-collision assessment would need; no
    # velocity is calculated today because a single frame has no
    # reliable tracking history.
    timestamp: Optional[float] = Field(
        default=None, ge=0, allow_inf_nan=False
    )  # seconds


# --- Frame reliability: duplicate tracking IDs + staleness ---------------------
# CONFIGURABLE PROTOTYPE VALUE (not a safety threshold): a detection
# whose timestamp differs from its frame reference by more than this
# is not treated as current (see POST /analyze-frame). Tune here only.
FRAME_DETECTION_STALENESS_LIMIT_SECONDS = 5.0


def reject_duplicate_tracking_ids(detections) -> None:
    """Raise ValueError if a provided tracking_id repeats within a frame.

    Detections without a tracking_id (None) are exempt -- producers
    without tracking must not crash; only contradictory IDs reject.
    Shared by FrameAnalysisRequest and RoadSafetyRequest.
    """
    seen: set[int] = set()
    for detection in detections:
        tracking_id = detection.tracking_id
        if tracking_id is None:
            continue
        if tracking_id in seen:
            raise ValueError(
                f"duplicate tracking_id {tracking_id} within the same frame"
            )
        seen.add(tracking_id)


def detection_timestamp_delta(
    reference_timestamp: Optional[float], detection_timestamp: Optional[float]
) -> Optional[float]:
    """Signed (reference - detection) delta in seconds, or None if unknown.

    Positive = detection is older than the reference; negative =
    detection claims to be from the future. None when either side is
    missing (staleness then cannot be judged -- never guessed).
    """
    if reference_timestamp is None or detection_timestamp is None:
        return None
    return reference_timestamp - detection_timestamp


def detection_is_stale(
    reference_timestamp: Optional[float], detection_timestamp: Optional[float]
) -> bool:
    """True when a detection is too old (or too far in the future) to
    be treated as part of the current frame. False when within the
    limit, or when timestamps are missing (cannot judge)."""
    delta = detection_timestamp_delta(reference_timestamp, detection_timestamp)
    return delta is not None and abs(delta) > FRAME_DETECTION_STALENESS_LIMIT_SECONDS


class FrameAnalysisRequest(BaseModel):
    """One camera frame's worth of structured detections (Phase 5).

    `detections` MAY be empty: a frame where nothing was detected is
    valid input and returns an empty processed list. A tracking_id
    may appear at most once per frame (HTTP 422 otherwise).
    """

    frame_id: str = Field(min_length=1, max_length=MAX_FRAME_ID_LENGTH)
    # Frame capture time, seconds on the same clock as detection
    # timestamps. Optional for old clients; when absent, staleness is
    # judged against the newest detection timestamp in the frame.
    timestamp: Optional[float] = Field(
        default=None, ge=0, allow_inf_nan=False
    )
    detections: list[FrameDetectionInput] = Field(
        default_factory=list, max_length=MAX_DETECTIONS_PER_FRAME
    )
    # Perception processing time for this frame (Member 1), echoed
    # into scene metadata for Member 4. Optional metadata only.
    perception_processing_ms: Optional[float] = Field(
        default=None, ge=0, allow_inf_nan=False
    )
    # Walkability segmentation reliability for this frame (Member 1):
    # high | moderate | low | unavailable | unknown. When low/
    # unavailable/unknown, producer-supplied path_overlap_fraction
    # values are discarded to unknown by the backend (defence in
    # depth -- unreliable segmentation never yields path claims).
    # Optional for legacy clients (absent = trust supplied overlap,
    # preserving prior behaviour).
    walkability_reliability: Optional[str] = None

    @field_validator("walkability_reliability")
    @classmethod
    def normalize_walkability_reliability(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if cleaned not in {"high", "moderate", "low", "unavailable", "unknown"}:
            raise ValueError(
                "walkability_reliability must be one of "
                "high|moderate|low|unavailable|unknown"
            )
        return cleaned

    @field_validator("frame_id")
    @classmethod
    def strip_and_reject_blank(cls, value: str) -> str:
        """Same blank-name protection as DetectionInput (HTTP 422)."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("frame_id must not be blank")
        return cleaned

    @model_validator(mode="after")
    def check_unique_tracking_ids(self):
        reject_duplicate_tracking_ids(self.detections)
        return self


# --- Member 3 response schemas (step 9) ---------------------------------------
# These describe what POST /detections and POST /analyze-frame return,
# so Member 4 / Android can code against a checked contract instead
# of guessing at dict shapes. Field names match the existing JSON
# exactly (including "object"); distance_source is additive.

class DetectionRiskResponse(BaseModel):
    """Risk result for one detection (POST /detections).

    `distance_is_measured` (additive): True only when distance_source
    is "sensor". An "estimated" distance is preserved as estimated --
    never relabelled as measured -- and "unknown"/unspecified is False.
    """

    object: str
    confidence: float
    distance_m: Optional[float] = None
    category: str
    risk_level: str  # HIGH | MEDIUM | LOW | UNKNOWN
    reason: str
    distance_source: Optional[str] = None
    distance_is_measured: bool = False


class ProcessedDetectionResponse(DetectionRiskResponse):
    """Risk result plus the tracking fields echoed from the input.

    `is_stale` (additive): True when the detection timestamp was too
    far from the frame reference, so its risk was forced to UNKNOWN
    instead of being presented as current. Defaults False so older
    hand-built model instances keep parsing.
    """

    tracking_id: Optional[int] = None
    bounding_box: Optional[BoundingBox] = None
    timestamp: Optional[float] = None
    is_stale: bool = False
    # Path-centric danger intelligence (Part 6, additive):
    # path_overlap_fraction echoes the producer's walkability
    # overlap (None = unknown); path_status classifies it
    # (blocking|partial|outside_path|unknown); warning_priority is
    # 1 (act first) .. 4 for Member 4; uncertainty is True whenever
    # the risk could not be established (UNKNOWN/stale).
    path_overlap_fraction: Optional[float] = None
    path_status: str = "unknown"
    warning_priority: int = Field(default=4, ge=1, le=4)
    uncertainty: bool = False


class SceneMetadataResponse(BaseModel):
    """Raw scene counts for Member 4 (no cognitive logic here)."""

    object_count: int = Field(default=0, ge=0)
    path_obstruction_count: int = Field(default=0, ge=0)
    unknown_risk_count: int = Field(default=0, ge=0)
    stale_detection_count: int = Field(default=0, ge=0)
    untracked_count: int = Field(default=0, ge=0)
    average_confidence: Optional[float] = None
    path_unknown_fraction: Optional[float] = None
    perception_processing_ms: Optional[float] = None


class RiskTrendResponse(BaseModel):
    """Per-tracking-id trend report vs the previous frame."""

    trends: dict[str, str] = Field(default_factory=dict)
    disappeared: list[int] = Field(default_factory=list)
    stale_observations: list[int] = Field(default_factory=list)
    untracked_count: int = Field(default=0, ge=0)


class PredictionResponse(BaseModel):
    """Motion prediction; velocity/TTC only when justified (Part 6.3)."""

    status: str = "unknown"
    velocity_mps: Optional[float] = None
    time_to_collision_s: Optional[float] = None
    reliability: str = "insufficient"
    reason: str = "insufficient data"


class FrameAnalysisResponse(BaseModel):
    """Frame-level danger-scoring response (POST /analyze-frame).

    Additive frame-reliability fields: `timestamp` echoes the frame
    timestamp sent by the producer (None for old clients) and
    `stale_detection_count` counts detections not treated as current.
    """

    frame_id: str
    detection_count: int
    processed_detections: list[ProcessedDetectionResponse]
    timestamp: Optional[float] = None
    stale_detection_count: int = Field(default=0, ge=0)
    # Part 6 additive intelligence (all defaulted for old clients):
    scene_metadata: SceneMetadataResponse = Field(default_factory=SceneMetadataResponse)
    risk_trend: RiskTrendResponse = Field(default_factory=RiskTrendResponse)
    predictions: dict[str, PredictionResponse] = Field(default_factory=dict)


# --- Phase 9: road safety (POST /road-safety) ---------------------------------
# Reuses FrameDetectionInput validation (incl. distance_source) and adds
# the optional traffic-signal state reported by the AI team. Allowed
# states are exactly the vocabulary backend.road_safety understands;
# anything else is rejected with HTTP 422 rather than guessed at.

ALLOWED_SIGNAL_STATES = {"red", "amber", "green", "off", "unknown"}


class RoadFrameDetectionInput(FrameDetectionInput):
    """One detection within a road-safety frame."""

    signal_state: Optional[str] = None

    @field_validator("signal_state")
    @classmethod
    def normalize_signal_state(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if cleaned not in ALLOWED_SIGNAL_STATES:
            raise ValueError(
                f"signal_state must be one of {sorted(ALLOWED_SIGNAL_STATES)}"
            )
        return cleaned


class RoadSafetyRequest(BaseModel):
    """One camera frame for road interpretation. Detections MAY be empty."""

    frame_id: str = Field(min_length=1, max_length=MAX_FRAME_ID_LENGTH)
    timestamp: Optional[float] = Field(
        default=None, ge=0, allow_inf_nan=False
    )
    detections: list[RoadFrameDetectionInput] = Field(
        default_factory=list, max_length=MAX_DETECTIONS_PER_FRAME
    )

    @field_validator("frame_id")
    @classmethod
    def strip_and_reject_blank(cls, value: str) -> str:
        """Same blank-name protection as FrameAnalysisRequest (HTTP 422)."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("frame_id must not be blank")
        return cleaned

    @model_validator(mode="after")
    def check_unique_tracking_ids(self):
        reject_duplicate_tracking_ids(self.detections)
        return self


class RoadHazardResponse(BaseModel):
    """One road hazard exactly as RoadHazard.to_dict() emits it."""

    object: str
    category: str
    risk_level: str  # HIGH | MEDIUM | LOW | UNKNOWN
    confidence: float
    distance_m: Optional[float] = None
    distance_source: Optional[str] = None
    signal_state: Optional[str] = None
    message: str
    speak: bool
    vibrate: bool
    vibration_pattern: str
    uncertainty: bool
    uncertainty_reason: Optional[str] = None


class RoadSafetyResponse(BaseModel):
    """Road-safety assessment of one frame (RoadSafetyResult.to_dict())."""

    frame_id: str
    hazards: list[RoadHazardResponse]
    category_counts: dict[str, int]
    vehicle_count: int
    pedestrian_count: int
    pedestrian_crossing_present: bool
    traffic_light_summary: str  # red|amber|green|conflicting|unknown|none
    highest_risk_level: Optional[str] = None
    summary: str
    uncertainty_notes: list[str]
    # Additive frame-reliability fields (mirrors /analyze-frame):
    timestamp: Optional[float] = None
    stale_detection_count: int = Field(default=0, ge=0)


class RoadSafetyFrameResponse(BaseModel):
    """POST /road-safety envelope: the assessment under `road_safety`."""

    road_safety: RoadSafetyResponse


# --- Phase 8: OCR (POST /ocr) ---------------------------------------------------
# Response shape mirrors OcrResult.to_dict() exactly; low-confidence
# words are reported separately and never merged into recognized_text.

class OcrWordResponse(BaseModel):
    text: str
    confidence: float


class OcrResponse(BaseModel):
    """Structured outcome of one manual OCR read (POST /ocr)."""

    status: str  # ok | no_text | low_confidence | unavailable
    recognized_text: str
    confidence: float
    words: list[OcrWordResponse]
    low_confidence_words: list[OcrWordResponse]
    should_read_aloud: bool
    message: str


