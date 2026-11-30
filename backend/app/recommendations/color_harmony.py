"""Rule-based colour harmony scoring in CIE LCh space.

Encodes widely used styling heuristics as explicit, testable rules:
* fashion neutrals (black, white, grey, beige, navy, denim, olive, brown...) pair with anything;
* at most one or two saturated accent colours;
* analogous (similar hue) and complementary (opposite hue) accents work; ~90 deg apart clashes;
* some light/dark contrast between top and bottom reads as intentional; all-identical is flat
  unless it is a deliberate monochrome/tonal look.
Returns a score in [0, 1] plus human-readable reasons.
"""

from __future__ import annotations

from itertools import combinations

from app.domain.colors import hue_distance, is_neutral
from app.domain.taxonomy import Slot
from app.recommendations.types import Garment, GarmentColor


def _accents(items: list[Garment]) -> list[GarmentColor]:
    accents = []
    for g in items:
        c = g.primary_color
        if c is not None and not is_neutral(c.name, c.lab) and c.lab.chroma >= 18:
            accents.append(c)
    return accents


def color_harmony(items: list[Garment]) -> tuple[float, list[str]]:
    main = [g for g in items if g.slot != Slot.ACCESSORY]
    colored = [g for g in main if g.primary_color is not None]
    if len(colored) < 2:
        return 0.6, []
    reasons: list[str] = []
    accents = _accents(colored)
    score = 0.75

    if not accents:
        score = 0.82
        reasons.append("a neutral palette that is easy to wear")
    elif len(accents) == 1:
        score = 0.9
        reasons.append(f"{accents[0].name} adds a single accent against neutrals")
    else:
        pair_scores = []
        for a, b in combinations(accents, 2):
            d = hue_distance(a.lab.hue, b.lab.hue)
            if a.name == b.name or d < 30:
                pair_scores.append(0.85)  # analogous / tonal
            elif 150 <= d <= 210:
                pair_scores.append(0.7)  # complementary: bold but intentional
            elif 60 <= d <= 120 and min(a.lab.chroma, b.lab.chroma) > 35:
                pair_scores.append(0.25)  # strong clash
            else:
                pair_scores.append(0.5)
        score = sum(pair_scores) / len(pair_scores)
        if len(accents) >= 3:
            score -= 0.15
        if score >= 0.8:
            reasons.append("accent colours are harmonious")
        elif score <= 0.35:
            reasons.append("accent colours clash")

    tops = [g for g in colored if g.slot in (Slot.TOP, Slot.ONE_PIECE)]
    bottoms = [g for g in colored if g.slot == Slot.BOTTOM]
    if tops and bottoms:
        top_c, bottom_c = tops[0].primary_color, bottoms[0].primary_color
        assert top_c is not None and bottom_c is not None
        dl = abs(top_c.lab.l - bottom_c.lab.l)
        if dl >= 25:
            score += 0.06
            reasons.append("good light-dark contrast between top and bottom")
        elif dl < 6 and top_c.name == bottom_c.name and not is_neutral(top_c.name, top_c.lab):
            score -= 0.1  # same saturated colour head to toe rarely reads as intended
    return max(0.0, min(1.0, score)), reasons


def color_name_family(name: str) -> str:
    families = {
        "black": "dark", "charcoal": "dark", "navy": "dark", "chocolate": "dark",
        "white": "light", "off-white": "light", "cream": "light", "light grey": "light",
        "beige": "earth", "khaki": "earth", "camel": "earth", "tan": "earth", "brown": "earth", "olive": "earth",
        "rust": "earth", "grey": "grey", "silver": "grey", "denim blue": "blue", "blue": "blue",
        "sky blue": "blue", "teal": "blue", "turquoise": "blue",
    }
    return families.get(name, "colour")
