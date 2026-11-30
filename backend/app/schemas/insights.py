from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.domain.colors import PALETTE_HEX
from app.domain.taxonomy import SUBCATEGORIES


class GapOut(BaseModel):
    gap_type: str
    severity: str
    title: str
    explanation: str
    occasion: str | None
    suggested_subcategory: str | None
    evidence: dict[str, Any]


class CoverageOut(BaseModel):
    occasion: str
    label: str
    days_per_month: float
    weight: float
    needed: int
    good_outfits: int
    coverage: float


class GapReportOut(BaseModel):
    id: uuid.UUID
    utility: float
    summary: str
    item_count: int
    coverage: list[CoverageOut]
    gaps: list[GapOut]
    created_at: datetime


class CandidateIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    subcategory: str
    color_name: str
    pattern: str = "solid"
    price: int = Field(gt=0, le=1_000_000)
    url: str | None = Field(default=None, max_length=500)

    @field_validator("subcategory")
    @classmethod
    def _sub(cls, v: str) -> str:
        if v not in SUBCATEGORIES:
            raise ValueError("Unknown subcategory")
        return v

    @field_validator("color_name")
    @classmethod
    def _color(cls, v: str) -> str:
        if v not in PALETTE_HEX:
            raise ValueError("Unknown colour")
        return v

    @field_validator("url")
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        if v and not v.startswith(("https://", "http://")):
            raise ValueError("URL must start with http(s)://")
        return v


class CandidateOut(CandidateIn):
    id: uuid.UUID


class ProductOut(BaseModel):
    id: uuid.UUID
    provider: str
    title: str
    brand: str
    subcategory: str
    subcategory_label: str
    color_name: str
    color_hex: str
    pattern: str
    price: int
    currency: str
    url: str | None
    is_demo: bool
    compatibility: float | None = None
    compatible_items: int | None = None


class ProductSearchOut(BaseModel):
    products: list[ProductOut]
    provider: str
    is_demo: bool
    notice: str | None


class OptimizationRequest(BaseModel):
    budget: int = Field(ge=0, le=1_000_000)
    max_items: int = Field(default=3, ge=1, le=5)
    include_catalog: bool = True
    include_candidates: bool = True


class PurchaseOut(BaseModel):
    title: str
    source: str
    subcategory: str
    subcategory_label: str
    color_name: str
    color_hex: str
    price: int
    is_demo: bool
    url: str | None
    contexts: dict[str, list[float]]
    enabled_outfits: list[list[str]]
    complements: list[str]
    gaps_addressed: list[str]
    redundancy: float


class OptimizationOut(BaseModel):
    id: uuid.UUID
    status: str
    solver_status: str | None
    budget: int
    total_cost: int
    remaining_budget: int
    baseline_utility: float
    optimized_utility: float
    greedy_utility: float | None
    candidates_considered: int
    duration_ms: int
    summary: str
    purchases: list[PurchaseOut]
    coverage: dict[str, dict[str, float]]
    objective: dict[str, Any]
    uses_demo_data: bool
    created_at: datetime
