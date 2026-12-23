"""Real-model smoke tests (Stage 1) -- skipped without weights/deps.

These run ONLY when ultralytics is installed AND the weights file
exists locally (models/ is gitignored). In a fresh clone or CI
without downloads they skip cleanly; the fake-backend suite in
test_perception.py always runs. No network access happens here:
the weights must already be present on disk.

Run: .\\venv\\Scripts\\python.exe -m pytest tests\\test_real_model_smoke.py -q
"""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from perception import PerceptionConfig, PerceptionPipeline

ROOT = Path(__file__).resolve().parent.parent
WEIGHTS = ROOT / "models" / "yolo11n-seg.pt"
SAMPLE = ROOT / "models" / "sample_bus.jpg"

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("ultralytics") is None or not WEIGHTS.exists(),
    reason="real-model smoke: ultralytics and/or yolo11n-seg weights not present",
)


@pytest.fixture(scope="module")
def real_pipeline():
    config = PerceptionConfig(model_path=str(WEIGHTS), device="cpu",
                              confidence=0.25, image_size=640)
    return PerceptionPipeline(config=config)


def test_real_model_blank_image_yields_no_detections(real_pipeline):
    blank = np.full((240, 320, 3), 128, dtype=np.uint8)
    result = real_pipeline.process(blank)
    assert result.detections == []
    assert result.backend == "yolo"


def test_real_model_sample_photo_detects_with_masks(real_pipeline):
    if not SAMPLE.exists():
        pytest.skip("sample_bus.jpg not present in models/")
    import cv2

    image = cv2.imread(str(SAMPLE))
    assert image is not None
    result = real_pipeline.process(image)
    assert len(result.detections) >= 1
    names = {d.class_name for d in result.detections}
    assert "bus" in names
    for det in result.detections:
        assert 0.0 <= det.confidence <= 1.0
        assert det.mask_area_px is not None and det.mask_area_px > 0
        assert det.bbox.x_max > det.bbox.x_min
        assert det.bbox.y_max > det.bbox.y_min


def test_real_model_latency_sane_on_sample(real_pipeline):
    import cv2

    if not SAMPLE.exists():
        pytest.skip("sample_bus.jpg not present in models/")
    image = cv2.imread(str(SAMPLE))
    result = real_pipeline.process(image)  # warm-up already/device settled
    assert result.inference_ms > 0
    # Generous ceiling: this is a smoke bound, not a performance gate.
    assert result.inference_ms < 5000
