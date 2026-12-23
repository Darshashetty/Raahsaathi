"""Walkable-area understanding (Member 1, Part 4).

A semantic-segmentation model independent of YOLO detection labels
regions of the image. Labels are bucketed into:

- potentially walkable ground (walkable/sidewalk/path/pavement/ground)
- road (traversable surface, but NOT a safe walking path)
- obstacle (vehicles, people, furniture, vegetation, ...)
- unknown (void/ignore/unrecognised/no prediction)

Safety rules: unknown is never counted safe; road/sidewalk labels
never guarantee safety (surface type != current safety); when the
model is unavailable the summary is available=False with all
fractions None -- never an invented mask.
"""

from dataclasses import dataclass
from typing import Optional, Protocol

import numpy as np

from perception.contracts import WalkabilitySummary
from perception.detector import PerceptionUnavailableError

WALKABLE_LABELS = {"walkable", "sidewalk", "path", "pavement", "ground", "earth"}
ROAD_LABELS = {"road", "street", "highway", "driveway"}
OBSTACLE_LABELS = {
    "obstacle", "vehicle", "car", "person", "bicycle", "motorcycle",
    "furniture", "vegetation", "tree", "wall", "building", "pole",
}
UNKNOWN_LABELS = {"unknown", "void", "ignore", "unlabeled", "unlabelled"}


class SemanticSegmentationBackend(Protocol):
    """segment(image) -> 2D label map (strings or ints), image-shaped."""

    def segment(self, image: np.ndarray) -> np.ndarray:
        ...


class UnavailableWalkableEstimator:
    """Explicit no-walkability backend: always unavailable."""

    def segment(self, image: np.ndarray) -> np.ndarray:
        raise PerceptionUnavailableError("walkability model is disabled")


# Pixels whose segmentation confidence is below this are bucketed
# as unknown regardless of their label (Part 2B reliability rule).
LOW_CONFIDENCE_THRESHOLD = 0.5


