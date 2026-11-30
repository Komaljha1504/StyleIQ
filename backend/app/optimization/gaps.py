"""Wardrobe gap analysis: genuine deficiencies relative to the user's lifestyle and preferences.

A gap is reported only with evidence: an occasion the user dresses for that lacks enough good outfits,
an archetype whose addition measurably raises utility, a slot that bottlenecks combinations, a style the
user wants but does not own, missing season-appropriate layers for their climate, or redundancy. Empty
categories that the user's lifestyle does not need are NOT gaps.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import numpy as np

from app.domain.colors import delta_e2000
from app.domain.taxonomy import OCCASIONS, SUBCATEGORIES, Slot
from app.optimization.archetypes import archetype_garment, archetypes_for
from app.optimization.utility import (
    ContextCoverage,
    LifestyleContext,
    evaluate_coverage,
    neutral_feedback,
    outfit_pool,
    select_rotation,
    utility,
)
from app.recommendations.generator import usable_for_occasion
from app.recommendations.types import FeedbackProfile, Garment, RequestContext, ScoredOutfit, UserPreferences

MIN_ARCHETYPE_GAIN = 0.02  # +2 utility points; smaller gains are not worth recommending a purchase


@dataclass
class Gap:
    gap_type: str
    severity: str  # high | medium | low
    title: str
    explanation: str
    occasion: str | None = None
    suggested_subcategory: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass
class MarginalGain:
    gain: float
    per_context: dict[str, tuple[float, float]]  # occasion -> (coverage before, after)
    new_outfits: list[ScoredOutfit]


@dataclass
class GapReport:
    utility: float
    coverages: list[ContextCoverage]
    gaps: list[Gap]
    versatility: dict[str, int]  # item id -> number of selected rotation outfits it appears in
    summary: str


def marginal_gain(wardrobe: list[Garment], coverages: list[ContextCoverage], new_items: list[Garment],
                  prefs: UserPreferences, feedback: FeedbackProfile) -> MarginalGain:
    """Utility gain from adding hypothetical items (only outfits that use a new item need generating)."""
    extended = wardrobe + new_items
    total = 0.0
    per_context: dict[str, tuple[float, float]] = {}
    new_selected: list[ScoredOutfit] = []
    for cov in coverages:
        probe = RequestContext(occasion=cov.context.occasion)
        if not all(usable_for_occasion(g, probe) for g in new_items):
            continue
        new_pool, _, _ = outfit_pool(extended, cov.context.occasion, prefs, feedback,
                                     include=[g.id for g in new_items], n=cov.context.need + 4)
        if not new_pool:
            continue
        selected, quality = select_rotation(cov.pool + new_pool, cov.context)
        after = min(1.0, quality / cov.context.need)
        if after > cov.coverage + 1e-9:
            total += cov.context.weight * (after - cov.coverage)
            per_context[cov.context.occasion] = (round(cov.coverage, 3), round(after, 3))
            ids = {g.id for g in new_items}
            new_selected += [o for o in selected if ids & set(o.item_ids)]
    return MarginalGain(round(total, 4), per_context, new_selected)


def _bottleneck(wardrobe: list[Garment], occasion: str) -> tuple[str | None, dict[str, int]]:
    probe = RequestContext(occasion=occasion)
    counts = Counter(g.slot.value for g in wardrobe if usable_for_occasion(g, probe))
    separates = min(counts.get("top", 0), counts.get("bottom", 0))
    if counts.get("one_piece", 0) == 0 and separates == 0:
        missing = "top" if counts.get("top", 0) == 0 else "bottom"
        return missing, dict(counts)
    if counts.get("footwear", 0) == 0:
        return "footwear", dict(counts)
    candidates = {"top": counts.get("top", 0), "bottom": counts.get("bottom", 0),
                  "footwear": counts.get("footwear", 0) * 2}
    return min(candidates, key=lambda k: candidates[k]), dict(counts)


def _redundancy(wardrobe: list[Garment]) -> list[Gap]:
    gaps = []
    by_sub: dict[str, list[Garment]] = defaultdict(list)
    for g in wardrobe:
        if g.primary_color is not None:
            by_sub[g.subcategory].append(g)
    for sub, items in by_sub.items():
        clusters: list[list[Garment]] = []
        for g in items:
            assert g.primary_color is not None
            g_lab = np.array([g.primary_color.lab.l, g.primary_color.lab.a, g.primary_color.lab.b])
            for cluster in clusters:
                ref = cluster[0]
                assert ref.primary_color is not None
                r_lab = np.array([ref.primary_color.lab.l, ref.primary_color.lab.a, ref.primary_color.lab.b])
                close_colour = float(delta_e2000(g_lab, r_lab)) < 10 and g.pattern == ref.pattern
                close_visual = (g.embedding is not None and ref.embedding is not None
                                and float(g.embedding @ ref.embedding) > 0.93)
                if close_colour or close_visual:
                    cluster.append(g)
                    break
            else:
                clusters.append([g])
        for cluster in clusters:
            if len(cluster) >= 3:
                colour = cluster[0].primary_color.name if cluster[0].primary_color else ""
                label = SUBCATEGORIES[sub].label.lower()
                gaps.append(Gap(
                    "redundancy", "low", f"{len(cluster)} very similar {colour} {label}s",
                    f"You own {len(cluster)} near-identical {colour} {label}s. Extra copies add almost no new "
                    f"outfit variety, so avoid buying another; rotate them or donate the least-worn one.",
                    suggested_subcategory=None,
                    evidence={"item_ids": [g.id for g in cluster], "subcategory": sub}))
    return gaps


def analyze_gaps(wardrobe: list[Garment], contexts: list[LifestyleContext], prefs: UserPreferences,
                 climate: str = "warm", disliked: set[str] | None = None, today: date | None = None,
                 max_archetypes: int = 3) -> GapReport:
    today = today or date.today()
    feedback = neutral_feedback(disliked)
    coverages = evaluate_coverage(wardrobe, contexts, prefs, feedback)
    u = utility(coverages)
    gaps: list[Gap] = []

    # 1. Occasion coverage against lifestyle requirements.
    for cov in coverages:
        occ = OCCASIONS[cov.context.occasion]
        if cov.coverage >= 0.8:
            continue
        bottleneck, counts = _bottleneck(wardrobe, occ.code)
        severity = "high" if cov.coverage < 0.4 and cov.context.weight >= 0.15 else (
            "medium" if cov.coverage < 0.65 else "low")
        good = len(cov.selected)
        detail = f"limited mainly by {bottleneck} suitable for {occ.label.lower()}" if bottleneck else ""
        gaps.append(Gap(
            "occasion_coverage", severity, f"Limited {occ.label.lower()} options",
            f"You dress for {occ.label.lower()} about {cov.context.days_per_month:g} days a month and need roughly "
            f"{cov.context.need} distinct outfits for a two-week rotation, but your wardrobe supports {good} good "
            f"one(s) (coverage {cov.coverage:.0%}){'; ' + detail if detail else ''}.",
            occasion=occ.code,
            evidence={"coverage": round(cov.coverage, 3), "good_outfits": good, "needed": cov.context.need,
                      "bottleneck_slot": bottleneck, "usable_items_by_slot": counts}))

    # 2. Versatile items with measurable marginal utility.
    owned_subs = Counter(g.subcategory for g in wardrobe)
    archetype_gains: list[tuple[MarginalGain, Any]] = []
    deficit_contexts = [c for c in coverages if c.coverage < 0.999]
    if deficit_contexts:
        for arch in archetypes_for(prefs.wardrobe_preference):
            if arch.color in prefs.avoided_colors:
                continue
            same = [g for g in wardrobe if g.subcategory == arch.subcategory and g.primary_color
                    and g.primary_color.name == arch.color]
            if same:
                continue  # already owned: not a gap
            virtual = archetype_garment(arch)
            if not any(usable_for_occasion(virtual, RequestContext(occasion=c.context.occasion))
                       for c in deficit_contexts):
                continue
            mg = marginal_gain(wardrobe, coverages, [virtual], prefs, feedback)
            if mg.gain >= MIN_ARCHETYPE_GAIN:
                archetype_gains.append((mg, arch))
    archetype_gains.sort(key=lambda x: -x[0].gain)
    chosen_subs: set[str] = set()
    for mg, arch in archetype_gains:
        if arch.subcategory in chosen_subs:
            continue
        chosen_subs.add(arch.subcategory)
        occs = ", ".join(OCCASIONS[o].label.lower() for o in mg.per_context)
        partners = Counter(g.name for o in mg.new_outfits for g in o.items if not g.is_virtual)
        top_partners = [name for name, _ in partners.most_common(3)]
        gaps.append(Gap(
            "missing_versatile_item", "medium" if mg.gain >= 0.06 else "low",
            f"Consider {arch.label.lower()}",
            f"Adding {arch.label.lower()} would create {len(mg.new_outfits)} new good outfit(s) for {occs}, raising "
            f"wardrobe utility by {mg.gain * 100:.1f} points"
            + (f". It pairs with your {', '.join(top_partners)}." if top_partners else "."),
            suggested_subcategory=arch.subcategory,
            evidence={"archetype": arch.code, "gain": mg.gain, "per_context": mg.per_context,
                      "new_outfits": len(mg.new_outfits), "pairs_with": top_partners,
                      "owned_same_subcategory": owned_subs.get(arch.subcategory, 0)}))
        if len(chosen_subs) >= max_archetypes:
            break

    # 3. Slot balance (combinations bottlenecked by one slot).
    slot_counts = Counter(g.slot for g in wardrobe)
    tops, bottoms, shoes = slot_counts.get(Slot.TOP, 0), slot_counts.get(Slot.BOTTOM, 0), slot_counts.get(
        Slot.FOOTWEAR, 0)
    if tops >= 4 and bottoms and tops / bottoms >= 3:
        gaps.append(Gap("category_balance", "medium", "Bottoms limit your combinations",
                        f"You have {tops} tops but only {bottoms} bottom(s). Every top competes for the same "
                        f"bottoms, so a versatile bottom adds more outfits than another top.",
                        suggested_subcategory="chinos" if "chinos" not in owned_subs else "jeans",
                        evidence={"tops": tops, "bottoms": bottoms}))
    elif bottoms >= 4 and tops and bottoms / tops >= 2.5:
        gaps.append(Gap("category_balance", "medium", "Tops limit your combinations",
                        f"You have {bottoms} bottoms but only {tops} top(s).",
                        evidence={"tops": tops, "bottoms": bottoms}))
    main_items = tops + bottoms + slot_counts.get(Slot.ONE_PIECE, 0)
    if shoes == 1 and main_items >= 6:
        gaps.append(Gap("category_balance", "medium", "One pair of shoes carries every outfit",
                        f"All {main_items} main garments depend on a single pair of footwear, which limits occasion "
                        f"range and wears the shoes out quickly.", evidence={"footwear": shoes}))

    # 4. Style coverage relative to stated preferences.
    owned_styles = Counter(s for g in wardrobe for s in g.styles[:2])
    for style in prefs.styles:
        if owned_styles.get(style, 0) == 0 and len(wardrobe) >= 5:
            gaps.append(Gap("style_coverage", "low", f"Nothing reads as {style.replace('_', ' ')} yet",
                            f"You chose {style.replace('_', ' ')} as a preferred style, but none of your items were "
                            f"identified with it.", evidence={"style": style}))

    # 5. Seasonal coverage based on the user's climate.
    warm_layers = [g for g in wardrobe if g.eff_warmth >= 2 and g.slot in (Slot.OUTERWEAR, Slot.TOP)]
    if climate in ("cold_winters", "moderate") and not warm_layers:
        gaps.append(Gap("seasonal", "medium" if climate == "cold_winters" else "low", "No warm layers",
                        "Your climate has cool months but you have no sweaters, sweatshirts or jackets.",
                        suggested_subcategory="sweater", evidence={"climate": climate}))

    # 6. Colour diversity (only informative when it conflicts with stated favourites).
    names = Counter(g.primary_color.name for g in wardrobe if g.primary_color)
    if prefs.favorite_colors and len(wardrobe) >= 6 and not (set(prefs.favorite_colors) & set(names)):
        gaps.append(Gap("color_diversity", "low", "Your favourite colours are missing",
                        f"You like {', '.join(prefs.favorite_colors[:3])}, but none of your items are those colours.",
                        evidence={"owned_colors": dict(names.most_common(5))}))

    # 7. Underused but versatile items (no purchase needed). Only meaningful once the user logs what they wear;
    #    otherwise every item in a new wardrobe would look "unworn".
    versatility: Counter[str] = Counter(g.id for cov in coverages for o in cov.selected for g in o.items)
    if any(g.last_worn is not None for g in wardrobe):
        underused = [g for g in wardrobe if versatility.get(g.id, 0) >= 3
                     and (g.last_worn is None or (today - g.last_worn).days > 30)]
        for g in sorted(underused, key=lambda x: -versatility[x.id])[:3]:
            gaps.append(Gap("underused", "low", f"Rediscover your {g.name}",
                            f"Your {g.name} appears in {versatility[g.id]} of your best rotation outfits but has not "
                            f"been worn {'yet' if g.last_worn is None else 'in over a month'}.",
                            evidence={"item_id": g.id, "versatility": versatility[g.id]}))

    gaps += _redundancy(wardrobe)
    order = {"high": 0, "medium": 1, "low": 2}
    gaps.sort(key=lambda gp: (order[gp.severity], gp.gap_type != "occasion_coverage"))
    if u >= 0.85:
        summary = f"Your wardrobe covers your lifestyle well (utility {u:.0%}). No purchase is necessary."
    elif u >= 0.6:
        summary = f"Your wardrobe covers most of your lifestyle (utility {u:.0%}); a few targeted additions would help."
    else:
        summary = f"Your wardrobe covers {u:.0%} of what your lifestyle needs; the gaps below are worth addressing."
    return GapReport(round(u, 4), coverages, gaps, dict(versatility), summary)
