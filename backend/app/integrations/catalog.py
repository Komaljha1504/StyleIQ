"""Shopping catalogue providers.

StyleIQ does not scrape retailers. Product data must come from a legitimate source (an affiliate feed or
partner API such as the Flipkart Affiliate product feeds or Amazon's Creators API, both of which require an
approved affiliate account). Until such credentials exist, the bundled ``DemoCatalogProvider`` serves a
generated, clearly labelled DEMONSTRATION catalogue: product names, brands and prices are illustrative and
are never presented as live listings (every product carries ``is_demo = true`` and the UI says so).

To add a live provider: implement ``CatalogProvider.sync()`` to ingest the feed into ``catalog_products``
offline (never call partner APIs per user request) and set CATALOG_PROVIDER.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.taxonomy import SUBCATEGORIES
from app.models import CatalogProduct
from app.optimization.archetypes import ARCHETYPES

# Illustrative price tiers in INR per subcategory (budget, mid, premium). NOT market data.
DEMO_PRICE_TIERS: dict[str, tuple[int, int, int]] = {
    "tshirt": (399, 799, 1499), "shirt_formal": (799, 1499, 2499), "shirt_casual": (699, 1299, 2199),
    "polo": (599, 1099, 1899), "blouse": (599, 1199, 1999), "crop_top": (399, 699, 1199),
    "jeans": (999, 1799, 2999), "chinos": (899, 1599, 2499), "trousers_formal": (899, 1699, 2799),
    "skirt": (599, 1099, 1899), "joggers": (599, 999, 1699), "sneakers": (1299, 2299, 3999),
    "formal_shoes": (1499, 2499, 3999), "loafers": (1299, 2199, 3499), "juttis": (599, 1199, 2199),
    "kolhapuris": (499, 999, 1799), "flats": (599, 1099, 1799), "heels": (899, 1599, 2699),
    "sports_shoes": (1499, 2499, 4499), "blazer": (1999, 3499, 5999), "denim_jacket": (1299, 1999, 3199),
    "cardigan": (799, 1399, 2299), "sweatshirt": (699, 1199, 1999), "sweater": (899, 1599, 2599),
    "kurta": (599, 1199, 2299), "churidar": (399, 699, 1199), "kurti": (499, 899, 1599),
    "palazzo": (399, 799, 1299), "dupatta": (299, 699, 1299), "nehru_jacket": (999, 1799, 2999),
    "anarkali": (1299, 2299, 3999), "dress_formal": (1299, 2299, 3799), "jumpsuit": (999, 1799, 2799),
    "track_pants": (499, 899, 1499), "sports_top": (399, 699, 1199), "belt": (399, 799, 1499),
    "watch": (999, 1999, 3999),
}
_TIER_NAMES = ("Essential", "Everyday", "Premium")
_ALT_COLORS: dict[str, list[str]] = {
    "white": ["off-white", "light grey"], "black": ["charcoal", "navy"], "navy": ["black", "charcoal"],
    "beige": ["khaki", "olive"], "denim blue": ["black", "grey"], "brown": ["tan", "black"],
    "grey": ["charcoal", "navy"], "maroon": ["bottle green", "navy"], "tan": ["brown", "black"],
    "sky blue": ["white", "lavender"], "olive": ["khaki", "navy"], "cream": ["white", "beige"],
    "gold": ["maroon", "silver"], "silver": ["gold", "black"],
}


@dataclass(frozen=True)
class ProductFilters:
    subcategories: list[str] | None = None
    category_subcategories: list[str] | None = None
    max_price: int | None = None
    min_price: int | None = None
    color: str | None = None
    brand: str | None = None
    style: str | None = None
    wearers: list[str] | None = None
    limit: int = 60


class CatalogProvider(Protocol):
    name: str
    is_demo: bool
    notice: str | None

    def search(self, db: Session, filters: ProductFilters) -> list[CatalogProduct]: ...

    def sync(self, db: Session) -> int: ...


class DemoCatalogProvider:
    name = "demo"
    is_demo = True
    notice = ("Demonstration catalogue: products, brands and prices are illustrative, not live listings. "
              "Connect an affiliate feed to show real products.")

    def generate(self) -> list[dict[str, object]]:
        products = []
        for arch in ARCHETYPES:
            tiers = DEMO_PRICE_TIERS.get(arch.subcategory)
            if tiers is None:
                continue
            colours = [arch.color] + _ALT_COLORS.get(arch.color, [])[:1]
            for colour in colours:
                for tier_name, price in zip(_TIER_NAMES, tiers, strict=True):
                    products.append({
                        "provider": self.name, "external_id": f"{arch.code}-{colour.replace(' ', '_')}-{tier_name}",
                        "title": f"{colour.title()} {SUBCATEGORIES[arch.subcategory].label.lower()}",
                        "brand": f"Demo {tier_name}", "subcategory": arch.subcategory, "color_name": colour,
                        "pattern": arch.pattern, "styles": list(arch.styles), "wearer": arch.wearer.value,
                        "price": price, "currency": "INR", "url": None, "is_demo": True,
                    })
        return products

    def sync(self, db: Session) -> int:
        rows = self.generate()
        stmt = insert(CatalogProduct).values(rows)
        stmt = stmt.on_conflict_do_update(constraint="uq_catalog_provider_external",
                                          set_={"price": stmt.excluded.price, "title": stmt.excluded.title})
        db.execute(stmt)
        return len(rows)

    def search(self, db: Session, filters: ProductFilters) -> list[CatalogProduct]:
        stmt = select(CatalogProduct).where(CatalogProduct.provider == self.name)
        subs = filters.subcategories or filters.category_subcategories
        if subs:
            stmt = stmt.where(CatalogProduct.subcategory.in_(subs))
        if filters.max_price is not None:
            stmt = stmt.where(CatalogProduct.price <= filters.max_price)
        if filters.min_price is not None:
            stmt = stmt.where(CatalogProduct.price >= filters.min_price)
        if filters.color:
            stmt = stmt.where(CatalogProduct.color_name == filters.color)
        if filters.brand:
            stmt = stmt.where(CatalogProduct.brand.ilike(f"%{filters.brand}%"))
        if filters.style:
            stmt = stmt.where(CatalogProduct.styles.any(filters.style))
        if filters.wearers:
            stmt = stmt.where(CatalogProduct.wearer.in_(filters.wearers))
        return list(db.scalars(stmt.order_by(CatalogProduct.price).limit(filters.limit)).all())


def get_catalog_provider() -> CatalogProvider:
    return DemoCatalogProvider()
