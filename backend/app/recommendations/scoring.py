"""Outfit compatibility rules and multi-component scoring.

score(outfit) = sum_k w_k * f_k(outfit) / sum_k w_k      with every f_k in [0, 1]

Components: category compatibility, colour harmony, pattern balance, style consistency, occasion
suitability, preference alignment, comfort, weather, visual (image-embedding) signals, novelty and
personal feedback. Components that lack data (no weather, no embeddings, no feedback) are omitted and
the remaining weights re-normalise, so a missing signal never silently counts as zero.
Hard rules (invalid category combinations, banned items for an occasion) reject an outfit outright.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations

import numpy as np

from app.domain.taxonomy import BOLD_PATTERNS, OCCASIONS, Occasion, Slot, Tradition
from app.recommendations.color_harmony import color_harmony
from app.recommendations.types import FeedbackProfile, Garment, RequestContext, UserPreferences


@dataclass(frozen=True)
class ScoringWeights:
    category: float = 1.2
    color: float = 1.0
    pattern: float = 0.6
    style: float = 0.8
    occasion: float = 1.5
    preference: float = 0.8
    comfort: float = 0.5
    weather: float = 0.9
    visual: float = 0.7
    novelty: float = 0.6
    personal: float = 0.8
    minimal: float = 0.9  # only active when the user asks for a minimalist look


DEFAULT_WEIGHTS = ScoringWeights()

# --- Category compatibility --------------------------------------------------------------------

_ETHNIC_TOPS = {"kurta", "kurti", "sherwani"}
_ETHNIC_BOTTOMS = {"churidar", "dhoti"}
_ACTIVE = {"sports_top", "track_pants", "sports_shoes"}
_INCOMPATIBLE_PAIRS: set[frozenset[str]] = {frozenset(p) for p in [
    ("kurta", "shorts"), ("kurta", "joggers"), ("kurta", "cargo_pants"), ("kurta", "track_pants"),
    ("kurti", "shorts"), ("kurti", "track_pants"), ("sherwani", "jeans"), ("sherwani", "shorts"),
    ("sherwani", "chinos"), ("sherwani", "joggers"), ("sherwani", "sneakers"), ("sherwani", "sports_shoes"),
    ("sherwani", "sandals"), ("blazer", "hoodie"), ("blazer", "sweatshirt"), ("blazer", "tank_top"),
    ("blazer", "kurta"), ("blazer", "track_pants"), ("blazer", "shorts"), ("blazer", "sports_top"),
    ("coat", "shorts"), ("formal_shoes", "shorts"), ("formal_shoes", "joggers"), ("formal_shoes", "track_pants"),
    ("formal_shoes", "cargo_pants"), ("heels", "track_pants"), ("heels", "joggers"), ("sports_shoes", "skirt"),
    ("sports_shoes", "trousers_formal"), ("sports_shoes", "dress_formal"), ("shirt_formal", "track_pants"),
    ("shirt_formal", "shorts"), ("nehru_jacket", "tshirt"), ("nehru_jacket", "hoodie"),
    ("nehru_jacket", "sports_top"), ("dupatta", "saree"), ("loafers", "track_pants"),
    ("juttis", "track_pants"), ("juttis", "sports_top"),
]}
_GOOD_PAIRS: dict[frozenset[str], float] = {frozenset(p): s for p, s in [
    (("shirt_formal", "trousers_formal"), 1.0), (("shirt_formal", "chinos"), 0.95), (("polo", "chinos"), 0.95),
    (("tshirt", "jeans"), 0.95), (("shirt_casual", "jeans"), 0.95), (("shirt_casual", "chinos"), 0.95),
    (("kurta", "churidar"), 1.0), (("kurta", "jeans"), 0.85), (("kurti", "jeans"), 0.9),
    (("kurti", "palazzo"), 0.95), (("kurti", "leggings"), 0.9), (("kurta", "dhoti"), 0.95),
    (("sherwani", "churidar"), 1.0), (("blouse", "trousers_formal"), 0.95), (("blouse", "skirt"), 0.95),
    (("blazer", "shirt_formal"), 1.0), (("blazer", "trousers_formal"), 1.0), (("blazer", "blouse"), 0.95),
    (("nehru_jacket", "kurta"), 1.0), (("nehru_jacket", "shirt_formal"), 0.85), (("sneakers", "jeans"), 0.95),
    (("formal_shoes", "trousers_formal"), 1.0), (("loafers", "chinos"), 1.0), (("juttis", "kurta"), 1.0),
    (("juttis", "churidar"), 1.0), (("kolhapuris", "kurta"), 0.95), (("heels", "dress_formal"), 1.0),
    (("sports_top", "track_pants"), 1.0), (("sports_shoes", "track_pants"), 1.0), (("hoodie", "joggers"), 0.95),
    (("sweater", "chinos"), 0.9), (("denim_jacket", "tshirt"), 0.9), (("flats", "kurti"), 0.9),
    (("heels", "saree"), 0.95), (("juttis", "lehenga"), 1.0), (("juttis", "anarkali"), 1.0),
]}


def pair_compatibility(a: Garment, b: Garment) -> tuple[bool, float]:
    """Return (allowed, score in [0,1]) for two garments worn together."""
    key = frozenset((a.subcategory, b.subcategory))
    if key in _INCOMPATIBLE_PAIRS:
        return False, 0.0
    if key in _GOOD_PAIRS:
        return True, _GOOD_PAIRS[key]
    ta, tb = a.tradition, b.tradition
    # Western tops with strictly traditional bottoms (dhoti, churidar) are rejected.
    for x, y in ((a, b), (b, a)):
        if x.slot == Slot.TOP and x.tradition == Tradition.WESTERN and y.subcategory in _ETHNIC_BOTTOMS:
            return False, 0.0
    # Activewear mixed with formal pieces.
    if (a.subcategory in _ACTIVE) != (b.subcategory in _ACTIVE):
        other = b if a.subcategory in _ACTIVE else a
        if other.eff_formality >= 4:
            return False, 0.0
    gap = abs(a.eff_formality - b.eff_formality)
    if gap >= 4:
        return False, 0.0
    score = 0.85 - 0.12 * gap
    if Tradition.ETHNIC in (ta, tb) and Tradition.WESTERN in (ta, tb):
        score -= 0.15  # fusion pairings are allowed but need to earn their place through other signals
    return True, max(0.2, min(1.0, score))


def category_component(items: list[Garment]) -> tuple[bool, float]:
    scores = []
    for a, b in combinations(items, 2):
        if Slot.ACCESSORY in (a.slot, b.slot):
            continue
        ok, s = pair_compatibility(a, b)
        if not ok:
            return False, 0.0
        scores.append(s)
    return True, _mean(scores) if scores else 0.7


def grammar_violation(items: list[Garment]) -> str | None:
    """Structural validity: one footwear; top+bottom or a one-piece; bounded optional layers."""
    counts: dict[Slot, int] = {}
    for g in items:
        counts[g.slot] = counts.get(g.slot, 0) + 1
    if len({g.id for g in items}) != len(items):
        return "the same item appears twice"
    if counts.get(Slot.FOOTWEAR, 0) != 1:
        return "an outfit needs exactly one pair of footwear"
    has_separates = counts.get(Slot.TOP, 0) == 1 and counts.get(Slot.BOTTOM, 0) == 1
    has_one_piece = counts.get(Slot.ONE_PIECE, 0) == 1 and not counts.get(Slot.TOP) and not counts.get(Slot.BOTTOM)
    if not (has_separates or has_one_piece):
        return "an outfit needs one top and one bottom, or one one-piece garment"
    if counts.get(Slot.OUTERWEAR, 0) > 1 or counts.get(Slot.LAYER, 0) > 1 or counts.get(Slot.ACCESSORY, 0) > 2:
        return "too many layers or accessories"
    return None


# --- Other components --------------------------------------------------------------------------

def pattern_component(items: list[Garment]) -> float:
    bold = sum(1.0 if g.pattern in BOLD_PATTERNS else (0.5 if g.pattern == "embroidered" else 0.0)
               for g in items if g.slot != Slot.ACCESSORY)
    if bold <= 1.0:
        return 1.0
    if bold <= 1.5:
        return 0.75
    if bold <= 2.0:
        return 0.4
    return 0.15


def _unit(vec: dict[str, float]) -> dict[str, float]:
    norm = math.sqrt(sum(v * v for v in vec.values()))
    return {k: v / norm for k, v in vec.items()} if norm else {}


def _style_vector(g: Garment) -> dict[str, float]:
    """Unit-length style vector, cached on the garment (styles do not change during a request)."""
    key = tuple(g.styles)
    cached = g.__dict__.get("_style_vec")
    if cached is None or cached[0] != key:
        cached = (key, _unit({s: w for s, w in zip(g.styles, (1.0, 0.6, 0.35), strict=False)}))
        g.__dict__["_style_vec"] = cached
    return cached[1]


def _dot(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(k, 0.0) for k, v in a.items())


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)



def style_component(items: list[Garment], target_styles: list[str]) -> float | None:
    vectors = [_style_vector(g) for g in items if g.styles and g.slot != Slot.ACCESSORY]
    if len(vectors) < 2:
        return None
    coherence = _mean([_dot(a, b) for a, b in combinations(vectors, 2)])
    if not target_styles:
        return coherence
    target = _unit({s: 1.0 for s in target_styles})
    alignment = _mean([_dot(v, target) for v in vectors])
    return 0.55 * coherence + 0.45 * alignment


def occasion_component(items: list[Garment], occasion: Occasion, want_formal: bool) -> tuple[bool, float, float]:
    """Return (allowed, score, mean formality)."""
    main = [g for g in items if g.slot != Slot.ACCESSORY]
    if any(g.subcategory in occasion.banned_subcategories for g in items):
        return False, 0.0, 0.0
    formality = _mean([float(g.eff_formality) for g in main])
    ideal = min(5.0, occasion.formality_ideal + (0.6 if want_formal else 0.0))
    if formality < occasion.formality_min - 0.75 or formality > occasion.formality_max + 0.75:
        return False, 0.0, formality
    formality_fit = max(0.0, 1.0 - abs(formality - ideal) / 2.5)
    tradition_fit = _mean([occasion.traditions.get(g.tradition, 0.8) for g in main])
    declared = [g for g in main if g.occasions]
    declared_bonus = 0.0
    if declared:
        declared_bonus = 0.1 * (sum(occasion.code in g.occasions for g in declared) / len(declared)) - 0.05
    return True, max(0.0, min(1.0, 0.6 * formality_fit + 0.4 * tradition_fit + declared_bonus)), formality


def preference_component(items: list[Garment], prefs: UserPreferences) -> tuple[float, list[str]]:
    reasons: list[str] = []
    score = 0.6
    names = {c.name for g in items for c in g.colors[:2]}
    fav = names & set(prefs.favorite_colors)
    avoided = names & set(prefs.avoided_colors)
    if fav:
        score += 0.15
        reasons.append(f"features your favourite colour {sorted(fav)[0]}")
    if avoided:
        score -= 0.35
    if prefs.styles:
        item_styles = {s for g in items for s in g.styles[:2]}
        if item_styles & set(prefs.styles):
            score += 0.12
    fit_matches = [prefs.preferred_fits.get(g.slot.value) == g.fit for g in items
                   if g.fit and prefs.preferred_fits.get(g.slot.value)]
    if fit_matches:
        score += 0.1 * (sum(fit_matches) / len(fit_matches)) - 0.03
    if any(g.favorite for g in items):
        score += 0.05
    return max(0.0, min(1.0, score)), reasons


def comfort_component(items: list[Garment]) -> float:
    main = [g for g in items if g.slot != Slot.ACCESSORY]
    return _mean([(g.eff_comfort - 1) / 2 for g in main])


def weather_component(items: list[Garment], temperature_c: float) -> tuple[float, list[str]]:
    warmth = sum(g.eff_warmth for g in items if g.slot in (Slot.TOP, Slot.BOTTOM, Slot.ONE_PIECE, Slot.OUTERWEAR))
    if temperature_c >= 32:
        target = 1.5
    elif temperature_c >= 26:
        target = 2.5
    elif temperature_c >= 19:
        target = 3.5
    elif temperature_c >= 12:
        target = 5.0
    else:
        target = 6.5
    score = max(0.0, 1.0 - abs(warmth - target) * 0.22)
    reasons = []
    heavy = [g for g in items if g.eff_warmth >= 3]
    if temperature_c >= 28 and heavy:
        score *= 0.4
    elif temperature_c >= 28 and score >= 0.7:
        reasons.append(f"light layers suit {temperature_c:.0f}°C")
    elif temperature_c < 16 and any(g.slot == Slot.OUTERWEAR for g in items):
        reasons.append(f"includes a layer for {temperature_c:.0f}°C")
    return score, reasons


def novelty_component(items: list[Garment], signature: str, feedback: FeedbackProfile, today: date) -> float:
    penalty = 0.0
    for g in items:
        if g.last_worn is not None:
            days = (today - g.last_worn).days
            if 0 <= days < 7:
                penalty += 0.22 * (1 - days / 7)
    penalty += min(0.45, 0.15 * feedback.recently_shown.get(signature, 0))
    return max(0.0, 1.0 - penalty)


def personal_component(items: list[Garment], feedback: FeedbackProfile) -> float | None:
    ids = [g.id for g in items]
    signals = [feedback.item_affinity[i] for i in ids if i in feedback.item_affinity]
    signals += [feedback.pair_affinity[frozenset(p)] for p in combinations(ids, 2)
                if frozenset(p) in feedback.pair_affinity]
    if not signals:
        return None
    return 0.5 + 0.5 * float(np.clip(np.mean(signals), -1, 1))


def minimal_component(items: list[Garment]) -> float:
    from app.recommendations.color_harmony import _accents

    main = [g for g in items if g.slot != Slot.ACCESSORY]
    accents = len(_accents(main))
    patterned = sum(g.pattern != "solid" for g in main)
    extras = sum(g.slot in (Slot.ACCESSORY, Slot.LAYER) for g in items)
    return max(0.0, 1.0 - 0.3 * accents - 0.25 * patterned - 0.1 * extras)


@dataclass
class VisualContext:
    """Image-embedding signals precomputed for one request."""

    occasion_text: np.ndarray | None = None
    item_occasion_sim: dict[str, float] = field(default_factory=dict)  # item id -> normalised [0,1]


def visual_component(items: list[Garment], visual: VisualContext | None,
                     feedback: FeedbackProfile) -> float | None:
    parts: list[float] = []
    if visual is not None:
        sims = [visual.item_occasion_sim[g.id] for g in items if g.id in visual.item_occasion_sim]
        if sims:
            parts.append(float(np.mean(sims)))
    if feedback.liked_centroid is not None:
        embs = [g.embedding for g in items if g.embedding is not None]
        if embs:
            cos = float(np.mean([e @ feedback.liked_centroid for e in embs]))
            parts.append(float(np.clip((cos - 0.2) / 0.6, 0, 1)))
    return float(np.mean(parts)) if parts else None


# --- Combined scoring --------------------------------------------------------------------------

@dataclass
class ScoreResult:
    valid: bool
    score: float  # 0..1
    components: dict[str, float]
    reasons: list[str]
    reject_reason: str | None = None


def score_outfit(items: list[Garment], ctx: RequestContext, prefs: UserPreferences, feedback: FeedbackProfile,
                 visual: VisualContext | None = None, weights: ScoringWeights = DEFAULT_WEIGHTS) -> ScoreResult:
    from app.recommendations.types import outfit_signature

    occasion = OCCASIONS[ctx.occasion]
    reasons: list[str] = []
    violation = grammar_violation(items)
    if violation:
        return ScoreResult(False, 0.0, {}, [], violation)
    ok, category = category_component(items)
    if not ok:
        return ScoreResult(False, 0.0, {}, [], "incompatible garment combination")
    ok, occ_score, formality = occasion_component(items, occasion, ctx.want_formal)
    if not ok:
        return ScoreResult(False, 0.0, {}, [], f"not suitable for {occasion.label.lower()}")

    comps: dict[str, float] = {"category": category, "occasion": occ_score}
    w: dict[str, float] = {"category": weights.category, "occasion": weights.occasion}

    color, color_reasons = color_harmony(items)
    comps["color"], w["color"] = color, weights.color
    reasons += color_reasons
    comps["pattern"], w["pattern"] = pattern_component(items), weights.pattern

    target_styles = [ctx.style] if ctx.style else (list(occasion.preferred_styles) + prefs.styles)
    style = style_component(items, target_styles)
    if style is not None:
        comps["style"], w["style"] = style, weights.style

    pref, pref_reasons = preference_component(items, prefs)
    comps["preference"], w["preference"] = pref, weights.preference
    reasons += pref_reasons

    comfort_weight = weights.comfort * (0.5 + occasion.comfort_weight) * (0.6 + 0.3 * prefs.comfort_priority)
    if ctx.want_comfortable:
        comfort_weight *= 2.5
    comps["comfort"], w["comfort"] = comfort_component(items), comfort_weight

    if ctx.temperature_c is not None:
        weather, weather_reasons = weather_component(items, ctx.temperature_c)
        comps["weather"], w["weather"] = weather, weights.weather
        reasons += weather_reasons

    visual_score = visual_component(items, visual, feedback)
    if visual_score is not None:
        comps["visual"], w["visual"] = visual_score, weights.visual

    signature = outfit_signature([g.id for g in items])
    comps["novelty"], w["novelty"] = novelty_component(items, signature, feedback, ctx.today or date.today()), \
        weights.novelty

    personal = personal_component(items, feedback)
    if personal is not None:
        comps["personal"], w["personal"] = personal, weights.personal

    if ctx.want_minimal:
        comps["minimal"], w["minimal"] = minimal_component(items), weights.minimal

    base = sum(comps[k] * w[k] for k in comps) / sum(w.values())
    if feedback.learned_model is not None and feedback.learned_weight > 0:
        from app.recommendations.personalization import predict_like_probability

        p_like = predict_like_probability(feedback.learned_model, comps)
        if p_like is not None:
            comps["learned"] = p_like
            base = (1 - feedback.learned_weight) * base + feedback.learned_weight * p_like

    if occ_score >= 0.75:
        reasons.insert(0, f"formality ({formality:.1f}/5) suits {occasion.label.lower()}")
    return ScoreResult(True, float(np.clip(base, 0, 1)), {k: round(v, 3) for k, v in comps.items()}, reasons)
