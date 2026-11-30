"""Recommendation orchestration: request context, feedback signals, persistence and serialisation."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import UTC, date, datetime, timedelta

import numpy as np
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.computer_vision.registry import registry
from app.core.config import get_settings
from app.core.errors import NotFoundError, ValidationAppError
from app.domain.taxonomy import OCCASIONS, SUBCATEGORIES
from app.integrations.weather import WeatherSnapshot, get_weather_provider
from app.models import (
    ClothingImage,
    ClothingItem,
    Outfit,
    OutfitHistory,
    OutfitItem,
    RecommendationEvent,
    SavedOutfit,
    User,
    UserFeedback,
)
from app.recommendations.generator import GenerationResult, RecommendationError, generate_outfits, plan_days
from app.recommendations.personalization import FeedbackEvent, build_feedback_profile
from app.recommendations.scoring import VisualContext, score_outfit
from app.recommendations.types import FeedbackProfile, Garment, RequestContext, ScoredOutfit, outfit_signature
from app.schemas.outfits import (
    HistoryEntry,
    OutfitItemOut,
    OutfitOut,
    PlanDay,
    RecommendationRequest,
    RecommendationResponse,
)
from app.services.converters import load_wardrobe, profile_to_preferences
from app.services.wardrobe_service import record_wear

# --- Signals -------------------------------------------------------------------------------------

def _weather_for(user: User, req: RecommendationRequest) -> WeatherSnapshot | None:
    if req.temperature_c is not None:
        return WeatherSnapshot(req.temperature_c, req.temperature_c, 0.0, "user")
    profile = user.profile
    if req.use_weather and profile and profile.latitude is not None and profile.longitude is not None:
        return get_weather_provider().current(profile.latitude, profile.longitude)
    return None


def visual_context(wardrobe: list[Garment], occasion: str) -> VisualContext | None:
    """Image-text similarity between each garment and the occasion prompt, min-max normalised per wardrobe."""
    if registry.encoder_status.state != "ready" or registry.classifier is None:
        return None
    embedded = [g for g in wardrobe if g.embedding is not None]
    if len(embedded) < 3:
        return None
    text_vec = registry.classifier.label_embedding("occasion", occasion)  # precomputed at model load
    if text_vec is None:
        return None
    sims = np.array([float(g.embedding @ text_vec) for g in embedded])  # type: ignore[operator]
    lo, hi = float(sims.min()), float(sims.max())
    if hi - lo < 1e-6:
        return None
    return VisualContext(text_vec, {g.id: float((s - lo) / (hi - lo)) for g, s in zip(embedded, sims, strict=True)})


def feedback_profile(db: Session, user: User, wardrobe: list[Garment], extra_shown: set[str] | None = None,
                     today: date | None = None) -> FeedbackProfile:
    today = today or date.today()
    outfit_items: dict[uuid.UUID, list[str]] = {}
    signatures: dict[uuid.UUID, str] = {}
    for oid, iid, sig in db.execute(select(OutfitItem.outfit_id, OutfitItem.item_id, Outfit.signature)
                                    .join(Outfit, Outfit.id == OutfitItem.outfit_id)
                                    .where(Outfit.user_id == user.id)).all():
        outfit_items.setdefault(oid, []).append(str(iid))
        signatures[oid] = sig
    events: list[FeedbackEvent] = []
    for fb in db.scalars(select(UserFeedback).where(UserFeedback.user_id == user.id)).all():
        if fb.outfit_id in outfit_items:
            events.append(FeedbackEvent(outfit_items[fb.outfit_id], fb.kind, signatures[fb.outfit_id],
                                        dict(fb.components or {})))
    for saved in db.scalars(select(SavedOutfit).where(SavedOutfit.user_id == user.id)).all():
        if saved.outfit_id in outfit_items:
            events.append(FeedbackEvent(outfit_items[saved.outfit_id], "save", signatures[saved.outfit_id], {}))
    recent_worn: set[str] = set()
    for h in db.scalars(select(OutfitHistory).where(OutfitHistory.user_id == user.id,
                                                    OutfitHistory.worn_on >= today - timedelta(days=60))).all():
        if h.outfit_id in outfit_items:
            events.append(FeedbackEvent(outfit_items[h.outfit_id], "wore", signatures[h.outfit_id], {}, h.worn_on))
            if (today - h.worn_on).days <= 10:
                recent_worn.add(signatures[h.outfit_id])
    shown = Counter(db.scalars(
        select(Outfit.signature).join(RecommendationEvent, RecommendationEvent.outfit_id == Outfit.id)
        .where(RecommendationEvent.user_id == user.id,
               RecommendationEvent.created_at >= datetime.now(UTC) - timedelta(hours=24))).all())
    for sig in extra_shown or set():
        shown[sig] += 3
    embeddings = {g.id: g.embedding for g in wardrobe if g.embedding is not None}
    return build_feedback_profile(events, recent_worn, dict(shown), embeddings)


# --- Persistence & serialisation -------------------------------------------------------------------

def persist_outfits(db: Session, user_id: uuid.UUID, outfits: list[ScoredOutfit],
                    source: str = "engine") -> dict[str, Outfit]:
    """Upsert many outfits in a constant number of round trips (was ~6 queries per outfit).

    Returns signature -> Outfit row."""
    unique: dict[str, ScoredOutfit] = {}
    for o in outfits:
        unique.setdefault(o.signature, o)
    if not unique:
        return {}
    values = [{"id": uuid.uuid4(), "user_id": user_id, "signature": sig, "occasion": o.occasion,
               "template": o.template, "score": o.score, "components": o.components, "explanation": o.explanation,
               "source": source} for sig, o in unique.items()]
    stmt = insert(Outfit).values(values)
    stmt = stmt.on_conflict_do_update(constraint="uq_outfit_user_signature", set_={
        "occasion": stmt.excluded.occasion, "score": stmt.excluded.score, "components": stmt.excluded.components,
        "explanation": stmt.excluded.explanation, "template": stmt.excluded.template})
    db.execute(stmt)
    rows = {r.signature: r for r in db.scalars(select(Outfit).where(
        Outfit.user_id == user_id, Outfit.signature.in_(list(unique))).execution_options(populate_existing=True))}
    existing = {(r[0], r[1]) for r in db.execute(select(OutfitItem.outfit_id, OutfitItem.item_id).where(
        OutfitItem.outfit_id.in_([r.id for r in rows.values()]))).all()}
    links = [{"outfit_id": rows[sig].id, "item_id": uuid.UUID(g.id), "slot": g.slot.value}
             for sig, o in unique.items() for g in o.items if (rows[sig].id, uuid.UUID(g.id)) not in existing]
    if links:
        db.execute(insert(OutfitItem).values(links).on_conflict_do_nothing())
    return rows


def persist_outfit(db: Session, user_id: uuid.UUID, outfit: ScoredOutfit, source: str = "engine") -> Outfit:
    return persist_outfits(db, user_id, [outfit], source)[outfit.signature]


def _item_cards(db: Session, user_id: uuid.UUID, item_ids: set[uuid.UUID]) -> dict[uuid.UUID, OutfitItemOut]:
    if not item_ids:
        return {}
    items = db.scalars(select(ClothingItem).options(selectinload(ClothingItem.colors))
                       .where(ClothingItem.user_id == user_id, ClothingItem.id.in_(item_ids))).all()
    thumbs = {iid: img_id for iid, img_id in db.execute(
        select(ClothingImage.item_id, ClothingImage.id).where(ClothingImage.item_id.in_(item_ids),
                                                              ClothingImage.kind == "thumbnail")).all()}
    prefix = get_settings().api_prefix
    cards = {}
    for i in items:
        spec = SUBCATEGORIES.get(i.subcategory or "")
        cards[i.id] = OutfitItemOut(
            id=i.id, name=i.name, slot=spec.slot.value if spec else "unknown", subcategory=i.subcategory or "",
            subcategory_label=spec.label if spec else "Unknown", primary_color=i.colors[0].name if i.colors else None,
            primary_hex=i.colors[0].hex if i.colors else None,
            thumbnail_url=f"{prefix}/media/{thumbs[i.id]}" if i.id in thumbs else None)
    return cards


SLOT_ORDER = {"outerwear": 0, "top": 1, "one_piece": 1, "layer": 2, "bottom": 3, "footwear": 4, "accessory": 5}


def outfits_out(db: Session, user_id: uuid.UUID, outfits: list[Outfit],
                tips: dict[str, list[str]] | None = None) -> list[OutfitOut]:
    ids = [o.id for o in outfits]
    links = db.execute(select(OutfitItem.outfit_id, OutfitItem.item_id).where(OutfitItem.outfit_id.in_(ids))).all()
    by_outfit: dict[uuid.UUID, list[uuid.UUID]] = {}
    for oid, iid in links:
        by_outfit.setdefault(oid, []).append(iid)
    cards = _item_cards(db, user_id, {iid for _, iid in links})
    saved = set(db.scalars(select(SavedOutfit.outfit_id).where(SavedOutfit.user_id == user_id,
                                                               SavedOutfit.outfit_id.in_(ids))).all())
    feedback = dict(db.execute(select(UserFeedback.outfit_id, UserFeedback.kind)
                               .where(UserFeedback.user_id == user_id, UserFeedback.outfit_id.in_(ids))).all())
    out = []
    for o in outfits:
        items = sorted((cards[i] for i in by_outfit.get(o.id, []) if i in cards), key=lambda c: SLOT_ORDER.get(c.slot, 9))
        out.append(OutfitOut(id=o.id, occasion=o.occasion,
                             occasion_label=OCCASIONS[o.occasion].label if o.occasion in OCCASIONS else None,
                             score=o.score, components=dict(o.components or {}), explanation=list(o.explanation or []),
                             tips=(tips or {}).get(o.signature, []), items=items, saved=o.id in saved,
                             feedback=feedback.get(o.id), created_at=o.created_at))
    return out


def get_outfit(db: Session, user: User, outfit_id: uuid.UUID) -> Outfit:
    outfit = db.scalar(select(Outfit).where(Outfit.id == outfit_id, Outfit.user_id == user.id))
    if outfit is None:
        raise NotFoundError("Outfit not found")
    return outfit


# --- Use cases -------------------------------------------------------------------------------------

def _context(req: RecommendationRequest, weather: WeatherSnapshot | None) -> RequestContext:
    return RequestContext(occasion=req.occasion,
                          temperature_c=weather.apparent_temperature_c if weather else None,
                          want_comfortable=req.comfortable, want_minimal=req.minimal, want_formal=req.formal,
                          color=req.color, style=req.style,
                          include_item_ids=[str(i) for i in req.include_item_ids],
                          exclude_item_ids=[str(i) for i in req.exclude_item_ids])


def recommend(db: Session, user: User, req: RecommendationRequest) -> RecommendationResponse:
    wardrobe = load_wardrobe(db, user.id)
    owned = {g.id for g in wardrobe}
    missing_anchor = [str(i) for i in req.include_item_ids if str(i) not in owned]
    if missing_anchor:
        raise ValidationAppError("Anchor items must be analysed items in your wardrobe",
                                 details={"item_ids": missing_anchor})
    extra_shown: set[str] = set()
    if req.regenerate:
        last = db.scalar(select(RecommendationEvent.request_id).where(RecommendationEvent.user_id == user.id)
                         .order_by(RecommendationEvent.created_at.desc()).limit(1))
        if last is not None:
            extra_shown = set(db.scalars(select(Outfit.signature).join(
                RecommendationEvent, RecommendationEvent.outfit_id == Outfit.id)
                .where(RecommendationEvent.request_id == last)).all())
    weather = _weather_for(user, req)
    ctx = _context(req, weather)
    prefs = profile_to_preferences(user.profile)
    feedback = feedback_profile(db, user, wardrobe, extra_shown)
    try:
        result: GenerationResult = generate_outfits(wardrobe, ctx, prefs, feedback, n=req.count,
                                                    visual=visual_context(wardrobe, req.occasion))
    except RecommendationError as exc:
        raise ValidationAppError(str(exc)) from exc
    request_id = uuid.uuid4()
    all_outfits = list(result.outfits) + [a for o in result.outfits for a in result.alternatives.get(o.signature, [])]
    persisted = persist_outfits(db, user.id, all_outfits)
    rows = [persisted[o.signature] for o in result.outfits]
    context = {"temperature_c": ctx.temperature_c, "color": req.color, "comfortable": req.comfortable,
               "minimal": req.minimal, "formal": req.formal, "anchors": ctx.include_item_ids}
    if rows:
        db.execute(insert(RecommendationEvent).values([
            {"id": uuid.uuid4(), "user_id": user.id, "request_id": request_id, "outfit_id": row.id,
             "occasion": req.occasion, "rank": rank, "score": outfit.score, "context": context}
            for rank, (outfit, row) in enumerate(zip(result.outfits, rows, strict=True))]))
    # Serialise main outfits and alternatives in one pass (one set of queries for all of them).
    unique_rows = list({r.id: r for r in persisted.values()}.values())
    cards = {o.id: o for o in outfits_out(db, user.id, unique_rows, result.tips)}
    payload = []
    for outfit, row in zip(result.outfits, rows, strict=True):
        card = cards[row.id].model_copy()
        card.alternatives = [cards[persisted[a.signature].id].model_copy(update={"tips": []})
                             for a in result.alternatives.get(outfit.signature, [])]
        payload.append(card)
    weather_info = None
    if weather is not None:
        weather_info = {"temperature_c": weather.temperature_c, "apparent_temperature_c": weather.apparent_temperature_c,
                        "precipitation_mm": weather.precipitation_mm, "source": weather.source}
    return RecommendationResponse(request_id=request_id, occasion=req.occasion, outfits=payload,
                                  weather=weather_info, message=result.message, diagnostics=result.diagnostics)


def score_custom_outfit(db: Session, user: User, item_ids: list[uuid.UUID], occasion: str) -> OutfitOut:
    if occasion not in OCCASIONS:
        raise ValidationAppError("Unknown occasion")
    wardrobe = {g.id: g for g in load_wardrobe(db, user.id)}
    items = [wardrobe.get(str(i)) for i in item_ids]
    if any(g is None for g in items):
        raise ValidationAppError("All items must be analysed items in your wardrobe")
    garments = [g for g in items if g is not None]
    ctx = RequestContext(occasion=occasion)
    result = score_outfit(garments, ctx, profile_to_preferences(user.profile),
                          feedback_profile(db, user, list(wardrobe.values())))
    if not result.valid:
        raise ValidationAppError(f"These items do not work together: {result.reject_reason}")
    outfit = ScoredOutfit(garments, "custom", round(result.score * 100, 1), result.components,
                          [r[0].upper() + r[1:] for r in result.reasons], occasion)
    row = persist_outfit(db, user.id, outfit, source="user")
    return outfits_out(db, user.id, [row])[0]


def set_feedback(db: Session, user: User, outfit_id: uuid.UUID, kind: str, reasons: list[str]) -> OutfitOut:
    outfit = get_outfit(db, user, outfit_id)
    stmt = insert(UserFeedback).values(id=uuid.uuid4(), user_id=user.id, outfit_id=outfit.id, kind=kind,
                                       reasons=reasons, occasion=outfit.occasion, components=outfit.components)
    db.execute(stmt.on_conflict_do_update(constraint="uq_feedback_user_outfit",
                                          set_={"kind": kind, "reasons": reasons, "created_at": func.now()}))
    db.flush()
    return outfits_out(db, user.id, [outfit])[0]


def clear_feedback(db: Session, user: User, outfit_id: uuid.UUID) -> None:
    db.execute(delete(UserFeedback).where(UserFeedback.user_id == user.id, UserFeedback.outfit_id == outfit_id))


def save_outfit(db: Session, user: User, outfit_id: uuid.UUID, note: str | None) -> OutfitOut:
    outfit = get_outfit(db, user, outfit_id)
    db.execute(insert(SavedOutfit).values(user_id=user.id, outfit_id=outfit.id, note=note)
               .on_conflict_do_update(index_elements=["user_id", "outfit_id"], set_={"note": note}))
    db.flush()
    return outfits_out(db, user.id, [outfit])[0]


def unsave_outfit(db: Session, user: User, outfit_id: uuid.UUID) -> None:
    db.execute(delete(SavedOutfit).where(SavedOutfit.user_id == user.id, SavedOutfit.outfit_id == outfit_id))


def list_saved(db: Session, user: User) -> list[OutfitOut]:
    rows = db.scalars(select(Outfit).join(SavedOutfit, SavedOutfit.outfit_id == Outfit.id)
                      .where(SavedOutfit.user_id == user.id).order_by(SavedOutfit.saved_at.desc())).all()
    return outfits_out(db, user.id, list(rows))


def mark_worn(db: Session, user: User, outfit_id: uuid.UUID, worn_on: date | None, occasion: str | None) -> HistoryEntry:
    outfit = get_outfit(db, user, outfit_id)
    day = worn_on or date.today()
    if day > date.today():
        raise ValidationAppError("You cannot log an outfit as worn in the future")
    existing = db.scalar(select(OutfitHistory).where(OutfitHistory.user_id == user.id,
                                                     OutfitHistory.outfit_id == outfit.id,
                                                     OutfitHistory.worn_on == day))
    if existing is None:
        existing = OutfitHistory(user_id=user.id, outfit_id=outfit.id, worn_on=day,
                                 occasion=occasion or outfit.occasion)
        db.add(existing)
        item_ids = list(db.scalars(select(OutfitItem.item_id).where(OutfitItem.outfit_id == outfit.id)).all())
        record_wear(db, user.id, item_ids, day)
        db.flush()
    return HistoryEntry(id=existing.id, worn_on=existing.worn_on, occasion=existing.occasion,
                        outfit=outfits_out(db, user.id, [outfit])[0])


def history(db: Session, user: User, limit: int = 60) -> list[HistoryEntry]:
    rows = db.execute(select(OutfitHistory, Outfit).join(Outfit, Outfit.id == OutfitHistory.outfit_id)
                      .where(OutfitHistory.user_id == user.id)
                      .order_by(OutfitHistory.worn_on.desc(), OutfitHistory.created_at.desc()).limit(limit)).all()
    outs = {o.id: o for o in outfits_out(db, user.id, list({o.id: o for _, o in rows}.values()))}
    return [HistoryEntry(id=h.id, worn_on=h.worn_on, occasion=h.occasion, outfit=outs[o.id]) for h, o in rows]


def plan(db: Session, user: User, occasion: str, days: int, start: date | None) -> list[PlanDay]:
    if occasion not in OCCASIONS:
        raise ValidationAppError("Unknown occasion")
    wardrobe = load_wardrobe(db, user.id)
    start = start or date.today()
    contexts = [RequestContext(occasion=occasion, today=start + timedelta(days=i)) for i in range(days)]
    feedback = feedback_profile(db, user, wardrobe)
    picks = plan_days(wardrobe, contexts, profile_to_preferences(user.profile), feedback,
                      {occasion: v} if (v := visual_context(wardrobe, occasion)) else None)
    out: list[PlanDay] = []
    for i, pick in enumerate(picks):
        card = outfits_out(db, user.id, [persist_outfit(db, user.id, pick)])[0] if pick else None
        out.append(PlanDay(date=start + timedelta(days=i), outfit=card))
    return out


def signature_for(item_ids: list[str]) -> str:
    return outfit_signature(item_ids)
