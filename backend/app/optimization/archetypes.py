"""Archetypes: versatile, generic garments used to probe which *kind* of item would fill a gap.

Archetypes are hypothetical items (no price, no brand). Gap analysis adds each one virtually to the
wardrobe and measures the change in utility U(W). Prices only enter in budget optimisation, where real
candidates come from the user's own shortlist or a (clearly labelled) catalogue provider.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.colors import named_color_lab
from app.domain.taxonomy import SUBCATEGORIES, Wearer
from app.recommendations.types import Garment, GarmentColor


@dataclass(frozen=True)
class Archetype:
    code: str
    label: str
    subcategory: str
    color: str
    styles: tuple[str, ...]
    pattern: str = "solid"

    @property
    def wearer(self) -> Wearer:
        return SUBCATEGORIES[self.subcategory].wearer


ARCHETYPES: list[Archetype] = [
    Archetype("white_sneakers", "White sneakers", "sneakers", "white", ("casual", "minimalist", "streetwear")),
    Archetype("black_formal_shoes", "Black formal shoes", "formal_shoes", "black", ("formal", "classic")),
    Archetype("brown_loafers", "Brown loafers", "loafers", "brown", ("smart_casual", "classic")),
    Archetype("tan_juttis", "Tan juttis", "juttis", "tan", ("traditional",)),
    Archetype("tan_kolhapuris", "Tan kolhapuris", "kolhapuris", "tan", ("traditional", "casual")),
    Archetype("black_flats", "Black flats", "flats", "black", ("classic", "smart_casual")),
    Archetype("nude_heels", "Beige heels", "heels", "beige", ("formal", "contemporary")),
    Archetype("grey_sports_shoes", "Grey running shoes", "sports_shoes", "grey", ("sporty",)),
    Archetype("white_formal_shirt", "White formal shirt", "shirt_formal", "white", ("formal", "classic")),
    Archetype("sky_formal_shirt", "Light blue formal shirt", "shirt_formal", "sky blue", ("formal", "classic")),
    Archetype("white_tshirt", "White T-shirt", "tshirt", "white", ("casual", "minimalist")),
    Archetype("black_tshirt", "Black T-shirt", "tshirt", "black", ("casual", "minimalist", "streetwear")),
    Archetype("navy_polo", "Navy polo", "polo", "navy", ("smart_casual", "classic")),
    Archetype("olive_casual_shirt", "Olive casual shirt", "shirt_casual", "olive", ("casual", "smart_casual")),
    Archetype("white_blouse", "White blouse", "blouse", "white", ("formal", "smart_casual", "classic")),
    Archetype("black_crop_top", "Black crop top", "crop_top", "black", ("contemporary", "streetwear")),
    Archetype("blue_jeans", "Blue jeans", "jeans", "denim blue", ("casual", "streetwear")),
    Archetype("black_jeans", "Black jeans", "jeans", "black", ("casual", "streetwear", "minimalist")),
    Archetype("beige_chinos", "Beige chinos", "chinos", "beige", ("smart_casual", "classic")),
    Archetype("navy_chinos", "Navy chinos", "chinos", "navy", ("smart_casual", "classic")),
    Archetype("black_formal_trousers", "Black formal trousers", "trousers_formal", "black", ("formal", "classic")),
    Archetype("grey_formal_trousers", "Grey formal trousers", "trousers_formal", "grey", ("formal", "classic")),
    Archetype("black_skirt", "Black skirt", "skirt", "black", ("classic", "smart_casual")),
    Archetype("black_joggers", "Black joggers", "joggers", "black", ("casual", "sporty")),
    Archetype("navy_blazer", "Navy blazer", "blazer", "navy", ("formal", "smart_casual", "classic")),
    Archetype("denim_jacket", "Denim jacket", "denim_jacket", "denim blue", ("casual", "streetwear")),
    Archetype("beige_cardigan", "Beige cardigan", "cardigan", "beige", ("classic", "minimalist")),
    Archetype("grey_sweatshirt", "Grey sweatshirt", "sweatshirt", "grey", ("casual", "sporty")),
    Archetype("navy_sweater", "Navy sweater", "sweater", "navy", ("classic", "smart_casual")),
    Archetype("white_kurta", "White kurta", "kurta", "white", ("traditional", "minimalist")),
    Archetype("navy_kurta", "Navy kurta", "kurta", "navy", ("traditional",)),
    Archetype("maroon_kurta", "Maroon kurta", "kurta", "maroon", ("traditional",)),
    Archetype("cream_churidar", "Cream churidar", "churidar", "cream", ("traditional",)),
    Archetype("white_kurti", "White kurti", "kurti", "white", ("traditional", "casual")),
    Archetype("beige_palazzo", "Beige palazzo", "palazzo", "beige", ("traditional", "casual")),
    Archetype("gold_dupatta", "Gold dupatta", "dupatta", "gold", ("traditional",)),
    Archetype("maroon_nehru_jacket", "Maroon Nehru jacket", "nehru_jacket", "maroon", ("traditional", "formal")),
    Archetype("maroon_anarkali", "Maroon anarkali", "anarkali", "maroon", ("traditional",)),
    Archetype("black_formal_dress", "Black formal dress", "dress_formal", "black", ("formal", "contemporary")),
    Archetype("navy_jumpsuit", "Navy jumpsuit", "jumpsuit", "navy", ("contemporary", "smart_casual")),
    Archetype("black_track_pants", "Black track pants", "track_pants", "black", ("sporty",)),
    Archetype("black_sports_top", "Black sports tee", "sports_top", "black", ("sporty",)),
    Archetype("brown_belt", "Brown leather belt", "belt", "brown", ("classic",)),
    Archetype("silver_watch", "Silver watch", "watch", "silver", ("classic", "formal")),
]


def archetype_garment(arch: Archetype, price: int | None = None, item_id: str | None = None) -> Garment:
    lab = named_color_lab(arch.color)
    return Garment(id=item_id or f"virtual:{arch.code}", name=arch.label, subcategory=arch.subcategory,
                   colors=[GarmentColor(arch.color, lab, 1.0)], pattern=arch.pattern, styles=list(arch.styles),
                   is_virtual=True, price=price)


def archetypes_for(wardrobe_preference: str | None) -> list[Archetype]:
    if wardrobe_preference in (None, "both", "all"):
        return ARCHETYPES
    allowed = {Wearer.UNISEX, Wearer.MENSWEAR if wardrobe_preference == "menswear" else Wearer.WOMENSWEAR}
    return [a for a in ARCHETYPES if a.wearer in allowed]
