"""Tests for Part 6 advanced danger intelligence.

Path-centric risk, risk trends, predictive hazard analysis, and
scene-complexity metadata -- all additive over the unchanged
Phase 2 HIGH/MEDIUM/LOW/UNKNOWN scoring.

Run: .\\venv\\Scripts\\python.exe -m pytest tests\\test_danger_intelligence.py -q
"""

import numpy as np
import pytest
from fastapi.testclient import TestClient

import backend.main as main_module
from backend.danger_intelligence import (
    Observation,
    assess_prediction,
    classify_path_overlap,
    warning_priority,
)
from backend.main import app
from perception import PerceptionResult, to_member3_frame_payload
from perception.contracts import BoundingBoxXYXY, Detection

client = TestClient(app)


@pytest.fixture(autouse=True)
def _reset_history():
    main_module.reset_danger_history()
    yield
    main_module.reset_danger_history()


def det(name="car", confidence=0.9, distance_m=0.5, **extra):
    payload = {"object_name": name, "confidence": confidence,
               "distance_m": distance_m}
    payload.update(extra)
    return payload


def frame(detections, frame_id="di-1", timestamp=None):
    body = {"frame_id": frame_id, "detections": detections}
    if timestamp is not None:
        body["timestamp"] = timestamp
    return client.post("/analyze-frame", json=body)


# --- Path-centric risk ---------------------------------------------------------------

def test_object_outside_path():
    response = frame([det(name="chair", distance_m=6.0, distance_source="sensor",
                          path_overlap_fraction=0.0)])
    d = response.json()["processed_detections"][0]
    assert d["risk_level"] == "LOW"
    assert d["path_status"] == "outside_path"
    assert d["warning_priority"] == 3
    assert d["uncertainty"] is False


def test_object_partially_obstructing_path():
    response = frame([det(name="person", distance_m=0.5, distance_source="sensor",
                          path_overlap_fraction=0.3)])
    d = response.json()["processed_detections"][0]
    assert d["risk_level"] == "HIGH"
    assert d["path_status"] == "partial"
    assert d["warning_priority"] == 1


def test_object_blocking_path_promotes_priority():
    # MEDIUM risk (car at 4 m, vehicle upgrade) blocking the path -> priority 1.
    response = frame([det(name="car", distance_m=4.0, distance_source="estimated",
                          path_overlap_fraction=0.8)])
    d = response.json()["processed_detections"][0]
    assert d["risk_level"] == "MEDIUM"
    assert d["path_status"] == "blocking"
    assert d["warning_priority"] == 1


def test_unknown_walkability_is_unknown_not_assumed_safe():
    response = frame([det(name="person", distance_m=0.5, distance_source="sensor")])
    d = response.json()["processed_detections"][0]
    assert d["path_status"] == "unknown"
    assert d["path_overlap_fraction"] is None
    assert d["risk_level"] == "HIGH"  # risk itself unaffected by missing path data


def test_blocking_unknown_risk_gets_uncertainty_and_priority2():
    response = frame([det(name="car", distance_m=None,
                          path_overlap_fraction=0.9)])
    d = response.json()["processed_detections"][0]
    assert d["risk_level"] == "UNKNOWN"
    assert d["uncertainty"] is True
    assert d["warning_priority"] == 2


def test_classify_and_priority_helpers():
    assert classify_path_overlap(None) == "unknown"
    assert classify_path_overlap(1.5) == "unknown"  # invalid defensive case
    assert classify_path_overlap(0.1) == "outside_path"
    assert classify_path_overlap(0.25) == "partial"
    assert classify_path_overlap(0.5) == "blocking"
    assert warning_priority("LOW", "blocking") == 2
    assert warning_priority("LOW", "outside_path") == 3
    assert warning_priority("UNKNOWN", "outside_path") == 4


# --- Trends ----------------------------------------------------------------------------

