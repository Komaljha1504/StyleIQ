"""Garment foreground segmentation with OpenCV.

Wardrobe photos are usually a single garment on a bed, floor, hanger or wall. We first try a
fast background model estimated from the image border (works for plain backgrounds); when the
border is cluttered we fall back to GrabCut initialised with a centred rectangle. The mask is
used for colour extraction so the background does not pollute garment colours.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

from app.domain.colors import delta_e2000, srgb_to_lab

WORK_SIDE = 320


@dataclass(frozen=True)
class SegmentationResult:
    mask: np.ndarray  # bool array at the working resolution
    rgb: np.ndarray  # uint8 RGB array at the working resolution
    method: str  # border_model | grabcut | full_frame
    foreground_ratio: float


def _resize(image: Image.Image) -> np.ndarray:
    img = image.convert("RGB")
    scale = WORK_SIDE / max(img.size)
    if scale < 1:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))),
                         Image.Resampling.BILINEAR)
    return np.asarray(img, dtype=np.uint8)


def _clean(mask: np.ndarray) -> np.ndarray:
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    m = cv2.morphologyEx(mask.astype(np.uint8) * 255, cv2.MORPH_OPEN, kernel)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, kernel, iterations=2)
    # Keep the largest connected component (the garment).
    count, labels, stats, _ = cv2.connectedComponentsWithStats((m > 0).astype(np.uint8))
    if count <= 1:
        return m > 0
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return labels == largest


def segment_garment(image: Image.Image) -> SegmentationResult:
    rgb = _resize(image)
    h, w = rgb.shape[:2]
    band = max(2, int(min(h, w) * 0.06))
    border = np.concatenate([rgb[:band].reshape(-1, 3), rgb[-band:].reshape(-1, 3),
                             rgb[:, :band].reshape(-1, 3), rgb[:, -band:].reshape(-1, 3)])
    border_lab = srgb_to_lab(border)
    bg_lab = np.median(border_lab, axis=0)
    border_spread = float(np.percentile(delta_e2000(border_lab, bg_lab[None, :]), 90))

    if border_spread < 14:  # fairly uniform background
        lab = srgb_to_lab(rgb.reshape(-1, 3))
        distance = delta_e2000(lab, bg_lab[None, :]).reshape(h, w)
        threshold = max(12.0, border_spread * 1.6)
        mask = _clean(distance > threshold)
        ratio = float(mask.mean())
        if 0.04 < ratio < 0.97:
            return SegmentationResult(mask, rgb, "border_model", ratio)

    mask = np.zeros((h, w), np.uint8)
    rect = (int(w * 0.08), int(h * 0.08), int(w * 0.84), int(h * 0.84))
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), mask, rect, bgd, fgd, 4, cv2.GC_INIT_WITH_RECT)
        fg = _clean(np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)))
        ratio = float(fg.mean())
        if 0.04 < ratio < 0.98:
            return SegmentationResult(fg, rgb, "grabcut", ratio)
    except cv2.error:
        pass
    full = np.ones((h, w), bool)
    return SegmentationResult(full, rgb, "full_frame", 1.0)
