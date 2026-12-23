"""RaahSaathi OCR module (Phase 8) -- manual text reading only.

Design rules:
  * OCR is SEPARATE from object detection (Phase 2/5 pipeline is
    untouched). This module is invoked only when the user explicitly
    presses a "Read Text" action -- never automatically per frame,
    so the same text is not read aloud repeatedly.
  * Uncertain text is never presented as confirmed information:
    words below MIN_CONFIDENCE are reported separately, and only
    trusted words form `recognized_text`.
  * The OCR *engine* (EasyOCR by default) is pluggable behind the
    OcrEngine protocol, so PaddleOCR can replace it later without
    changing callers. Engine packages are imported lazily: this
    module works (and is fully testable with a fake engine) even
    when the heavyweight engine is not installed.
"""

import threading
from dataclasses import dataclass
from typing import Optional, Protocol

import cv2
import numpy as np


# --- CONFIGURABLE PROTOTYPE SETTINGS -----------------------------------------
MIN_CONFIDENCE = 0.5            # words below this are NOT trusted as text
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB upload cap for a manual still photo
UPSCALE_BELOW_PX = 1000         # images smaller than this get upscaled 2x
# Decoded-image caps (checked in decode_image, before any OCR work):
# a small compressed file can still decompress to a huge bitmap, so
# byte size alone is not a memory bound. Typical phone photos are
# ~12 MP; 25 MP / 8000 px per side is a generous prototype ceiling.
MAX_IMAGE_WIDTH_PX = 8000
MAX_IMAGE_HEIGHT_PX = 8000
MAX_IMAGE_PIXELS = 25_000_000


class OcrUnavailableError(RuntimeError):
    """Raised when no OCR engine package is installed/usable."""


class ImageTooLargeError(ValueError):
    """Raised when a decoded image exceeds the dimension/pixel caps."""


@dataclass
class OcrWord:
    """One recognised word and the engine's confidence in it (0..1)."""

    text: str
    confidence: float


@dataclass
class OcrResult:
    """Structured outcome of one manual OCR read."""

    status: str                 # ok | no_text | low_confidence | unavailable
    recognized_text: str        # trusted words only (never low-confidence text)
    confidence: float           # average confidence of trusted words (0 if none)
    words: list[OcrWord]        # trusted words
    low_confidence_words: list[OcrWord]  # reported separately, NOT read as fact
    message: str                # human-readable explanation

    @property
    def should_read_aloud(self) -> bool:
        """Android TTS hint: speak only when we have trusted text."""
        return self.status == "ok" and bool(self.recognized_text.strip())

    def to_dict(self) -> dict:
        """Convert to plain JSON-ready dict for the API response."""
        return {
            "status": self.status,
            "recognized_text": self.recognized_text,
            "confidence": round(self.confidence, 4),
            "words": [
                {"text": w.text, "confidence": round(w.confidence, 4)}
                for w in self.words
            ],
            "low_confidence_words": [
                {"text": w.text, "confidence": round(w.confidence, 4)}
                for w in self.low_confidence_words
            ],
            "should_read_aloud": self.should_read_aloud,
            "message": self.message,
        }


class OcrEngine(Protocol):
    """Contract every OCR engine adapter must satisfy.

    Input: a preprocessed grayscale image (numpy array).
    Output: raw words with confidences. Implementations: EasyOcrEngine
    (default) and test fakes today; a PaddleOcrEngine can be added
    behind this same contract later without caller changes.
    """

    def extract_words(self, image: np.ndarray) -> list[OcrWord]:
        ...


class EasyOcrEngine:
    """EasyOCR adapter. Imports easyocr/torch lazily on first use.

    EasyOCR is the recommended prototype engine (see
    docs/ocr-engine-evaluation.md). If it is not installed, this
    raises OcrUnavailableError -- callers turn that into a safe
    "unavailable" result / HTTP 503, never a crash or fake text.

    The Reader (expensive model load) is a CLASS-level singleton,
    created once via double-checked locking: concurrent requests
    share it safely instead of each rebuilding the model, and every
    EasyOcrEngine instance reuses the same Reader.
    """

    _reader = None
    _reader_lock = threading.Lock()

    @classmethod
    def _get_reader(cls):
        if cls._reader is None:
            with cls._reader_lock:
                if cls._reader is None:
                    try:
                        import easyocr  # heavy: pulls in PyTorch on first import
                    except ImportError as exc:
                        raise OcrUnavailableError(
                            "EasyOCR is not installed. Install it (and PyTorch) "
                            "to enable backend OCR; see docs/ocr-engine-evaluation.md."
                        ) from exc
                    cls._reader = easyocr.Reader(["en"], gpu=False, verbose=False)
        return cls._reader

    def extract_words(self, image: np.ndarray) -> list[OcrWord]:
        reader = self._get_reader()
        raw_results = reader.readtext(image)
        # EasyOCR returns (box, text, confidence) tuples per word/line.
        return [
            OcrWord(text=text.strip(), confidence=float(confidence))
            for _box, text, confidence in raw_results
            if text.strip()
        ]


