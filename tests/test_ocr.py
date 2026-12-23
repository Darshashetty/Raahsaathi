"""Tests for backend.ocr + POST /ocr (Phase 8).

Run from project root:
    .\\venv\\Scripts\\python.exe -m pytest tests\\ -v

No real OCR engine needed: module tests inject FakeEngine, API tests
monkeypatch backend.main.get_ocr_engine. The synthetic test image is
generated with OpenCV (rectangle on white) and JPEG-encoded in memory.
EasyOCR itself is NOT installed in this environment -- the 503 path
tests that missing-engine behaviour is safe, never fake text.
"""

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import backend.main as main_module
from backend.main import app
from backend.ocr import (
    EasyOcrEngine,
    OcrUnavailableError,
    OcrWord,
    decode_image,
    preprocess_image,
    recognize_text,
)

client = TestClient(app)


class FakeEngine:
    """Test double implementing the OcrEngine protocol."""

    def __init__(self, words):
        self._words = words
        self.seen_shape = None

    def extract_words(self, image):
        self.seen_shape = image.shape
        return list(self._words)


class UnavailableEngine:
    def extract_words(self, image):
        raise OcrUnavailableError("fake engine unavailable")


def synthetic_image(width=120, height=60):
    """Small white image with a dark rectangle (BGR), like a sign. """
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (10, 15), (width - 10, height - 15), (0, 0, 0), -1)
    return image


def jpeg_bytes_of(image):
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    return encoded.tobytes()


# --- Preprocessing ------------------------------------------------------------

def test_preprocess_grayscale_and_upscales_small_images():
    processed = preprocess_image(synthetic_image(120, 60))
    assert processed.ndim == 2                 # grayscale, not color
    assert processed.shape == (120, 240)       # 60x120 upscaled 2x


def test_decode_image_roundtrip_and_garbage():
    assert decode_image(jpeg_bytes_of(synthetic_image())) is not None
    assert decode_image(b"this is not an image") is None
    assert decode_image(b"") is None


# --- recognize_text with fake engines -------------------------------------------

def test_recognize_ok_separates_low_confidence_words():
    engine = FakeEngine([
        OcrWord("EXIT", 0.95),
        OcrWord("gate", 0.80),
        OcrWord("gibberish", 0.21),   # below 0.5: must NOT become text
    ])
    result = recognize_text(synthetic_image(), engine=engine)

    assert result.status == "ok"
    assert result.recognized_text == "EXIT gate"
    assert result.confidence == pytest.approx(0.875)
    assert [w.text for w in result.low_confidence_words] == ["gibberish"]
    assert result.should_read_aloud is True


def test_recognize_no_text_found():
    result = recognize_text(synthetic_image(), engine=FakeEngine([]))
    assert result.status == "no_text"
    assert result.recognized_text == ""
    assert result.should_read_aloud is False


def test_recognize_all_low_confidence_is_not_presented_as_text():
    engine = FakeEngine([OcrWord("blurry", 0.30), OcrWord("sign", 0.10)])
    result = recognize_text(synthetic_image(), engine=engine)

    assert result.status == "low_confidence"
    assert result.recognized_text == ""          # never claim uncertain text
    assert len(result.low_confidence_words) == 2
    assert result.should_read_aloud is False
    assert "clearer photo" in result.message


def test_recognize_missing_image_is_safe():
    result = recognize_text(None, engine=FakeEngine([OcrWord("x", 0.9)]))
    assert result.status == "unavailable"
    assert result.recognized_text == ""


def test_recognize_unavailable_engine_is_safe_result_not_crash():
    result = recognize_text(synthetic_image(), engine=UnavailableEngine())
    assert result.status == "unavailable"
    assert result.recognized_text == ""
    assert "fake engine unavailable" in result.message


def test_easyocr_engine_without_package_raises_unavailable():
    # Only meaningful when easyocr is absent (current environment).
    # If a future dev installs EasyOCR, skip: behaviour differs then.
    import importlib.util

    if importlib.util.find_spec("easyocr") is not None:
        pytest.skip("easyocr is installed; unavailable-path does not apply")
    with pytest.raises(OcrUnavailableError):
        EasyOcrEngine().extract_words(synthetic_image())


# --- API tests (mock engine injected) ----------------------------------------------

@pytest.fixture()
def fake_ocr(monkeypatch):
    """Replace the real engine factory with a fake-words engine."""
    engine = FakeEngine([OcrWord("EXIT", 0.95), OcrWord("blur", 0.20)])
    monkeypatch.setattr(main_module, "get_ocr_engine", lambda: engine)
    return engine


