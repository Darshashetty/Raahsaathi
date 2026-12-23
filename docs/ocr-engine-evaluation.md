# OCR Engine Evaluation — EasyOCR vs PaddleOCR (Phase 8)

**Status:** recommendation for the RaahSaathi *prototype backend*, based
on documented characteristics — **no benchmark was run on this machine
or on project images** (neither engine is installed here; installing
both heavyweight stacks just to benchmark was judged poor use of time
for a student prototype). Revisit with real sample photos (book pages,
signboards, labels — in whatever languages users need) before any
production claim.

## Comparison

| Criterion | EasyOCR | PaddleOCR |
|---|---|---|
| Install | `pip install easyocr` pulls **PyTorch** (large download, ~hundreds of MB–GB with CUDA-less wheels vary) | `pip install paddleocr` pulls **PaddlePaddle** (also large; historically stricter version coupling with NumPy/Python) |
| Python 3.12 (our env) | Modern PyTorch wheels support 3.12; EasyOCR is pure-Python glue on top | Paddle 3.x supports 3.12, but wheel availability has historically lagged new Pythons — higher install-friction risk on a student laptop |
| API simplicity | Very simple: `Reader(['en']).readtext(image)` → (box, text, confidence) | Simple too, but more paddlex-era API/config surface to learn |
| Accuracy (general scene/print text) | Good for printed English text; fine for prototype signs/labels | Generally excellent, often stronger/faster on scene text and CJK |
| Languages | 80+ languages incl. Devanagari (`hi`) in its model zoo | 100+ languages; strong Chinese/English, Indic options exist |
| CPU performance | Runs on CPU but PyTorch memory/startup footprint is heavy; per-image latency higher | Inference engine (Paddle Lite/ONNX exports) is lighter/faster on CPU once installed |
| Model download | En + recognizer ~tens–100 MB, downloaded on first use | Similar magnitude, also first-use download |
| Fit for *this* backend | **Best prototype fit**: one `pip install`, tiny adapter code (done in `backend/ocr.py`), manual-only calls mean latency is tolerable | Better long-term performance ceiling, worse first-week install risk |

## Recommendation

**Prototype: EasyOCR** behind the `OcrEngine` protocol in
`backend/ocr.py` — chosen for installation simplicity and minimal
adapter code on Python 3.12, accepting slower/heavier inference
because OCR here is *manual, occasional* (user taps "Read Text"),
not per-frame.

**Swap trigger:** if the team benchmarks real user photos and finds
EasyOCR too slow/inaccurate, add a `PaddleOcrEngine` implementing the
same `extract_words(image) -> list[OcrWord]` contract — callers,
tests with the fake engine, and the API response do not change.

**Not recommended as written:** running either engine on the phone
for this phase, or auto-running OCR per detected frame (repeats the
same text aloud, wastes battery). Manual still-image capture ->
backend OCR -> Android TTS of trusted text only (see
`android-integration/README.md` §8) is the Phase 8 design.

## Installation (when the team is ready — NOT done on the Member-3 PC yet)

```powershell
.\venv\Scripts\Activate.ps1
pip install easyocr        # pulls PyTorch; needs disk space + time
python -c "import easyocr; print(easyocr.__version__)"
```
First `EasyOcrEngine` use downloads models (~100 MB) — do this on
unmetered Wi-Fi. Until then `POST /ocr` correctly returns
**HTTP 503 "EasyOCR is not installed…"**, and all OCR logic is
tested with fake engines (`tests/test_ocr.py`).
