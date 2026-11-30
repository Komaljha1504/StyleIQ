from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ValidationAppError
from app.core.security import decrypt_json, encrypt_json
from app.domain.colors import PALETTE_HEX
from app.domain.taxonomy import CATEGORY_LABELS, FITS, LIFESTYLE_PRESETS, OCCASIONS, PATTERNS, SUBCATEGORIES, Style
from app.integrations.weather import get_weather_provider
from app.models import BodyMeasurement, OccasionPreference, User, UserProfile
from app.schemas.profile import BodyMeasurements, ProfileOut, ProfileUpdate, TaxonomyOut


def _frequencies(db: Session, user: User) -> dict[str, str]:
    rows = db.scalars(select(OccasionPreference).where(OccasionPreference.user_id == user.id)).all()
    return {r.occasion: r.frequency for r in rows}


def get_profile(db: Session, user: User) -> ProfileOut:
    profile = user.profile or UserProfile(user_id=user.id)
    has_body = db.get(BodyMeasurement, user.id) is not None
    return ProfileOut(
        gender=profile.gender, wardrobe_preference=profile.wardrobe_preference, lifestyle=profile.lifestyle,
        styles=list(profile.styles or []), favorite_colors=list(profile.favorite_colors or []),
        avoided_colors=list(profile.avoided_colors or []), preferred_fits=dict(profile.preferred_fits or {}),
        sizes=dict(profile.sizes or {}), comfort_priority=profile.comfort_priority, climate=profile.climate,
        city=profile.city, has_location=profile.latitude is not None, monthly_budget=profile.monthly_budget,
        currency=profile.currency, onboarding_step=profile.onboarding_step,
        onboarding_completed=profile.onboarding_completed, occasion_frequencies=_frequencies(db, user),
        has_body_measurements=has_body,
        body_measurements_available=bool(get_settings().body_data_encryption_key))


def set_occasion_frequencies(db: Session, user: User, frequencies: dict[str, str]) -> None:
    db.execute(delete(OccasionPreference).where(OccasionPreference.user_id == user.id))
    for occasion, frequency in frequencies.items():
        if frequency != "never":
            db.add(OccasionPreference(user_id=user.id, occasion=occasion, frequency=frequency))


def update_profile(db: Session, user: User, update: ProfileUpdate) -> ProfileOut:
    profile = user.profile
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
        user.profile = profile
    data = update.model_dump(exclude_unset=True)
    frequencies = data.pop("occasion_frequencies", None)
    city = data.pop("city", None) if "city" in data else ...
    if (update.favorite_colors is not None and update.avoided_colors is not None
            and set(update.favorite_colors) & set(update.avoided_colors)):
        raise ValidationAppError("A colour cannot be both a favourite and avoided")
    for key, value in data.items():
        setattr(profile, key, value)
    if city is not ...:
        profile.city = city
        profile.latitude = profile.longitude = None
        if city:
            location = get_weather_provider().geocode(city)
            if location is not None:
                profile.latitude, profile.longitude = location.latitude, location.longitude
    if frequencies is not None:
        set_occasion_frequencies(db, user, frequencies)
    elif update.lifestyle and not _frequencies(db, user):
        set_occasion_frequencies(db, user, LIFESTYLE_PRESETS[update.lifestyle])
    db.flush()
    return get_profile(db, user)


def save_body_measurements(db: Session, user: User, data: BodyMeasurements) -> None:
    if not data.consent:
        raise ValidationAppError("Explicit consent is required to store body measurements")
    payload = data.model_dump(exclude={"consent"}, exclude_none=True)
    existing = db.get(BodyMeasurement, user.id)
    ciphertext = encrypt_json(payload)
    if existing:
        existing.ciphertext = ciphertext
    else:
        db.add(BodyMeasurement(user_id=user.id, ciphertext=ciphertext))


def get_body_measurements(db: Session, user: User) -> dict[str, float] | None:
    row = db.get(BodyMeasurement, user.id)
    return decrypt_json(row.ciphertext) if row else None


def delete_body_measurements(db: Session, user: User) -> None:
    db.execute(delete(BodyMeasurement).where(BodyMeasurement.user_id == user.id))


def taxonomy() -> TaxonomyOut:
    return TaxonomyOut(
        categories=[{"code": c.value, "label": label} for c, label in CATEGORY_LABELS.items()],
        subcategories=[{"code": s.code, "label": s.label, "category": s.category.value, "slot": s.slot.value,
                        "tradition": s.tradition.value, "wearer": s.wearer.value, "formality": s.formality,
                        "warmth": s.warmth, "comfort": s.comfort}
                       for s in SUBCATEGORIES.values()],
        occasions=[{"code": o.code, "label": o.label, "formality_ideal": o.formality_ideal}
                   for o in OCCASIONS.values()],
        styles=[s.value for s in Style], colors=PALETTE_HEX, patterns=list(PATTERNS), fits=list(FITS),
        lifestyles=LIFESTYLE_PRESETS)
