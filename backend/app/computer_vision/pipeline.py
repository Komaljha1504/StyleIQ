"""Garment analysis pipeline: segmentation -> colours -> embedding -> zero-shot attributes.

``ModelGarmentAnalyzer`` uses FashionSigLIP. ``FallbackGarmentAnalyzer`` is used when the model
cannot be loaded (no network to download weights, CV disabled, out of memory). The fallback still
performs real pixel analysis (segmentation, colours, texture-based pattern estimate) but leaves the
category for the user to confirm; results are explicitly marked ``source="fallback"``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np
from PIL import Image

from app.computer_vision.color import ColorResult, extract_colors, texture_statistics
from app.computer_vision.embedder import FashionEncoder
from app.computer_vision.segmentation import segment_garment
from app.computer_vision.zero_shot import ZeroShotClassifier
from app.domain.taxonomy import SUBCATEGORIES, subcategories_for_wearer


@dataclass
class AttributePrediction:
    value: str
    confidence: float | None
    alternatives: list[tuple[str, float]] = field(default_factory=list)


@dataclass
class GarmentAnalysis:
    source: str  # model | fallback
    model_version: str
    subcategory: AttributePrediction | None
    category: str | None
    pattern: AttributePrediction
    styles: list[tuple[str, float]]
    colors: list[ColorResult]
    formality: int | None
    warmth: int | None
    comfort: int | None
    embedding: np.ndarray | None
    is_clothing_probability: float | None
    segmentation_method: str
    timings_ms: dict[str, float]


class GarmentAnalyzer(Protocol):
    source: str
    model_version: str

    def analyze(self, image: Image.Image, wardrobe_preference: str | None = None,
                low_confidence: float = 0.45) -> GarmentAnalysis: ...


def _timed(timings: dict[str, float], key: str, start: float) -> float:
    now = time.perf_counter()
    timings[key] = round((now - start) * 1000, 1)
    return now


class ModelGarmentAnalyzer:
    source = "model"

    def __init__(self, encoder: FashionEncoder, classifier: ZeroShotClassifier) -> None:
        self.encoder = encoder
        self.classifier = classifier
        self.model_version = f"{encoder.info.version}+zs1/{encoder.info.image_backend}"

    def embed(self, image: Image.Image) -> np.ndarray:
        return self.encoder.encode_images([image])[0]

    def analyze(self, image: Image.Image, wardrobe_preference: str | None = None,
                low_confidence: float = 0.45) -> GarmentAnalysis:
        timings: dict[str, float] = {}
        t = time.perf_counter()
        seg = segment_garment(image)
        t = _timed(timings, "segmentation", t)
        colors = extract_colors(seg.rgb, seg.mask)
        t = _timed(timings, "colors", t)
        embedding = self.embed(image)
        t = _timed(timings, "embedding", t)

        allowed = {s.code for s in subcategories_for_wearer(wardrobe_preference)}
        sub_pred = self.classifier.predict(embedding, "subcategory", allowed=allowed)
        pattern_pred = self.classifier.predict(embedding, "pattern")
        style_pred = self.classifier.predict(embedding, "style", top_k=3)
        formality_probs = self.classifier.predict_aggregated(embedding, "formality")
        clothing_probs = self.classifier.predict_aggregated(embedding, "is_clothing")
        _timed(timings, "zero_shot", t)

        sub = SUBCATEGORIES[sub_pred.label]
        formal_shift = (formality_probs.get("formal", 0.5) - 0.5) * 2  # -1 .. 1
        formality = int(np.clip(round(sub.formality + formal_shift * 0.75), 1, 5))
        pattern_value = pattern_pred.label
        # Pixel evidence overrides a weak "patterned" guess when the garment is clearly one flat colour.
        if pattern_value != "solid" and pattern_pred.confidence < 0.5 and colors and colors[0].ratio > 0.85:
            pattern_value = "solid"

        return GarmentAnalysis(
            source=self.source, model_version=self.model_version,
            subcategory=AttributePrediction(sub.code, sub_pred.confidence, sub_pred.ranking),
            category=sub.category.value,
            pattern=AttributePrediction(pattern_value, pattern_pred.confidence, pattern_pred.ranking),
            styles=style_pred.ranking, colors=colors, formality=formality, warmth=sub.warmth,
            comfort=sub.comfort, embedding=embedding, is_clothing_probability=clothing_probs.get("clothing"),
            segmentation_method=seg.method, timings_ms=timings,
        )


class FallbackGarmentAnalyzer:
    source = "fallback"
    model_version = "opencv-fallback-1"

    def analyze(self, image: Image.Image, wardrobe_preference: str | None = None,
                low_confidence: float = 0.45) -> GarmentAnalysis:
        timings: dict[str, float] = {}
        t = time.perf_counter()
        seg = segment_garment(image)
        t = _timed(timings, "segmentation", t)
        colors = extract_colors(seg.rgb, seg.mask)
        stats = texture_statistics(seg.rgb, seg.mask)
        _timed(timings, "colors", t)
        dominant = colors[0].ratio if colors else 1.0
        patterned = stats["edge_density"] > 0.09 or (len(colors) >= 2 and dominant < 0.6)
        pattern = AttributePrediction("printed" if patterned else "solid", None)
        return GarmentAnalysis(
            source=self.source, model_version=self.model_version, subcategory=None, category=None,
            pattern=pattern, styles=[], colors=colors, formality=None, warmth=None, comfort=None, embedding=None,
            is_clothing_probability=None, segmentation_method=seg.method, timings_ms=timings,
        )
