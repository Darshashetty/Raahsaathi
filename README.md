# RaahSaathi

RaahSaathi is an Android application foundation for an AI-powered smart glasses
assistance system. It is built with Kotlin, Jetpack Compose, Material 3, and
Navigation Compose.

## Build

Open this repository in Android Studio and sync the Gradle project, or run:

```powershell
.\gradlew.bat :app:assembleDebug
.\gradlew.bat :app:testDebugUnitTest
```

The UI includes welcome and mode selection, login/create-account preview forms,
accessible and companion navigation, voice-assistant states, language and alert
preferences, emergency-contact entry, and disconnected/empty states. Language
choices include English, Hindi, Kannada, and Marathi. Android speech recognition
and TextToSpeech are used for voice interactions. Account forms are presentation
only; entered data is not sent or saved. Demo-only glasses and hazard previews
are clearly identified as simulated.

Camera OCR, object detection, Bluetooth glasses control, location collection
or sharing, caregiver authentication, backend calls, and automatic SOS
notifications are not integrated. The SOS flow only opens the phone dialer for
the user to place a call.

## Member 2 object tracking

`member2_tracking/` implements Member 2's Python tracking layer: YOLO detection
adapters, ByteTrack tracking with stable IDs, multi-object tracking, direction
(LEFT/CENTER/RIGHT), movement (APPROACHING/MOVING_AWAY/STATIONARY/UNKNOWN),
optional calibrated distance estimation, proximity bands, JSONL/video pipeline,
and interfaces for Member 3 and Member 4. Distance is `UNKNOWN` unless camera
calibration and class height priors are supplied; calibrated values are clearly
labelled estimates.

```powershell
python -m pip install -r member2_tracking/requirements.txt
python -m pytest member2_tracking/tests -q
```

See [docs/member2-integration.md](docs/member2-integration.md) for models,
YOLO/video integration, Member 3/4 payloads, test results and limitations.

## Member 4 safety integration

Member 4 adds the Android-side safety alerting layer: scene-complexity
estimation, estimated alert burden, adaptive speech/vibration policy, alert
prioritisation, duplicate suppression, and critical-alert delivery. It consumes
Member 1–3 data through Kotlin contracts and does not call invented endpoints or
generate fake detections. See
[docs/member4-integration.md](docs/member4-integration.md) for input contracts,
scoring details, and integration guidance.

Safety monitoring stays in an honest “not receiving inputs” state until a
Member 1/2/3 adapter supplies frames. `HIGH`-risk alerts are always delivered
immediately. Alert burden is an estimate of alert load, not a measurement of the
user's mental state. Tone, vibration, and TextToSpeech delivery use Android APIs;
physical delivery should be verified on a connected device.
