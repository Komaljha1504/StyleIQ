from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import EMBEDDING_DIM, Base, TimestampMixin, uuid_pk


class ClothingSubcategory(Base):
    """Taxonomy table seeded from app.domain.taxonomy; enforces referential integrity for items."""

    __tablename__ = "clothing_subcategories"

    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    slot: Mapped[str] = mapped_column(String(20), nullable=False)
    tradition: Mapped[str] = mapped_column(String(20), nullable=False)
    wearer: Mapped[str] = mapped_column(String(20), nullable=False)
    default_formality: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    default_warmth: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    default_comfort: Mapped[int] = mapped_column(SmallInteger, nullable=False)


ITEM_STATUSES = ("processing", "needs_review", "ready", "failed")


class ClothingItem(Base, TimestampMixin):
    __tablename__ = "clothing_items"
    __table_args__ = (
        CheckConstraint("formality IS NULL OR formality BETWEEN 1 AND 5", name="ck_item_formality"),
        CheckConstraint("warmth IS NULL OR warmth BETWEEN 0 AND 3", name="ck_item_warmth"),
        CheckConstraint("comfort IS NULL OR comfort BETWEEN 1 AND 3", name="ck_item_comfort"),
        CheckConstraint("status IN ('processing','needs_review','ready','failed')", name="ck_item_status"),
        CheckConstraint("purchase_price IS NULL OR purchase_price >= 0", name="ck_item_price"),
        Index("ix_items_user_status", "user_id", "status"),
        Index("ix_items_user_category", "user_id", "category"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
                                               nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str | None] = mapped_column(String(30))
    subcategory: Mapped[str | None] = mapped_column(String(40), ForeignKey("clothing_subcategories.code"))
    pattern: Mapped[str | None] = mapped_column(String(30))
    formality: Mapped[int | None] = mapped_column(SmallInteger)
    warmth: Mapped[int | None] = mapped_column(SmallInteger)
    comfort: Mapped[int | None] = mapped_column(SmallInteger)
    fit: Mapped[str | None] = mapped_column(String(20))
    styles: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list, nullable=False)
    occasions: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, nullable=False)
    brand: Mapped[str | None] = mapped_column(String(80))
    size: Mapped[str | None] = mapped_column(String(20))
    purchase_price: Mapped[int | None] = mapped_column(Integer)
    purchase_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="processing", nullable=False)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    wear_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_worn_at: Mapped[date | None] = mapped_column(Date)
    analysis_source: Mapped[str | None] = mapped_column(String(20))  # model | fallback | manual
    model_version: Mapped[str | None] = mapped_column(String(80))
    processing_error: Mapped[str | None] = mapped_column(Text)

    images: Mapped[list[ClothingImage]] = relationship(back_populates="item", cascade="all, delete-orphan",
                                                       order_by="ClothingImage.created_at")
    colors: Mapped[list[ClothingItemColor]] = relationship(back_populates="item", cascade="all, delete-orphan",
                                                           order_by="ClothingItemColor.rank")
    attributes: Mapped[list[ClothingAttribute]] = relationship(back_populates="item", cascade="all, delete-orphan")


class ClothingImage(Base):
    __tablename__ = "clothing_images"

    id: Mapped[uuid.UUID] = uuid_pk()
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clothing_items.id",
                                                                              ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
                                               index=True)
    kind: Mapped[str] = mapped_column(String(20), default="original", nullable=False)  # original | thumbnail
    storage_key: Mapped[str] = mapped_column(String(400), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    phash: Mapped[int | None] = mapped_column(BigInteger)
    mean_lab: Mapped[list[float] | None] = mapped_column(ARRAY(Float))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    item: Mapped[ClothingItem] = relationship(back_populates="images")


class ClothingItemColor(Base):
    __tablename__ = "clothing_item_colors"

    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clothing_items.id",
                                                                              ondelete="CASCADE"), primary_key=True)
    rank: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    hex: Mapped[str] = mapped_column(String(7), nullable=False)
    lab_l: Mapped[float] = mapped_column(Float, nullable=False)
    lab_a: Mapped[float] = mapped_column(Float, nullable=False)
    lab_b: Mapped[float] = mapped_column(Float, nullable=False)
    ratio: Mapped[float] = mapped_column(Float, nullable=False)

    item: Mapped[ClothingItem] = relationship(back_populates="colors")


class ClothingAttribute(Base):
    """Model predictions and user corrections, kept as structured, versioned data."""

    __tablename__ = "clothing_attributes"

    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clothing_items.id",
                                                                              ondelete="CASCADE"), primary_key=True)
    attribute: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(120), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(10), nullable=False)  # model | user | fallback
    predicted_value: Mapped[str | None] = mapped_column(String(120))  # original model value if user corrected
    alternatives: Mapped[list[list[Any]]] = mapped_column(JSONB, default=list, nullable=False)  # [[label, p], ..]
    model_version: Mapped[str | None] = mapped_column(String(80))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())

    item: Mapped[ClothingItem] = relationship(back_populates="attributes")


class AttributeCorrection(Base):
    """Append-only log of user corrections: a labelled dataset for future model evaluation/fine-tuning."""

    __tablename__ = "attribute_corrections"

    id: Mapped[uuid.UUID] = uuid_pk()
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clothing_items.id",
                                                                              ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    attribute: Mapped[str] = mapped_column(String(40), nullable=False)
    old_value: Mapped[str | None] = mapped_column(String(120))
    new_value: Mapped[str] = mapped_column(String(120), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ClothingEmbedding(Base):
    __tablename__ = "clothing_embeddings"

    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clothing_items.id",
                                                                              ondelete="CASCADE"), primary_key=True)
    model_version: Mapped[str] = mapped_column(String(80), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
                                               index=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Job(Base):
    """Durable background job (DB-backed queue claimed with SELECT ... FOR UPDATE SKIP LOCKED)."""

    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_status_created", "status", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
