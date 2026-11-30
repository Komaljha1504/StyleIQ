"""Plain data types for the recommendation engine (no ORM / web dependencies => unit-testable)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np

from app.domain.colors import Lab
from app.domain.taxonomy import SUBCATEGORIES, Slot, Subcategory, Tradition


@dataclass(frozen=True)
class GarmentColor:
    name: str
    lab: Lab
    ratio: float


@dataclass
class Garment:
    id: str
    name: str
    subcategory: str
    colors: list[GarmentColor]
    pattern: str = "solid"
    formality: int | None = None
    warmth: int | None = None
    comfort: int | None = None
    styles: list[str] = field(default_factory=list)
    occasions: list[str] = field(default_factory=list)  # user-declared suitability (optional)
    fit: str | None = None
    favorite: bool = False
    wear_count: int = 0
    last_worn: date | None = None
    embedding: np.ndarray | None = None
    is_virtual: bool = False  # a hypothetical purchase candidate
    price: int | None = None

    @property
    def spec(self) -> Subcategory:
        return SUBCATEGORIES[self.subcategory]

    @property
    def slot(self) -> Slot:
        return self.spec.slot

    @property
    def tradition(self) -> Tradition:
        return self.spec.tradition

    @property
    def eff_formality(self) -> int:
        return self.formality if self.formality is not None else self.spec.formality

    @property
    def eff_warmth(self) -> int:
        return self.warmth if self.warmth is not None else self.spec.warmth

    @property
    def eff_comfort(self) -> int:
        return self.comfort if self.comfort is not None else self.spec.comfort

    @property
    def primary_color(self) -> GarmentColor | None:
        return self.colors[0] if self.colors else None


@dataclass
class UserPreferences:
    styles: list[str] = field(default_factory=list)
    favorite_colors: list[str] = field(default_factory=list)
    avoided_colors: list[str] = field(default_factory=list)
    preferred_fits: dict[str, str] = field(default_factory=dict)  # slot -> fit
    comfort_priority: int = 2  # 1 low .. 3 high
    wardrobe_preference: str = "both"


@dataclass
class RequestContext:
    occasion: str
    temperature_c: float | None = None
    raining: bool = False
    want_comfortable: bool = False
    want_minimal: bool = False
    want_formal: bool = False
    color: str | None = None
    include_item_ids: list[str] = field(default_factory=list)
    exclude_item_ids: list[str] = field(default_factory=list)
    style: str | None = None
    today: date | None = None


@dataclass
class FeedbackProfile:
    """Signals learned from a user's likes/dislikes/wears (built by the personalisation module)."""

    item_affinity: dict[str, float] = field(default_factory=dict)  # item id -> [-1, 1]
    pair_affinity: dict[frozenset[str], float] = field(default_factory=dict)
    disliked_signatures: set[str] = field(default_factory=set)
    recently_worn_signatures: set[str] = field(default_factory=set)  # exact outfits worn recently
    recently_shown: dict[str, int] = field(default_factory=dict)  # signature -> times shown recently
    liked_centroid: np.ndarray | None = None  # mean embedding of items in liked outfits
    learned_model: object | None = None  # optional sklearn classifier over component vectors
    learned_weight: float = 0.0  # blend factor for the learned model


@dataclass
class ScoredOutfit:
    items: list[Garment]
    template: str
    score: float  # 0..100
    components: dict[str, float]
    explanation: list[str]
    occasion: str

    @property
    def signature(self) -> str:
        return outfit_signature([g.id for g in self.items])

    @property
    def item_ids(self) -> list[str]:
        return [g.id for g in self.items]

    @property
    def core_signature(self) -> str:
        """Identity of the outfit ignoring optional extras (outer layer, dupatta, accessories).

        Adding a belt to an existing outfit does not create a genuinely new outfit, so rotations and the
        optimiser treat variants sharing a core as one outfit."""
        from app.domain.taxonomy import Slot

        core = [g.id for g in self.items if g.slot in (Slot.TOP, Slot.BOTTOM, Slot.ONE_PIECE, Slot.FOOTWEAR)]
        return outfit_signature(core)


def outfit_signature(item_ids: list[str]) -> str:
    import hashlib

    return hashlib.sha256("|".join(sorted(item_ids)).encode()).hexdigest()
