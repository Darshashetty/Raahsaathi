# Member 4 Integration: Safety Alerting and Adaptive Delivery

This document describes the Android-side contracts and behavior implemented for
Member 4. Member 4 consumes outputs from Members 1–3; it does not run object
detection, tracking, distance estimation, a backend risk engine, or any network
request. There are no invented endpoints and no fake safety data in these paths.

## Data flow

```text
Member 1 detections ──┐
Member 2 tracks ──────┤
Member 3 risks ───────┼──> SafetyFrame ──> AppViewModel.processSafetyFrame(...)
Environment signals ──┘                         │
                                                v
                                  AlertCoordinator.evaluateFrame(...)
                                   ├─ SceneComplexityEstimator
                                   ├─ AlertBurdenEstimator
                                   ├─ AdaptiveAlertPolicy
                                   └─ prioritisation / duplicate suppression
                                                │
                                                v
                         AlertPlan + alertEvents (delivered alerts only)
                                                │
                                                v
                       RaahSaathiNavHost -> AlertDeliveryController
                       (ToneGenerator, vibration, TextToSpeech)
```

`SafetyFrameGateway` is an optional adapter helper for polling the Member 1–3
interfaces and building a `SafetyFrame`. It performs no I/O beyond calling the
supplied interface methods.

## Input contracts

Defined in
`app/src/main/java/com/raahsaathi/app/domain/contracts/SafetyContracts.kt`.

| Type | Fields | Expected meaning |
| --- | --- | --- |
| `DetectionResult` | `detectionId?`, `objectClass`, `confidence` | Member 1 detections. `confidence` is clamped to `0..1`. Detections with blank class or confidence below `0.25` are ignored by scene-complexity estimation. |
| `TrackResult` | `trackId`, `objectClass`, `direction`, `proximity`, `movement`, `distanceMeters?` | Member 2 tracked objects. `trackId` should be stable and unique. Direction defaults to `UNKNOWN`, proximity to `UNKNOWN`, movement to `UNKNOWN`. |
| `RiskResult` | `trackId`, `riskClassification`, `dangerScore?`, `objectClass?` | Member 3 risk output. `dangerScore` is expected in `0..100` when present; non-finite values are ignored. `objectClass` is optional fallback metadata. |
| `EnvironmentSignals` | `ambientNoise`, `motionHesitation` | Optional normalized `0..1` context signals. Values outside the range are clamped. Defaults are `0.0`. |
| `SafetyFrame` | `detections`, `tracks`, `risks`, `environment` | One snapshot passed to `AppViewModel.processSafetyFrame(frame)` or the overload with individual lists. All collections default to empty. |

Interfaces:

```kotlin
interface DetectionInput { suspend fun latestDetections(): List<DetectionResult> }
interface TrackingInput { suspend fun latestTracks(): List<TrackResult> }
interface RiskInput { suspend fun latestRisks(): List<RiskResult> }
interface EnvironmentInput { suspend fun latestEnvironment(): EnvironmentSignals }
```

Example adapter wiring (implementations come from Members 1–3):

```kotlin
val gateway = SafetyFrameGateway(
    detectionInput = memberOneDetections,
    trackingInput = memberTwoTracks,
    riskInput = memberThreeRisks,
    environmentInput = optionalEnvironmentSource,
)

val frame = gateway.snapshot()
val plan = appViewModel.processSafetyFrame(frame)
```

## Scene complexity

Implemented by `SceneComplexityEstimator`.

- Tracks are authoritative when at least one valid track ID is present. Duplicate
  track IDs are counted once. If there are no valid tracks, valid detections are
  used instead.
- `density = min(1, trackCount / 8)` for tracks, or
  `min(1, sum(confidence) / 8)` for detections.
- `diversity = min(1, distinctClassCount / 4)`.
- `nearPressure` = fraction of unique tracks with `ProximityBand.NEAR` (`0` when
  using detections only).
- `directionSpread = distinctKnownDirections / 3`, ignoring
  `RelativeDirection.UNKNOWN` (`0` when using detections only).
- `score = 0.35 * density + 0.20 * diversity + 0.25 * nearPressure + 0.20 * directionSpread`.
- Levels: `CALM` below `0.34`, `MODERATE` from `0.34` to below `0.67`, `BUSY` at
  `0.67` and above.
- `objectCount` is the count of unique valid tracks, or valid detections when no
  tracks are present. `classCount` is the number of distinct class names.

## Estimated alert burden

Implemented by `AlertBurdenEstimator`. This is an estimate of alert load derived
from available signals; it is **not** a measurement of the user's actual mental
state.

