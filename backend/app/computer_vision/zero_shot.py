"""Zero-shot garment attribute classification with FashionSigLIP text prompts.

No fashion classifier is trained here (we have no licensed, labelled dataset yet), so category,
pattern and style labels come from image-text similarity against prompt ensembles. Label text
embeddings are computed once and cached on disk keyed by model + prompt hash. Probabilities are
softmax(logit_scale * cosine) over the label set; confidence = top-1 probability.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.computer_vision.embedder import FashionEncoder
from app.domain.taxonomy import OCCASIONS, PATTERNS, STYLE_PROMPTS, SUBCATEGORIES

logger = logging.getLogger(__name__)

SUBCATEGORY_TEMPLATES = ("{p}", "a product photo of {l}", "{l}, clothing item")


@dataclass(frozen=True)
class LabelSet:
    name: str
    labels: list[str]
    embeddings: np.ndarray  # (L, D) mean of prompt-ensemble embeddings, re-normalised


@dataclass(frozen=True)
class Prediction:
    label: str
    confidence: float
    ranking: list[tuple[str, float]]


def _label_prompts() -> dict[str, dict[str, list[str]]]:
    subcats = {code: [t.format(p=s.zero_shot_prompt, l=s.label.lower()) for t in SUBCATEGORY_TEMPLATES]
               for code, s in SUBCATEGORIES.items()}
    patterns = {k: [v, v.replace("a photo of", "a close-up of")] for k, v in PATTERNS.items()}
    styles = {k: [f"a photo of {v}", f"{v}"] for k, v in STYLE_PROMPTS.items()}
    formality = {"formal": ["a photo of formal elegant dressy clothing"],
                 "casual": ["a photo of casual relaxed everyday clothing"]}
    is_clothing = {"clothing": ["a photo of a clothing item, shoes or a fashion accessory"],
                   "not_clothing": ["a photo of a person's face", "a photo of a room or furniture",
                                    "a photo of food", "a photo of a document or screen"]}
    # Occasion prompts are used by the recommender's visual signal; precomputing them means request handling
    # never has to wait for the encoder while background jobs are embedding images.
    occasions = {code: [o.prompt] for code, o in OCCASIONS.items()}
    return {"subcategory": subcats, "pattern": patterns, "style": styles, "formality": formality,
            "is_clothing": is_clothing, "occasion": occasions}


class ZeroShotClassifier:
    def __init__(self, encoder: FashionEncoder, cache_dir: Path) -> None:
        self.encoder = encoder
        self.label_sets: dict[str, LabelSet] = {}
        prompts = _label_prompts()
        digest = hashlib.sha256(json.dumps(prompts, sort_keys=True).encode()
                                + encoder.model_name.encode()).hexdigest()[:16]
        cache_path = cache_dir / f"label_embeddings_{digest}.npz"
        cached = self._load(cache_path)
        for set_name, label_prompts in prompts.items():
            labels = list(label_prompts)
            if cached is not None and f"{set_name}__emb" in cached:
                emb = cached[f"{set_name}__emb"]
            else:
                emb = np.stack([self._ensemble(label_prompts[label]) for label in labels])
            self.label_sets[set_name] = LabelSet(set_name, labels, emb)
        if cached is None:
            self._save(cache_path)

    def _ensemble(self, prompts: list[str]) -> np.ndarray:
        vectors = self.encoder.encode_texts(prompts)
        mean = vectors.mean(axis=0)
        return mean / np.linalg.norm(mean)

    @staticmethod
    def _load(path: Path) -> dict[str, np.ndarray] | None:
        if not path.exists():
            return None
        try:
            with np.load(path) as data:
                return {k: data[k] for k in data.files}
        except (OSError, ValueError) as exc:
            logger.warning("Ignoring corrupt label cache %s: %s", path, exc)
            return None

    def _save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, **{f"{n}__emb": s.embeddings for n, s in self.label_sets.items()})

    def predict(self, image_embedding: np.ndarray, set_name: str, allowed: set[str] | None = None,
                top_k: int = 5) -> Prediction:
        label_set = self.label_sets[set_name]
        sims = label_set.embeddings @ image_embedding
        logits = self.encoder.logit_scale * sims
        if allowed is not None:
            logits = np.where([label in allowed for label in label_set.labels], logits, -np.inf)
        logits = logits - np.max(logits)
        probs = np.exp(logits)
        probs = probs / probs.sum()
        order = np.argsort(-probs)[:top_k]
        ranking = [(label_set.labels[i], round(float(probs[i]), 4)) for i in order if np.isfinite(logits[i])]
        return Prediction(ranking[0][0], ranking[0][1], ranking)

    def predict_aggregated(self, image_embedding: np.ndarray, set_name: str) -> dict[str, float]:
        """Return the probability of every label in a set (used for formality / is_clothing)."""
        labels = self.label_sets[set_name].labels
        return dict(self.predict(image_embedding, set_name, top_k=len(labels)).ranking)

    def label_embedding(self, set_name: str, label: str) -> np.ndarray | None:
        label_set = self.label_sets.get(set_name)
        if label_set is None or label not in label_set.labels:
            return None
        return label_set.embeddings[label_set.labels.index(label)]

    def text_embedding(self, text: str) -> np.ndarray:
        return self.encoder.encode_texts([text])[0]
