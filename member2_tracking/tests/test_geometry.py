from __future__ import annotations

import pytest

from member2_tracking.geometry import (
    CameraCalibration,
    DirectionEstimator,
    DistanceEstimator,
    MovementEstimator,
    ProximityThresholds,
    TrackObservation,
)
from member2_tracking.models import BoundingBox, Direction, Movement, Proximity


def _box_with_center_x(center_x: float, width: float = 20.0) -> BoundingBox:
    return BoundingBox(center_x - width / 2, 10, center_x + width / 2, 110)


def test_direction_estimator_uses_frame_zones() -> None:
    estimator = DirectionEstimator(left_boundary=1 / 3, right_boundary=2 / 3)

    assert estimator.estimate(_box_with_center_x(20), 300) == Direction.LEFT
    assert estimator.estimate(_box_with_center_x(150), 300) == Direction.CENTER
    assert estimator.estimate(_box_with_center_x(280), 300) == Direction.RIGHT
    assert estimator.estimate(_box_with_center_x(150), None) == Direction.UNKNOWN
    assert estimator.estimate(_box_with_center_x(150), 0) == Direction.UNKNOWN


def test_direction_estimator_validates_boundaries() -> None:
    with pytest.raises(ValueError):
        DirectionEstimator(left_boundary=0.7, right_boundary=0.3)


def test_movement_estimator_from_bbox_scale() -> None:
    estimator = MovementEstimator(window_frames=4, min_scale_change=0.05)

    approaching = [
        TrackObservation(0, BoundingBox(100, 200, 160, 300)),
        TrackObservation(1, BoundingBox(100, 190, 160, 310)),
        TrackObservation(2, BoundingBox(100, 180, 160, 320)),
    ]
    moving_away = [
        TrackObservation(0, BoundingBox(100, 100, 160, 300)),
        TrackObservation(1, BoundingBox(100, 110, 160, 290)),
        TrackObservation(2, BoundingBox(100, 120, 160, 280)),
    ]
    stationary = [
        TrackObservation(0, BoundingBox(100, 100, 160, 220)),
        TrackObservation(1, BoundingBox(120, 100, 180, 222)),
        TrackObservation(2, BoundingBox(140, 100, 200, 219)),
    ]

    assert estimator.estimate(approaching) == Movement.APPROACHING
    assert estimator.estimate(moving_away) == Movement.MOVING_AWAY
    assert estimator.estimate(stationary) == Movement.STATIONARY
    assert estimator.estimate(stationary[:1]) == Movement.UNKNOWN


def test_movement_estimator_compares_against_window_reference() -> None:
    estimator = MovementEstimator(window_frames=1, min_scale_change=0.05)
    observations = [
        TrackObservation(0, BoundingBox(0, 0, 50, 100)),
        TrackObservation(1, BoundingBox(0, 0, 50, 150)),
        TrackObservation(2, BoundingBox(0, 0, 50, 155)),
    ]

    assert estimator.estimate(observations) == Movement.STATIONARY


def test_distance_estimator_returns_unknown_without_calibration() -> None:
    estimator = DistanceEstimator()
    distance, proximity = estimator.estimate("person", BoundingBox(0, 0, 40, 200))

    assert distance is None
    assert proximity == Proximity.UNKNOWN


def test_distance_estimator_uses_calibrated_pinhole_height_prior() -> None:
    estimator = DistanceEstimator(
        calibration=CameraCalibration(
            focal_length_px=800.0,
            object_heights_m={"Person": 1.7},
        ),
    )

    medium_distance, medium_proximity = estimator.estimate(
        "person",
        BoundingBox(0, 0, 100, 200),
    )
    near_distance, near_proximity = estimator.estimate(
        "PERSON",
        BoundingBox(0, 0, 200, 500),
    )
    far_distance, far_proximity = estimator.estimate(
        "person",
        BoundingBox(0, 0, 50, 100),
    )
    missing_distance, missing_proximity = estimator.estimate(
        "bicycle",
        BoundingBox(0, 0, 50, 100),
    )

    assert medium_distance is not None
    assert medium_distance.meters == pytest.approx(6.8)
    assert medium_distance.is_estimate is True
    assert medium_distance.method == "pinhole_height_prior"
    assert medium_proximity == Proximity.MEDIUM

    assert near_distance is not None
    assert near_distance.meters == pytest.approx(2.72)
    assert near_proximity == Proximity.NEAR

    assert far_distance is not None
    assert far_distance.meters == pytest.approx(13.6)
    assert far_proximity == Proximity.FAR

    assert missing_distance is None
    assert missing_proximity == Proximity.UNKNOWN


def test_proximity_threshold_validation_and_invalid_meters() -> None:
    with pytest.raises(ValueError):
        ProximityThresholds(near_max_m=8.0, medium_max_m=3.0)

    assert DistanceEstimator().proximity_for(-1.0) == Proximity.UNKNOWN
    assert DistanceEstimator().proximity_for(float("nan")) == Proximity.UNKNOWN
