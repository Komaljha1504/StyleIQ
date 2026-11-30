from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.domain.colors import PALETTE_HEX
from app.domain.taxonomy import FITS, OCCASIONS, PATTERNS, SUBCATEGORIES, Style


class ColorOut(BaseModel):
    name: str
    hex: str
    ratio: float


class AttributeOut(BaseModel):
    attribute: str
    value: str
    confidence: float | None
    source: str
    predicted_value: str | None


class ItemOut(BaseModel):
    id: uuid.UUID
    name: str
    category: str | None
    subcategory: str | None
    subcategory_label: str | None
    slot: str | None
    pattern: str | None
    formality: int | None
    warmth: int | None
    comfort: int | None
    fit: str | None
    styles: list[str]
    occasions: list[str]
    brand: str | None
    size: str | None
    purchase_price: int | None
    purchase_date: date | None
    notes: str | None
    status: str
    favorite: bool
    wear_count: int
    last_worn_at: date | None
    analysis_source: str | None
    model_version: str | None
    processing_error: str | None
    colors: list[ColorOut]
    attributes: list[AttributeOut]
    image_url: str | None
    thumbnail_url: str | None
    needs_review_fields: list[str]
    created_at: datetime


class ItemList(BaseModel):
    items: list[ItemOut]
    total: int


class ItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    subcategory: str | None = None
    pattern: str | None = None
    colors: list[str] | None = Field(default=None, min_length=1, max_length=3)
    formality: int | None = Field(default=None, ge=1, le=5)
    warmth: int | None = Field(default=None, ge=0, le=3)
    comfort: int | None = Field(default=None, ge=1, le=3)
    fit: str | None = None
    styles: list[str] | None = Field(default=None, max_length=3)
    occasions: list[str] | None = None
    brand: str | None = Field(default=None, max_length=80)
    size: str | None = Field(default=None, max_length=20)
    purchase_price: int | None = Field(default=None, ge=0, le=10_000_000)
    purchase_date: date | None = None
    notes: str | None = Field(default=None, max_length=1000)
    favorite: bool | None = None
    mark_reviewed: bool = False

    @field_validator("subcategory")
    @classmethod
    def _sub(cls, v: str | None) -> str | None:
        if v is not None and v not in SUBCATEGORIES:
            raise ValueError("Unknown subcategory")
        return v

    @field_validator("pattern")
    @classmethod
    def _pattern(cls, v: str | None) -> str | None:
        if v is not None and v not in PATTERNS:
            raise ValueError("Unknown pattern")
        return v

    @field_validator("colors")
    @classmethod
    def _colors(cls, v: list[str] | None) -> list[str] | None:
        if v is not None and any(c not in PALETTE_HEX for c in v):
            raise ValueError("Unknown colour name")
        return v

    @field_validator("fit")
    @classmethod
    def _fit(cls, v: str | None) -> str | None:
        if v is not None and v not in FITS:
            raise ValueError("Unknown fit")
        return v

    @field_validator("styles")
    @classmethod
    def _styles(cls, v: list[str] | None) -> list[str] | None:
        allowed = {s.value for s in Style}
        if v is not None and any(s not in allowed for s in v):
            raise ValueError("Unknown style")
        return v

    @field_validator("occasions")
    @classmethod
    def _occasions(cls, v: list[str] | None) -> list[str] | None:
        if v is not None and any(o not in OCCASIONS for o in v):
            raise ValueError("Unknown occasion")
        return v


class UploadResult(BaseModel):
    items: list[ItemOut]
    rejected: list[dict[str, str]]


class SimilarItem(BaseModel):
    item: ItemOut
    similarity: float
    method: Literal["embedding", "attributes"]


class SearchQuery(BaseModel):
    q: str | None = None
    category: str | None = None
    subcategory: str | None = None
    color: str | None = None
    pattern: str | None = None
    style: str | None = None
    occasion: str | None = None
    status: str | None = None
    favorite: bool | None = None
    sort: Literal["newest", "oldest", "most_worn", "least_worn", "name"] = "newest"
    limit: int = Field(default=200, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class JobOut(BaseModel):
    id: uuid.UUID
    kind: str
    status: str
    attempts: int
    error: str | None
