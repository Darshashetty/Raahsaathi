# Road Safety Mode — Limitations & Future Work (Phase 9)

## What this is

A *supplementary interpretation layer* over the existing pipeline:
structured detections (from the AI team's model, delivered as JSON)
are risk-assessed by Phase 2, classified into road categories by
`backend/road_safety.py`, and returned with road-specific messages
plus the existing Phase 3 alert instructions — for Android
speech/vibration. It contains **no detection model of its own**;
reusing Phase 2/3/4 avoids duplicate AI implementations.

## Hard safety limitations (state these in the project report)

1. **Never instructs crossing.** No message says "cross now", "you
   can cross", or equivalent. A green-appearing light is reported
   with "camera detection alone does not confirm crossing is safe."
2. **Single frame ≠ signal truth.** Lights change, can be occluded,
   dirty, sun-glared, or facing another direction. Conflicting
   colours (e.g. red + green in one frame) are reported as
   `conflicting` — never resolved to the favourable one.
3. **Distance is only as good as its source.** If the AI pipeline
   sends `distance_m: null`, risk is `UNKNOWN` and messages say
   "unable to assess". Camera-only distance is never exact, and
   confidence is never converted into distance.
4. **Labels are a contract, not a guarantee.** Categories depend on
   the AI team's label names (`traffic light`, `stop sign`,
   `pedestrian crossing`, …). Unlisted labels fall to `other` and
   only get generic `/analyze-frame` alerts.
5. **Prototype thresholds.** Phase 2 bands (1 m/2.5 m etc.) are
   configurable demonstration values, not certified safety limits.
6. **Not a mobility aid substitute.** This prototype does not
   replace a white cane, guide dog, or orientation & mobility
   training, and must be presented that way.

## Uncertainty handling in code

Missing distance / confidence < 0.5 → `UNKNOWN` hazard with
`uncertainty=true` and the Phase 2 reason attached. Unknown signal
colour → announced as unconfirmed. Every traffic-light and crossing
hazard carries an `uncertainty_reason`, and the result-level
`uncertainty_notes` summarise them for Android/reporting.

## Future improvements (outside this phase)

- Multi-frame signal tracking (confirm a colour over several frames
  and track changes) once the AI team supplies track ids + states.
- Direction-of-travel reasoning (which signal faces the user) —
  requires geometry the current JSON does not carry.
- Benchmarking on real road photos/video with the AI team's model;
  tune label sets and message wording with mobility instructors.
- Optional infrastructure inputs (e.g. accessible pedestrian signal
  audio) — only with explicit safety review.
- Trusted-speech UX testing with visually impaired users before
  any wording is treated as final.
