"""Tests for Part 4 walkable-area + Part 5 inference scheduling.

Fake backends only -- no real segmentation model or weights.
Run: .\\venv\\Scripts\\python.exe -m pytest tests\\test_walkable_scheduler.py -q
"""

import numpy as np
import pytest

from perception import PerceptionConfig, PerceptionPipeline
from perception.contracts import BoundingBoxXYXY
from perception.detector import PerceptionUnavailableError, RawDetection
from perception.scheduler import (
    BoundedFrameQueue,
    InferenceScheduler,
    QueuedFrame,
    SchedulerConfig,
)
from perception.walkable import (
    UnavailableWalkableEstimator,
    analyze_walkability,
    categorize_labels,
    overlap_fraction,
)


def sample_image(width=120, height=80):
    return np.full((height, width, 3), 128, dtype=np.uint8)


def walkable_labels(width=120, height=80):
    """Left half sidewalk, right half road."""
    labels = np.full((height, width), "road", dtype=object)
    labels[:, : width // 2] = "sidewalk"
    return labels


class FakeDetector:
    name = "fake"

    def detect(self, image):
        mask = np.zeros(image.shape[:2], dtype=bool)
        mask[10:30, 20:60] = True  # fully on the sidewalk (left) half
        return [
            RawDetection("car", 0.9, BoundingBoxXYXY(20, 10, 60, 30),
                         class_id=2, mask=mask),
            RawDetection("person", 0.85, BoundingBoxXYXY(70, 20, 95, 70),
                         class_id=0, mask=None),  # bbox on road (right) half
        ]


class FakeWalkable:
    name = "fake-semantic"

    def segment(self, image):
        return walkable_labels(image.shape[1], image.shape[0])


# --- Walkable-area analysis --------------------------------------------------------

def test_analyze_walkability_valid_mask_fractions():
    labels = np.array([["sidewalk"] * 4 + ["road"] * 3 + ["car"] * 2 + ["unknown"]],
                       dtype=object)
    summary, masks = analyze_walkability(labels, (1, 10, 3))
    assert summary.available is True
    assert summary.walkable_fraction == pytest.approx(0.4)
    assert summary.road_fraction == pytest.approx(0.3)
    assert summary.obstacle_fraction == pytest.approx(0.2)
    assert summary.unknown_fraction == pytest.approx(0.1)
    assert summary.reliability == "high"
    assert masks["walkable"].sum() == 4


def test_analyze_walkability_invalid_shape_raises():
    with pytest.raises(ValueError, match="does not match"):
        analyze_walkability(np.full((5, 5), "road", dtype=object), (80, 120, 3))
    with pytest.raises(ValueError):
        categorize_labels(np.array([], dtype=object))


def test_all_unknown_region_is_unreliable_never_safe():
    labels = np.full((10, 10), "unknown", dtype=object)
    summary, masks = analyze_walkability(labels, (10, 10, 3))
    assert summary.walkable_fraction == 0.0
    assert summary.unknown_fraction == 1.0
    assert summary.reliability == "low"


def test_unrecognized_labels_count_as_unknown():
    labels = np.array([["sidewalk", "mystery-label", None, "road"]], dtype=object)
    summary, _ = analyze_walkability(labels, (1, 4, 3))
    assert summary.unknown_fraction == pytest.approx(0.5)
    assert summary.reliability == "low"


def test_overlap_fraction_mask_bbox_and_partial():
    _, masks = analyze_walkability(walkable_labels(), (80, 120, 3))
    walkable = masks["walkable"]
    # Bbox fully on sidewalk half
    assert overlap_fraction(None, (0, 0, 60, 80), walkable) == pytest.approx(1.0)
    # Bbox straddling the boundary: half walkable
    assert overlap_fraction(None, (30, 0, 90, 80), walkable) == pytest.approx(0.5)
    # Bbox fully on road half
    assert overlap_fraction(None, (60, 0, 120, 80), walkable) == pytest.approx(0.0)
    # No region information -> unknown (None), never a guessed fraction
    assert overlap_fraction(None, None, walkable) is None


def test_pipeline_walkable_overlap_per_detection():
    pipe = PerceptionPipeline(detector=FakeDetector(),
                              walkable_estimator=FakeWalkable())
    result = pipe.process(sample_image())
    car, person = result.detections
    assert result.walkability.available is True
    assert result.walkability.walkable_fraction == pytest.approx(0.5)
    assert car.path_overlap_fraction == pytest.approx(1.0)    # obstacle ON path
    assert person.path_overlap_fraction == pytest.approx(0.0)  # on road half


def test_pipeline_walkable_missing_model_degrades_to_unknown():
    pipe = PerceptionPipeline(detector=FakeDetector(),
                              walkable_estimator=UnavailableWalkableEstimator())
    result = pipe.process(sample_image())
    assert result.walkability.available is False
    assert result.walkability.walkable_fraction is None
    assert all(d.path_overlap_fraction is None for d in result.detections)
    assert len(result.detections) == 2  # detection itself unaffected


def test_pipeline_walkable_disabled_by_config():
    config = PerceptionConfig(enable_walkable=False)
    pipe = PerceptionPipeline(config=config, detector=FakeDetector(),
                              walkable_estimator=FakeWalkable())
    result = pipe.process(sample_image())
    assert result.walkability.available is False
    assert all(d.path_overlap_fraction is None for d in result.detections)


def test_pipeline_walkable_invalid_model_output_degrades():
    class BadWalkable:
        def segment(self, image):
            return np.full((3, 3), "sidewalk", dtype=object)  # wrong shape

    pipe = PerceptionPipeline(detector=FakeDetector(), walkable_estimator=BadWalkable())
    result = pipe.process(sample_image())
    assert result.walkability.available is False
    assert len(result.detections) == 2


def test_pipeline_empty_image_rejected_before_walkability():
    pipe = PerceptionPipeline(detector=FakeDetector(), walkable_estimator=FakeWalkable())
    with pytest.raises(ValueError):
        pipe.process(np.array([], dtype=np.uint8))


# --- Inference scheduling ------------------------------------------------------------

def test_scheduler_intervals_gate_models():
    sched = InferenceScheduler(SchedulerConfig(
        detection_interval_frames=3,
        segmentation_interval_frames=10,
        depth_interval_frames=10,
    ))
    assert sched.should_run_detection(0) is True
    assert sched.should_run_detection(1) is False
    assert sched.should_run_detection(3) is True
    assert sched.should_run_segmentation(5) is False
    assert sched.should_run_segmentation(10) is True
    assert sched.should_run_depth(10) is True
    assert sched.should_run_depth(5) is False


def test_scheduler_on_demand_overrides_intervals():
    sched = InferenceScheduler(SchedulerConfig(
        segmentation_interval_frames=100, depth_interval_frames=100))
    assert sched.should_run_segmentation(7, path_needed=True) is True
    assert sched.should_run_depth(7, has_relevant_objects=True) is True
    assert sched.should_run_depth(7, high_uncertainty=True) is True
    assert sched.should_run_depth(7) is False


def test_scheduler_disabled_models_never_run():
    sched = InferenceScheduler(SchedulerConfig(
        detection_enabled=False, segmentation_enabled=False, depth_enabled=False))
    decision = sched.decide(0, path_needed=True, has_relevant_objects=True)
    assert decision.run_detection is False
    assert decision.run_segmentation is False
    assert decision.run_depth is False
    assert sched.should_run_depth(0, has_relevant_objects=True) is False


def test_scheduler_ocr_only_on_user_request_and_never_gates_detection():
    sched = InferenceScheduler(SchedulerConfig(detection_interval_frames=2))
    assert sched.should_run_ocr(user_requested=False) is False
    assert sched.should_run_ocr(user_requested=True) is True
    # OCR requested must not change the detection decision either way.
    assert sched.decide(0).run_detection is True
    assert sched.decide(0, ocr_requested=True).run_detection is True
    assert sched.decide(1, ocr_requested=True).run_detection is False
    disabled = InferenceScheduler(SchedulerConfig(ocr_enabled=False))
    assert disabled.should_run_ocr(user_requested=True) is False


def test_scheduler_optional_failures_do_not_block_pipeline_detection():
    from perception.depth import UnavailableDepthEstimator

    pipe = PerceptionPipeline(
        detector=FakeDetector(),
        depth_estimator=UnavailableDepthEstimator(),
        walkable_estimator=UnavailableWalkableEstimator(),
        scheduler=InferenceScheduler(),
    )
    result = pipe.process(sample_image(), frame_index=0)
    assert [d.class_name for d in result.detections] == ["car", "person"]


def test_pipeline_scheduler_skips_detection_and_reuses_last_result():
    sched = InferenceScheduler(SchedulerConfig(detection_interval_frames=3))
    pipe = PerceptionPipeline(detector=FakeDetector(), scheduler=sched)
    first = pipe.process(sample_image(), frame_index=0)
    reused = pipe.process(sample_image(), frame_index=1)
    assert reused is first
    third = pipe.process(sample_image(), frame_index=3)
    assert third is not first
    stats = sched.latency_stats()
    assert stats["detection"]["count"] == 2.0  # frames 0 and 3 only
    assert stats["pipeline"]["count"] == 2.0


def test_scheduler_latency_stats():
    sched = InferenceScheduler()
    sched.record_latency("detection", 10.0)
    sched.record_latency("detection", 30.0)
    stats = sched.latency_stats()["detection"]
    assert stats["count"] == 2.0
    assert stats["avg_ms"] == pytest.approx(20.0)
    assert stats["max_ms"] == 30.0
    assert stats["last_ms"] == 30.0


# --- Bounded frame queue -------------------------------------------------------------

def test_queue_is_bounded_and_drops_oldest():
    queue = BoundedFrameQueue(maxsize=3, max_frame_age=15)
    for index in range(5):
        queue.push(QueuedFrame(frame_index=index, payload=index))
    assert len(queue) == 3
    assert queue.dropped_oldest_count == 2
    assert queue.latest().frame_index == 4
    assert queue.pop().frame_index == 2


def test_queue_drops_stale_frames():
    queue = BoundedFrameQueue(maxsize=10, max_frame_age=15)
    for index in (0, 50, 99):
        queue.push(QueuedFrame(frame_index=index))
    dropped = queue.drop_stale(current_frame_index=100)
    assert [f.frame_index for f in dropped] == [0, 50]
    assert queue.dropped_stale_count == 2
    assert len(queue) == 1  # frame 99 (age 1) survives


def test_queue_rejects_nonpositive_size():
    with pytest.raises(ValueError):
        BoundedFrameQueue(maxsize=0)


# --- Stage 2B: model-independent walkability architecture ---------------------------

class FakeWalkableAllRoad:
    name = "fake-all-road"

    def segment(self, image):
        return np.full(image.shape[:2], "road", dtype=object)


def test_factory_creates_registered_segformer_adapter():
    from perception.walkable import HuggingFaceWalkableEstimator, create_walkable_estimator

    est = create_walkable_estimator("segformer_b0_ade20k")
    assert isinstance(est, HuggingFaceWalkableEstimator)
    assert est._model_id == "nvidia/segformer-b0-finetuned-ade-512-512"
    assert est.name == "segformer_b0_ade20k"
    # Default (no name) is the planned research-prototype adapter.
    assert isinstance(create_walkable_estimator(), HuggingFaceWalkableEstimator)


def test_factory_unavailable_and_model_id_override():
    from perception.walkable import create_walkable_estimator

    est = create_walkable_estimator("unavailable")
    assert isinstance(est, UnavailableWalkableEstimator)
    custom = create_walkable_estimator("segformer_b0_ade20k", model_id="local/ckpt")
    assert custom._model_id == "local/ckpt"


def test_factory_unknown_model_name_raises_and_lists_options():
    from perception.walkable import create_walkable_estimator

    with pytest.raises(ValueError, match="unknown walkability model"):
        create_walkable_estimator("segformer_b9_that_does_not_exist")


def test_switching_mock_estimators_same_contract_different_result():
    # Identical output contract (WalkabilitySummary + overlap floats),
    # different underlying estimator -- swapped purely by injection/
    # configuration, no pipeline or backend change.
    pipe_a = PerceptionPipeline(detector=FakeDetector(), walkable_estimator=FakeWalkable())
    pipe_b = PerceptionPipeline(detector=FakeDetector(),
                                walkable_estimator=FakeWalkableAllRoad())
    result_a = pipe_a.process(sample_image())
    result_b = pipe_b.process(sample_image())
    assert result_a.walkability.walkable_fraction == pytest.approx(0.5)
    assert result_b.walkability.walkable_fraction == 0.0
    assert result_b.walkability.road_fraction == pytest.approx(1.0)
    assert [d.class_name for d in result_a.detections] == \
           [d.class_name for d in result_b.detections]
    assert result_a.detections[0].path_overlap_fraction == pytest.approx(1.0)
    assert result_b.detections[0].path_overlap_fraction == 0.0


def test_config_selects_unavailable_walkability_without_injection():
    config = PerceptionConfig(walkable_model="unavailable")
    pipe = PerceptionPipeline(config=config, detector=FakeDetector())
    result = pipe.process(sample_image())
    assert result.walkability.available is False
    assert len(result.detections) == 2


def test_config_invalid_walkable_model_rejected_at_construction():
    with pytest.raises(ValueError, match="unknown walkability model"):
        PerceptionPipeline(
            config=PerceptionConfig(walkable_model="bogus-model"),
            detector=FakeDetector(),
        )


def test_config_model_id_override_reaches_adapter():
    config = PerceptionConfig(walkable_model="segformer_b0_ade20k",
                              semantic_model_id="local/my-ckpt")
    pipe = PerceptionPipeline(config=config, detector=FakeDetector())
    assert pipe._walkable._model_id == "local/my-ckpt"


def test_hf_adapter_missing_transformers_is_unavailable_not_crash(monkeypatch):
    import sys

    from perception.walkable import HuggingFaceWalkableEstimator

    monkeypatch.setitem(sys.modules, "transformers", None)
    est = HuggingFaceWalkableEstimator()
    with pytest.raises(PerceptionUnavailableError, match="transformers"):
        est.segment(sample_image())


def test_earth_label_counts_as_walkable_ground():
    labels = np.array([["earth", "earth", "road", "unknown"]], dtype=object)
    summary, _ = analyze_walkability(labels, (1, 4, 3))
    assert summary.walkable_fraction == pytest.approx(0.5)


def test_low_confidence_pixels_are_unknown_never_walkable():
    # All labelled sidewalk, but left half confident, right half not.
    labels = np.full((2, 4), "sidewalk", dtype=object)
    confidence = np.array([[0.9, 0.9, 0.1, 0.1], [0.9, 0.9, 0.1, 0.1]])
    summary, masks = analyze_walkability(
        labels, (2, 4, 3), confidence_map=confidence)
    assert summary.walkable_fraction == pytest.approx(0.5)
    assert summary.unknown_fraction == pytest.approx(0.5)
    assert summary.reliability == "low"
    assert masks["walkable"].sum() == 4


def test_all_low_confidence_never_becomes_safe():
    labels = np.full((4, 4), "sidewalk", dtype=object)
    confidence = np.full((4, 4), 0.2)
    summary, masks = analyze_walkability(
        labels, (4, 4, 3), confidence_map=confidence)
    assert summary.walkable_fraction == 0.0
    assert summary.unknown_fraction == 1.0
    assert masks["walkable"].sum() == 0


def test_confidence_map_shape_mismatch_raises():
    with pytest.raises(ValueError, match="confidence map shape"):
        analyze_walkability(
            np.full((2, 2), "sidewalk", dtype=object), (2, 2, 3),
            confidence_map=np.zeros((3, 3)))


class FakeWalkableWithConfidence:
    name = "fake-confident"

    def segment_with_confidence(self, image):
        labels = walkable_labels(image.shape[1], image.shape[0])
        confidence = np.full(image.shape[:2], 0.9)
        confidence[:, 60:] = 0.1  # road half also low-confidence
        return labels, confidence

    def segment(self, image):
        labels, _conf = self.segment_with_confidence(image)
        return labels


def test_pipeline_uses_confidence_aware_estimator():
    pipe = PerceptionPipeline(detector=FakeDetector(),
                              walkable_estimator=FakeWalkableWithConfidence())
    result = pipe.process(sample_image())
    # Left (sidewalk, confident) stays walkable; right becomes unknown.
    # 50% unknown => reliability "low" => overlap is suppressed to
    # unknown (None), never reported from surviving pixels alone.
    assert result.walkability.walkable_fraction == pytest.approx(0.5)
    assert result.walkability.unknown_fraction == pytest.approx(0.5)
    assert result.walkability.reliability == "low"
    assert result.detections[0].path_overlap_fraction is None


# --- Stage 2 hardening: low-reliability walkability must not yield overlap -------

class FakeWalkableMostlyUnknown:
    """40% sidewalk (left), 60% unknown -> low reliability."""
    name = "fake-mostly-unknown"

    def segment(self, image):
        labels = np.full(image.shape[:2], "unknown", dtype=object)
        labels[:, : int(image.shape[1] * 0.4)] = "sidewalk"
        return labels


class FakeWalkableAllUnknown:
    name = "fake-all-unknown"

    def segment(self, image):
        return np.full(image.shape[:2], "unknown", dtype=object)


class FakeWalkableMostlyReliable:
    """80% sidewalk, 20% unknown -> moderate reliability."""
    name = "fake-moderate"

    def segment(self, image):
        labels = np.full(image.shape[:2], "unknown", dtype=object)
        labels[:, : int(image.shape[1] * 0.8)] = "sidewalk"
        return labels


def test_low_reliability_some_walkable_pixels_overlap_is_unknown():
    pipe = PerceptionPipeline(detector=FakeDetector(),
                              walkable_estimator=FakeWalkableMostlyUnknown())
    result = pipe.process(sample_image())
    assert result.walkability.available is True
    assert result.walkability.walkable_fraction == pytest.approx(0.4)
    assert result.walkability.reliability == "low"
    # Car sits on the surviving sidewalk pixels, yet overlap must be
    # unknown -- never a fabricated value in either direction.
    assert result.detections[0].path_overlap_fraction is None


def test_low_reliability_no_walkable_pixels_overlap_is_none_not_zero():
    pipe = PerceptionPipeline(detector=FakeDetector(),
                              walkable_estimator=FakeWalkableAllUnknown())
    result = pipe.process(sample_image())
    assert result.walkability.walkable_fraction == 0.0
    assert result.walkability.reliability == "low"
    for det in result.detections:
        assert det.path_overlap_fraction is None  # explicitly not 0.0


def test_unavailable_walkability_overlap_unknown_propagates_to_backend():
    from fastapi.testclient import TestClient

    from backend.main import app
    from perception import to_member3_frame_payload

    pipe = PerceptionPipeline(detector=FakeDetector(),
                              walkable_estimator=UnavailableWalkableEstimator())
    result = pipe.process(sample_image())
    assert result.walkability.available is False
    assert all(d.path_overlap_fraction is None for d in result.detections)

    payload = to_member3_frame_payload(
        result, frame_id="lowrel-001",
        metric_distances={0: (0.5, "sensor")},
    )
    assert "path_overlap_fraction" not in payload["detections"][0]
    response = TestClient(app).post("/analyze-frame", json=payload)
    assert response.status_code == 200, response.text
    processed = response.json()["processed_detections"][0]
    assert processed["path_status"] == "unknown"  # propagated, not safe/clear


def test_low_reliability_unknown_propagates_to_danger_intelligence():
    from fastapi.testclient import TestClient

    import backend.main as main_module
    from backend.main import app
    from perception import to_member3_frame_payload

    main_module.reset_danger_history()
    pipe = PerceptionPipeline(detector=FakeDetector(),
                              walkable_estimator=FakeWalkableMostlyUnknown())
    result = pipe.process(sample_image())
    payload = to_member3_frame_payload(
        result, frame_id="lowrel-002",
        metric_distances={0: (0.5, "sensor"), 1: (1.0, "sensor")},
    )
    response = TestClient(app).post("/analyze-frame", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    paths = [d["path_status"] for d in body["processed_detections"]]
    assert paths == ["unknown", "unknown"]
    assert body["scene_metadata"]["path_unknown_fraction"] == pytest.approx(1.0)


def test_reliable_and_moderate_walkability_preserve_overlap():
    # High reliability (existing FakeWalkable: 0% unknown) preserved.
    pipe_high = PerceptionPipeline(detector=FakeDetector(),
                                   walkable_estimator=FakeWalkable())
    result_high = pipe_high.process(sample_image())
    assert result_high.walkability.reliability == "high"
    assert result_high.detections[0].path_overlap_fraction == pytest.approx(1.0)

    # Moderate reliability (20% unknown) still reports overlap.
    pipe_mod = PerceptionPipeline(detector=FakeDetector(),
                                  walkable_estimator=FakeWalkableMostlyReliable())
    result_mod = pipe_mod.process(sample_image())
    assert result_mod.walkability.reliability == "moderate"
    assert result_mod.detections[0].path_overlap_fraction == pytest.approx(1.0)


def test_walkability_allows_overlap_policy():
    from perception.contracts import WalkabilitySummary
    from perception.walkable import walkability_allows_overlap

    assert walkability_allows_overlap(
        WalkabilitySummary(available=True, reliability="high")) is True
    assert walkability_allows_overlap(
        WalkabilitySummary(available=True, reliability="moderate")) is True
    assert walkability_allows_overlap(
        WalkabilitySummary(available=True, reliability="low")) is False
    assert walkability_allows_overlap(
        WalkabilitySummary(available=False, reliability="unknown")) is False
