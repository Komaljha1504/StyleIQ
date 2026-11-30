from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Query, Response

from app.core.deps import CurrentUser, DbSession
from app.schemas.insights import (
    CandidateIn,
    CandidateOut,
    GapReportOut,
    OptimizationOut,
    OptimizationRequest,
    ProductSearchOut,
)
from app.services import analytics_service, insights_service

router = APIRouter(tags=["insights"])


@router.post("/insights/gaps", response_model=GapReportOut)
def run_gaps(user: CurrentUser, db: DbSession) -> GapReportOut:
    return insights_service.run_gap_analysis(db, user)


@router.get("/insights/gaps/latest", response_model=GapReportOut | None)
def latest_gaps(user: CurrentUser, db: DbSession) -> GapReportOut | None:
    return insights_service.latest_gap_report(db, user)


@router.get("/analytics/dashboard")
def dashboard(user: CurrentUser, db: DbSession) -> dict[str, Any]:
    return analytics_service.dashboard(db, user)


@router.get("/shopping/products", response_model=ProductSearchOut)
def products(
    user: CurrentUser,
    db: DbSession,
    subcategory: str | None = None,
    category: str | None = None,
    max_price: int | None = Query(None, ge=0),
    min_price: int | None = Query(None, ge=0),
    color: str | None = None,
    brand: str | None = None,
    style: str | None = None,
    gap_driven: bool = False,
    sort: Literal["compatibility", "price_asc", "price_desc"] = "compatibility",
) -> ProductSearchOut:
    return insights_service.search_products(
        db,
        user,
        subcategory=subcategory,
        category=category,
        max_price=max_price,
        min_price=min_price,
        color=color,
        brand=brand,
        style=style,
        sort=sort,
        gap_driven=gap_driven,
    )


@router.get("/shopping/candidates", response_model=list[CandidateOut])
def candidates(user: CurrentUser, db: DbSession) -> list[CandidateOut]:
    return insights_service.list_candidates(db, user)


@router.post("/shopping/candidates", response_model=CandidateOut, status_code=201)
def add_candidate(user: CurrentUser, db: DbSession, body: CandidateIn) -> CandidateOut:
    return insights_service.add_candidate(db, user, body)


@router.delete("/shopping/candidates/{candidate_id}", status_code=204)
def delete_candidate(user: CurrentUser, db: DbSession, candidate_id: uuid.UUID) -> Response:
    insights_service.delete_candidate(db, user, candidate_id)
    return Response(status_code=204)


@router.post("/optimization/runs", response_model=OptimizationOut)
def optimize(user: CurrentUser, db: DbSession, body: OptimizationRequest) -> OptimizationOut:
    return insights_service.run_optimization(db, user, body)


@router.get("/optimization/runs", response_model=list[OptimizationOut])
def runs(user: CurrentUser, db: DbSession) -> list[OptimizationOut]:
    return insights_service.list_runs(db, user)
