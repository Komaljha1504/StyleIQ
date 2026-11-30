from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.domain.colors import PALETTE_HEX
from app.domain.taxonomy import FITS, FREQUENCY_DAYS_PER_MONTH, LIFESTYLE_PRESETS, OCCASIONS, Style

Frequency = Literal["never", "rarely", "monthly", "weekly", "most_days"]
WardrobePreference = Literal["menswear", "womenswear", "both"]
Climate = Literal["hot", "warm", "moderate", "cold_winters"]


def _check_colors(values: list[str]) -> list[str]:
    unknown = [v for v in values if v not in PALETTE_HEX]
    if unknown:
        raise ValueError(f"Unknown colours: {', '.join(unknown)}")
    return list(dict.fromkeys(values))


class ProfileUpdate(BaseModel):
    gender: Literal["woman", "man", "non_binary", "prefer_not_to_say"] | None = None
    wardrobe_preference: WardrobePreference | None = None
    lifestyle: str | None = None
    styles: list[str] | None = Field(default=None, max_length=9)
    favorite_colors: list[str] | None = Field(default=None, max_length=12)
    avoided_colors: list[str] | None = Field(default=None, max_length=12)
    preferred_fits: dict[str, str] | None = None
    sizes: dict[str, str] | None = None
    comfort_priority: int | None = Field(default=None, ge=1, le=3)
    climate: Climate | None = None
    city: str | None = Field(default=None, max_length=80)
    monthly_budget: int | None = Field(default=None, ge=0, le=10_000_000)
    onboarding_step: int | None = Field(default=None, ge=0, le=10)
    onboarding_completed: bool | None = None
    occasion_frequencies: dict[str, Frequency] | None = None

    @field_validator("lifestyle")
    @classmethod
    def _lifestyle(cls, v: str | None) -> str | None:
        if v is not None and v not in LIFESTYLE_PRESETS:
            raise ValueError(f"lifestyle must be one of {sorted(LIFESTYLE_PRESETS)}")
        return v

    @field_validator("styles")
    @classmethod
    def _styles(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        allowed = {s.value for s in Style}
        bad = [s for s in v if s not in allowed]
        if bad:
            raise ValueError(f"Unknown styles: {bad}")
        return list(dict.fromkeys(v))

    @field_validator("favorite_colors", "avoided_colors")
    @classmethod
    def _colors(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else _check_colors(v)

    @field_validator("preferred_fits")
    @classmethod
    def _fits(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        if v is None:
            return v
        for slot, fit in v.items():
            if slot not in ("top", "bottom", "one_piece", "outerwear") or fit not in FITS:
                raise ValueError(f"Invalid fit preference {slot}={fit}")
        return v

    @field_validator("sizes")
    @classmethod
    def _sizes(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        if v is None:
            return v
        allowed = {"top", "bottom", "shoe", "dress", "waist", "kurta"}
        if set(v) - allowed or any(len(s) > 12 for s in v.values()):
            raise ValueError(f"Size keys must be within {sorted(allowed)} and values short")
        return {k: s.strip() for k, s in v.items() if s.strip()}

    @field_validator("occasion_frequencies")
    @classmethod
    def _occasions(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        if v is None:
            return v
        unknown = set(v) - set(OCCASIONS)
        if unknown:
            raise ValueError(f"Unknown occasions: {sorted(unknown)}")
        return v


class ProfileOut(BaseModel):
    gender: str | None
    wardrobe_preference: str
    lifestyle: str | None
    styles: list[str]
    favorite_colors: list[str]
    avoided_colors: list[str]
    preferred_fits: dict[str, str]
    sizes: dict[str, str]
    comfort_priority: int
    climate: str
    city: str | None
    has_location: bool
    monthly_budget: int | None
    currency: str
    onboarding_step: int
    onboarding_completed: bool
    occasion_frequencies: dict[str, str]
    has_body_measurements: bool
    body_measurements_available: bool = Field(description="False when encryption is not configured")


class BodyMeasurements(BaseModel):
    height_cm: float | None = Field(default=None, gt=50, lt=260)
    chest_cm: float | None = Field(default=None, gt=30, lt=250)
    waist_cm: float | None = Field(default=None, gt=30, lt=250)
    hips_cm: float | None = Field(default=None, gt=30, lt=250)
    inseam_cm: float | None = Field(default=None, gt=20, lt=150)
    consent: bool = Field(description="Explicit consent to store this sensitive data")


class TaxonomyOut(BaseModel):
    categories: list[dict[str, str]]
    subcategories: list[dict[str, object]]
    occasions: list[dict[str, object]]
    styles: list[str]
    colors: dict[str, str]
    patterns: list[str]
    fits: list[str]
    lifestyles: dict[str, dict[str, str]]
    frequencies: list[str] = Field(default_factory=lambda: list(FREQUENCY_DAYS_PER_MONTH))
