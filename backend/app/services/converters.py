"""Translate ORM rows into the plain domain types used by the recommendation/optimisation engines."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain.colors import Lab
from app.domain.taxonomy import SUBCATEGORIES
from app.models import ClothingEmbedding, ClothingItem, OccasionPreference, UserProfile
from app.optimization.utility import LifestyleContext, contexts_from_frequencies
from app.recommendations.types import Garment, GarmentColor, UserPreferences

RECOMMENDABLE_STATUSES = ("ready", "needs_review")


def load_embeddings(db: Session, user_id: uuid.UUID, item_ids: Sequence[uuid.UUID]) -> dict[str, np.ndarray]:
    if not item_ids:
        return {}
    rows = db.execute(
        select(ClothingEmbedding.item_id, ClothingEmbedding.embedding, ClothingEmbedding.model_version)
        .where(ClothingEmbedding.user_id == user_id, ClothingEmbedding.item_id.in_(item_ids))
        .order_by(ClothingEmbedding.created_at.desc())).all()
    out: dict[str, np.ndarray] = {}
    for item_id, emb, _version in rows:
        out.setdefault(str(item_id), np.asarray(emb, dtype=np.float32))
    return out


def item_to_garment(item: ClothingItem, embedding: np.ndarray | None = None) -> Garment | None:
    if not item.subcategory or item.subcategory not in SUBCATEGORIES:
        return None
    colors = [GarmentColor(c.name, Lab(c.lab_l, c.lab_a, c.lab_b), c.ratio) for c in item.colors]
    return Garment(id=str(item.id), name=item.name, subcategory=item.subcategory, colors=colors,
                   pattern=item.pattern or "solid", formality=item.formality, warmth=item.warmth,
                   comfort=item.comfort, styles=list(item.styles or []), occasions=list(item.occasions or []),
                   fit=item.fit, favorite=item.favorite, wear_count=item.wear_count, last_worn=item.last_worn_at,
                   embedding=embedding)


def load_wardrobe(db: Session, user_id: uuid.UUID, with_embeddings: bool = True) -> list[Garment]:
    items = db.scalars(
        select(ClothingItem).options(selectinload(ClothingItem.colors))
        .where(ClothingItem.user_id == user_id, ClothingItem.status.in_(RECOMMENDABLE_STATUSES))
        .order_by(ClothingItem.created_at)).all()
    embeddings = load_embeddings(db, user_id, [i.id for i in items]) if with_embeddings else {}
    garments = [item_to_garment(i, embeddings.get(str(i.id))) for i in items]
    return [g for g in garments if g is not None]


def profile_to_preferences(profile: UserProfile | None) -> UserPreferences:
    if profile is None:
        return UserPreferences()
    return UserPreferences(styles=list(profile.styles or []), favorite_colors=list(profile.favorite_colors or []),
                           avoided_colors=list(profile.avoided_colors or []),
                           preferred_fits=dict(profile.preferred_fits or {}),
                           comfort_priority=profile.comfort_priority,
                           wardrobe_preference=profile.wardrobe_preference)


def load_contexts(db: Session, user_id: uuid.UUID) -> list[LifestyleContext]:
    rows = db.scalars(select(OccasionPreference).where(OccasionPreference.user_id == user_id)).all()
    return contexts_from_frequencies({r.occasion: r.frequency for r in rows})