Hazard pressure from Member 3 risks:

- `UNKNOWN` risks are excluded.
- `maxClassificationWeight`: `HIGH = 1.0`, `MEDIUM = 0.55`, `LOW = 0.20`.
- `density = min(1, knownRiskCount / 4)`.
- `scorePressure = max(dangerScore) / 100`, or `maxClassificationWeight` when no
  finite `dangerScore` is present.
- `hazardPressure = 0.50 * maxClassificationWeight + 0.20 * density + 0.30 * scorePressure`.

Alert burden from signals:

```text
score = 0.25 * sceneComplexity
      + 0.20 * ambientNoise
      + 0.15 * motionHesitation
      + 0.20 * recentAlertLoad
      + 0.20 * hazardPressure
```

- Levels: `LOW` below `0.40`, `MODERATE` from `0.40` to below `0.70`, `HIGH` at
  `0.70` and above.
- `recentAlertLoad` is calculated by `AlertCoordinator` from delivered alerts in
  the last 10 seconds. Each delivered alert contributes a linearly decaying weight
  (`remainingWindow / 10000 ms`), and the sum is divided by `4` and clamped to
  `0..1`.

## Alert decisions

Implemented by `AdaptiveAlertPolicy`.

- `LOW` and `UNKNOWN` risk classifications produce no alert candidate.
- `HIGH` risk produces a `CRITICAL` alert:
  - `immediate = true`, `neverSuppress = true`
  - short alarm tone and vibration
  - no speech
  - ignores alert burden and the audio/vibration preferences
- `MEDIUM` risk is routine and adapts to estimated burden:
  - `LOW` burden: full spoken sentence (for example, “Caution: auto on your
    right.”) when audio is enabled.
  - `MODERATE` burden: short spoken phrase (for example, “Auto right”) when audio
    is enabled.
  - `HIGH` burden: short tone when audio is enabled, plus vibration when vibration
    is enabled.
  - If audio is disabled and vibration is enabled, routine alerts fall back to
    vibration. If both are disabled, routine alerts produce no candidate.
- Spoken wording never claims it is safe to cross.

## Prioritisation and duplicate suppression

Implemented by `AlertCoordinator`.

- Risks are grouped by `trackId`. If a track has multiple risk rows, the highest
  classification is used, along with the highest finite danger score and the
  first available object class.
- All `HIGH`/critical candidates are delivered, even if several are present or if
  they repeat inside the duplicate window.
- If any critical candidate exists in a frame, all routine candidates are
  suppressed with `SuppressionReason.LOWER_PRIORITY`.
- Routine candidates are ordered by risk classification, danger score, proximity
  (nearer first), then track ID.
- At most one routine alert is delivered per frame. Duplicate identity is
  `trackId:riskClassification`; repeats within 5 seconds are suppressed with
  `SuppressionReason.DUPLICATE`. A suppressed top routine candidate does not block
  the next unique routine candidate in the same frame.
- `AlertPlan.delivered` contains only alerts that should be delivered.
  `AlertPlan.decisions` also includes suppressed candidates and their reasons.
- `AlertCoordinator.reset()` clears duplicate and delivery history. The navigation
  host resets safety monitoring when leaving `SafetyMonitoring`.

## Android delivery and UI

- `RaahSaathiNavHost` collects `AppViewModel.alertEvents` and passes each delivered
  decision to `AlertDeliveryController` with the selected `AppLanguage`.
- `AlertDeliveryController` lazily creates an alarm-stream `ToneGenerator`,
  vibrates through `VibratorManager`/`Vibrator`, and uses
  `TextToSpeechController` for spoken alerts. If TTS fails to speak a routine
  alert, a short fallback tone is played. Resources are released on disposal.
- `SafetyMonitoringScreen` shows scene complexity and estimated alert burden only
  after an external `SafetyFrame` has been received. Before that it shows a paused
  “not receiving inputs” state so it never implies that live detection is active.
- `AndroidManifest.xml` includes `android.permission.VIBRATE`.
- Audio and vibration settings in the accessible settings screen are honored for
  routine alerts. Critical `HIGH` alerts bypass those settings by design.

## Tests

Member 4 unit tests cover scene complexity, alert burden, adaptive policy,
prioritisation, duplicate suppression, escalation, recency decay, audio/vibration
fallbacks, and `AppViewModel` integration:

```powershell
.\gradlew.bat :app:testDebugUnitTest --offline
.\gradlew.bat :app:assembleDebug --offline
```

Physical TTS, tone, and vibration behavior still requires verification on a
connected Android device; unit tests validate the decision logic and build
integration only.