def test_ocr_endpoint_happy_path(fake_ocr):
    response = client.post(
        "/ocr",
        files={"file": ("sign.jpg", jpeg_bytes_of(synthetic_image()), "image/jpeg")},
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["status"] == "ok"
    assert body["recognized_text"] == "EXIT"       # low-confidence excluded
    assert body["confidence"] == pytest.approx(0.95)
    assert body["should_read_aloud"] is True
    assert body["low_confidence_words"][0]["text"] == "blur"


def test_ocr_endpoint_rejects_non_image_upload(fake_ocr):
    response = client.post(
        "/ocr",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 422


def test_ocr_endpoint_rejects_undecodable_image(fake_ocr):
    response = client.post(
        "/ocr",
        files={"file": ("fake.jpg", b"not really a jpeg", "image/jpeg")},
    )
    assert response.status_code == 422


def test_ocr_endpoint_engine_unavailable_is_503(monkeypatch):
    monkeypatch.setattr(main_module, "get_ocr_engine", lambda: UnavailableEngine())
    response = client.post(
        "/ocr",
        files={"file": ("sign.jpg", jpeg_bytes_of(synthetic_image()), "image/jpeg")},
    )
    assert response.status_code == 503


def test_existing_routes_still_work():
    assert client.get("/health").status_code == 200
    resp = client.post(
        "/detections",
        json={"object_name": "car", "confidence": 0.9, "distance_m": 4.0},
    )
    assert resp.status_code == 200


# --- Priority 3: dependency failures, image safety, Reader reuse -----------------

def test_ocr_endpoint_missing_dependencies_is_structured_503(monkeypatch):
    # Simulate OpenCV/OCR stack absent: importing backend.ocr fails.
    import sys

    monkeypatch.setitem(sys.modules, "backend.ocr", None)
    response = client.post(
        "/ocr",
        files={"file": ("sign.jpg", jpeg_bytes_of(synthetic_image()), "image/jpeg")},
    )
    assert response.status_code == 503, response.text
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["recognized_text"] == ""          # never fabricated text
    assert body["should_read_aloud"] is False


def test_ocr_endpoint_missing_upload_field_is_422():
    assert client.post("/ocr").status_code == 422


def test_ocr_endpoint_upload_over_5mb_is_413():
    oversized = b"\xff\xd8" + b"x" * (5 * 1024 * 1024)
    response = client.post(
        "/ocr", files={"file": ("big.jpg", oversized, "image/jpeg")}
    )
    assert response.status_code == 413


def test_ocr_endpoint_empty_file_is_422(fake_ocr):
    response = client.post(
        "/ocr", files={"file": ("empty.jpg", b"", "image/jpeg")}
    )
    assert response.status_code == 422


def test_ocr_endpoint_decoded_too_many_pixels_is_413(fake_ocr, monkeypatch):
    import backend.ocr as ocr_module

    monkeypatch.setattr(ocr_module, "MAX_IMAGE_PIXELS", 5_000, raising=False)
    response = client.post(
        "/ocr",
        files={"file": ("sign.jpg", jpeg_bytes_of(synthetic_image(120, 60)),
                        "image/jpeg")},
    )
    assert response.status_code == 413, response.text


def test_ocr_endpoint_decoded_too_wide_is_413(fake_ocr, monkeypatch):
    import backend.ocr as ocr_module

    monkeypatch.setattr(ocr_module, "MAX_IMAGE_WIDTH_PX", 50, raising=False)
    response = client.post(
        "/ocr",
        files={"file": ("sign.jpg", jpeg_bytes_of(synthetic_image(120, 60)),
                        "image/jpeg")},
    )
    assert response.status_code == 413, response.text


def test_decode_image_rejects_oversized_dimensions(monkeypatch):
    import backend.ocr as ocr_module
    from backend.ocr import ImageTooLargeError, decode_image

    monkeypatch.setattr(ocr_module, "MAX_IMAGE_PIXELS", 5_000, raising=False)
    with pytest.raises(ImageTooLargeError):
        decode_image(jpeg_bytes_of(synthetic_image(120, 60)))


def _install_fake_easyocr(monkeypatch, constructions, delay=0.0):
    """Fake easyocr module counting Reader constructions."""
    import sys
    import time
    import types

    fake = types.ModuleType("easyocr")

    class FakeReader:
        def __init__(self, *args, **kwargs):
            constructions.append(1)
            if delay:
                time.sleep(delay)

        def readtext(self, image):
            return [(None, "EXIT", 0.95)]

    fake.Reader = FakeReader
    monkeypatch.setitem(sys.modules, "easyocr", fake)
    monkeypatch.setattr(EasyOcrEngine, "_reader", None, raising=False)
    return fake


def test_easyocr_reader_reused_across_instances(monkeypatch):
    constructions = []
    _install_fake_easyocr(monkeypatch, constructions)
    first = EasyOcrEngine().extract_words(synthetic_image())
    second = EasyOcrEngine().extract_words(synthetic_image())
    assert [w.text for w in first] == ["EXIT"]
    assert [w.text for w in second] == ["EXIT"]
    assert len(constructions) == 1


def test_easyocr_reader_created_once_under_concurrency(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    constructions = []
    _install_fake_easyocr(monkeypatch, constructions, delay=0.05)
    image = synthetic_image()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(
            lambda _: EasyOcrEngine().extract_words(image), range(8)
        ))
    assert all([w.text for w in r] == ["EXIT"] for r in results)
    assert len(constructions) == 1


def test_ocr_endpoint_unexpected_programming_error_is_500_not_503(monkeypatch):
    class BuggyEngine:
        def extract_words(self, image):
            raise RuntimeError("simulated programming bug")

    monkeypatch.setattr(main_module, "get_ocr_engine", lambda: BuggyEngine())
    strict_client = TestClient(app, raise_server_exceptions=False)
    response = strict_client.post(
        "/ocr",
        files={"file": ("sign.jpg", jpeg_bytes_of(synthetic_image()), "image/jpeg")},
    )
    # A bug must surface as 500, never be disguised as "engine unavailable".
    assert response.status_code == 500