def decode_image(image_bytes: bytes) -> Optional[np.ndarray]:
    """Decode uploaded image bytes to a BGR numpy array, or None.

    Returns None for undecodable input so the API can answer HTTP 422
    instead of crashing. Raises ImageTooLargeError when the decoded
    bitmap exceeds MAX_IMAGE_WIDTH_PX / MAX_IMAGE_HEIGHT_PX /
    MAX_IMAGE_PIXELS, so oversized images are rejected before any
    expensive OCR preprocessing or engine work (the API maps this
    to HTTP 413).
    """
    if not image_bytes:
        return None
    array = np.frombuffer(image_bytes, dtype=np.uint8)
    decoded = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if decoded is None:
        return None  # not a decodable image
    height, width = decoded.shape[:2]
    if (
        width > MAX_IMAGE_WIDTH_PX
        or height > MAX_IMAGE_HEIGHT_PX
        or width * height > MAX_IMAGE_PIXELS
    ):
        raise ImageTooLargeError(
            f"Decoded image is {width}x{height} ({width * height} pixels), "
            f"exceeding the {MAX_IMAGE_PIXELS}-pixel / "
            f"{MAX_IMAGE_WIDTH_PX}x{MAX_IMAGE_HEIGHT_PX} limit."
        )
    return decoded


def preprocess_image(image: np.ndarray) -> np.ndarray:
    """Prepare an image for OCR: grayscale -> upscale small -> CLAHE.

    Why: OCR engines work best on clean, adequately sized, contrasty
    text. CLAHE (contrast-limited adaptive histogram equalisation)
    improves local contrast in uneven lighting without blowing out
    bright/dark regions the way global equalisation can.
    Blurry photos cannot be made sharp by preprocessing -- a blurry
    source may still yield low-confidence words, which `recognize_text`
    handles honestly instead of guessing.
    """
    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image

    height, width = gray.shape[:2]
    if max(width, height) < UPSCALE_BELOW_PX:
        gray = cv2.resize(
            gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC
        )

    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return clahe.apply(gray)


def recognize_text(
    image: Optional[np.ndarray],
    engine: Optional[OcrEngine] = None,
    min_confidence: float = MIN_CONFIDENCE,
) -> OcrResult:
    """Run OCR on one still image and return a safe structured result.

    Args:
        image: BGR/grayscale numpy array, or None (no/undecodable image).
        engine: OcrEngine to use; defaults to EasyOcrEngine.
        min_confidence: words at/above this count as trusted text.

    Never raises for missing/empty/low-confidence input -- every case
    returns an OcrResult explaining what happened.
    """
    if image is None:
        return OcrResult(
            status="unavailable",
            recognized_text="",
            confidence=0.0,
            words=[],
            low_confidence_words=[],
            message="No image was provided or the image could not be decoded.",
        )

    if engine is None:
        engine = EasyOcrEngine()

    try:
        prepared = preprocess_image(image)
        raw_words = engine.extract_words(prepared)
    except OcrUnavailableError as exc:
        return OcrResult(
            status="unavailable",
            recognized_text="",
            confidence=0.0,
            words=[],
            low_confidence_words=[],
            message=str(exc),
        )

    trusted = [w for w in raw_words if w.confidence >= min_confidence]
    weak = [w for w in raw_words if w.confidence < min_confidence]

    if not raw_words:
        return OcrResult(
            status="no_text",
            recognized_text="",
            confidence=0.0,
            words=[],
            low_confidence_words=[],
            message="No text was found in this image.",
        )

    if not trusted:
        return OcrResult(
            status="low_confidence",
            recognized_text="",
            confidence=0.0,
            words=[],
            low_confidence_words=weak,
            message=(
                f"Text may be present but all of it scored below "
                f"{min_confidence:.2f} confidence, so it is not "
                "presented as confirmed text. Try a clearer photo."
            ),
        )

    average = sum(w.confidence for w in trusted) / len(trusted)
    return OcrResult(
        status="ok",
        recognized_text=" ".join(w.text for w in trusted),
        confidence=average,
        words=trusted,
        low_confidence_words=weak,
        message="Text recognised; low-confidence words (if any) are listed separately.",
    )
