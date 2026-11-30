from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, uuid_pk


class User(Base, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("auth_provider", "external_id", name="uq_users_provider_external"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    auth_provider: Mapped[str] = mapped_column(String(20), default="local", nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profile: Mapped[UserProfile] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserProfile(Base, TimestampMixin):
    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint("comfort_priority BETWEEN 1 AND 3", name="ck_profile_comfort"),
        CheckConstraint("monthly_budget IS NULL OR monthly_budget >= 0", name="ck_profile_budget"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
                                               primary_key=True)
    gender: Mapped[str | None] = mapped_column(String(30))
    wardrobe_preference: Mapped[str] = mapped_column(String(20), default="both", nullable=False)
    lifestyle: Mapped[str | None] = mapped_column(String(40))
    styles: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list, nullable=False)
    favorite_colors: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list, nullable=False)
    avoided_colors: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list, nullable=False)
    preferred_fits: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict, nullable=False)
    sizes: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict, nullable=False)
    comfort_priority: Mapped[int] = mapped_column(SmallInteger, default=2, nullable=False)
    climate: Mapped[str] = mapped_column(String(20), default="warm", nullable=False)
    city: Mapped[str | None] = mapped_column(String(80))
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    monthly_budget: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    onboarding_step: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped[User] = relationship(back_populates="profile")


class OccasionPreference(Base):
    """How often a user dresses for each occasion: the lifestyle weights used by gap analysis."""

    __tablename__ = "occasion_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
                                               primary_key=True)
    occasion: Mapped[str] = mapped_column(String(40), primary_key=True)
    frequency: Mapped[str] = mapped_column(String(20), nullable=False)


class BodyMeasurement(Base):
    """Optional, encrypted-at-application-level body measurements (sensitive personal data)."""

    __tablename__ = "body_measurements"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
                                               primary_key=True)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    consent_given_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())
