"""MOCK ESP32-CAM server for pre-hardware integration testing.

IMPORTANT: this is a *test double* running on a PC. It is NOT a real
camera, NOT a working hardware stream, and must never be described
as one. Its only job is to let the Android app (or curl) exercise
the exact same HTTP contract a real ESP32-CAM firmware provides:

    GET /capture  -> 200 image/jpeg (one JPEG frame)
    GET /status   -> 200 JSON {device, mock, frames_served}
    anything else -> 404

Run it (stdlib only, Python 3.12):
    python tools\\mock_esp32cam.py                  # 127.0.0.1:8080
    python tools\\mock_esp32cam.py --host 0.0.0.0 --port 8080  # phone on same Wi-Fi
    python tools\\mock_esp32cam.py --jpeg-file path\\to\\frame.jpg  # serve your own JPEG

Then point the app's Esp32CamCameraSource / GlassesConfig at this
machine:  hostAddress=<this PC's LAN IP>, port=8080, snapshotPath="/capture".
When real hardware arrives, swap this mock for the device -- the
app-side code does not change.
"""

import argparse
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _make_default_jpeg(width: int = 320, height: int = 240) -> bytes:
    """Generate a real JPEG test pattern (gradient + box + label).

    Uses Pillow, which this dev/test tool requires (see
    requirements.txt). A realistic 320x240 frame also lets you
    sanity-check frame sizes/bandwidth before real hardware exists.
    """
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for y in range(height):
        for x in range(width):
            pixels[x, y] = (x * 255 // width, y * 255 // height, 128)
    draw = ImageDraw.Draw(image)
    draw.rectangle([40, 40, 160, 140], outline=(255, 255, 0), width=4)
    draw.text((50, 150), "MOCK FRAME - not camera hardware", fill=(255, 255, 255))

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=80)
    return buffer.getvalue()


try:
    DEFAULT_JPEG = _make_default_jpeg()
except ImportError as exc:  # pragma: no cover - environment problem
    raise SystemExit(
        "This mock tool requires Pillow. Install with:\n"
        "  .\\venv\\Scripts\\python.exe -m pip install Pillow"
    ) from exc


class MockEsp32CamHandler(BaseHTTPRequestHandler):
    """HTTP handler emulating the ESP32-CAM snapshot/status contract."""

    # Class-level so tests can swap in a JPEG file's bytes.
    jpeg_bytes: bytes = DEFAULT_JPEG
    frames_served: int = 0
    _lock = threading.Lock()

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 (stdlib naming convention)
        if self.path == "/capture":
            with MockEsp32CamHandler._lock:
                MockEsp32CamHandler.frames_served += 1
            self._send(200, MockEsp32CamHandler.jpeg_bytes, "image/jpeg")
        elif self.path == "/status":
            with MockEsp32CamHandler._lock:
                served = MockEsp32CamHandler.frames_served
            body = json.dumps(
                {
                    "device": "mock-esp32-cam",
                    "mock": True,
                    "frames_served": served,
                }
            ).encode("utf-8")
            self._send(200, body, "application/json")
        elif self.path == "/":
            body = (
                "MOCK ESP32-CAM (test double, not hardware)\n"
                "GET /capture -> JPEG frame\nGET /status -> JSON\n"
            ).encode("utf-8")
            self._send(200, body, "text/plain")
        else:
            self._send(404, b"not found", "text/plain")

    def log_message(self, format: str, *args) -> None:  # keep console quiet
        pass


def make_server(host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    """Create (but do not start) a mock server. Port 0 = pick a free port."""
    return ThreadingHTTPServer((host, port), MockEsp32CamHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1",
                        help="bind address (use 0.0.0.0 for phone-on-Wi-Fi tests)")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--jpeg-file", default=None,
                        help="serve this JPEG file instead of the built-in tiny frame")
    args = parser.parse_args()

    if args.jpeg_file:
        MockEsp32CamHandler.jpeg_bytes = Path(args.jpeg_file).read_bytes()

    server = make_server(args.host, args.port)
    bound_host, bound_port = server.server_address[:2]
    print("=" * 64)
    print("MOCK ESP32-CAM server (test double on this PC -- NOT hardware)")
    print(f"Listening on http://{bound_host}:{bound_port}")
    print("App config: Esp32CamCameraSource(hostAddress=<PC-LAN-IP>, "
          f"port={bound_port}, snapshotPath='/capture')")
    print("Press Ctrl+C to stop.")
    print("=" * 64)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMock server stopped.")


if __name__ == "__main__":
    main()