class HuggingFaceWalkableEstimator:
    """Lazy transformers image-segmentation backend (model adapter).

    All model-specific preprocessing/inference/postprocessing lives
    in this adapter; it emits the stable contract -- a 2D label map
    (`segment`) and optionally per-pixel confidence
    (`segment_with_confidence`) -- which downstream code consumes
    model-independently. Labels unrecognised by the bucket sets fall
    into "unknown" (the safe bucket). Missing packages raise
    PerceptionUnavailableError, never a fabricated mask.
    """

    def __init__(
        self,
        model_id: str = "nvidia/segformer-b0-finetuned-ade-512-512",
        backend_name: str = "huggingface-semantic",
    ):
        self._model_id = model_id
        self.name = backend_name
        self._pipe = None
        self._label_names: list[str] = []

    def _ensure_pipe(self):
        if self._pipe is None:
            try:
                from transformers import pipeline
            except ImportError as exc:
                raise PerceptionUnavailableError(
                    "transformers is not installed for walkability segmentation"
                ) from exc
            self._pipe = pipeline(
                "image-segmentation", model=self._model_id, device="cpu"
            )
            config = getattr(self._pipe.model, "config", None)
            id2label = getattr(config, "id2label", {}) or {}
            self._label_names = [str(id2label.get(i, "unknown"))
                                   for i in range(len(id2label))]
        return self._pipe

    def segment_with_confidence(
        self, image: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        pipe = self._ensure_pipe()
        try:
            from PIL import Image
        except ImportError as exc:
            raise PerceptionUnavailableError("Pillow is not installed") from exc
        segments = pipe(Image.fromarray(image))
        return _label_and_confidence_maps(
            segments, image.shape[:2], self._label_names
        )

    def segment(self, image: np.ndarray) -> np.ndarray:
        label_map, _confidence = self.segment_with_confidence(image)
        return label_map


def _label_and_confidence_maps(
    segments, shape, label_names
) -> tuple[np.ndarray, np.ndarray]:
    """Build (label_map, confidence_map) from per-segment masks.

    `segments`: iterable of dicts with "label" (str or int id),
    "mask" (PIL image or array) and optional "score" confidence
    (missing/invalid score -> 0.0, i.e. unknown). Later segments
    win overlaps. Inconsistent segment shapes are skipped.
    """
    label_map = np.full(shape, "unknown", dtype=object)
    confidence_map = np.zeros(shape, dtype=np.float64)
    for segment in segments:
        label = segment.get("label", "unknown")
        if isinstance(label, (int, np.integer)):
            label = label_names[int(label)] if 0 <= int(label) < len(label_names) else "unknown"
        mask = segment.get("mask")
        if mask is None:
            continue
        mask_array = np.asarray(mask)
        if mask_array.ndim == 3:
            mask_array = mask_array[:, :, 0]
        if mask_array.shape != shape:
            continue  # inconsistent segment: skip, never guess
        region = np.asarray(mask_array) > 0
        label_map[region] = str(label).strip().lower()
        score = segment.get("score", 0.0)
        try:
            score_value = float(score)
        except (TypeError, ValueError):
            score_value = 0.0
        if not np.isfinite(score_value):
            score_value = 0.0
        confidence_map[region] = min(1.0, max(0.0, score_value))
    return label_map, confidence_map


def semantic_label_map(segments, shape, label_names) -> np.ndarray:
    """Build an (H, W) string label map from per-segment masks."""
    label_map, _confidence = _label_and_confidence_maps(segments, shape, label_names)
    return label_map


def categorize_labels(label_map: np.ndarray) -> dict[str, np.ndarray]:
    """Validate a label map and bucket pixels into category masks.

    Raises ValueError for non-2D/empty maps. Unrecognised labels and
    None entries count as unknown (never safe).
    """
    labels = np.asarray(label_map, dtype=object)
    if labels.ndim != 2 or labels.size == 0:
        raise ValueError(f"label map must be a non-empty 2D array, got shape {labels.shape}")

    # Fast path (measured): np.isin directly on the object array.
    # The previous Python per-pixel normalisation loop cost ~100 ms
    # at 512x512, and unicode conversion+lower proved slower still.
    # Adapters (semantic_label_map) already emit lowercase labels;
    # any other casing simply falls into "unknown" below -- the
    # safe bucket -- never into walkable.
    flat = labels.ravel()

    def in_set(label_set):
        return np.isin(flat, list(label_set)).reshape(labels.shape)

    walkable = in_set(WALKABLE_LABELS)
    road = in_set(ROAD_LABELS)
    obstacle = in_set(OBSTACLE_LABELS)
    unknown = ~(walkable | road | obstacle)
    return {
        "walkable": walkable,
        "road": road,
        "obstacle": obstacle,
        "unknown": unknown,
    }


def analyze_walkability(
    label_map: np.ndarray,
    image_shape: tuple[int, ...],
    backend: str = "semantic",
    confidence_map: Optional[np.ndarray] = None,
    low_confidence_threshold: float = LOW_CONFIDENCE_THRESHOLD,
) -> tuple[WalkabilitySummary, dict[str, np.ndarray]]:
    """Validate + summarise a label map. Returns (summary, masks).

    Raises ValueError when the map shape does not match the image.
    When a confidence map is supplied, pixels below
    `low_confidence_threshold` (or with non-finite confidence) are
    bucketed as unknown REGARDLESS of label -- low-confidence
    predictions never become walkable/safe. Reliability degrades
    with the unknown fraction; a mostly-unknown map is "low".
    """
    labels = np.asarray(label_map, dtype=object)
    if labels.ndim != 2 or labels.shape != image_shape[:2]:
        raise ValueError(
            f"label map shape {labels.shape} does not match image shape {image_shape[:2]}"
        )
    masks = categorize_labels(labels)
    if confidence_map is not None:
        confidence = np.asarray(confidence_map, dtype=np.float64)
        if confidence.shape != labels.shape:
            raise ValueError(
                f"confidence map shape {confidence.shape} does not match "
                f"label map shape {labels.shape}"
            )
        unreliable = ~np.isfinite(confidence) | (confidence < low_confidence_threshold)
        for name in ("walkable", "road", "obstacle"):
            masks[name] = masks[name] & ~unreliable
        masks["unknown"] = masks["unknown"] | unreliable
    total = labels.size
    fractions = {name: float(mask.sum()) / total for name, mask in masks.items()}
    unknown_fraction = fractions["unknown"]
    if unknown_fraction >= 0.5:
        reliability = "low"
    elif unknown_fraction > 0.1:
        reliability = "moderate"
    else:
        reliability = "high"
    summary = WalkabilitySummary(
        available=True,
        backend=backend,
        walkable_fraction=fractions["walkable"],
        road_fraction=fractions["road"],
        obstacle_fraction=fractions["obstacle"],
        unknown_fraction=unknown_fraction,
        reliability=reliability,
    )
    return summary, masks


def walkability_allows_overlap(summary: WalkabilitySummary) -> bool:
    """Whether per-object path overlap may be reported at all.

    Only adequate reliability (high/moderate) with an available
    summary qualifies. Low reliability (unknown-dominated) or
    unavailable segmentation must yield path overlap UNKNOWN --
    surviving walkable pixels in a mostly-unknown map are not
    sufficient evidence about the path, and converting that
    ignorance to 0.0 would fabricate an "outside path" claim.
    """
    return bool(
        summary is not None
        and summary.available
        and summary.reliability in ("high", "moderate")
    )


def overlap_fraction(
    region_mask: Optional[np.ndarray],
    bbox_xyxy: Optional[tuple[float, float, float, float]],
    walkable_mask: np.ndarray,
) -> Optional[float]:
    """Fraction of an object's pixels lying on walkable ground.

    Uses the instance mask when available, else the bbox rectangle.
    Returns None (unknown path relation) for empty/misshapen input.
    """
    walkable = np.asarray(walkable_mask, dtype=bool)
    if walkable.ndim != 2 or walkable.size == 0:
        return None
    if region_mask is not None and np.asarray(region_mask).shape == walkable.shape:
        region = np.asarray(region_mask, dtype=bool)
        count = int(region.sum())
        if count == 0:
            return None
        return float(np.count_nonzero(region & walkable)) / count
    if bbox_xyxy is not None:
        # Count directly on the clipped slice -- no full-frame
        # temporary mask allocation per detection.
        height, width = walkable.shape
        x_min = max(0, int(bbox_xyxy[0])); y_min = max(0, int(bbox_xyxy[1]))
        x_max = min(width, int(round(bbox_xyxy[2]))); y_max = min(height, int(round(bbox_xyxy[3])))
        if x_max <= x_min or y_max <= y_min:
            return None
        region_count = (x_max - x_min) * (y_max - y_min)
        walkable_count = int(np.count_nonzero(walkable[y_min:y_max, x_min:x_max]))
        return walkable_count / region_count
    return None


# --- Model registry + factory (model selection without backend changes) -------
# To plug in a future Apache-2.0 walkability model: write an adapter
# class implementing SemanticSegmentationBackend (its preprocessing,
# inference, class mapping and postprocessing stay inside the
# adapter), register a WalkabilityModelSpec below, and select it via
# PerceptionConfig.walkable_model. Backend/danger code is untouched.
# No entry is registered for a model that has no adapter yet --
# unimplemented models are never presented as available.

@dataclass(frozen=True)
class WalkabilityModelSpec:
    name: str
    model_id: str
    backend_kind: str  # "huggingface" | "unavailable"
    license_name: str
    notes: str = ""


WALKABLE_MODEL_REGISTRY: dict[str, WalkabilityModelSpec] = {
    "segformer_b0_ade20k": WalkabilityModelSpec(
        name="segformer_b0_ade20k",
        model_id="nvidia/segformer-b0-finetuned-ade-512-512",
        backend_kind="huggingface",
        license_name="NVIDIA Source Code License (non-commercial research/evaluation only)",
        notes="Planned research-prototype adapter; 14.3 MB, ADE20K labels.",
    ),
    "upernet_convnext_tiny": WalkabilityModelSpec(
        name="upernet_convnext_tiny",
        model_id="openmmlab/upernet-convnext-tiny",
        backend_kind="huggingface",
        license_name="See MMSegmentation/OpenMMLab checkpoint terms",
        notes="Previous default; retained as an option (~230 MB, heavy for CPU).",
    ),
    "unavailable": WalkabilityModelSpec(
        name="unavailable",
        model_id="",
        backend_kind="unavailable",
        license_name="n/a",
        notes="Explicit no-model selection: walkability stays unknown.",
    ),
}

DEFAULT_WALKABLE_MODEL = "segformer_b0_ade20k"


def create_walkable_estimator(
    model_name: Optional[str] = None, *, model_id: Optional[str] = None
) -> SemanticSegmentationBackend:
    """Create a walkability estimator from the registry by name.

    `model_id` overrides the registered weights id (e.g. a local
    checkpoint path) without changing the adapter. Unknown names
    raise ValueError listing the registered options -- a typo must
    never silently fall back to some other model. Construction is
    lazy: no package import or model load happens here.
    """
    name = model_name or DEFAULT_WALKABLE_MODEL
    spec = WALKABLE_MODEL_REGISTRY.get(name)
    if spec is None:
        raise ValueError(
            f"unknown walkability model {name!r}; "
            f"available: {sorted(WALKABLE_MODEL_REGISTRY)}"
        )
    if spec.backend_kind == "unavailable":
        return UnavailableWalkableEstimator()
    if spec.backend_kind == "huggingface":
        return HuggingFaceWalkableEstimator(
            model_id=model_id or spec.model_id,
            backend_name=spec.name,
        )
    raise ValueError(f"unsupported walkability backend kind: {spec.backend_kind!r}")
