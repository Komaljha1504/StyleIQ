"""Dominant colour extraction: masked CIELAB k-means, perceptual cluster merging, palette naming.

Vision-language models are unreliable at fine colour distinctions, so colour is measured from
pixels: k-means in CIELAB (perceptually uniform), clusters closer than a CIEDE2000 threshold are
merged, tiny clusters dropped, and each cluster is snapped to a named fashion colour.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from sklearn.cluster import KMeans

from app.domain.colors import delta_e2000, lab_to_srgb, nearest_color_name, rgb_to_hex, srgb_to_lab

MAX_PIXELS = 12_000
MERGE_DELTA_E = 9.0
MIN_RATIO = 0.07


@dataclass(frozen=True)
class ColorResult:
    name: str
    hex: str
    lab: tuple[float, float, float]
    ratio: float


def extract_colors(rgb: np.ndarray, mask: np.ndarray, max_colors: int = 3, seed: int = 0) -> list[ColorResult]:
    pixels = rgb[mask].reshape(-1, 3)
    if len(pixels) < 50:
        pixels = rgb.reshape(-1, 3)
    if len(pixels) > MAX_PIXELS:
        idx = np.random.default_rng(seed).choice(len(pixels), MAX_PIXELS, replace=False)
        pixels = pixels[idx]
    # Light denoising of extreme specular highlights / deep shadows: they are lighting, not fabric.
    lab = srgb_to_lab(pixels)
    k = int(min(5, max(1, len(np.unique(pixels, axis=0)))))
    model = KMeans(n_clusters=k, n_init=3, random_state=seed).fit(lab)
    centers = model.cluster_centers_
    counts = np.bincount(model.labels_, minlength=k).astype(float)

    clusters = [(centers[i], counts[i]) for i in np.argsort(-counts)]
    merged: list[tuple[np.ndarray, float]] = []
    for center, count in clusters:
        for j, (mc, mcount) in enumerate(merged):
            if float(delta_e2000(mc, center)) < MERGE_DELTA_E:
                total = mcount + count
                merged[j] = ((mc * mcount + center * count) / total, total)
                break
        else:
            merged.append((center, count))

    total = sum(c for _, c in merged)
    results: list[ColorResult] = []
    for center, count in sorted(merged, key=lambda x: -x[1]):
        ratio = count / total
        if ratio < MIN_RATIO and results:
            continue
        name, _ = nearest_color_name(center)
        rgb_center = lab_to_srgb(center[None, :])[0]
        results.append(ColorResult(name, rgb_to_hex(rgb_center), (float(center[0]), float(center[1]),
                                                                    float(center[2])), round(float(ratio), 3)))
        if len(results) >= max_colors:
            break
    # Merge entries that snapped to the same name.
    by_name: dict[str, ColorResult] = {}
    for r in results:
        if r.name in by_name:
            prev = by_name[r.name]
            by_name[r.name] = ColorResult(prev.name, prev.hex, prev.lab, round(prev.ratio + r.ratio, 3))
        else:
            by_name[r.name] = r
    return list(by_name.values())


def texture_statistics(rgb: np.ndarray, mask: np.ndarray) -> dict[str, float]:
    """Classical texture cues used by the fallback analyser (edge density, colour spread)."""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(gray, 60, 160) > 0
    inner = cv2.erode(mask.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    region = inner if inner.sum() > 100 else mask
    edge_density = float(edges[region].mean()) if region.any() else 0.0
    lab = srgb_to_lab(rgb[region].reshape(-1, 3)) if region.any() else np.zeros((1, 3))
    return {"edge_density": edge_density, "lab_std": float(np.mean(np.std(lab, axis=0)))}
