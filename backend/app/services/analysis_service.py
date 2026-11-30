"""Background garment analysis: CV pipeline results -> structured wardrobe data."""

from __future__ import annotations

import io
import logging
import uuid
from typing import Any

from PIL import Image
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.computer_vision.detector import crop_detection
from app.computer_vision.pipeline import GarmentAnalysis
from app.computer_vision.preprocessing import decode_upload
from app.computer_vision.registry import registry
from app.core.config import get_settings
from app.database.session import session_scope
from app.domain.taxonomy import SUBCATEGORIES
from app.integrations.storage import get_storage
from app.models import ClothingAttribute, ClothingEmbedding, ClothingItem, ClothingItemColor, UserProfile
from app.services import jobs
from app.services.wardrobe_service import DEFAULT_NAME, store_image

logger = logging.getLogger(__name__)


def _user_attr(item: ClothingItem, name: str) -> bool:
    return any(a.attribute == name and a.source == "user" for a in item.attributes)


def _upsert_attr(item: ClothingItem, name: str, value: str, confidence: float | None, source: str,
                 alternatives: list[tuple[str, float]], model_version: str) -> None:
    existing = next((a for a in item.attributes if a.attribute == name), None)
    alts = [[label, float(p)] for label, p in alternatives[:3]]
    if existing is None:
        item.attributes.append(ClothingAttribute(attribute=name, value=value, confidence=confidence, source=source,
                                                 alternatives=alts, model_version=model_version))
    elif existing.source != "user":
        existing.value, existing.confidence, existing.source = value, confidence, source
        existing.alternatives, existing.model_version = alts, model_version


def apply_analysis(db: Session, item: ClothingItem, analysis: GarmentAnalysis) -> None:
    settings = get_settings()
    item.analysis_source = analysis.source
    item.model_version = analysis.model_version
    if not _user_attr(item, "colors") and analysis.colors:
        item.colors.clear()
        db.flush()
        for rank, c in enumerate(analysis.colors):
            item.colors.append(ClothingItemColor(rank=rank, name=c.name, hex=c.hex, lab_l=c.lab[0], lab_a=c.lab[1],
                                                 lab_b=c.lab[2], ratio=c.ratio))
        _upsert_attr(item, "colors", ",".join(c.name for c in analysis.colors), None, analysis.source, [],
                     analysis.model_version)
    if analysis.subcategory is not None and not _user_attr(item, "subcategory"):
        spec = SUBCATEGORIES[analysis.subcategory.value]
        item.subcategory = spec.code
        item.category = spec.category.value
        _upsert_attr(item, "subcategory", spec.code, analysis.subcategory.confidence, analysis.source,
                     analysis.subcategory.alternatives, analysis.model_version)
    if not _user_attr(item, "pattern"):
        item.pattern = analysis.pattern.value
        _upsert_attr(item, "pattern", analysis.pattern.value, analysis.pattern.confidence, analysis.source,
                     analysis.pattern.alternatives, analysis.model_version)
    for field_name in ("formality", "warmth", "comfort"):
        value = getattr(analysis, field_name)
        if value is not None and not _user_attr(item, field_name):
            setattr(item, field_name, value)
    if analysis.styles and not _user_attr(item, "styles"):
        item.styles = [s for s, p in analysis.styles[:2] if p >= 0.12] or [analysis.styles[0][0]]
        _upsert_attr(item, "styles", ",".join(item.styles), analysis.styles[0][1], analysis.source,
                     analysis.styles, analysis.model_version)
    if item.name == DEFAULT_NAME and item.subcategory:
        colour = item.colors[0].name if item.colors else ""
        item.name = f"{colour} {SUBCATEGORIES[item.subcategory].label}".strip().capitalize()[:120]

    if analysis.embedding is not None:
        db.execute(delete(ClothingEmbedding).where(ClothingEmbedding.item_id == item.id,
                                                   ClothingEmbedding.model_version == analysis.model_version))
        db.add(ClothingEmbedding(item_id=item.id, user_id=item.user_id, model_version=analysis.model_version,
                                 embedding=analysis.embedding.astype(float).tolist()))

    low = settings.cv_low_confidence
    messages = []
    if analysis.source == "fallback":
        messages.append("The fashion model is unavailable, so only colours and pattern were detected. "
                        "Please choose the clothing type.")
    if analysis.is_clothing_probability is not None and analysis.is_clothing_probability < 0.5:
        messages.append("This photo may not show a clothing item.")
    confident = (analysis.subcategory is not None and analysis.subcategory.confidence is not None
                 and analysis.subcategory.confidence >= low) or _user_attr(item, "subcategory")
    item.status = "ready" if confident and not messages and item.subcategory else "needs_review"
    item.processing_error = " ".join(messages) or None


def _load_original(item: ClothingItem) -> Image.Image:
    original = next(i for i in item.images if i.kind == "original")
    return Image.open(io.BytesIO(get_storage().get(original.storage_key))).convert("RGB")


def _wardrobe_preference(db: Session, user_id: uuid.UUID) -> str:
    profile = db.get(UserProfile, user_id)
    return profile.wardrobe_preference if profile else "both"


def _split_into_items(db: Session, item: ClothingItem, image: Image.Image) -> list[ClothingItem] | None:
    detector = registry.detector()
    if detector is None:
        item.processing_error = "Multi-item detection is unavailable; analysed as a single item."
        return None
    detections = detector.detect(image)
    if len(detections) < 2:
        return None
    children: list[ClothingItem] = []
    for det in detections:
        crop = crop_detection(image, det)
        buffer = io.BytesIO()
        crop.save(buffer, format="JPEG", quality=92)
        processed = decode_upload(buffer.getvalue())
        child = ClothingItem(user_id=item.user_id, name=DEFAULT_NAME, status="processing", styles=[], occasions=[],
                             notes=f"Detected in a multi-item photo ({det.query.replace('a photo of ', '')}, "
                                   f"score {det.score:.2f})")
        db.add(child)
        db.flush()
        store_image(db, item.user_id, child, processed.data, processed.thumbnail, processed.width,
                    processed.height, processed.phash, processed.mean_lab)
        db.flush()
        db.refresh(child)
        children.append(child)
    return children


def handle_analyze_item(job_id: uuid.UUID, payload: dict[str, Any]) -> None:
    item_id = uuid.UUID(payload["item_id"])
    with session_scope() as db:
        item = db.get(ClothingItem, item_id)
        if item is None:
            return  # deleted before processing
        image = _load_original(item)
        preference = _wardrobe_preference(db, item.user_id)
        targets = [item]
        if payload.get("split"):
            children = _split_into_items(db, item, image)
            if children:
                original_keys = [i.storage_key for i in item.images]
                db.delete(item)
                db.flush()
                for key in original_keys:
                    get_storage().delete(key)
                targets = children
        analyzer = registry.analyzer
        for target in targets:
            target_image = image if target is item else _load_original(target)
            analysis = analyzer.analyze(target_image, preference, get_settings().cv_low_confidence)
            apply_analysis(db, target, analysis)
            logger.info("Analysed item %s via %s in %s", target.id, analysis.source, analysis.timings_ms)


def _on_analysis_failed(db: Session, payload: dict[str, Any], error: str) -> None:
    item = db.get(ClothingItem, uuid.UUID(payload["item_id"]))
    if item is not None:
        item.status = "failed"
        item.processing_error = "Image analysis failed. You can retry or enter the details manually."


jobs.register_handler("analyze_item", handle_analyze_item)
jobs.register_failure_hook("analyze_item", _on_analysis_failed)
