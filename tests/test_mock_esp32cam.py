"""Mock tests for the ESP32-CAM connection/frame contract (Phase 7).

Tests tools/mock_esp32cam.py -- a PC-side TEST DOUBLE, not hardware.
Uses only the Python standard library (urllib + http.server) against
a server started on an ephemeral localhost port in a thread.

Run:  python -m pytest tests\\test_mock_esp32cam.py -v
"""

import json
import threading
import urllib.error
import urllib.request

import pytest

from tools.mock_esp32cam import make_server


@pytest.fixture()
def mock_cam():
    """Start the mock server on a free port; shut it down after the test."""
    server = make_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    yield f"http://{host}:{port}"
    server.shutdown()
    server.server_close()


def get(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, response.headers.get_content_type(), response.read()


def test_capture_returns_a_real_jpeg_frame(mock_cam):
    status, content_type, body = get(f"{mock_cam}/capture")
    assert status == 200
    assert content_type == "image/jpeg"
    assert len(body) > 0
    assert body.startswith(b"\xff\xd8")  # JPEG start marker
    assert body.endswith(b"\xff\xd9")    # JPEG end marker


def test_status_reports_mock_device_and_frame_count(mock_cam):
    get(f"{mock_cam}/capture")
    get(f"{mock_cam}/capture")

    status, content_type, body = get(f"{mock_cam}/status")
    assert status == 200
    assert content_type == "application/json"

    data = json.loads(body)
    assert data["device"] == "mock-esp32-cam"
    assert data["mock"] is True           # honestly labelled as a mock
    assert data["frames_served"] >= 2


def test_unknown_path_is_404(mock_cam):
    with pytest.raises(urllib.error.HTTPError) as excinfo:
        get(f"{mock_cam}/definitely-not-an-endpoint")
    assert excinfo.value.code == 404


def test_root_page_says_it_is_a_mock(mock_cam):
    status, _, body = get(f"{mock_cam}/")
    assert status == 200
    assert b"MOCK" in body  # never lets a tester mistake it for hardware