def test_trend_new_persistent_increasing_disappeared():
    r1 = frame([det(distance_m=5.0, distance_source="estimated", tracking_id=1,
                    timestamp=10.0)], frame_id="t1", timestamp=10.0)
    assert r1.json()["risk_trend"]["trends"] == {"1": "new"}

    r2 = frame([det(distance_m=5.0, distance_source="estimated", tracking_id=1,
                    timestamp=11.0)], frame_id="t2", timestamp=11.0)
    assert r2.json()["risk_trend"]["trends"] == {"1": "persistent"}  # still MEDIUM

    r3 = frame([det(distance_m=0.8, distance_source="estimated", tracking_id=1,
                    timestamp=12.0)], frame_id="t3", timestamp=12.0)
    assert r3.json()["risk_trend"]["trends"] == {"1": "increasing"}  # MEDIUM -> HIGH

    r4 = frame([det(name="person", distance_m=3.0, distance_source="sensor",
                    tracking_id=2, timestamp=13.0)],
               frame_id="t4", timestamp=13.0)
    trend4 = r4.json()["risk_trend"]
    assert trend4["trends"] == {"2": "new"}
    assert trend4["disappeared"] == [1]


def test_trend_decreasing_and_stale_observation():
    frame([det(name="chair", distance_m=0.5, distance_source="sensor",
               tracking_id=5, timestamp=10.0)], frame_id="d1", timestamp=10.0)
    r = frame([det(name="chair", distance_m=6.0, distance_source="sensor",
                   tracking_id=5, timestamp=11.0)], frame_id="d2", timestamp=11.0)
    assert r.json()["risk_trend"]["trends"] == {"5": "decreasing"}  # HIGH -> LOW

    stale = frame([det(name="car", distance_m=0.5, distance_source="sensor",
                       tracking_id=9, timestamp=80.0)],
                  frame_id="d3", timestamp=100.0)
    trend = stale.json()["risk_trend"]
    assert trend["stale_observations"] == [9]
    assert stale.json()["processed_detections"][0]["is_stale"] is True


def test_missing_tracking_ids_are_untracked_not_trended():
    response = frame([
        det(distance_m=0.5, distance_source="sensor"),
        det(name="person", distance_m=0.5, distance_source="sensor"),
    ])
    body = response.json()
    assert body["risk_trend"]["trends"] == {}
    assert body["risk_trend"]["untracked_count"] == 2
    assert body["scene_metadata"]["untracked_count"] == 2
    assert body["predictions"] == {}


# --- Predictive hazard analysis --------------------------------------------------------

def _obs(tid=1, distance=4.0, source="sensor", ts=10.0, level="MEDIUM"):
    return Observation(tracking_id=tid, risk_level=level, distance_m=distance,
                       distance_source=source, timestamp=ts)


def test_prediction_approaching_sensor_velocity_and_ttc():
    pred = assess_prediction(_obs(distance=4.0, ts=10.0),
                             _obs(distance=2.0, ts=12.0))
    assert pred.status == "approaching"
    assert pred.velocity_mps == pytest.approx(-1.0)
    assert pred.time_to_collision_s == pytest.approx(2.0)
    assert pred.reliability == "sensor"


def test_prediction_estimated_reliability_labelled():
    pred = assess_prediction(_obs(distance=4.0, source="estimated", ts=10.0),
                             _obs(distance=3.0, source="estimated", ts=11.0))
    assert pred.status == "approaching"
    assert pred.reliability == "estimated"
    assert pred.velocity_mps == pytest.approx(-1.0)


