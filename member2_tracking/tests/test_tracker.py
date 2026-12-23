from __future__ import annotations

import pytest

from member2_tracking.geometry import CameraCalibration, ProximityThresholds
from member2_tracking.models import (
    BoundingBox,
    Detection,
    Direction,
    FrameDetections,
    Movement,
    Proximity,
    Track,
)
from member2_tracking.pipeline import process_detection_sequence
from member2_tracking.tracker import ObjectTracker, TrackerConfig


def _detection(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    object_class: str = "person",
    confidence: float = 0.9,
) -> Detection:
    return Detection(
        bbox=BoundingBox(x1, y1, x2, y2),
        confidence=confidence,
        object_class=object_class,
    )


def _frame(
    detections: tuple[Detection, ...],
    frame_width: int = 640,
    frame_height: int = 360,
    timestamp_s: float | None = None,
) -> FrameDetections:
    return FrameDetections(
        detections=detections,
        frame_width=frame_width,
        frame_height=frame_height,
        timestamp_s=timestamp_s,
    )


def test_multiple_objects_keep_consistent_ids_and_directions() -> None:
    frames = []
    for frame_index in range(4):
        frames.append(
            _frame(
                (
                    _detection(0 + frame_index, 100, 40 + frame_index, 200, "left_object"),
                    _detection(280 + frame_index, 100, 320 + frame_index, 200, "center_object"),
                    _detection(560 + frame_index, 100, 600 + frame_index, 200, "right_object"),
                ),
                frame_width=600,
                frame_height=400,
                timestamp_s=frame_index / 30,
            ),
        )

    results = process_detection_sequence(frames, ObjectTracker())

    assert [len(result.tracks) for result in results] == [3, 3, 3, 3]
    first_ids = {track.object_class: track.track_id for track in results[0].tracks}
    assert len(set(first_ids.values())) == 3
    for result in results:
        assert {track.object_class: track.track_id for track in result.tracks} == first_ids

    last_tracks = {track.object_class: track for track in results[-1].tracks}
    assert last_tracks["left_object"].direction == Direction.LEFT
    assert last_tracks["center_object"].direction == Direction.CENTER
    assert last_tracks["right_object"].direction == Direction.RIGHT
    assert all(track.frames_seen == 4 for track in last_tracks.values())
    assert all(track.proximity == Proximity.UNKNOWN for track in last_tracks.values())
    assert all(track.distance_meters is None for track in last_tracks.values())


@pytest.mark.parametrize(
    ("heights", "expected"),
    [
        ([100, 120, 140, 160], Movement.APPROACHING),
        ([180, 160, 140, 120], Movement.MOVING_AWAY),
        ([120, 120, 119, 121], Movement.STATIONARY),
    ],
)
def test_movement_is_estimated_from_box_scale(
    heights: list[int],
    expected: Movement,
) -> None:
    tracker = ObjectTracker()
    observed_movements: list[Movement] = []
    for frame_index, height in enumerate(heights):
        result = tracker.update(
            (_detection(100 + frame_index, 200 - height, 140 + frame_index, 200),),
            frame_width=640,
            frame_height=360,
        )
        assert len(result.tracks) == 1
        observed_movements.append(result.tracks[0].movement)

    assert observed_movements[0] == Movement.UNKNOWN
    assert observed_movements[-1] == expected


def test_temporary_disappearance_keeps_track_id_and_history() -> None:
    tracker = ObjectTracker(TrackerConfig(lost_track_buffer=10))
    observations = [
        (100, 100, 160, 220),
        (102, 100, 162, 220),
        None,
        None,
        (108, 100, 168, 220),
        (110, 100, 170, 220),
    ]
    results = []
    for box in observations:
        detections = () if box is None else (_detection(*box, "person"),)
        results.append(tracker.update(detections, frame_width=640, frame_height=360))

    assert [len(result.tracks) for result in results] == [1, 1, 0, 0, 1, 1]
    first_id = results[0].tracks[0].track_id
    assert results[1].tracks[0].track_id == first_id
    assert results[4].tracks[0].track_id == first_id
    assert results[5].tracks[0].track_id == first_id
    assert results[4].tracks[0].frames_seen == 3
    assert results[5].tracks[0].frames_seen == 4


