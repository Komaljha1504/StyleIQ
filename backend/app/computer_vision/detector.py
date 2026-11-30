"""Multi-garment detection for photos containing several items (flat-lays, outfit photos).

Model choice: OWL-ViT (google/owlvit-base-patch32, Apache-2.0) open-vocabulary detection via
Hugging Face transformers. We deliberately do not use Ultralytics YOLO here because (1) its
pretrained COCO weights have no garment classes (only person/tie/handbag/backpack...), so it
would need fine-tuning on a licensed clothing dataset, and (2) Ultralytics code and weights are
AGPL-3.0, which would impose AGPL on the whole StyleIQ repository. OWL-ViT detects garments from
text queries with no training. The model loads lazily (only when a user requests splitting).
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

GARMENT_QUERIES = [
    "a photo of a shirt", "a photo of a t-shirt", "a photo of a top", "a photo of a kurta",
    "a photo of pants", "a photo of jeans", "a photo of shorts", "a photo of a skirt", "a photo of a dress",
    "a photo of a saree", "a photo of a jacket", "a photo of a blazer", "a photo of a sweater",
    "a photo of shoes", "a photo of sneakers", "a photo of sandals", "a photo of heels",
    "a photo of a handbag", "a photo of a belt", "a photo of a watch", "a photo of sunglasses",
]


@dataclass(frozen=True)
class Detection:
    box: tuple[int, int, int, int]  # x0, y0, x1, y1 in original pixels
    score: float
    query: str


def _iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ix0, iy0, ix1, iy1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return inter / float(area_a + area_b - inter + 1e-9)


class GarmentDetector:
    def __init__(self, model_name: str) -> None:
        from transformers import OwlViTForObjectDetection, OwlViTProcessor

        start = time.perf_counter()
        self.processor = OwlViTProcessor.from_pretrained(model_name)
        self.model = OwlViTForObjectDetection.from_pretrained(model_name)
        self.model.eval()
        self.model_name = model_name
        self._lock = threading.Lock()
        logger.info("Garment detector loaded in %.1fs", time.perf_counter() - start)

    def detect(self, image: Image.Image, threshold: float = 0.12, max_items: int = 6) -> list[Detection]:
        import torch

        inputs = self.processor(text=[GARMENT_QUERIES], images=image, return_tensors="pt")
        with self._lock, torch.inference_mode():
            outputs = self.model(**inputs)
        target = torch.tensor([[image.height, image.width]])
        result = self.processor.post_process_object_detection(outputs, threshold=threshold, target_sizes=target)[0]
        candidates: list[Detection] = []
        img_area = image.width * image.height
        for box, score, label in zip(result["boxes"], result["scores"], result["labels"], strict=False):
            x0, y0, x1, y1 = (int(v) for v in box.tolist())
            x0, y0 = max(0, x0), max(0, y0)
            x1, y1 = min(image.width, x1), min(image.height, y1)
            area = (x1 - x0) * (y1 - y0)
            if area < img_area * 0.015 or area > img_area * 0.95:
                continue
            candidates.append(Detection((x0, y0, x1, y1), float(score), GARMENT_QUERIES[int(label)]))
        # Class-agnostic non-maximum suppression: one box per physical garment.
        kept: list[Detection] = []
        for det in sorted(candidates, key=lambda d: -d.score):
            if all(_iou(det.box, k.box) < 0.45 for k in kept):
                kept.append(det)
            if len(kept) >= max_items:
                break
        return kept


def crop_detection(image: Image.Image, det: Detection, pad_ratio: float = 0.06) -> Image.Image:
    x0, y0, x1, y1 = det.box
    pw, ph = int((x1 - x0) * pad_ratio), int((y1 - y0) * pad_ratio)
    box = (max(0, x0 - pw), max(0, y0 - ph), min(image.width, x1 + pw), min(image.height, y1 + ph))
    return image.crop(box)


def boxes_as_array(detections: list[Detection]) -> np.ndarray:
    return np.array([d.box for d in detections], dtype=np.int32).reshape(-1, 4)