@pytest.mark.parametrize("prev,curr,why", [
    (None, _obs(), "no history"),
    (_obs(ts=None), _obs(ts=11.0), "missing prev timestamp"),
    (_obs(ts=10.0), _obs(ts=10.0), "zero dt"),
    (_obs(ts=10.0), _obs(ts=9.0), "backwards time"),
    (_obs(ts=10.0), _obs(ts=30.0), "dt beyond plausibility limit"),
    (_obs(distance=None), _obs(distance=2.0, ts=11.0), "missing prev distance"),
    (_obs(distance=4.0), _obs(distance=None, ts=11.0), "missing curr distance"),
    (_obs(source="unknown"), _obs(source="sensor", ts=11.0), "unknown source"),
    (_obs(source=None), _obs(source="sensor", ts=11.0), "unspecified source"),
])
def test_prediction_insufficient_data_is_unknown(prev, curr, why):
    pred = assess_prediction(prev, curr)
    assert pred.status == "unknown", why
    assert pred.velocity_mps is None
    assert pred.time_to_collision_s is None
    assert pred.reliability == "insufficient"


def test_prediction_flows_through_api():
    frame([det(distance_m=4.0, distance_source="sensor", tracking_id=3,
               timestamp=10.0)], frame_id="p1", timestamp=10.0)
    r2 = frame([det(distance_m=2.0, distance_source="sensor", tracking_id=3,
                    timestamp=12.0)], frame_id="p2", timestamp=12.0)
    pred = r2.json()["predictions"]["3"]
    assert pred["status"] == "approaching"
    assert pred["velocity_mps"] == pytest.approx(-1.0)
    assert pred["time_to_collision_s"] == pytest.approx(2.0)
    assert pred["reliability"] == "sensor"


# --- Scene metadata ----------------------------------------------------------------------

def test_scene_metadata_counts():
    response = frame([
        det(name="person", confidence=0.9, distance_m=0.5,
            distance_source="sensor", tracking_id=1, path_overlap_fraction=0.9),
        det(name="car", confidence=0.7, distance_m=None, tracking_id=2),
        det(name="chair", confidence=0.8, distance_m=6.0,
            distance_source="sensor"),
    ], frame_id="meta-1", timestamp=20.0)
    # perception_processing_ms supplied by producer (Member 1 adapter does this)
    meta = response.json()["scene_metadata"]
    assert meta["object_count"] == 3
    assert meta["path_obstruction_count"] == 1       # blocking person only
    assert meta["unknown_risk_count"] == 1           # car, missing distance
    assert meta["untracked_count"] == 1              # chair has no tracking_id
    assert meta["average_confidence"] == pytest.approx((0.9 + 0.7 + 0.8) / 3)
    assert meta["path_unknown_fraction"] == pytest.approx(2 / 3)
    assert meta["perception_processing_ms"] is None  # not supplied here


def test_scene_metadata_echoes_perception_processing_time():
    response = client.post("/analyze-frame", json={
        "frame_id": "meta-2", "perception_processing_ms": 42.5,
        "detections": [det(distance_m=1.0, distance_source="sensor")],
    })
    assert response.json()["scene_metadata"]["perception_processing_ms"] == 42.5


# --- Stage 2 hardening: backend reliability gate (defence in depth) ------------------
# Even if a producer supplies path_overlap_fraction computed from
# unreliable segmentation, low/unavailable reliability must discard
# it to unknown -- never blocking/outside-path claims from bad data.

def test_low_reliability_discards_supplied_overlap_at_backend():
    response = client.post("/analyze-frame", json={
        "frame_id": "gate-low-1",
        "walkability_reliability": "low",
        "detections": [det(name="car", distance_m=4.0,
                           distance_source="estimated",
                           path_overlap_fraction=0.9)],
    })
    assert response.status_code == 200, response.text
    d = response.json()["processed_detections"][0]
    assert d["risk_level"] == "MEDIUM"          # risk itself unchanged
    assert d["path_overlap_fraction"] is None   # discarded, not trusted
    assert d["path_status"] == "unknown"
    assert d["warning_priority"] == 2           # MEDIUM base, no promotion


