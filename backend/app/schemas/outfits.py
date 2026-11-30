from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.domain.colors import PALETTE_HEX
from app.domain.taxonomy import OCCASIONS, Style


class RecommendationRequest(BaseModel):
    occasion: str = "everyday_casual"
    count: int = Field(default=6, ge=1, le=12)
    comfortable: bool = False
    minimal: bool = False
    formal: bool = False
    color: str | None = None
    style: str | None = None
    include_item_ids: list[uuid.UUID] = Field(default_factory=list, max_length=4)
    exclude_item_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    temperature_c: float | None = Field(default=None, ge=-30, le=55)
    use_weather: bool = True
    regenerate: bool = False

    @field_validator("occasion")
    @classmethod
    def _occasion(cls, v: str) -> str:
        if v not in OCCASIONS:
            raise ValueError(f"Unknown occasion. Choose one of {sorted(OCCASIONS)}")
        return v

    @field_validator("color")
    @classmethod
    def _color(cls, v: str | None) -> str | None:
        if v is not None and v not in PALETTE_HEX:
            raise ValueError("Unknown colour")
        return v

    @field_validator("style")
    @classmethod
    def _style(cls, v: str | None) -> str | None:
        if v is not None and v not in {s.value for s in Style}:
            raise ValueError("Unknown style")
        return v


class OutfitItemOut(BaseModel):
    id: uuid.UUID
    name: str
    slot: str
    subcategory: str
    subcategory_label: str
    primary_color: str | None
    primary_hex: str | None
    thumbnail_url: str | None


class OutfitOut(BaseModel):
    id: uuid.UUID
    occasion: str | None
    occasion_label: str | None
    score: float | None
    components: dict[str, float]
    explanation: list[str]
    tips: list[str] = Field(default_factory=list)
    items: list[OutfitItemOut]
    saved: bool = False
    feedback: str | None = None
    alternatives: list[OutfitOut] = Field(default_factory=list)
    created_at: datetime | None = None


class RecommendationResponse(BaseModel):
    request_id: uuid.UUID
    occasion: str
    outfits: list[OutfitOut]
    weather: dict[str, object] | None
    message: str | None
    diagnostics: dict[str, object]


class FeedbackRequest(BaseModel):
    kind: Literal["like", "dislike"]
    reasons: list[str] = Field(default_factory=list, max_length=6)


class WearRequest(BaseModel):
    worn_on: date | None = None
    occasion: str | None = None


class SaveRequest(BaseModel):
    note: str | None = Field(default=None, max_length=280)


class CustomOutfitRequest(BaseModel):
    item_ids: list[uuid.UUID] = Field(min_length=2, max_length=7)
    occasion: str = "everyday_casual"


class HistoryEntry(BaseModel):
    id: uuid.UUID
    worn_on: date
    occasion: str | None
    outfit: OutfitOut


class PlanRequest(BaseModel):
    occasion: str = "college"
    days: int = Field(default=5, ge=1, le=14)
    start_date: date | None = None


class PlanDay(BaseModel):
    date: date
    outfit: OutfitOut | None
