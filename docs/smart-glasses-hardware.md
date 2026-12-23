# RaahSaathi Smart-Glasses Hardware — Compatibility & Integration Guide

**Status: design + pre-hardware testing only.** No ESP32-CAM hardware is
connected to this project at the time of writing, and nothing in this
document should be read as claiming a working hardware stream. The
phone-side client (`Esp32CamCameraSource`), the mock server
(`tools/mock_esp32cam.py`), and this guide define the contract that
real hardware must satisfy when it arrives.

## 1. What fits the existing architecture

```
ESP32-CAM (glasses rig) ──Wi-Fi/LAN, HTTP JPEG snapshots──► Android phone
                                                                │  detection (AI member)
Smartphone CameraX ──────────────────────────────────────────┤
                                                                ▼
                                        POST /analyze-frame (structured JSON only)
                                                                ▼
                                        FastAPI: risk → complexity → alerts → phone TTS/vibration
```

- **Frames never go to the backend.** ESP32→phone carries JPEG frames;
  phone→backend carries small detection JSON (already the Phase 5
  contract). This keeps backend bandwidth tiny and keeps the backend
  identical for both camera modes — no duplicate AI pipeline.
- The common interface is `CameraFrameSource` (`CameraMode.kt`):
  `frames()` + `connectionState`. Phone = `SmartphoneCameraSource`,
  glasses = `Esp32CamCameraSource` behind `GlassesConnectionManager`.

## 2. ESP32-CAM compatibility facts (verify against your exact board)

| Item | Typical ESP32-CAM (AI-Thinker) reality | Implication for RaahSaathi |
|---|---|---|
| SoC + camera | ESP32-S + OV2640 (2 MP) | JPEG capture in hardware; fine for QVGA/VGA prototype frames |
| PSRAM | **Needed for SVGA and above**; non-PSRAM boards are unreliable at high resolutions | Stay at QVGA (320×240) or VGA (640×480) for the prototype |
| Wi-Fi | 2.4 GHz 802.11 b/g/n, station (STA) or access-point (AP) modes | Same-LAN operation only; no internet needed |
| Firmware endpoints | The common Arduino `CameraWebServer` example serves `GET /capture` (single JPEG), `GET /stream` (MJPEG), `GET /status` (JSON) | Our client polls `/capture` by default; path is configurable (`snapshotPath`) because other firmware uses e.g. `/jpg` |
| Power | Camera + Wi-Fi bursts cause brown-outs on weak supplies | Use a **5 V / 2 A** capable supply for bring-up (see §4) |

Board revisions and clones vary — always confirm the pinout, PSRAM
presence, and example firmware for the exact module in hand. This
project targets the *interface* (HTTP JPEG snapshot), not one vendor.

## 3. Frame-transfer method (chosen, with reasons)

**Chosen for the prototype: HTTP snapshot polling over trusted LAN.**
Each poll = one JPEG the phone requests; the ESP32 does no pushing.

| Option | Bandwidth | Latency | Complexity | Verdict |
|---|---|---|---|---|
| Snapshot polling (~1 fps) | Lowest; one JPEG per poll | Up to ~1 poll interval + capture time | Simple, robust, easy to debug with a browser/curl | **Prototype choice** |
| MJPEG stream (`/stream`) | Higher; continuous frames | Lower, smoother | Multipart parsing on phone; more heat/power | Later upgrade behind the same interface |
| WebRTC/RTSP | Efficient | Low | ESP32-CAM firmware support is poor/absent | Not for ESP32-CAM |

**Rules:** frames stay on the home/lab LAN (WPA2-protected Wi-Fi);
never port-forward or expose the device; the phone never forwards raw
frames to the backend. Plain HTTP is acceptable only under that LAN
threat model for a prototype — a shared-token header is listed as
future hardening if the firmware supports custom headers.

## 4. Bandwidth, latency, battery, heat (rough planning estimates)

*These are order-of-magnitude estimates to size the design — measure
with your real board before quoting any number in a report.*

| Frame setting | Approx JPEG size | @1 fps ≈ | Notes |
|---|---|---|---|
| QVGA 320×240 | ~8–25 KB | ~0.1–0.2 Mbit/s | Prototype default; detection still usable |
| VGA 640×480 | ~30–70 KB | ~0.3–0.6 Mbit/s | Better detection; needs PSRAM board |
| VGA @3 fps | same/frame | ~1–2 Mbit/s | More heat/power, little gain for alerts |

- **Latency:** snapshot polling adds up to one poll interval (~1 s)
  before a new frame even exists. Acceptable for prototype alerts;
  do not present the system as real-time safety equipment.
- **Battery:** an ESP32-CAM with Wi-Fi active draws hundreds of mA
  (spiky). A small battery worn on glasses will run down fast and
  sags under transmit bursts. Prototype suggestion: bench supply or
  a larger external pack; measure runtime, don't guess it.
- **Heat:** SoC + voltage regulator get hot in an enclosure.
  Provide airflow/a heatsink, avoid sealed wearables at this stage,
  and duty-cycle via the poll interval. **This is a bench-rig
  prototype, not a safe-to-wear product.**

## 5. Bring-up checklist (when hardware arrives)

1. Flash the `CameraWebServer` example (or your firmware); select
   AI-Thinker board; confirm PSRAM detected in the serial log.
2. Set **framesize QVGA** and JPEG quality ~12–15 (Arduino scale).
3. Power from a proper 5 V/2 A supply. Symptom of a weak supply:
   brown-out resets / `Brownout detector was triggered` in serial log.
4. Connect as Wi-Fi station; give it a **static IP or DHCP
   reservation** so the app config stays valid across reboots.
5. From the phone browser on the same Wi-Fi, open
   `http://<esp32-ip>/` (see live view), `/capture` (one JPEG),
   `/status` (JSON). All three must work before touching the app.
6. In the app: Smart Glasses mode, set host/port/path
   (e.g. `192.168.1.50`, `80`, `/capture`) and watch status:
   `Connecting → Connected: <ip>`.
7. Power the ESP32 off: status must degrade to `Reconnecting (n…)`
   with no crash and no alerts. Power it back on: it reconnects.
8. Switch Smartphone ↔ Smart Glasses repeatedly; only one source
   runs at a time and its status label follows the active mode.
9. Pre-hardware rehearsal (available today): run
   `tools/mock_esp32cam.py` on a PC and point the app at it —
   same contract, honestly labelled mock. Python contract tests:
   `tests/test_mock_esp32cam.py`.

## 6. Troubleshooting quick table

| Symptom | Likely cause | Fix |
|---|---|---|
| Reconnecting from attempt 1, never connects | Wrong IP/subnet, or phone on different Wi-Fi/VLAN | Same LAN; ping from phone browser via `/status` |
| Connects, then drops repeatedly | Weak 5 V supply (brown-out) | 5 V/2 A supply, short thick cable |
| `/capture` 404 | Firmware uses a different path | Set `snapshotPath` to your firmware's route (e.g. `/jpg`) |
| Blank/garbled frames at VGA | No PSRAM / framesize too large | Drop to QVGA; use PSRAM board for VGA |
| Laggy, seconds behind | Poll interval + retry backoff stacking | Lower poll interval; check Wi-Fi signal at the rig |

## 7. Open decisions for the hardware owner

- Exact board + firmware fork to standardise on (record it here).
- Station vs AP networking for the demo venue Wi-Fi.
- Snapshot polling vs MJPEG once detection latency is measured.
- Battery pack sizing and enclosure/thermal design for any
  head-worn rig — requires measurement and safety review.
