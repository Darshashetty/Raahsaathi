from __future__ import annotations

from typing import Protocol, Sequence, runtime_checkable

import numpy as np

from .models import Detection, FrameTrackingResult


@runtime_checkable
class FrameDetector(Protocol):
    def __call__(self, frame: np.ndarray, frame_index: int) -> Sequence[Detection]:
        ...


@runtime_checkable
class TrackingResultSink(Protocol):
    def __call__(self, result: FrameTrackingResult) -> None:
        ...
