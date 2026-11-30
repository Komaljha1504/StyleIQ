"""Garment taxonomy, outfit slots, occasions and styles.

This module is the single source of truth for fashion domain knowledge used by the
computer-vision prompts, the recommendation grammar, gap analysis and optimisation.
It is deliberately data-driven so categories can be extended without code changes
elsewhere. The taxonomy covers Western, Indian traditional and fusion clothing for
menswear and womenswear.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Category(StrEnum):
    UPPER_WEAR = "upper_wear"
    LOWER_WEAR = "lower_wear"
    FOOTWEAR = "footwear"
    ACCESSORIES = "accessories"
    DRESSES = "dresses"
    ETHNIC_WEAR = "ethnic_wear"
    OUTERWEAR = "outerwear"
    ACTIVEWEAR = "activewear"


class Slot(StrEnum):
    TOP = "top"
    BOTTOM = "bottom"
    ONE_PIECE = "one_piece"
    FOOTWEAR = "footwear"
    OUTERWEAR = "outerwear"
    LAYER = "layer"  # dupatta / stole
    ACCESSORY = "accessory"


class Tradition(StrEnum):
    WESTERN = "western"
    ETHNIC = "ethnic"
    FUSION = "fusion"  # works in both contexts (e.g. palazzo, juttis)
    NEUTRAL = "neutral"  # accessories / basic footwear


class Wearer(StrEnum):
    UNISEX = "unisex"
    MENSWEAR = "menswear"
    WOMENSWEAR = "womenswear"


@dataclass(frozen=True)
class Subcategory:
    code: str
    label: str
    category: Category
    slot: Slot
    tradition: Tradition
    formality: int  # 1 (very casual) .. 5 (very formal)
    warmth: int  # 0 (very light) .. 3 (heavy)
    comfort: int  # 1 (structured / less comfortable) .. 3 (very comfortable)
    wearer: Wearer = Wearer.UNISEX
    prompt: str = ""  # zero-shot text prompt for the vision-language model
    activewear: bool = False

    @property
    def zero_shot_prompt(self) -> str:
        return self.prompt or f"a photo of {self.label.lower()}"


def _s(code: str, label: str, category: Category, slot: Slot, tradition: Tradition, formality: int,
       warmth: int, comfort: int, wearer: Wearer = Wearer.UNISEX, prompt: str = "",
       activewear: bool = False) -> Subcategory:
    return Subcategory(code, label, category, slot, tradition, formality, warmth, comfort, wearer, prompt,
                       activewear)


C, S, T, W = Category, Slot, Tradition, Wearer

SUBCATEGORIES: dict[str, Subcategory] = {s.code: s for s in [
    # Upper wear
    _s("tshirt", "T-shirt", C.UPPER_WEAR, S.TOP, T.WESTERN, 1, 1, 3, prompt="a photo of a t-shirt"),
    _s("shirt_casual", "Casual shirt", C.UPPER_WEAR, S.TOP, T.WESTERN, 2, 1, 2,
       prompt="a photo of a casual button-up shirt"),
    _s("shirt_formal", "Formal shirt", C.UPPER_WEAR, S.TOP, T.WESTERN, 4, 1, 2,
       prompt="a photo of a formal dress shirt"),
    _s("polo", "Polo shirt", C.UPPER_WEAR, S.TOP, T.WESTERN, 2, 1, 3, prompt="a photo of a polo shirt"),
    _s("blouse", "Blouse / top", C.UPPER_WEAR, S.TOP, T.WESTERN, 3, 1, 2, W.WOMENSWEAR,
       prompt="a photo of a women's blouse top"),
    _s("crop_top", "Crop top", C.UPPER_WEAR, S.TOP, T.WESTERN, 1, 0, 2, W.WOMENSWEAR,
       prompt="a photo of a crop top"),
    _s("tank_top", "Tank top", C.UPPER_WEAR, S.TOP, T.WESTERN, 1, 0, 3, prompt="a photo of a sleeveless tank top"),
    _s("sweatshirt", "Sweatshirt", C.UPPER_WEAR, S.TOP, T.WESTERN, 1, 2, 3, prompt="a photo of a sweatshirt"),
    _s("hoodie", "Hoodie", C.UPPER_WEAR, S.TOP, T.WESTERN, 1, 2, 3, prompt="a photo of a hoodie"),
    _s("sweater", "Sweater", C.UPPER_WEAR, S.TOP, T.WESTERN, 3, 3, 2, prompt="a photo of a knitted sweater"),
    # Lower wear
    _s("jeans", "Jeans", C.LOWER_WEAR, S.BOTTOM, T.FUSION, 2, 2, 2, prompt="a photo of denim jeans"),
    _s("trousers_formal", "Formal trousers", C.LOWER_WEAR, S.BOTTOM, T.WESTERN, 4, 1, 2,
       prompt="a photo of formal tailored trousers"),
    _s("chinos", "Chinos", C.LOWER_WEAR, S.BOTTOM, T.WESTERN, 3, 1, 2, prompt="a photo of chino pants"),
    _s("shorts", "Shorts", C.LOWER_WEAR, S.BOTTOM, T.WESTERN, 1, 0, 3, prompt="a photo of shorts"),
    _s("skirt", "Skirt", C.LOWER_WEAR, S.BOTTOM, T.WESTERN, 3, 1, 2, W.WOMENSWEAR, prompt="a photo of a skirt"),
    _s("leggings", "Leggings", C.LOWER_WEAR, S.BOTTOM, T.FUSION, 1, 1, 3, W.WOMENSWEAR,
       prompt="a photo of leggings"),
    _s("joggers", "Joggers", C.LOWER_WEAR, S.BOTTOM, T.WESTERN, 1, 1, 3, prompt="a photo of jogger pants"),
    _s("cargo_pants", "Cargo pants", C.LOWER_WEAR, S.BOTTOM, T.WESTERN, 1, 1, 3, prompt="a photo of cargo pants"),
    # Outerwear
    _s("denim_jacket", "Denim jacket", C.OUTERWEAR, S.OUTERWEAR, T.WESTERN, 2, 2, 2,
       prompt="a photo of a denim jacket"),
    _s("jacket_casual", "Casual jacket", C.OUTERWEAR, S.OUTERWEAR, T.WESTERN, 2, 2, 2,
       prompt="a photo of a casual jacket"),
    _s("blazer", "Blazer", C.OUTERWEAR, S.OUTERWEAR, T.WESTERN, 5, 2, 1, prompt="a photo of a blazer"),
    _s("coat", "Coat", C.OUTERWEAR, S.OUTERWEAR, T.WESTERN, 4, 3, 2, prompt="a photo of a long coat"),
    _s("cardigan", "Cardigan", C.OUTERWEAR, S.OUTERWEAR, T.WESTERN, 2, 2, 3, prompt="a photo of a cardigan"),
    _s("shrug", "Shrug", C.OUTERWEAR, S.OUTERWEAR, T.FUSION, 2, 1, 3, W.WOMENSWEAR, prompt="a photo of a shrug"),
    # Footwear
    _s("sneakers", "Sneakers", C.FOOTWEAR, S.FOOTWEAR, T.WESTERN, 2, 1, 3, prompt="a photo of sneakers"),
    _s("sports_shoes", "Sports shoes", C.FOOTWEAR, S.FOOTWEAR, T.WESTERN, 1, 1, 3,
       prompt="a photo of running shoes", activewear=True),
    _s("formal_shoes", "Formal shoes", C.FOOTWEAR, S.FOOTWEAR, T.WESTERN, 5, 1, 1,
       prompt="a photo of formal leather oxford shoes"),
    _s("loafers", "Loafers", C.FOOTWEAR, S.FOOTWEAR, T.WESTERN, 4, 1, 2, prompt="a photo of loafers"),
    _s("boots", "Boots", C.FOOTWEAR, S.FOOTWEAR, T.WESTERN, 3, 2, 2, prompt="a photo of boots"),
    _s("sandals", "Sandals", C.FOOTWEAR, S.FOOTWEAR, T.NEUTRAL, 1, 0, 3, prompt="a photo of sandals"),
    _s("flats", "Flats", C.FOOTWEAR, S.FOOTWEAR, T.NEUTRAL, 3, 0, 2, W.WOMENSWEAR,
       prompt="a photo of ballet flats"),
    _s("heels", "Heels", C.FOOTWEAR, S.FOOTWEAR, T.NEUTRAL, 4, 0, 1, W.WOMENSWEAR,
       prompt="a photo of high heels"),
    _s("juttis", "Juttis / mojaris", C.FOOTWEAR, S.FOOTWEAR, T.ETHNIC, 3, 0, 2,
       prompt="a photo of embroidered jutti mojari shoes"),
    _s("kolhapuris", "Kolhapuri chappals", C.FOOTWEAR, S.FOOTWEAR, T.FUSION, 2, 0, 2,
       prompt="a photo of kolhapuri leather chappals"),
    # Accessories
    _s("belt", "Belt", C.ACCESSORIES, S.ACCESSORY, T.NEUTRAL, 3, 0, 3, prompt="a photo of a leather belt"),
    _s("watch", "Watch", C.ACCESSORIES, S.ACCESSORY, T.NEUTRAL, 3, 0, 3, prompt="a photo of a wrist watch"),
    _s("bag", "Bag", C.ACCESSORIES, S.ACCESSORY, T.NEUTRAL, 3, 0, 3, prompt="a photo of a handbag"),
    _s("backpack", "Backpack", C.ACCESSORIES, S.ACCESSORY, T.WESTERN, 1, 0, 3, prompt="a photo of a backpack"),
    _s("sunglasses", "Sunglasses", C.ACCESSORIES, S.ACCESSORY, T.NEUTRAL, 2, 0, 3,
       prompt="a photo of sunglasses"),
    _s("cap", "Cap", C.ACCESSORIES, S.ACCESSORY, T.WESTERN, 1, 0, 3, prompt="a photo of a baseball cap"),
    _s("scarf", "Scarf / stole", C.ACCESSORIES, S.ACCESSORY, T.NEUTRAL, 3, 1, 3, prompt="a photo of a scarf"),
    _s("jewellery", "Jewellery", C.ACCESSORIES, S.ACCESSORY, T.NEUTRAL, 4, 0, 3,
       prompt="a photo of jewellery earrings necklace"),
    # Dresses / one-piece
    _s("dress_casual", "Casual dress", C.DRESSES, S.ONE_PIECE, T.WESTERN, 2, 1, 3, W.WOMENSWEAR,
       prompt="a photo of a casual summer dress"),
    _s("dress_formal", "Formal / party dress", C.DRESSES, S.ONE_PIECE, T.WESTERN, 4, 1, 1, W.WOMENSWEAR,
       prompt="a photo of an elegant evening dress"),
    _s("jumpsuit", "Jumpsuit", C.DRESSES, S.ONE_PIECE, T.WESTERN, 3, 1, 2, W.WOMENSWEAR,
       prompt="a photo of a jumpsuit"),
    # Ethnic wear
    _s("kurta", "Kurta", C.ETHNIC_WEAR, S.TOP, T.ETHNIC, 3, 1, 3, prompt="a photo of an indian kurta"),
    _s("kurti", "Kurti", C.ETHNIC_WEAR, S.TOP, T.FUSION, 2, 1, 3, W.WOMENSWEAR,
       prompt="a photo of a short indian kurti top"),
    _s("sherwani", "Sherwani", C.ETHNIC_WEAR, S.TOP, T.ETHNIC, 5, 2, 1, W.MENSWEAR,
       prompt="a photo of an embroidered indian sherwani"),
    _s("saree", "Saree", C.ETHNIC_WEAR, S.ONE_PIECE, T.ETHNIC, 4, 1, 1, W.WOMENSWEAR,
       prompt="a photo of an indian saree"),
    _s("lehenga", "Lehenga", C.ETHNIC_WEAR, S.ONE_PIECE, T.ETHNIC, 5, 1, 1, W.WOMENSWEAR,
       prompt="a photo of an indian lehenga choli"),
    _s("anarkali", "Anarkali suit", C.ETHNIC_WEAR, S.ONE_PIECE, T.ETHNIC, 4, 1, 2, W.WOMENSWEAR,
       prompt="a photo of an anarkali suit dress"),
    _s("churidar", "Churidar / salwar", C.ETHNIC_WEAR, S.BOTTOM, T.ETHNIC, 3, 1, 3,
       prompt="a photo of churidar salwar pants"),
    _s("palazzo", "Palazzo pants", C.ETHNIC_WEAR, S.BOTTOM, T.FUSION, 2, 1, 3, W.WOMENSWEAR,
       prompt="a photo of wide palazzo pants"),
    _s("dhoti", "Dhoti pants", C.ETHNIC_WEAR, S.BOTTOM, T.ETHNIC, 4, 1, 2, W.MENSWEAR,
       prompt="a photo of indian dhoti pants"),
    _s("dupatta", "Dupatta", C.ETHNIC_WEAR, S.LAYER, T.ETHNIC, 3, 0, 3, W.WOMENSWEAR,
       prompt="a photo of an indian dupatta stole"),
    _s("nehru_jacket", "Nehru jacket", C.ETHNIC_WEAR, S.OUTERWEAR, T.FUSION, 4, 1, 2,
       prompt="a photo of a nehru jacket waistcoat"),
    # Activewear
    _s("sports_top", "Sports top / tee", C.ACTIVEWEAR, S.TOP, T.WESTERN, 1, 0, 3,
       prompt="a photo of a sports gym t-shirt", activewear=True),
    _s("track_pants", "Track pants", C.ACTIVEWEAR, S.BOTTOM, T.WESTERN, 1, 1, 3,
       prompt="a photo of track pants", activewear=True),
]}

CATEGORY_LABELS: dict[Category, str] = {
    C.UPPER_WEAR: "Upper wear",
    C.LOWER_WEAR: "Lower wear",
    C.FOOTWEAR: "Footwear",
    C.ACCESSORIES: "Accessories",
    C.DRESSES: "Dresses & one-piece",
    C.ETHNIC_WEAR: "Ethnic & traditional",
    C.OUTERWEAR: "Outerwear",
    C.ACTIVEWEAR: "Activewear",
}

PATTERNS: dict[str, str] = {
    "solid": "a photo of plain solid colored clothing with no pattern",
    "striped": "a photo of striped clothing",
    "checked": "a photo of checked plaid clothing",
    "floral": "a photo of floral print clothing",
    "printed": "a photo of clothing with an all-over print",
    "graphic": "a photo of clothing with a graphic logo print",
    "embroidered": "a photo of embroidered clothing",
    "polka_dot": "a photo of polka dot clothing",
    "textured": "a photo of textured knit clothing",
}
BOLD_PATTERNS = frozenset({"striped", "checked", "floral", "printed", "graphic", "polka_dot"})


class Style(StrEnum):
    MINIMALIST = "minimalist"
    CASUAL = "casual"
    STREETWEAR = "streetwear"
    FORMAL = "formal"
    SMART_CASUAL = "smart_casual"
    TRADITIONAL = "traditional"
    SPORTY = "sporty"
    CLASSIC = "classic"
    CONTEMPORARY = "contemporary"


STYLE_PROMPTS: dict[str, str] = {
    Style.MINIMALIST: "minimalist clean simple clothing",
    Style.CASUAL: "casual everyday clothing",
    Style.STREETWEAR: "streetwear urban clothing",
    Style.FORMAL: "formal business clothing",
    Style.SMART_CASUAL: "smart casual clothing",
    Style.TRADITIONAL: "traditional indian ethnic clothing",
    Style.SPORTY: "sporty athletic clothing",
    Style.CLASSIC: "classic timeless clothing",
    Style.CONTEMPORARY: "contemporary trendy fashion clothing",
}


@dataclass(frozen=True)
class Occasion:
    code: str
    label: str
    formality_min: int
    formality_max: int
    formality_ideal: float
    traditions: dict[Tradition, float]  # suitability multiplier per tradition
    comfort_weight: float  # how much comfort matters (0..1)
    boldness_tolerance: float  # 0 = muted colours preferred, 1 = bold welcome
    prompt: str
    banned_subcategories: frozenset[str] = field(default_factory=frozenset)
    preferred_styles: tuple[str, ...] = ()


_WESTERN_FIRST = {T.WESTERN: 1.0, T.FUSION: 0.9, T.NEUTRAL: 1.0, T.ETHNIC: 0.55}
_ANY = {T.WESTERN: 1.0, T.FUSION: 1.0, T.NEUTRAL: 1.0, T.ETHNIC: 0.9}
_ETHNIC_FIRST = {T.WESTERN: 0.6, T.FUSION: 0.95, T.NEUTRAL: 1.0, T.ETHNIC: 1.0}
_ACTIVE = frozenset({"sports_top", "track_pants", "sports_shoes"})
_LOUNGE = frozenset({"shorts", "tank_top", "joggers", "track_pants", "sports_top", "crop_top", "hoodie",
                     "sandals", "cap", "sports_shoes", "cargo_pants", "backpack"})

OCCASIONS: dict[str, Occasion] = {o.code: o for o in [
    Occasion("college", "College", 1, 3, 1.8, _ANY, 0.8, 0.7, "a casual college campus outfit",
             frozenset({"sherwani", "lehenga", "blazer", "coat", "heels", "formal_shoes"}),
             (Style.CASUAL, Style.STREETWEAR, Style.MINIMALIST)),
    Occasion("everyday_casual", "Everyday casual", 1, 3, 1.6, _ANY, 0.9, 0.7, "a relaxed everyday casual outfit",
             frozenset({"sherwani", "lehenga", "blazer", "formal_shoes"}), (Style.CASUAL, Style.MINIMALIST)),
    Occasion("office", "Office", 3, 5, 3.8, _WESTERN_FIRST | {T.ETHNIC: 0.75}, 0.5, 0.3,
             "a professional office work outfit", _LOUNGE | frozenset({"lehenga", "sherwani"}),
             (Style.FORMAL, Style.SMART_CASUAL, Style.CLASSIC)),
    Occasion("internship", "Internship", 2, 4, 3.2, _WESTERN_FIRST | {T.ETHNIC: 0.75}, 0.6, 0.4,
             "a smart casual internship outfit", _LOUNGE | frozenset({"lehenga", "sherwani"}),
             (Style.SMART_CASUAL, Style.CLASSIC)),
    Occasion("formal_meeting", "Formal meeting", 4, 5, 4.6, _WESTERN_FIRST | {T.ETHNIC: 0.6}, 0.3, 0.2,
             "a formal business meeting outfit with tailored clothing",
             _LOUNGE | frozenset({"lehenga", "sherwani", "sneakers", "denim_jacket", "jeans"}),
             (Style.FORMAL, Style.CLASSIC)),
    Occasion("party", "Party", 2, 5, 3.2, _ANY, 0.4, 1.0, "a stylish party night outfit",
             _ACTIVE, (Style.CONTEMPORARY, Style.STREETWEAR, Style.SMART_CASUAL)),
    Occasion("dinner", "Dinner outing", 2, 4, 3.0, _ANY, 0.5, 0.7, "a smart dinner date outfit",
             _ACTIVE | frozenset({"shorts", "tank_top", "track_pants"}), (Style.SMART_CASUAL, Style.CLASSIC)),
    Occasion("wedding", "Wedding & celebrations", 3, 5, 4.4, _ETHNIC_FIRST, 0.3, 0.9,
             "a festive indian wedding celebration outfit",
             _LOUNGE | frozenset({"denim_jacket", "jeans", "sneakers"}), (Style.TRADITIONAL, Style.CONTEMPORARY)),
    Occasion("festive", "Festive / pooja", 2, 4, 3.2, _ETHNIC_FIRST, 0.6, 0.8, "a festive indian traditional outfit",
             _ACTIVE | frozenset({"shorts", "tank_top", "crop_top"}), (Style.TRADITIONAL,)),
    Occasion("travel", "Travel", 1, 3, 1.6, _ANY, 1.0, 0.5, "a comfortable travel outfit",
             frozenset({"sherwani", "lehenga", "saree", "heels", "formal_shoes", "blazer", "dress_formal"}),
             (Style.CASUAL, Style.SPORTY, Style.MINIMALIST)),
    Occasion("special_event", "Special event", 3, 5, 4.0, _ANY, 0.4, 0.8, "an elegant outfit for a special event",
             _LOUNGE, (Style.CONTEMPORARY, Style.CLASSIC, Style.FORMAL)),
    Occasion("gym", "Gym & sports", 1, 1, 1.0, {T.WESTERN: 1.0, T.FUSION: 0.6, T.NEUTRAL: 1.0, T.ETHNIC: 0.1},
             1.0, 0.6, "a sporty gym workout outfit",
             frozenset({"jeans", "trousers_formal", "chinos", "formal_shoes", "loafers", "heels", "blazer",
                        "saree", "lehenga", "sherwani", "kurta", "skirt", "dress_formal"}), (Style.SPORTY,)),
]}

# Occasion frequency answers in onboarding -> approximate days per month.
FREQUENCY_DAYS_PER_MONTH: dict[str, float] = {
    "never": 0.0,
    "rarely": 0.5,
    "monthly": 2.0,
    "weekly": 5.0,
    "most_days": 18.0,
}

# Lifestyle presets give sensible starting occasion frequencies (progressive onboarding).
LIFESTYLE_PRESETS: dict[str, dict[str, str]] = {
    "college_student": {"college": "most_days", "everyday_casual": "weekly", "party": "monthly",
                        "dinner": "monthly", "festive": "rarely", "wedding": "rarely", "travel": "rarely"},
    "working_professional": {"office": "most_days", "formal_meeting": "monthly", "everyday_casual": "weekly",
                             "dinner": "monthly", "wedding": "rarely", "festive": "rarely"},
    "hybrid": {"office": "weekly", "everyday_casual": "most_days", "formal_meeting": "monthly",
               "dinner": "monthly", "festive": "rarely"},
    "frequent_traveller": {"travel": "weekly", "everyday_casual": "weekly", "dinner": "monthly",
                           "office": "weekly"},
    "social_event": {"party": "weekly", "dinner": "weekly", "wedding": "monthly", "festive": "monthly",
                     "everyday_casual": "weekly", "special_event": "monthly"},
}

FITS = ("slim", "regular", "relaxed", "oversized")


def subcategory(code: str | None) -> Subcategory | None:
    return SUBCATEGORIES.get(code) if code else None


def subcategories_for_wearer(preference: str | None) -> list[Subcategory]:
    """Return subcategories relevant to a wardrobe preference: menswear, womenswear or both."""
    if preference in (None, "both", "all"):
        return list(SUBCATEGORIES.values())
    wearer = Wearer.MENSWEAR if preference == "menswear" else Wearer.WOMENSWEAR
    return [s for s in SUBCATEGORIES.values() if s.wearer in (Wearer.UNISEX, wearer)]