def test_unavailable_reliability_overlap_zero_not_outside_path():
    response = client.post("/analyze-frame", json={
        "frame_id": "gate-unavail-1",
        "walkability_reliability": "unavailable",
        "detections": [det(name="chair", distance_m=6.0,
                           distance_source="sensor",
                           path_overlap_fraction=0.0)],
    })
    d = response.json()["processed_detections"][0]
    assert d["path_overlap_fraction"] is None   # never fabricated 0.0 claim
    assert d["path_status"] == "unknown"        # NOT "outside_path"


def test_adequate_reliability_preserves_overlap():
    for reliability in ("high", "moderate"):
        response = client.post("/analyze-frame", json={
            "frame_id": f"gate-ok-{reliability}",
            "walkability_reliability": reliability,
            "detections": [det(name="car", distance_m=4.0,
                               distance_source="estimated",
                               path_overlap_fraction=0.8)],
        })
        d = response.json()["processed_detections"][0]
        assert d["path_overlap_fraction"] == pytest.approx(0.8)
        assert d["path_status"] == "blocking"


def test_legacy_payload_without_reliability_preserves_overlap_behaviour():
    response = frame([det(name="car", distance_m=4.0,
                          distance_source="estimated",
                          path_overlap_fraction=0.8)])
    d = response.json()["processed_detections"][0]
    assert d["path_status"] == "blocking"  # pre-hardening behaviour kept


def test_invalid_walkability_reliability_is_422():
    response = client.post("/analyze-frame", json={
        "frame_id": "gate-bad-1",
        "walkability_reliability": "trust-me",
        "detections": [],
    })
    assert response.status_code == 422


def test_adapter_emits_walkability_reliability():
    from perception.contracts import WalkabilitySummary

    reliable = PerceptionResult(
        detections=[Detection(class_name="car", confidence=0.9,
                              bbox=BoundingBoxXYXY(0, 0, 10, 10),
                              path_overlap_fraction=0.5)],
        image_width=120, image_height=80, backend="fake",
        walkability=WalkabilitySummary(available=True, reliability="high"),
    )
    payload = to_member3_frame_payload(reliable, frame_id="ad-rel-1")
    assert payload["walkability_reliability"] == "high"
    assert payload["detections"][0]["path_overlap_fraction"] == pytest.approx(0.5)

    unavailable = PerceptionResult(
        detections=[Detection(class_name="car", confidence=0.9,
                              bbox=BoundingBoxXYXY(0, 0, 10, 10))],
        image_width=120, image_height=80, backend="fake",
    )
    payload2 = to_member3_frame_payload(unavailable, frame_id="ad-rel-2")
    assert payload2["walkability_reliability"] == "unavailable"
    assert "path_overlap_fraction" not in payload2["detections"][0]


# --- Integration: perception result -> adapter -> backend path intelligence ---------

def test_perception_to_backend_path_intelligence_flow():
    from perception.contracts import WalkabilitySummary

    result = PerceptionResult(
        detections=[
            Detection(class_name="car", confidence=0.9,
                      bbox=BoundingBoxXYXY(10, 10, 60, 40),
                      path_overlap_fraction=0.9),
        ],
        image_width=120, image_height=80, backend="fake",
        # Consistent fixture: overlap only exists when walkability
        # was available+reliable (pipeline gate); mirror that here.
        walkability=WalkabilitySummary(available=True, reliability="high",
                                       walkable_fraction=0.4),
        inference_ms=12.5,
    )
    payload = to_member3_frame_payload(
        result, frame_id="perc-di-1", timestamp=30.0,
        tracking_ids=[21], metric_distances={0: (4.0, "estimated")},
    )
    assert payload["perception_processing_ms"] == 12.5
    response = client.post("/analyze-frame", json=payload)
    assert response.status_code == 200, response.text
    d = response.json()["processed_detections"][0]
    assert d["path_status"] == "blocking"
    assert d["path_overlap_fraction"] == pytest.approx(0.9)
    assert response.json()["scene_metadata"]["perception_processing_ms"] == 12.5
