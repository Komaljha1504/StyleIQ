"""Candidate generation, ranking and diversity for outfits built from a user's real wardrobe.

Pipeline: item filtering (occasion / weather / exclusions) -> outfit grammar (separates or one-piece,
plus optional outerwear, ethnic layer and one accessory) -> beam search over pre-scored pairs ->
full multi-component scoring -> hard-rule rejection -> de-duplication -> MMR diversity re-ranking.
Nothing here is random: identical inputs produce identical rankings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from itertools import product

import numpy as np

from app.domain.taxonomy import OCCASIONS, Slot, Tradition
from app.recommendations.color_harmony import color_harmony
from app.recommendations.explain import build_explanation, styling_tips
from app.recommendations.scoring import DEFAULT_WEIGHTS, ScoringWeights, VisualContext, pair_compatibility, score_outfit
from app.recommendations.types import (
    FeedbackProfile,
    Garment,
    RequestContext,
    ScoredOutfit,
    UserPreferences,
    outfit_signature,
)

PAIR_BEAM = 45
FOOTWEAR_BEAM = 3
MMR_LAMBDA = 0.72


class RecommendationError(ValueError):
    pass


@dataclass
class GenerationResult:
    outfits: list[ScoredOutfit]
    alternatives: dict[str, list[ScoredOutfit]]
    tips: dict[str, list[str]]
    diagnostics: dict[str, object] = field(default_factory=dict)
    message: str | None = None


def usable_for_occasion(g: Garment, ctx: RequestContext) -> bool:
    occasion = OCCASIONS[ctx.occasion]
    if g.subcategory in occasion.banned_subcategories:
        return False
    if g.slot != Slot.ACCESSORY and not (occasion.formality_min - 1 <= g.eff_formality <= occasion.formality_max + 1):
        return False
    if occasion.traditions.get(g.tradition, 1.0) < 0.3:
        return False
    return not (ctx.temperature_c is not None and ctx.temperature_c >= 32 and g.eff_warmth >= 3)


def _pools(wardrobe: list[Garment], ctx: RequestContext) -> dict[Slot, list[Garment]]:
    excluded = set(ctx.exclude_item_ids)
    pools: dict[Slot, list[Garment]] = {s: [] for s in Slot}
    for g in wardrobe:
        if g.id in excluded:
            continue
        if g.id in ctx.include_item_ids or usable_for_occasion(g, ctx):
            pools[g.slot].append(g)
    anchors = [g for g in wardrobe if g.id in set(ctx.include_item_ids)]
    anchored_slots: set[Slot] = set()
    for a in anchors:
        if a.slot in anchored_slots and a.slot != Slot.ACCESSORY:
            raise RecommendationError(f"Two anchor items share the {a.slot.value} slot")
        anchored_slots.add(a.slot)
    for slot in anchored_slots:
        pools[slot] = [a for a in anchors if a.slot == slot]
    if Slot.ONE_PIECE in anchored_slots:
        pools[Slot.TOP], pools[Slot.BOTTOM] = [], []
    if anchored_slots & {Slot.TOP, Slot.BOTTOM}:
        pools[Slot.ONE_PIECE] = []
    return pools


def _quick_pair_score(a: Garment, b: Garment) -> float:
    ok, compat = pair_compatibility(a, b)
    if not ok:
        return -1.0
    color, _ = color_harmony([a, b])
    return 0.55 * compat + 0.45 * color


def _bases(pools: dict[Slot, list[Garment]]) -> list[list[Garment]]:
    bases: list[tuple[float, list[Garment]]] = []
    for top, bottom in product(pools[Slot.TOP], pools[Slot.BOTTOM]):
        s = _quick_pair_score(top, bottom)
        if s >= 0:
            bases.append((s, [top, bottom]))
    bases.sort(key=lambda x: -x[0])
    out = [b for _, b in bases[:PAIR_BEAM]]
    out += [[op] for op in pools[Slot.ONE_PIECE]]
    return out


def _with_footwear(base: list[Garment], footwear: list[Garment]) -> list[list[Garment]]:
    ranked = []
    for shoe in footwear:
        scores = [_quick_pair_score(shoe, g) for g in base]
        if min(scores) < 0:
            continue
        ranked.append((float(np.mean(scores)), base + [shoe]))
    ranked.sort(key=lambda x: -x[0])
    return [r for _, r in ranked[:FOOTWEAR_BEAM]]


def _best_extras(core: list[Garment], pool: list[Garment], k: int) -> list[Garment]:
    ranked = []
    for extra in pool:
        scores = [_quick_pair_score(extra, g) for g in core]
        if min(scores) >= 0:
            ranked.append((float(np.mean(scores)), extra))
    ranked.sort(key=lambda x: -x[0])
    return [g for _, g in ranked[:k]]


def _optional_extensions(core: list[Garment], pools: dict[Slot, list[Garment]]) -> list[list[Garment]]:
    """Variants of a core outfit with an optional outer layer, ethnic layer and one accessory.

    Only the few best-matching extras per slot are tried, which bounds the search."""
    layers = [core]
    has_ethnic = any(g.tradition in (Tradition.ETHNIC, Tradition.FUSION) and g.slot in (Slot.TOP, Slot.ONE_PIECE)
                     for g in core)
    for outer in _best_extras(core, pools[Slot.OUTERWEAR], 3):
        layers.append(core + [outer])
    if has_ethnic:
        for layer in _best_extras(core, pools[Slot.LAYER], 2):
            layers.append(core + [layer])
    variants = list(layers)
    for base in layers:
        for acc in _best_extras(base, pools[Slot.ACCESSORY], 2):
            variants.append(base + [acc])
    return variants


def _jaccard(a: ScoredOutfit, b: ScoredOutfit) -> float:
    sa = {g.id for g in a.items if g.slot != Slot.ACCESSORY}
    sb = {g.id for g in b.items if g.slot != Slot.ACCESSORY}
    return len(sa & sb) / len(sa | sb) if sa | sb else 0.0


def mmr_select(candidates: list[ScoredOutfit], n: int, lam: float = MMR_LAMBDA) -> list[ScoredOutfit]:
    """Maximal Marginal Relevance: trade relevance (score) against similarity to already chosen outfits."""
    remaining = sorted(candidates, key=lambda o: -o.score)
    chosen: list[ScoredOutfit] = []
    while remaining and len(chosen) < n:
        best_idx, best_val = 0, -1e9
        for i, cand in enumerate(remaining):
            sim = max((_jaccard(cand, c) for c in chosen), default=0.0)
            val = lam * cand.score / 100 - (1 - lam) * sim
            if val > best_val:
                best_idx, best_val = i, val
        chosen.append(remaining.pop(best_idx))
    return chosen


def generate_outfits(wardrobe: list[Garment], ctx: RequestContext, prefs: UserPreferences,
                     feedback: FeedbackProfile, n: int = 6, visual: VisualContext | None = None,
                     weights: ScoringWeights = DEFAULT_WEIGHTS, with_alternatives: bool = True,
                     extend_cores: int = 30) -> GenerationResult:
    if ctx.occasion not in OCCASIONS:
        raise RecommendationError(f"Unknown occasion: {ctx.occasion}")
    ctx.today = ctx.today or date.today()
    pools = _pools(wardrobe, ctx)
    diagnostics: dict[str, object] = {"pool_sizes": {s.value: len(v) for s, v in pools.items()}}

    has_base = (pools[Slot.TOP] and pools[Slot.BOTTOM]) or pools[Slot.ONE_PIECE]
    if not has_base or not pools[Slot.FOOTWEAR]:
        missing = []
        if not (pools[Slot.TOP] and pools[Slot.BOTTOM]) and not pools[Slot.ONE_PIECE]:
            if not pools[Slot.TOP]:
                missing.append("tops")
            if not pools[Slot.BOTTOM]:
                missing.append("bottoms")
        if not pools[Slot.FOOTWEAR]:
            missing.append("footwear")
        label = OCCASIONS[ctx.occasion].label.lower()
        return GenerationResult([], {}, {}, diagnostics | {"missing": missing},
                                f"Your wardrobe has no suitable {' or '.join(missing)} for {label} yet.")

    seen: set[str] = set()
    scored: list[ScoredOutfit] = []
    counters = {"evaluated": 0, "rejected": 0}
    anchors = set(ctx.include_item_ids)

    def _evaluate(variant: list[Garment], keep_if_missing_anchor: bool) -> ScoredOutfit | None:
        sig = outfit_signature([g.id for g in variant])
        if sig in seen:
            return None
        seen.add(sig)
        counters["evaluated"] += 1
        if sig in feedback.disliked_signatures or sig in feedback.recently_worn_signatures:
            counters["rejected"] += 1
            return None
        result = score_outfit(variant, ctx, prefs, feedback, visual, weights)
        if not result.valid:
            counters["rejected"] += 1
            return None
        outfit = ScoredOutfit(variant, "one_piece" if variant[0].slot == Slot.ONE_PIECE else "separates",
                              round(result.score * 100, 1), result.components, result.reasons, ctx.occasion)
        complete = anchors <= {g.id for g in variant}
        colour_ok = not ctx.color or any(c.name == ctx.color for g in variant for c in g.colors[:2])
        if complete and colour_ok:
            scored.append(outfit)
        return outfit if (complete or keep_if_missing_anchor) else None

    # Stage 1: score core outfits (base + footwear). Stage 2: extend the best cores with optional layers.
    cores: list[ScoredOutfit] = []
    for base in _bases(pools):
        for outfit in _with_footwear(base, pools[Slot.FOOTWEAR]):
            core = _evaluate(outfit, keep_if_missing_anchor=True)
            if core is not None:
                cores.append(core)
    for core in sorted(cores, key=lambda o: -o.score)[:extend_cores]:
        for variant in _optional_extensions(core.items, pools)[1:]:
            _evaluate(variant, keep_if_missing_anchor=False)
    diagnostics |= {"candidates_evaluated": counters["evaluated"], "rejected": counters["rejected"],
                    "valid": len(scored)}
    if not scored:
        msg = "No outfit satisfied the constraints."
        if ctx.color:
            msg = f"No suitable outfit includes {ctx.color} for this occasion."
        return GenerationResult([], {}, {}, diagnostics, msg)

    # Keep, for each core combination, only its best accessory/outer variant before diversity selection.
    best_by_core: dict[str, ScoredOutfit] = {}
    for o in scored:
        core = outfit_signature([g.id for g in o.items if g.slot in (Slot.TOP, Slot.BOTTOM, Slot.ONE_PIECE,
                                                                        Slot.FOOTWEAR)])
        if core not in best_by_core or o.score > best_by_core[core].score:
            best_by_core[core] = o
    candidates = list(best_by_core.values())
    chosen = mmr_select(candidates, n)
    for o in chosen:
        o.explanation = build_explanation(o, ctx)
    alternatives: dict[str, list[ScoredOutfit]] = {}
    tips: dict[str, list[str]] = {}
    chosen_sigs = {o.signature for o in chosen}
    for o in chosen:
        tips[o.signature] = styling_tips(o, pools, ctx)
        if with_alternatives:
            core_ids = {g.id for g in o.items if g.slot != Slot.ACCESSORY}
            alts = [c for c in candidates if c.signature not in chosen_sigs
                    and 0 < len(core_ids & {g.id for g in c.items}) < len(core_ids)]
            alternatives[o.signature] = sorted(alts, key=lambda c: -c.score)[:2]
    return GenerationResult(chosen, alternatives, tips, diagnostics)


def plan_days(wardrobe: list[Garment], contexts: list[RequestContext], prefs: UserPreferences,
              feedback: FeedbackProfile, visual_by_occasion: dict[str, VisualContext] | None = None,
              max_item_uses: int = 2) -> list[ScoredOutfit | None]:
    """Plan one outfit per day with no repeated outfit and bounded reuse of each garment.

    Footwear and accessories may repeat more often (people rotate few pairs of shoes)."""
    usage: dict[str, int] = {}
    plan: list[ScoredOutfit | None] = []
    used_sigs: set[str] = set()
    for ctx in contexts:
        visual = (visual_by_occasion or {}).get(ctx.occasion)
        result = generate_outfits(wardrobe, ctx, prefs, feedback, n=25, visual=visual, with_alternatives=False)
        pick = None
        for cand in sorted(result.outfits, key=lambda o: -o.score):
            if cand.signature in used_sigs:
                continue
            limited = [g for g in cand.items if g.slot not in (Slot.FOOTWEAR, Slot.ACCESSORY)]
            if all(usage.get(g.id, 0) < max_item_uses for g in limited):
                pick = cand
                break
        if pick is None and result.outfits:
            pick = min((o for o in result.outfits if o.signature not in used_sigs),
                       key=lambda o: sum(usage.get(g.id, 0) for g in o.items), default=None)
        if pick is not None:
            used_sigs.add(pick.signature)
            for g in pick.items:
                usage[g.id] = usage.get(g.id, 0) + 1
        plan.append(pick)
    return plan
