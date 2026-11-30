from __future__ import annotations

import uuid

from fastapi import APIRouter, Response

from app.core.deps import CurrentUser, DbSession
from app.schemas.outfits import (
    CustomOutfitRequest,
    FeedbackRequest,
    HistoryEntry,
    OutfitOut,
    PlanDay,
    PlanRequest,
    RecommendationRequest,
    RecommendationResponse,
    SaveRequest,
    WearRequest,
)
from app.services import recommendation_service as svc

router = APIRouter(prefix="/outfits", tags=["outfits"])


@router.post("/recommendations", response_model=RecommendationResponse)
def recommend(user: CurrentUser, db: DbSession, body: RecommendationRequest) -> RecommendationResponse:
    return svc.recommend(db, user, body)


@router.post("/plan", response_model=list[PlanDay])
def plan(user: CurrentUser, db: DbSession, body: PlanRequest) -> list[PlanDay]:
    return svc.plan(db, user, body.occasion, body.days, body.start_date)


@router.post("/custom", response_model=OutfitOut, status_code=201)
def custom(user: CurrentUser, db: DbSession, body: CustomOutfitRequest) -> OutfitOut:
    return svc.score_custom_outfit(db, user, body.item_ids, body.occasion)


@router.get("/saved", response_model=list[OutfitOut])
def saved(user: CurrentUser, db: DbSession) -> list[OutfitOut]:
    return svc.list_saved(db, user)


@router.get("/history", response_model=list[HistoryEntry])
def history(user: CurrentUser, db: DbSession) -> list[HistoryEntry]:
    return svc.history(db, user)


@router.get("/{outfit_id}", response_model=OutfitOut)
def get_outfit(user: CurrentUser, db: DbSession, outfit_id: uuid.UUID) -> OutfitOut:
    return svc.outfits_out(db, user.id, [svc.get_outfit(db, user, outfit_id)])[0]


@router.post("/{outfit_id}/feedback", response_model=OutfitOut)
def feedback(user: CurrentUser, db: DbSession, outfit_id: uuid.UUID, body: FeedbackRequest) -> OutfitOut:
    return svc.set_feedback(db, user, outfit_id, body.kind, body.reasons)


@router.delete("/{outfit_id}/feedback", status_code=204)
def clear_feedback(user: CurrentUser, db: DbSession, outfit_id: uuid.UUID) -> Response:
    svc.clear_feedback(db, user, outfit_id)
    return Response(status_code=204)


@router.post("/{outfit_id}/save", response_model=OutfitOut)
def save(user: CurrentUser, db: DbSession, outfit_id: uuid.UUID, body: SaveRequest | None = None) -> OutfitOut:
    return svc.save_outfit(db, user, outfit_id, body.note if body else None)


@router.delete("/{outfit_id}/save", status_code=204)
def unsave(user: CurrentUser, db: DbSession, outfit_id: uuid.UUID) -> Response:
    svc.unsave_outfit(db, user, outfit_id)
    return Response(status_code=204)


@router.post("/{outfit_id}/wear", response_model=HistoryEntry, status_code=201)
def wear(user: CurrentUser, db: DbSession, outfit_id: uuid.UUID, body: WearRequest | None = None) -> HistoryEntry:
    body = body or WearRequest()
    return svc.mark_worn(db, user, outfit_id, body.worn_on, body.occasion)
