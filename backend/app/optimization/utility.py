"""Practical wardrobe utility U(W).

For each lifestyle context c (an occasion the user actually dresses for):
  pi_c   = share of the user's dressing days spent in c           (from occasion frequencies)
  need_c = distinct outfits needed for a two-week rotation         (min 1, max 10)
  Q_c(W) = sum of quality scores of at most need_c distinct, good outfits (score >= tau),
           chosen so that no core garment is reused more than m_c times
  coverage_c = Q_c / need_c in [0, 1]
U(W) = sum_c pi_c * coverage_c                                    in [0, 1]

Why this avoids "theoretical combinations": low-quality outfits count for nothing (threshold), a context
stops gaining once it has enough good outfits (saturation at need_c), contexts the user never dresses for
have zero weight, and reuse caps stop one garment from faking variety.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from app.domain.taxonomy import FREQUENCY_DAYS_PER_MONTH, OCCASIONS, Slot
from app.recommendations.generator import generate_outfits
from app.recommendations.scoring import VisualContext
from app.recommendations.types import FeedbackProfile, Garment, RequestContext, ScoredOutfit, UserPreferences

QUALITY_THRESHOLD = 60.0  # outfit score (0-100) needed to count as a genuinely wearable outfit
POOL_PER_CONTEXT = 30


@dataclass(frozen=True)
class LifestyleContext:
    occasion: str
    days_per_month: float
    weight: float  # pi_c
    need: int  # need_c

    @property
    def reuse_cap(self) -> int:
        return max(2, math.ceil(self.need / 2))


def contexts_from_frequencies(frequencies: dict[str, str]) -> list[LifestyleContext]:
    days = {occ: FREQUENCY_DAYS_PER_MONTH.get(freq, 0.0) for occ, freq in frequencies.items() if occ in OCCASIONS}
    days = {k: v for k, v in days.items() if v > 0}
    total = sum(days.values())
    if total <= 0:
        days, total = {"everyday_casual": 18.0}, 18.0
    return [LifestyleContext(occ, d, d / total, int(min(10, max(1, round(d * 14 / 30)))))
            for occ, d in sorted(days.items(), key=lambda x: -x[1])]


@dataclass
class ContextCoverage:
    context: LifestyleContext
    pool: list[ScoredOutfit]
    selected: list[ScoredOutfit]
    quality_sum: float
    message: str | None = None
    missing: list[str] = field(default_factory=list)

    @property
    def coverage(self) -> float:
        return min(1.0, self.quality_sum / self.context.need)


def select_rotation(pool: list[ScoredOutfit], ctx: LifestyleContext) -> tuple[list[ScoredOutfit], float]:
    """Greedy: highest-quality outfits first, respecting need_c and per-garment reuse caps."""
    usage: dict[str, int] = {}
    chosen: list[ScoredOutfit] = []
    cores: set[str] = set()
    for outfit in sorted(pool, key=lambda o: -o.score):
        if outfit.score < QUALITY_THRESHOLD or len(chosen) >= ctx.need or outfit.core_signature in cores:
            continue
        core = [g.id for g in outfit.items if g.slot not in (Slot.FOOTWEAR, Slot.ACCESSORY)]
        if any(usage.get(i, 0) >= ctx.reuse_cap for i in core):
            continue
        for i in core:
            usage[i] = usage.get(i, 0) + 1
        cores.add(outfit.core_signature)
        chosen.append(outfit)
    return chosen, sum(o.score / 100 for o in chosen)


def outfit_pool(wardrobe: list[Garment], occasion: str, prefs: UserPreferences, feedback: FeedbackProfile,
                include: list[str] | None = None, n: int = POOL_PER_CONTEXT,
                visual: VisualContext | None = None) -> tuple[list[ScoredOutfit], str | None, list[str]]:
    ctx = RequestContext(occasion=occasion, include_item_ids=list(include or []))
    # Only the best few cores can enter a rotation, so extras (layers/accessories) are tried on those only.
    result = generate_outfits(wardrobe, ctx, prefs, feedback, n=n, visual=visual, with_alternatives=False,
                              extend_cores=max(8, n))
    missing = result.diagnostics.get("missing", [])
    return result.outfits, result.message, list(missing) if isinstance(missing, list) else []


def evaluate_coverage(wardrobe: list[Garment], contexts: list[LifestyleContext], prefs: UserPreferences,
                      feedback: FeedbackProfile) -> list[ContextCoverage]:
    coverages = []
    for ctx in contexts:
        pool, message, missing = outfit_pool(wardrobe, ctx.occasion, prefs, feedback)
        selected, quality = select_rotation(pool, ctx)
        coverages.append(ContextCoverage(ctx, pool, selected, quality, message, missing))
    return coverages


def utility(coverages: list[ContextCoverage]) -> float:
    return sum(c.context.weight * c.coverage for c in coverages)


def neutral_feedback(disliked: set[str] | None = None) -> FeedbackProfile:
    """Wardrobe utility should not depend on what was shown recently; only hard dislikes are respected."""
    return FeedbackProfile(disliked_signatures=disliked or set())
