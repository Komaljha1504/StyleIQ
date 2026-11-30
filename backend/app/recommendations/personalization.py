"""Feedback-based personalisation.

Two complementary mechanisms:
1. Affinities (works from the first like): items/pairs in liked or worn outfits gain affinity,
   items/pairs in disliked outfits lose it. Disliked exact outfits are never re-recommended.
2. A learned per-user model (scikit-learn LogisticRegression) over the score-component vector,
   trained once the user has at least MIN_LABELS likes+dislikes with both classes present. Its
   like-probability is blended into the score with a weight that grows with data (capped at 0.4),
   so the hand-tuned prior dominates until the model has evidence.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from itertools import combinations

import numpy as np
from sklearn.linear_model import LogisticRegression

from app.recommendations.types import FeedbackProfile

COMPONENT_KEYS = ("category", "color", "pattern", "style", "occasion", "preference", "comfort", "weather",
                  "visual", "novelty", "personal", "minimal")
MIN_LABELS = 8
MIN_PER_CLASS = 3


@dataclass(frozen=True)
class FeedbackEvent:
    item_ids: list[str]
    kind: str  # like | dislike | wore | save
    signature: str
    components: dict[str, float]
    when: date | None = None


def component_vector(components: dict[str, float]) -> np.ndarray:
    return np.array([components.get(k, 0.5) for k in COMPONENT_KEYS], dtype=np.float64)


def train_like_model(events: list[FeedbackEvent]) -> tuple[LogisticRegression | None, float]:
    labelled = [e for e in events if e.kind in ("like", "dislike") and e.components]
    likes = sum(e.kind == "like" for e in labelled)
    dislikes = len(labelled) - likes
    if len(labelled) < MIN_LABELS or likes < MIN_PER_CLASS or dislikes < MIN_PER_CLASS:
        return None, 0.0
    x = np.stack([component_vector(e.components) for e in labelled])
    y = np.array([1 if e.kind == "like" else 0 for e in labelled])
    model = LogisticRegression(C=1.0, class_weight="balanced", max_iter=500).fit(x, y)
    return model, min(0.4, len(labelled) / 50)


def predict_like_probability(model: object, components: dict[str, float]) -> float | None:
    if not isinstance(model, LogisticRegression):
        return None
    return float(model.predict_proba(component_vector(components)[None, :])[0, 1])


def build_feedback_profile(events: list[FeedbackEvent], worn_recent_signatures: set[str],
                           recently_shown: dict[str, int],
                           item_embeddings: dict[str, np.ndarray] | None = None) -> FeedbackProfile:
    item_scores: dict[str, list[float]] = defaultdict(list)
    pair_scores: dict[frozenset[str], list[float]] = defaultdict(list)
    weights = {"like": 1.0, "save": 0.8, "wore": 0.6, "dislike": -1.0}
    disliked: set[str] = set()
    liked_items: set[str] = set()
    for e in events:
        w = weights.get(e.kind, 0.0)
        if e.kind == "dislike":
            disliked.add(e.signature)
        elif w > 0:
            liked_items.update(e.item_ids)
        for item in e.item_ids:
            item_scores[item].append(w * 0.5)  # items are only partly responsible for an outfit's verdict
        for pair in combinations(sorted(e.item_ids), 2):
            pair_scores[frozenset(pair)].append(w)
    centroid = None
    if item_embeddings:
        vecs = [item_embeddings[i] for i in liked_items if i in item_embeddings]
        if len(vecs) >= 2:
            mean = np.mean(vecs, axis=0)
            centroid = mean / np.linalg.norm(mean)
    model, weight = train_like_model(events)
    return FeedbackProfile(
        item_affinity={k: float(np.clip(np.mean(v), -1, 1)) for k, v in item_scores.items()},
        pair_affinity={k: float(np.clip(np.mean(v), -1, 1)) for k, v in pair_scores.items()},
        disliked_signatures=disliked,
        recently_worn_signatures=worn_recent_signatures,
        recently_shown=recently_shown,
        liked_centroid=centroid,
        learned_model=model,
        learned_weight=weight,
    )
