"""Reference data seeding (idempotent): taxonomy table and the demonstration catalogue."""

from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.taxonomy import SUBCATEGORIES
from app.integrations.catalog import get_catalog_provider
from app.models import ClothingSubcategory


def seed_taxonomy(db: Session) -> int:
    rows = [{"code": s.code, "label": s.label, "category": s.category.value, "slot": s.slot.value,
             "tradition": s.tradition.value, "wearer": s.wearer.value, "default_formality": s.formality,
             "default_warmth": s.warmth, "default_comfort": s.comfort} for s in SUBCATEGORIES.values()]
    stmt = insert(ClothingSubcategory).values(rows)
    stmt = stmt.on_conflict_do_update(index_elements=["code"], set_={
        k: getattr(stmt.excluded, k) for k in ("label", "category", "slot", "tradition", "wearer",
                                               "default_formality", "default_warmth", "default_comfort")})
    db.execute(stmt)
    return len(rows)


def seed_reference_data(db: Session) -> None:
    seed_taxonomy(db)
    db.flush()
    get_catalog_provider().sync(db)
