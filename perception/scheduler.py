"""Adaptive inference scheduling (Member 1, Part 5).

Decides which optional models run on which frame so the pipeline
stays within latency/thermal budgets on device:

- detection: every `detection_interval_frames` frames (callers may
  also sample frames before invoking the pipeline at all)
- segmentation/walkability: every `segmentation_interval_frames`,
  or on demand when path understanding is requested
- depth: every `depth_interval_frames`, or when relevant objects /
  high uncertainty justify it
- OCR: ONLY on explicit user request (never a per-frame cost)

Critical rule: optional stages (segmentation, depth, OCR) must
never block or delay basic detection / hazard assessment. This
module is Android-independent (pure frame-index logic + metrics)
and holds no model state.
"""

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class SchedulerConfig:
    detection_interval_frames: int = 1        # 1 = every processed frame
    segmentation_interval_frames: int = 10
    depth_interval_frames: int = 10
    detection_enabled: bool = True
    segmentation_enabled: bool = True
    depth_enabled: bool = True
    ocr_enabled: bool = True
    max_queue_frames: int = 30                # bounded queue (drop-oldest)
    max_frame_age_frames: int = 15            # older queued frames are stale-dropped


@dataclass
class ScheduleDecision:
    run_detection: bool
    run_segmentation: bool
    run_depth: bool
    reasons: tuple[str, ...] = ()


@dataclass
class QueuedFrame:
    frame_index: int
    payload: Any = None


class BoundedFrameQueue:
    """Fixed-size FIFO of frames awaiting processing.

    Overflow drops the OLDEST frame (counted); frames older than
    `max_frame_age_frames` relative to a caller-supplied current
    index are stale-dropped. Memory is therefore bounded by
    construction regardless of camera rate.
    """

    def __init__(self, maxsize: int = 30, max_frame_age: int = 15):
        if maxsize < 1:
            raise ValueError("maxsize must be >= 1")
        self._queue: deque[QueuedFrame] = deque()
        self._maxsize = maxsize
        self._max_frame_age = max_frame_age
        self.dropped_oldest_count = 0
        self.dropped_stale_count = 0

    def __len__(self) -> int:
        return len(self._queue)

    def push(self, frame: QueuedFrame) -> None:
        while len(self._queue) >= self._maxsize:
            self._queue.popleft()
            self.dropped_oldest_count += 1
        self._queue.append(frame)

    def pop(self) -> Optional[QueuedFrame]:
        return self._queue.popleft() if self._queue else None

    def latest(self) -> Optional[QueuedFrame]:
        return self._queue[-1] if self._queue else None

    def drop_stale(self, current_frame_index: int) -> list[QueuedFrame]:
        """Remove (and return) frames older than max_frame_age."""
        dropped = []
        while self._queue and (
            current_frame_index - self._queue[0].frame_index > self._max_frame_age
        ):
            dropped.append(self._queue.popleft())
        self.dropped_stale_count += len(dropped)
        return dropped


class InferenceScheduler:
    """Frame-index based gating + per-module latency metrics."""

    def __init__(self, config: Optional[SchedulerConfig] = None):
        self.config = config or SchedulerConfig()
        self._latency: dict[str, dict[str, float]] = {}

    # --- gating -----------------------------------------------------------
    def should_run_detection(self, frame_index: int) -> bool:
        if not self.config.detection_enabled:
            return False
        interval = max(1, self.config.detection_interval_frames)
        return frame_index % interval == 0

    def should_run_segmentation(
        self, frame_index: int, *, path_needed: bool = False
    ) -> bool:
        if not self.config.segmentation_enabled:
            return False
        if path_needed:
            return True  # explicit need overrides the interval
        interval = max(1, self.config.segmentation_interval_frames)
        return frame_index % interval == 0

    def should_run_depth(
        self,
        frame_index: int,
        *,
        has_relevant_objects: bool = False,
        high_uncertainty: bool = False,
    ) -> bool:
        if not self.config.depth_enabled:
            return False
        if has_relevant_objects or high_uncertainty:
            return True
        interval = max(1, self.config.depth_interval_frames)
        return frame_index % interval == 0

    def should_run_ocr(self, *, user_requested: bool) -> bool:
        """OCR is user-initiated only -- never scheduled per-frame."""
        return bool(user_requested and self.config.ocr_enabled)

    def decide(
        self,
        frame_index: int,
        *,
        path_needed: bool = False,
        has_relevant_objects: bool = False,
        high_uncertainty: bool = False,
        ocr_requested: bool = False,
    ) -> ScheduleDecision:
        reasons = []
        detect = self.should_run_detection(frame_index)
        segment = self.should_run_segmentation(frame_index, path_needed=path_needed)
        depth = self.should_run_depth(
            frame_index,
            has_relevant_objects=has_relevant_objects,
            high_uncertainty=high_uncertainty,
        )
        ocr = self.should_run_ocr(user_requested=ocr_requested)
        if detect:
            reasons.append("detection due")
        if segment:
            reasons.append("segmentation requested" if path_needed else "segmentation due")
        if depth:
            reasons.append("depth justified by objects/uncertainty"
                           if (has_relevant_objects or high_uncertainty) else "depth due")
        if ocr:
            reasons.append("ocr user-requested")
        # OCR is deliberately NOT part of ScheduleDecision execution
        # flags: it is a manual, user-requested action whose result
        # must never gate detection (critical path stays independent).
        return ScheduleDecision(
            run_detection=detect,
            run_segmentation=segment,
            run_depth=depth,
            reasons=tuple(reasons),
        )

    # --- metrics ------------------------------------------------------------
    def record_latency(self, module: str, elapsed_ms: float) -> None:
        stats = self._latency.setdefault(
            module, {"count": 0.0, "total_ms": 0.0, "max_ms": 0.0, "last_ms": 0.0}
        )
        stats["count"] += 1
        stats["total_ms"] += elapsed_ms
        stats["max_ms"] = max(stats["max_ms"], elapsed_ms)
        stats["last_ms"] = elapsed_ms

    def latency_stats(self) -> dict[str, dict[str, float]]:
        """Per-module {count,total_ms,avg_ms,max_ms,last_ms} snapshot."""
        snapshot = {}
        for module, stats in self._latency.items():
            count = stats["count"]
            snapshot[module] = {
                **stats,
                "avg_ms": (stats["total_ms"] / count) if count else 0.0,
            }
        return snapshot