def test_overlapping_duplicate_detections_are_suppressed_into_one_track() -> None:
    tracker = ObjectTracker()
    seen_ids: set[int] = set()
    for frame_index in range(3):
        result = tracker.update(
            (
                _detection(100 + frame_index, 100, 160 + frame_index, 220, "person", 0.9),
                _detection(101 + frame_index, 100, 161 + frame_index, 220, "person", 0.6),
            ),
            frame_width=640,
            frame_height=360,
        )
        assert len(result.tracks) == 1
        track = result.tracks[0]
        assert track.object_class == "person"
        assert track.confidence == pytest.approx(0.9)
        assert track.frames_seen == frame_index + 1
        seen_ids.add(track.track_id)

    assert len(seen_ids) == 1


def test_duplicate_detection_of_different_class_is_not_suppressed() -> None:
    tracker = ObjectTracker()
    result = tracker.update(
        (
            _detection(100, 100, 160, 220, "person", 0.9),
            _detection(101, 100, 161, 220, "vehicle", 0.6),
        ),
        frame_width=640,
        frame_height=360,
    )

    assert {track.object_class for track in result.tracks} == {"person", "vehicle"}


def test_uncalibrated_distance_and_proximity_are_unknown() -> None:
    tracker = ObjectTracker()
    result = tracker.update(
        (_detection(100, 100, 180, 300, "person"),),
        frame_width=640,
        frame_height=360,
    )
    track = result.tracks[0]

    assert track.distance is None
    assert track.distance_meters is None
    assert track.proximity == Proximity.UNKNOWN
    assert track.to_member4_dict()["distanceMeters"] is None


def test_calibrated_distance_estimate_and_member4_payload() -> None:
    tracker = ObjectTracker(
        TrackerConfig(
            calibration=CameraCalibration(
                focal_length_px=800.0,
                object_heights_m={"person": 1.7},
            ),
            proximity_thresholds=ProximityThresholds(near_max_m=3.0, medium_max_m=8.0),
        ),
    )
    result = tracker.update(
        (_detection(280, 100, 360, 300, "Person"),),
        frame_width=640,
        frame_height=360,
    )
    track = result.tracks[0]

    assert track.distance is not None
    assert track.distance.meters == pytest.approx(6.8)
    assert track.distance.is_estimate is True
    assert track.proximity == Proximity.MEDIUM
    payload = track.to_member4_dict()
    assert payload["trackId"] == str(track.track_id)
    assert payload["objectClass"] == "person"
    assert payload["direction"] == "AHEAD"
    assert payload["movement"] == "UNKNOWN"
    assert payload["proximity"] == "MEDIUM"
    assert payload["distanceMeters"] == pytest.approx(6.8)


def test_center_moving_away_maps_to_member4_enums() -> None:
    tracker = ObjectTracker()
    first = tracker.update(
        (_detection(300, 20, 340, 200, "person"),),
        frame_width=640,
        frame_height=360,
    )
    second = tracker.update(
        (_detection(300, 60, 340, 200, "person"),),
        frame_width=640,
        frame_height=360,
    )

    assert len(first.tracks) == 1
    track = second.tracks[0]
    assert track.track_id == first.tracks[0].track_id
    assert track.direction == Direction.CENTER
    assert track.movement == Movement.MOVING_AWAY
    payload = track.to_member4_dict()
    assert payload["direction"] == "AHEAD"
    assert payload["movement"] == "RECEDING"


def test_reset_clears_track_state_and_frame_counter() -> None:
    tracker = ObjectTracker()
    first = tracker.update((_detection(100, 100, 160, 220),), frame_width=640)
    second = tracker.update((_detection(102, 100, 162, 220),), frame_width=640)

    tracker.reset()
    restarted = tracker.update((_detection(100, 100, 160, 220),), frame_width=640)

    assert first.tracks[0].track_id == second.tracks[0].track_id
    assert restarted.frame_index == 0
    assert restarted.tracks[0].track_id == 1
    assert restarted.tracks[0].frames_seen == 1
    assert restarted.tracks[0].movement == Movement.UNKNOWN


def test_empty_detections_produce_empty_track_list() -> None:
    tracker = ObjectTracker()
    result = tracker.update((), frame_width=640, frame_height=360)

    assert result.frame_index == 0
    assert result.tracks == ()


def test_tracker_config_rejects_zero_duplicate_iou_threshold() -> None:
    with pytest.raises(ValueError, match="duplicate_iou_threshold"):
        TrackerConfig(duplicate_iou_threshold=0.0)

    config = TrackerConfig(duplicate_iou_threshold=1.0)
    assert config.duplicate_iou_threshold == 1.0
