"""Human-readable explanations and styling tips derived from score components (never from an LLM)."""

from __future__ import annotations

from app.domain.taxonomy import OCCASIONS, Slot
from app.recommendations.types import Garment, RequestContext, ScoredOutfit

COMPONENT_PHRASES = {
    "category": "pieces that belong together",
    "color": "colour coordination",
    "pattern": "balanced patterns",
    "style": "a consistent style",
    "occasion": "occasion fit",
    "preference": "your stated preferences",
    "comfort": "comfort",
    "weather": "today's weather",
    "visual": "visual match to the occasion",
    "novelty": "freshness (not worn recently)",
    "personal": "outfits you liked before",
    "minimal": "a minimalist look",
    "learned": "your feedback history",
}


def build_explanation(outfit: ScoredOutfit, ctx: RequestContext) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    for reason in outfit.explanation:
        if reason not in seen:
            lines.append(reason[0].upper() + reason[1:])
            seen.add(reason)
    strongest = sorted(((v, k) for k, v in outfit.components.items() if k in COMPONENT_PHRASES), reverse=True)
    top = [COMPONENT_PHRASES[k] for v, k in strongest[:3] if v >= 0.75]
    if top:
        lines.append("Scores highest on " + ", ".join(top))
    weak = [COMPONENT_PHRASES[k] for v, k in strongest if v < 0.45 and k in ("color", "weather", "comfort",
                                                                              "occasion")]
    if weak:
        lines.append("Trade-off: weaker on " + ", ".join(weak))
    if ctx.include_item_ids:
        anchors = [g.name for g in outfit.items if g.id in ctx.include_item_ids]
        if anchors:
            lines.insert(0, f"Built around your {anchors[0]}")
    fresh = [g for g in outfit.items if g.last_worn is None and not g.is_virtual and g.slot != Slot.ACCESSORY]
    if fresh and len(lines) < 5:
        lines.append(f"Puts your unworn {fresh[0].name} to use")
    return lines[:5]


def styling_tips(outfit: ScoredOutfit, pools: dict[Slot, list[Garment]], ctx: RequestContext) -> list[str]:
    tips: list[str] = []
    slots = {g.slot for g in outfit.items}
    occasion = OCCASIONS[ctx.occasion]
    bold = [g for g in outfit.items if g.pattern not in ("solid", "textured") and g.slot != Slot.ACCESSORY]
    if len(bold) == 1:
        tips.append(f"Let the {bold[0].pattern.replace('_', ' ')} {bold[0].name} be the focal point.")
    if Slot.ACCESSORY not in slots and occasion.formality_ideal >= 3.5:
        owned = [g for g in pools.get(Slot.ACCESSORY, []) if g.subcategory in ("watch", "belt")]
        if owned:
            tips.append(f"Finish the look with your {owned[0].name}.")
    if ctx.temperature_c is not None and ctx.temperature_c < 18 and Slot.OUTERWEAR not in slots:
        tips.append("It's cool out: carry a light layer.")
    top = next((g for g in outfit.items if g.slot == Slot.TOP), None)
    bottom = next((g for g in outfit.items if g.slot == Slot.BOTTOM), None)
    if top and bottom and top.subcategory in ("shirt_formal", "blouse") and occasion.formality_ideal >= 3.5:
        tips.append(f"Tuck the {top.name} in for a sharper silhouette.")
    if top and top.subcategory in ("kurta", "kurti") and Slot.LAYER not in slots and pools.get(Slot.LAYER):
        tips.append("A dupatta or stole would add a festive touch.")
    return tips[:3]
