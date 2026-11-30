"""Budget-constrained purchase optimisation with Google OR-Tools CP-SAT.

Decision variables
  x_j in {0,1}  buy candidate product j
  y_o in {0,1}  outfit o is part of the context's rotation (owned outfits or outfits using new items)

Objective (maximise)
  sum_c (pi_c / need_c) * sum_{o in P_c} s_o * y_o                       practical outfit utility
  - sum_j x_j * (alpha * redundancy_j + gamma * price_j / B - beta * preference_j)

Constraints
  sum_j price_j * x_j <= B                                               budget
  y_o <= x_j            for every new item j used by outfit o            outfit needs its new items
  sum_{o in P_c} y_o <= need_c                                           saturation per context
  sum_{o in P_c, i in o} y_o <= m_c  for every core garment i            reuse cap (real variety)
  sum_{j in subcategory k} x_j <= 1                                      no duplicate purchases
  sum_j x_j <= max_items

Saturation is expressed as a cardinality cap, so the objective stays linear. Outfits that need two new
items (e.g. new top + new bottom) are included, so complementary purchases are captured - something a
greedy one-item-at-a-time heuristic can miss. A greedy baseline is solved on the same model for an
honest comparison, and the reported gain excludes the penalty terms.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

from ortools.sat.python import cp_model

from app.domain.colors import named_color_lab
from app.domain.taxonomy import OCCASIONS, SUBCATEGORIES, Slot
from app.optimization.gaps import Gap, marginal_gain
from app.optimization.utility import (
    QUALITY_THRESHOLD,
    ContextCoverage,
    LifestyleContext,
    evaluate_coverage,
    neutral_feedback,
    outfit_pool,
    utility,
)
from app.recommendations.generator import _quick_pair_score, usable_for_occasion
from app.recommendations.types import Garment, GarmentColor, RequestContext, ScoredOutfit, UserPreferences

SCALE = 10_000
SHORTLIST = 14
PREFILTER = 28
MAX_PAIRS = 24
COMPLEMENTARY = {frozenset({Slot.TOP, Slot.BOTTOM}), frozenset({Slot.TOP, Slot.FOOTWEAR}),
                 frozenset({Slot.BOTTOM, Slot.FOOTWEAR}), frozenset({Slot.ONE_PIECE, Slot.FOOTWEAR}),
                 frozenset({Slot.TOP, Slot.OUTERWEAR}), frozenset({Slot.BOTTOM, Slot.OUTERWEAR})}


@dataclass(frozen=True)
class PurchaseOption:
    id: str
    source: str  # catalog | candidate
    title: str
    subcategory: str
    color_name: str
    price: int
    is_demo: bool
    pattern: str = "solid"
    styles: tuple[str, ...] = ()
    url: str | None = None

    def as_garment(self) -> Garment:
        return Garment(id=f"new:{self.id}", name=self.title, subcategory=self.subcategory,
                       colors=[GarmentColor(self.color_name, named_color_lab(self.color_name), 1.0)],
                       pattern=self.pattern, styles=list(self.styles), is_virtual=True, price=self.price)


@dataclass(frozen=True)
class OptimizationParams:
    budget: int
    max_items: int = 3
    redundancy_penalty: float = 0.08  # alpha
    price_penalty: float = 0.02  # gamma (tie-breaker: prefer cheaper equivalents, keep money)
    preference_bonus: float = 0.005  # beta: a tie-breaker only (0.03 let preference outweigh real utility)
    min_gain: float = 0.02  # below this, "no purchase recommended"
    time_limit_s: float = 5.0


@dataclass
class SelectedPurchase:
    option: PurchaseOption
    contexts: dict[str, tuple[float, float]]
    enabled_outfits: list[list[str]]  # item names per enabled outfit
    complements: list[str]
    gaps_addressed: list[str]
    redundancy: float


@dataclass
class OptimizationResult:
    status: str  # optimal | feasible | no_beneficial_purchase | no_affordable_candidates | no_candidates
    solver_status: str | None
    budget: int
    baseline_utility: float
    optimized_utility: float
    greedy_utility: float | None
    greedy_selection: list[str]
    selected: list[SelectedPurchase]
    total_cost: int
    candidates_considered: int
    duration_ms: int
    context_coverage: dict[str, dict[str, float]] = field(default_factory=dict)
    summary: str = ""
    objective: dict[str, Any] = field(default_factory=dict)


def _redundancy(option: Garment, wardrobe: list[Garment]) -> float:
    same = [g for g in wardrobe if g.subcategory == option.subcategory and g.primary_color]
    if not same:
        return 0.0
    from app.domain.colors import delta_e2000

    assert option.primary_color is not None
    o = option.primary_color.lab
    closest = min(float(delta_e2000([o.l, o.a, o.b], [g.primary_color.lab.l, g.primary_color.lab.a,
                                                      g.primary_color.lab.b])) for g in same if g.primary_color)
    return max(0.0, 1.0 - closest / 25.0)  # 1 = identical colour already owned, 0 = clearly different


def _preference(option: Garment, prefs: UserPreferences) -> float:
    score = 0.0
    if option.primary_color and option.primary_color.name in prefs.favorite_colors:
        score += 0.5
    if set(option.styles) & set(prefs.styles):
        score += 0.5
    return score


@dataclass
class _ModelData:
    contexts: list[ContextCoverage]
    options: list[PurchaseOption]
    garments: dict[str, Garment]  # option id -> virtual garment
    pools: dict[str, list[tuple[ScoredOutfit, frozenset[str]]]]  # occasion -> (outfit, new option ids)
    redundancy: dict[str, float]
    preference: dict[str, float]


@dataclass
class _Solution:
    status: str
    chosen: set[str]
    outfits: dict[str, list[ScoredOutfit]]
    utility: float  # outfit utility only (no penalty terms) - what users understand
    objective: float  # full objective (utility - penalties + preference), what the solver maximises


class _PurchaseModel:
    """The CP-SAT model, built once. Evaluating a fixed purchase set uses solver assumptions instead of
    rebuilding the model (model construction dominates runtime for small instances)."""

    def __init__(self, data: _ModelData, params: OptimizationParams) -> None:
        self.data, self.params = data, params
        model = cp_model.CpModel()
        self.x = {o.id: model.NewBoolVar(f"x_{i}") for i, o in enumerate(data.options)}
        objective_terms = []
        self.y_index: dict[str, list[tuple[cp_model.IntVar, ScoredOutfit]]] = {}
        for cov in data.contexts:
            ctx = cov.context
            ys = []
            usage: dict[str, list[cp_model.IntVar]] = {}
            by_core: dict[str, list[cp_model.IntVar]] = {}
            for k, (outfit, new_ids) in enumerate(data.pools.get(ctx.occasion, [])):
                y = model.NewBoolVar(f"y_{ctx.occasion}_{k}")
                for j in new_ids:
                    model.Add(y <= self.x[j])
                ys.append((y, outfit))
                objective_terms.append(round(SCALE * ctx.weight * (outfit.score / 100) / ctx.need) * y)
                by_core.setdefault(outfit.core_signature, []).append(y)
                for g in outfit.items:
                    if g.slot not in (Slot.FOOTWEAR, Slot.ACCESSORY):
                        usage.setdefault(g.id, []).append(y)
            model.Add(sum(y for y, _ in ys) <= ctx.need)
            for var_list in usage.values():
                if len(var_list) > ctx.reuse_cap:
                    model.Add(sum(var_list) <= ctx.reuse_cap)
            for var_list in by_core.values():  # an accessory/layer variant is not a new outfit
                if len(var_list) > 1:
                    model.Add(sum(var_list) <= 1)
            self.y_index[ctx.occasion] = ys
        budget = max(1, params.budget)
        for o in data.options:
            penalty = (params.redundancy_penalty * data.redundancy[o.id] + params.price_penalty * o.price / budget
                       - params.preference_bonus * data.preference[o.id])
            objective_terms.append(-round(SCALE * penalty) * self.x[o.id])
        model.Add(sum(o.price * self.x[o.id] for o in data.options) <= params.budget)
        by_sub: dict[str, list[cp_model.IntVar]] = {}
        for o in data.options:
            by_sub.setdefault(o.subcategory, []).append(self.x[o.id])
        for var_list in by_sub.values():
            if len(var_list) > 1:
                model.Add(sum(var_list) <= 1)
        model.Add(sum(self.x.values()) <= params.max_items)
        model.Maximize(sum(objective_terms))
        self.model = model

    def solve(self, fixed: set[str] | None = None, time_limit: float | None = None) -> _Solution:
        """Optimise over x, or (when ``fixed`` is given) evaluate exactly that purchase set."""
        self.model.ClearAssumptions()
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = time_limit or self.params.time_limit_s
        solver.parameters.random_seed = 7
        if fixed is not None:
            self.model.AddAssumptions([v if oid in fixed else v.Not() for oid, v in self.x.items()])
            solver.parameters.num_workers = 1  # assumptions require sequential search
        else:
            solver.parameters.num_workers = 4
        status = solver.Solve(self.model)
        status_name = solver.StatusName(status)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return _Solution(status_name, set(), {}, 0.0, float("-inf"))
        chosen = {oid for oid, var in self.x.items() if solver.Value(var)}
        outfits = {occ: [o for y, o in ys if solver.Value(y)] for occ, ys in self.y_index.items()}
        util = 0.0
        for cov in self.data.contexts:
            quality = sum(o.score / 100 for o in outfits.get(cov.context.occasion, []))
            util += cov.context.weight * min(1.0, quality / cov.context.need)
        return _Solution(status_name, chosen, outfits, util, solver.ObjectiveValue() / SCALE)


def _greedy(model: _PurchaseModel, base: _Solution) -> _Solution:
    """Classic cost-benefit greedy: repeatedly add the affordable item with the best objective gain per rupee."""
    params, options = model.params, model.data.options
    current, spent = base, 0
    while len(current.chosen) < params.max_items:
        best: tuple[float, _Solution, int] | None = None
        used_subs = {o.subcategory for o in options if o.id in current.chosen}
        for o in options:
            if o.id in current.chosen or o.subcategory in used_subs or spent + o.price > params.budget:
                continue
            trial = model.solve(fixed=current.chosen | {o.id}, time_limit=1.0)
            gain = trial.objective - current.objective
            if gain > 1e-6 and (best is None or gain / max(1, o.price) > best[0]):
                best = (gain / max(1, o.price), trial, o.price)
        if best is None:
            break
        current, spent = best[1], spent + best[2]
    return current


def optimize_purchases(wardrobe: list[Garment], contexts: list[LifestyleContext], prefs: UserPreferences,
                       options: list[PurchaseOption], params: OptimizationParams,
                       gaps: list[Gap] | None = None, disliked: set[str] | None = None) -> OptimizationResult:
    start = time.perf_counter()
    feedback = neutral_feedback(disliked)
    coverages = evaluate_coverage(wardrobe, contexts, prefs, feedback)
    base_util = utility(coverages)

    def _result(status: str, summary: str, **kw: Any) -> OptimizationResult:
        return OptimizationResult(status=status, solver_status=kw.get("solver_status"), budget=params.budget,
                                  baseline_utility=round(base_util, 4),
                                  optimized_utility=round(kw.get("optimized", base_util), 4),
                                  greedy_utility=kw.get("greedy"), greedy_selection=kw.get("greedy_selection", []),
                                  selected=kw.get("selected", []), total_cost=kw.get("cost", 0),
                                  candidates_considered=kw.get("considered", 0),
                                  duration_ms=int((time.perf_counter() - start) * 1000),
                                  context_coverage=kw.get("coverage", {}), summary=summary,
                                  objective=_objective_description(params) | {"comparison": kw.get("comparison", {})})

    if not options:
        return _result("no_candidates", "No purchase candidates are available. Add items you are considering or "
                                        "enable a catalogue provider.")
    eligible = [o for o in options if o.price <= params.budget and o.color_name not in prefs.avoided_colors
                and o.subcategory in SUBCATEGORIES]
    if not eligible:
        cheapest = min(o.price for o in options)
        return _result("no_affordable_candidates",
                       f"No candidate fits a budget of ₹{params.budget:,}. The cheapest option costs ₹{cheapest:,}.")

    # Options that look identical to the engine (same type, colour, pattern, styles) have identical utility, so
    # gain is computed once per group and only the cheapest option of each group is kept (the price penalty
    # would pick it anyway). User-entered candidates are grouped separately so they are always evaluated.
    groups: dict[tuple[object, ...], PurchaseOption] = {}
    for o in eligible:
        key = (o.source, o.subcategory, o.color_name, o.pattern, tuple(sorted(o.styles)))
        if key not in groups or o.price < groups[key].price:
            groups[key] = o
    representatives = list(groups.values())
    # Cheap candidate generation before precise scoring: rank catalogue options by how many owned garments they
    # pair well with, and keep the most promising ones. The user's own shortlist is always evaluated.
    if len(representatives) > PREFILTER:
        def _pairs_well(o: PurchaseOption) -> int:
            g = o.as_garment()
            return sum(1 for w in wardrobe if w.slot != g.slot and _quick_pair_score(g, w) >= 0.7)
        own = [o for o in representatives if o.source == "candidate"]
        catalogue = [o for o in representatives if o.source != "candidate"]
        ranked = sorted(catalogue, key=lambda o: (-_pairs_well(o), o.price))
        representatives = own + ranked[:PREFILTER]

    # Shortlist by single-item marginal gain (cheap anchored generation), then solve exactly.
    garments = {o.id: o.as_garment() for o in representatives}
    gains: list[tuple[float, PurchaseOption]] = []
    for o in representatives:
        mg = marginal_gain(wardrobe, coverages, [garments[o.id]], prefs, feedback)
        if mg.gain > 0:
            gains.append((mg.gain, o))
    gains.sort(key=lambda t: (-t[0], t[1].price))
    shortlist = [o for _, o in gains[:SHORTLIST]]
    if not shortlist:
        return _result("no_beneficial_purchase",
                       "None of the candidates would add a good new outfit for your lifestyle. Your money is "
                       "better kept, or spent on re-styling what you own.", considered=len(eligible))

    pools: dict[str, list[tuple[ScoredOutfit, frozenset[str]]]] = {}
    extended = wardrobe + [garments[o.id] for o in shortlist]
    gid_to_option = {garments[o.id].id: o.id for o in shortlist}
    for cov in coverages:
        occ = cov.context.occasion
        entries = [(o, frozenset()) for o in cov.pool if o.score >= QUALITY_THRESHOLD]
        probe = RequestContext(occasion=occ)
        usable = [o for o in shortlist if usable_for_occasion(garments[o.id], probe)]
        for o in usable:
            new_pool, _, _ = outfit_pool(extended, occ, prefs, feedback, include=[garments[o.id].id],
                                         n=cov.context.need + 4)
            entries += [(p, frozenset(gid_to_option[g.id] for g in p.items if g.id in gid_to_option))
                        for p in new_pool if p.score >= QUALITY_THRESHOLD]
        pairs = [(a, b) for a, b in combinations(usable, 2)
                 if frozenset({garments[a.id].slot, garments[b.id].slot}) in COMPLEMENTARY]
        for a, b in pairs[:MAX_PAIRS]:
            new_pool, _, _ = outfit_pool(extended, occ, prefs, feedback,
                                         include=[garments[a.id].id, garments[b.id].id], n=3)
            entries += [(p, frozenset(gid_to_option[g.id] for g in p.items if g.id in gid_to_option))
                        for p in new_pool if p.score >= QUALITY_THRESHOLD]
        dedup: dict[str, tuple[ScoredOutfit, frozenset[str]]] = {}
        for outfit, new_ids in entries:
            dedup.setdefault(outfit.signature, (outfit, new_ids))
        pools[occ] = list(dedup.values())

    data = _ModelData(coverages, shortlist, {o.id: garments[o.id] for o in shortlist}, pools,
                      {o.id: _redundancy(garments[o.id], wardrobe) for o in shortlist},
                      {o.id: _preference(garments[o.id], prefs) for o in shortlist})
    # Baseline = the same exact model with nothing bought, so before/after are directly comparable.
    purchase_model = _PurchaseModel(data, params)
    base = purchase_model.solve(fixed=set())
    base_util = model_base = base.utility
    base_outfits = base.outfits
    best = purchase_model.solve()
    status, chosen, selected_outfits, opt_util = best.status, best.chosen, best.outfits, best.utility
    if status not in ("OPTIMAL", "FEASIBLE"):
        return _result("infeasible", "The solver could not find a feasible selection.", solver_status=status,
                       considered=len(eligible))
    greedy = _greedy(purchase_model, base)
    greedy_set, greedy_util = greedy.chosen, greedy.utility
    comparison = {"cp_sat_objective": round(best.objective, 5), "greedy_objective": round(greedy.objective, 5),
                  "baseline_objective": round(base.objective, 5), "shortlist_size": len(shortlist),
                  "outfit_variables": sum(len(p) for p in pools.values())}
    gain = opt_util - model_base
    coverage_report = {}
    for cov in coverages:
        occ, need = cov.context.occasion, cov.context.need
        before = sum(o.score / 100 for o in base_outfits.get(occ, []))
        after = sum(o.score / 100 for o in selected_outfits.get(occ, []))
        coverage_report[occ] = {"before": round(min(1.0, before / need), 3),
                                "after": round(min(1.0, after / need), 3),
                                "weight": round(cov.context.weight, 3)}
    if not chosen or gain < params.min_gain:
        return _result("no_beneficial_purchase",
                       f"No combination within ₹{params.budget:,} improves your wardrobe enough "
                       f"(best gain {gain * 100:.1f} points). Keep the money.", solver_status=status,
                       considered=len(eligible), greedy=round(greedy_util, 4), coverage=coverage_report,
                       comparison=comparison)

    selected: list[SelectedPurchase] = []
    gap_list = gaps or []
    for oid in sorted(chosen, key=lambda i: -next(o.price for o in shortlist if o.id == i)):
        option = next(o for o in shortlist if o.id == oid)
        gid = garments[oid].id
        enabled = [o for occ_outfits in selected_outfits.values() for o in occ_outfits if gid in o.item_ids]
        complements: dict[str, int] = {}
        for o in enabled:
            for g in o.items:
                if not g.is_virtual:
                    complements[g.name] = complements.get(g.name, 0) + 1
        contexts_improved = {occ: (v["before"], v["after"]) for occ, v in coverage_report.items()
                             if any(gid in o.item_ids for o in selected_outfits.get(occ, []))}
        addressed = [g.title for g in gap_list if (g.suggested_subcategory == option.subcategory)
                     or (g.occasion in contexts_improved and g.gap_type == "occasion_coverage")]
        selected.append(SelectedPurchase(option, contexts_improved,
                                         [[g.name for g in o.items] for o in enabled[:6]],
                                         sorted(complements, key=lambda k: -complements[k])[:4], addressed,
                                         round(data.redundancy[oid], 3)))
    cost = sum(s.option.price for s in selected)
    occ_names = sorted({OCCASIONS[o].label.lower() for s in selected for o in s.contexts})
    summary = (f"Buying {len(selected)} item(s) for ₹{cost:,} (of ₹{params.budget:,}) raises wardrobe utility from "
               f"{model_base:.0%} to {opt_util:.0%}, mainly for {', '.join(occ_names) or 'your occasions'}.")
    return _result("optimal" if status == "OPTIMAL" else "feasible", summary, solver_status=status,
                   optimized=opt_util, greedy=round(greedy_util, 4), greedy_selection=sorted(greedy_set),
                   selected=selected, cost=cost, considered=len(eligible), coverage=coverage_report,
                   comparison=comparison)


def _objective_description(params: OptimizationParams) -> dict[str, Any]:
    return {
        "maximise": "sum over occasions of (share of your days) x (coverage of a two-week outfit rotation)",
        "quality_threshold": QUALITY_THRESHOLD,
        "penalties": {"redundancy_alpha": params.redundancy_penalty, "price_gamma": params.price_penalty},
        "preference_beta": params.preference_bonus,
        "constraints": ["total price <= budget", "at most one item per subcategory",
                        f"at most {params.max_items} items", "outfit counts saturate at what each occasion needs",
                        "each garment reused in a limited number of rotation outfits"],
        "solver": "Google OR-Tools CP-SAT (exact on the shortlisted candidates), greedy baseline for comparison",
    }
