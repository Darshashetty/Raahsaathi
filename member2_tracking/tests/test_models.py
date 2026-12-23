from __future__ import annotations

import pytest

from member2_tracking.models import (
    BoundingBox,
    Detection,
    Direction,
    DistanceEstimate,
    FrameDetections,
    FrameTrackingResult,
    Movement,
    Proximity,
    Track,
)


def test_bounding_box_geometry_and_iou() -> None:
    box = BoundingBox(0, 0, 100, 100)
    same = BoundingBox(0, 0, 100, 100)
    half = BoundingBox(50, 0, 150, 100)

    assert box.width == 100
    assert box.height == 100
    assert box.area == 10_000
    assert box.center_x == 50
    assert box.center_y == 50
    assert box.iou(same) == pytest.approx(1.0)
    assert box.iou(half) == pytest.approx(1.0 / 3.0)
    assert BoundingBox(0, 0, 10, 10).iou(BoundingBox(20, 20, 30, 30)) == 0.0

    with pytest.raises(ValueError):
        BoundingBox(10, 10, 10, 20)
    with pytest.raises(ValueError):
        BoundingBox.from_sequence([0, 0, 10])


def test_detection_from_dict_and_validation() -> None:
    detection = Detection.from_dict(
        {
            "bbox": [10, 20, 60, 120],
            "confidence": 0.8,
            "class_name": " Person ",
            "detection_id": 7,
        },
    )

    assert detection.bbox == BoundingBox(10, 20, 60, 120)
    assert detection.object_class == "Person"
    assert detection.detection_id == "7"

    with pytest.raises(ValueError):
        Detection.from_dict(
            {
                "bbox": {"x1": 0, "y1": 0, "x2": 10, "y2": 10},
                "confidence": 1.5,
                "object_class": "person",
            },
        )
    with pytest.raises(ValueError):
        Detection(BoundingBox(0, 0, 10, 10), 0.5, "   ")


def test_track_member3_and_member4_serialization() -> None:
    track = Track(
        track_id=12,
        object_class="person",
        bbox=BoundingBox(150, 100, 210, 220),
        confidence=0.91,
        direction=Direction.CENTER,
        movement=Movement.MOVING_AWAY,
        distance=DistanceEstimate(meters=4.5, method="pinhole_height_prior"),
        proximity=Proximity.MEDIUM,
        frames_seen=4,
    )

    member3_payload = track.to_dict()
    assert member3_payload["track_id"] == 12
    assert member3_payload["direction"] == "CENTER"
    assert member3_payload["movement"] == "MOVING_AWAY"
    assert member3_payload["distance_meters"] == 4.5
    assert member3_payload["distance_is_estimate"] is True
    assert member3_payload["proximity"] == "MEDIUM"

    member4_payload = track.to_member4_dict()
    assert member4_payload == {
        "trackId": "12",
        "objectClass": "person",
        "direction": "AHEAD",
        "proximity": "MEDIUM",
        "movement": "RECEDING",
        "distanceMeters": 4.5,
    }


def test_frame_result_payloads() -> None:
    track = Track(
        track_id=1,
        object_class="car",
        bbox=BoundingBox(0, 0, 50, 50),
        confidence=0.7,
        direction=Direction.LEFT,
        movement=Movement.UNKNOWN,
        proximity=Proximity.UNKNOWN,
    )
    result = FrameTrackingResult(
        frame_index=3,
        tracks=(track,),
        frame_width=640,
        frame_height=480,
        timestamp_s=0.1,
    )

    payload = result.to_dict()
    assert payload["frame_index"] == 3
    assert payload["tracks"][0]["track_id"] == 1
    assert payload["tracks"][0]["distance_meters"] is None

    member4_payload = result.to_member4_payload()
    assert member4_payload["frameIndex"] == 3
    assert member4_payload["tracks"][0]["direction"] == "LEFT"
    assert member4_payload["tracks"][0]["distanceMeters"] is None


def test_frame_detections_validation() -> None:
    with pytest.raises(ValueError):
        FrameDetections(frame_width=0)
    with pytest.raises(ValueError):
        FrameDetections(timestamp_s=float("nan"))
