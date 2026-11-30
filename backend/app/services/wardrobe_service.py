"""Wardrobe management: uploads, CRUD, corrections, search and visual similarity."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import date

import numpy as np
from sqlalchemy import Select, delete, func, or_, select, text
from sqlalchemy.orm import Session, selectinload

from app.computer_vision.preprocessing import decode_upload, is_duplicate
from app.computer_vision.registry import registry
from app.core.config import get_settings
from app.core.errors import NotFoundError, ValidationAppError
from app.domain.colors import PALETTE_HEX, delta_e2000, hex_to_rgb, srgb_to_lab
from app.domain.taxonomy import SUBCATEGORIES
from app.integrations.storage import get_storage
from app.models import (
    AttributeCorrection,
    ClothingAttribute,
    ClothingEmbedding,
    ClothingImage,
    ClothingItem,
    ClothingItemColor,
    Outfit,
    OutfitItem,
    User,
)
from app.schemas.wardrobe import AttributeOut, ColorOut, ItemOut, ItemUpdate, SearchQuery
from app.services import jobs

logger = logging.getLogger(__name__)
DEFAULT_NAME = "New item"
CORRECTABLE = ("subcategory", "pattern", "colors", "formality", "warmth", "comfort", "styles")


def _api(path: str) -> str:
    return f"{get_settings().api_prefix}{path}"


def needs_review_fields(item: ClothingItem) -> list[str]:
    if item.status == "processing":
        return []
    fields = [] if item.subcategory else ["subcategory"]
    threshold = get_settings().cv_low_confidence
    for attr in item.attributes:
        if (attr.source == "model" and attr.confidence is not None and attr.confidence < threshold
                and attr.attribute not in fields):
            fields.append(attr.attribute)
    return fields if item.status == "needs_review" else []


def item_out(item: ClothingItem) -> ItemOut:
    original = next((i for i in item.images if i.kind == "original"), None)
    thumb = next((i for i in item.images if i.kind == "thumbnail"), original)
    spec = SUBCATEGORIES.get(item.subcategory or "")
    return ItemOut(
        id=item.id, name=item.name, category=item.category, subcategory=item.subcategory,
        subcategory_label=spec.label if spec else None, slot=spec.slot.value if spec else None,
        pattern=item.pattern, formality=item.formality, warmth=item.warmth, comfort=item.comfort, fit=item.fit,
        styles=list(item.styles or []), occasions=list(item.occasions or []), brand=item.brand, size=item.size,
        purchase_price=item.purchase_price, purchase_date=item.purchase_date, notes=item.notes, status=item.status,
        favorite=item.favorite, wear_count=item.wear_count, last_worn_at=item.last_worn_at,
        analysis_source=item.analysis_source, model_version=item.model_version,
        processing_error=item.processing_error,
        colors=[ColorOut(name=c.name, hex=c.hex, ratio=c.ratio) for c in item.colors],
        attributes=[AttributeOut(attribute=a.attribute, value=a.value, confidence=a.confidence, source=a.source,
                                 predicted_value=a.predicted_value) for a in item.attributes],
        image_url=_api(f"/media/{original.id}") if original else None,
        thumbnail_url=_api(f"/media/{thumb.id}") if thumb else None,
        needs_review_fields=needs_review_fields(item), created_at=item.created_at)


def _item_query(user_id: uuid.UUID) -> Select[tuple[ClothingItem]]:
    return (select(ClothingItem)
            .options(selectinload(ClothingItem.images), selectinload(ClothingItem.colors),
                     selectinload(ClothingItem.attributes))
            .where(ClothingItem.user_id == user_id))


def get_item(db: Session, user: User, item_id: uuid.UUID) -> ClothingItem:
    item = db.scalar(_item_query(user.id).where(ClothingItem.id == item_id))
    if item is None:  # same response whether it does not exist or belongs to someone else
        raise NotFoundError("Item not found")
    return item


@dataclass
class UploadOutcome:
    items: list[ClothingItem]
    rejected: list[dict[str, str]]


def store_image(db: Session, user_id: uuid.UUID, item: ClothingItem, data: bytes, thumb: bytes, width: int,
                height: int, phash: int, mean_lab: tuple[float, float, float] | None = None) -> None:
    storage = get_storage()
    base = f"{user_id}/{item.id}/{uuid.uuid4().hex}"
    storage.put(f"{base}.jpg", data, "image/jpeg")
    storage.put(f"{base}_thumb.jpg", thumb, "image/jpeg")
    db.add_all([
        ClothingImage(item_id=item.id, user_id=user_id, kind="original", storage_key=f"{base}.jpg",
                      content_type="image/jpeg", width=width, height=height, size_bytes=len(data), phash=phash,
                      mean_lab=list(mean_lab) if mean_lab else None),
        ClothingImage(item_id=item.id, user_id=user_id, kind="thumbnail", storage_key=f"{base}_thumb.jpg",
                      content_type="image/jpeg", width=min(width, 480), height=min(height, 480),
                      size_bytes=len(thumb), phash=None),
    ])


def upload_items(db: Session, user: User, files: list[tuple[str, bytes]], split_multiple: bool = False) -> UploadOutcome:
    settings = get_settings()
    if not files:
        raise ValidationAppError("No files were uploaded")
    if len(files) > settings.max_files_per_upload:
        raise ValidationAppError(f"Upload at most {settings.max_files_per_upload} images at a time")
    existing_hashes = db.execute(
        select(ClothingImage.phash, ClothingImage.mean_lab, ClothingImage.item_id)
        .where(ClothingImage.user_id == user.id, ClothingImage.kind == "original",
               ClothingImage.phash.is_not(None))).all()
    created: list[ClothingItem] = []
    rejected: list[dict[str, str]] = []
    batch_hashes: list[tuple[int, tuple[float, float, float]]] = []
    for filename, raw in files:
        try:
            processed = decode_upload(raw)
        except ValidationAppError as exc:
            rejected.append({"filename": filename, "code": exc.code, "message": exc.message})
            continue
        duplicate = next((item_id for phash, lab, item_id in existing_hashes
                          if is_duplicate(phash, lab, processed.phash, processed.mean_lab)), None)
        if duplicate is not None or any(is_duplicate(h, lab, processed.phash, processed.mean_lab)
                                        for h, lab in batch_hashes):
            rejected.append({"filename": filename, "code": "duplicate_image",
                             "message": "This photo is identical to one already in your wardrobe",
                             "existing_item_id": str(duplicate) if duplicate else ""})
            continue
        batch_hashes.append((processed.phash, processed.mean_lab))
        item = ClothingItem(user_id=user.id, name=DEFAULT_NAME, status="processing", styles=[], occasions=[])
        db.add(item)
        db.flush()
        store_image(db, user.id, item, processed.data, processed.thumbnail, processed.width, processed.height,
                    processed.phash, processed.mean_lab)
        jobs.enqueue(db, "analyze_item", {"item_id": str(item.id), "split": split_multiple}, user_id=user.id)
        created.append(item)
    db.flush()
    return UploadOutcome([get_item(db, user, i.id) for i in created], rejected)


def list_items(db: Session, user: User, query: SearchQuery) -> tuple[list[ClothingItem], int]:
    stmt = _item_query(user.id)
    if query.category:
        stmt = stmt.where(ClothingItem.category == query.category)
    if query.subcategory:
        stmt = stmt.where(ClothingItem.subcategory == query.subcategory)
    if query.pattern:
        stmt = stmt.where(ClothingItem.pattern == query.pattern)
    if query.style:
        stmt = stmt.where(ClothingItem.styles.any(query.style))
    if query.occasion:
        stmt = stmt.where(ClothingItem.occasions.any(query.occasion))
    if query.status:
        stmt = stmt.where(ClothingItem.status == query.status)
    if query.favorite is not None:
        stmt = stmt.where(ClothingItem.favorite == query.favorite)
    if query.color:
        stmt = stmt.where(ClothingItem.colors.any(ClothingItemColor.name == query.color))

    if query.q:
        candidates = {i.id: i for i in db.scalars(stmt).unique().all()}
        ranked = semantic_search_ids(db, user, query.q, list(candidates))
        if ranked is not None:
            ordered = [candidates[i] for i in ranked if i in candidates]
            return ordered[query.offset:query.offset + query.limit], len(ordered)
        like = f"%{query.q.strip()}%"
        stmt = stmt.where(or_(ClothingItem.name.ilike(like), ClothingItem.subcategory.ilike(like),
                              ClothingItem.brand.ilike(like), ClothingItem.notes.ilike(like),
                              ClothingItem.colors.any(ClothingItemColor.name.ilike(like))))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    order = {
        "newest": ClothingItem.created_at.desc(), "oldest": ClothingItem.created_at.asc(),
        "most_worn": ClothingItem.wear_count.desc(), "least_worn": ClothingItem.wear_count.asc(),
        "name": ClothingItem.name.asc(),
    }[query.sort]
    items = db.scalars(stmt.order_by(order, ClothingItem.id).offset(query.offset).limit(query.limit)).unique().all()
    return list(items), int(total)


def semantic_search_ids(db: Session, user: User, q: str, candidate_ids: list[uuid.UUID],
                        min_similarity: float = 0.04) -> list[uuid.UUID] | None:
    """Text-to-image search with FashionSigLIP text embeddings over the user's item embeddings (pgvector).

    Returns None when the model is not loaded, so the caller falls back to keyword search."""
    if registry.encoder_status.state != "ready" or registry.encoder is None or not candidate_ids:
        return None
    vector = registry.encoder.encode_texts([f"a photo of {q.strip()}"])[0]
    rows = db.execute(
        select(ClothingEmbedding.item_id, (1 - ClothingEmbedding.embedding.cosine_distance(vector)).label("sim"))
        .where(ClothingEmbedding.user_id == user.id, ClothingEmbedding.item_id.in_(candidate_ids))
        .order_by(ClothingEmbedding.embedding.cosine_distance(vector)).limit(200)).all()
    if not rows:
        return None
    best = float(rows[0][1])
    # SigLIP text-image cosines are small; keep items close to the best match.
    return [item_id for item_id, sim in rows if float(sim) >= max(min_similarity, best - 0.05)]


def _set_attribute(db: Session, item: ClothingItem, attribute: str, value: str, user: User) -> None:
    current = next((a for a in item.attributes if a.attribute == attribute), None)
    old_value = current.value if current else None
    if old_value == value:
        if current is not None and current.source == "model":
            current.source = "user"  # user confirmed the prediction
            current.confidence = 1.0
        return
    db.add(AttributeCorrection(item_id=item.id, user_id=user.id, attribute=attribute, old_value=old_value,
                               new_value=value, model_version=item.model_version))
    if current is None:
        item.attributes.append(ClothingAttribute(attribute=attribute, value=value, source="user", confidence=1.0))
    else:
        if current.source != "user":
            current.predicted_value = current.value
        current.value, current.source, current.confidence = value, "user", 1.0


def _colors_from_names(names: list[str]) -> list[ClothingItemColor]:
    ratios = {1: [1.0], 2: [0.65, 0.35], 3: [0.55, 0.3, 0.15]}[len(names)]
    out = []
    for rank, (name, ratio) in enumerate(zip(names, ratios, strict=True)):
        lab = srgb_to_lab(np.array([hex_to_rgb(PALETTE_HEX[name])]))[0]
        out.append(ClothingItemColor(rank=rank, name=name, hex=PALETTE_HEX[name], lab_l=float(lab[0]),
                                     lab_a=float(lab[1]), lab_b=float(lab[2]), ratio=ratio))
    return out


def update_item(db: Session, user: User, item: ClothingItem, update: ItemUpdate) -> ClothingItem:
    # Edits are allowed while processing: analysis never overwrites user-confirmed attributes.
    data = update.model_dump(exclude_unset=True, exclude={"mark_reviewed", "colors"})
    if update.subcategory and update.subcategory != item.subcategory:
        # The type changed (usually correcting the model). Formality/warmth/comfort inferred for the old type
        # would be wrong for the new one, so reset them to the new type's defaults unless the user explicitly
        # changed them in this same request.
        spec = SUBCATEGORIES[update.subcategory]
        for attr, default in (("formality", spec.formality), ("warmth", spec.warmth), ("comfort", spec.comfort)):
            if data.get(attr) is None or data.get(attr) == getattr(item, attr):
                data[attr] = default
    for field_name in ("subcategory", "pattern", "formality", "warmth", "comfort"):
        if field_name in data and data[field_name] is not None:
            _set_attribute(db, item, field_name, str(data[field_name]), user)
    if "styles" in data and data["styles"] is not None:
        _set_attribute(db, item, "styles", ",".join(data["styles"]), user)
    for key, value in data.items():
        setattr(item, key, value)
    if item.subcategory:
        spec = SUBCATEGORIES[item.subcategory]
        item.category = spec.category.value
        item.formality = item.formality or spec.formality
        item.warmth = spec.warmth if item.warmth is None else item.warmth
        item.comfort = item.comfort or spec.comfort
    if update.colors is not None:
        current = ",".join(c.name for c in item.colors)
        new = ",".join(update.colors)
        if current != new:
            _set_attribute(db, item, "colors", new, user)
            item.colors.clear()
            db.flush()
            item.colors.extend(_colors_from_names(update.colors))
    if item.status in ("needs_review", "failed") and item.subcategory and (update.mark_reviewed or update.subcategory):
        item.status = "ready"
        item.processing_error = None
    if item.analysis_source is None:
        item.analysis_source = "manual"
    db.flush()
    db.refresh(item)
    return get_item(db, user, item.id)


def delete_item(db: Session, user: User, item: ClothingItem) -> None:
    outfit_ids = db.scalars(select(OutfitItem.outfit_id).where(OutfitItem.item_id == item.id)).all()
    if outfit_ids:
        db.execute(delete(Outfit).where(Outfit.id.in_(outfit_ids), Outfit.user_id == user.id))
    keys = [img.storage_key for img in item.images]
    db.delete(item)
    db.flush()
    storage = get_storage()
    for key in keys:
        try:
            storage.delete(key)
        except Exception:
            logger.exception("Failed to delete stored image %s", key)


def similar_items(db: Session, user: User, item: ClothingItem, k: int = 6) -> list[tuple[ClothingItem, float, str]]:
    embedding = db.scalar(select(ClothingEmbedding).where(ClothingEmbedding.item_id == item.id)
                          .order_by(ClothingEmbedding.created_at.desc()).limit(1))
    if embedding is not None:
        vector = np.asarray(embedding.embedding, dtype=np.float32)
        # Exact (sequential) scan restricted to this user's items: wardrobes are small, and filtered
        # approximate indexes can silently miss results under selective filters.
        rows = db.execute(
            select(ClothingEmbedding.item_id, (1 - ClothingEmbedding.embedding.cosine_distance(vector)).label("s"))
            .where(ClothingEmbedding.user_id == user.id, ClothingEmbedding.item_id != item.id,
                   ClothingEmbedding.model_version == embedding.model_version)
            .order_by(ClothingEmbedding.embedding.cosine_distance(vector)).limit(k)).all()
        by_id = {i.id: i for i in db.scalars(_item_query(user.id).where(
            ClothingItem.id.in_([r[0] for r in rows]))).all()}
        return [(by_id[r[0]], round(float(r[1]), 4), "embedding") for r in rows if r[0] in by_id]
    # Attribute fallback: same subcategory, nearest primary colour.
    others = db.scalars(_item_query(user.id).where(ClothingItem.id != item.id,
                                                   ClothingItem.category == item.category)).all()
    if not item.colors:
        return [(o, 0.5, "attributes") for o in others[:k]]
    ref = np.array([item.colors[0].lab_l, item.colors[0].lab_a, item.colors[0].lab_b])
    scored = []
    for o in others:
        if not o.colors:
            continue
        de = float(delta_e2000(ref, np.array([o.colors[0].lab_l, o.colors[0].lab_a, o.colors[0].lab_b])))
        sim = max(0.0, 1 - de / 60) * (1.0 if o.subcategory == item.subcategory else 0.7)
        scored.append((o, round(sim, 4), "attributes"))
    return sorted(scored, key=lambda t: -t[1])[:k]


def reanalyze(db: Session, user: User, item: ClothingItem) -> ClothingItem:
    item.status = "processing"
    item.processing_error = None
    jobs.enqueue(db, "analyze_item", {"item_id": str(item.id), "split": False}, user_id=user.id)
    db.flush()
    return item


def record_wear(db: Session, user_id: uuid.UUID, item_ids: list[uuid.UUID], worn_on: date) -> None:
    db.execute(text("""UPDATE clothing_items SET wear_count = wear_count + 1,
                       last_worn_at = GREATEST(COALESCE(last_worn_at, :d), :d)
                       WHERE user_id = :u AND id = ANY(:ids)"""),
               {"d": worn_on, "u": user_id, "ids": list(item_ids)})
