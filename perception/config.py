"""Perception configuration (Member 1).

Inference knobs live here only. Defaults are deliberately CPU-first
and offline-friendly; GPU is used only when explicitly configured
and available, otherwise the pipeline falls back to CPU.
"""

from dataclasses import dataclass


@dataclass
class PerceptionConfig:
    # Primary model weights. A *-seg.pt weights file gives boxes AND
    # masks in one consistent run; a plain detect weights file gives
    # boxes only. Weights are NOT bundled/downloaded automatically.
    model_path: str = "yolo11n.pt"
    # Requested device: "cpu" (default) or "cuda"/"gpu" if available.
    device: str = "cpu"
    # Detection confidence floor (detections below are dropped).
    confidence: float = 0.25
    # Inference image size passed to the model.
    image_size: int = 640
    # Instance segmentation is optional (resource-limited mode can
    # disable it; detections then carry mask_area_px=None).
    enable_segmentation: bool = True
    # Optional monocular depth (relative only -- see depth.py).
    # None disables depth entirely (depth fields stay "unknown").
    depth_model_id: str | None = None
    # Walkable-area semantic segmentation (independent model, see
    # walkable.py). Disabled entirely when False -- the pipeline
    # then reports walkability as unavailable/unknown.
    enable_walkable: bool = True
    # Registry name (perception.walkable.WALKABLE_MODEL_REGISTRY):
    # selects the walkability adapter without touching backend code.
    # Default is the planned SegFormer-B0 research-prototype adapter.
    walkable_model: str = "segformer_b0_ade20k"
    # Optional weights override (e.g. a local checkpoint path);
    # takes precedence over the registry entry's model_id.
    semantic_model_id: str | None = None
