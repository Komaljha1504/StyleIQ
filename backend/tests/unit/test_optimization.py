"""Wardrobe utility, gap analysis and budget optimisation tests."""

import pytest

from app.optimization.gaps import analyze_gaps, marginal_gain
from app.optimization.purchase import OptimizationParams, PurchaseOption, optimize_purchases
from app.optimization.utility import (
    contexts_from_frequencies,
    evaluate_coverage,
    neutral_feedback,
    select_rotation,
    utility,
)
from app.recommendations.types import ScoredOutfit, UserPreferences
from tests.factories import basic_wardrobe, garment

pytestmark = pytest.mark.no_db
PREFS = UserPreferences(wardrobe_preference="menswear")
OFFICE_HEAVY = contexts_from_frequencies({"office": "most_days", "everyday_casual": "weekly"})


def test_lifestyle_contexts_weights_and_needs() -> None:
    ctxs = contexts_from_frequencies({"college": "most_days", "party": "monthly", "gym": "never"})
    assert [c.occasion for c in ctxs] == ["college", "party"]
    assert sum(c.weight for c in ctxs) == pytest.approx(1.0)
    college = ctxs[0]
    assert college.need == 8 and ctxs[1].need == 1
    assert contexts_from_frequencies({})[0].occasion == "everyday_casual"


def test_rotation_saturates_and_respects_reuse_and_quality() -> None:
    w = {g.id: g for g in basic_wardrobe()}
    ctx = contexts_from_frequencies({"college": "monthly"})[0]  # need = 1
    pool = [ScoredOutfit([w["t1"], w["b1"], w["f1"]], "s", 90, {}, [], "college"),
            ScoredOutfit([w["t2"], w["b1"], w["f1"]], "s", 85, {}, [], "college")]
    chosen, quality = select_rotation(pool, ctx)
    assert len(chosen) == 1 and quality == pytest.approx(0.9)  # saturation at need_c
    low = [ScoredOutfit([w["t1"], w["b1"], w["f1"]], "s", 40, {}, [], "college")]
    assert select_rotation(low, ctx) == ([], 0)  # below the quality threshold counts for nothing


def test_accessory_variants_do_not_count_as_new_outfits() -> None:
    w = {g.id: g for g in basic_wardrobe()}
    belt = garment("acc", "belt", "brown")
    ctx = contexts_from_frequencies({"college": "most_days"})[0]
    pool = [ScoredOutfit([w["t1"], w["b1"], w["f1"]], "s", 80, {}, [], "college"),
            ScoredOutfit([w["t1"], w["b1"], w["f1"], belt], "s", 81, {}, [], "college")]
    chosen, _ = select_rotation(pool, ctx)
    assert len(chosen) == 1


def test_utility_rewards_coverage_of_lifestyle_not_raw_counts() -> None:
    w = basic_wardrobe()
    feedback = neutral_feedback()
    office = evaluate_coverage(w, OFFICE_HEAVY, PREFS, feedback)
    u = utility(office)
    assert 0 < u <= 1
    # Ten extra T-shirts add many theoretical combinations but little office utility.
    tees = [garment(f"x{i}", "tshirt", c) for i, c in enumerate(["red", "green", "yellow", "pink", "teal", "rust",
                                                                 "lavender", "coral", "mint", "peach"])]
    with_tees = utility(evaluate_coverage(w + tees, OFFICE_HEAVY, PREFS, feedback))
    formal_bottom = utility(evaluate_coverage(w + [garment("y", "trousers_formal", "navy")], OFFICE_HEAVY, PREFS,
                                              feedback))
    assert formal_bottom - u > with_tees - u


def test_gap_analysis_identifies_missing_formal_footwear() -> None:
    wardrobe = [g for g in basic_wardrobe() if g.id != "f2"]  # remove the only formal shoes
    report = analyze_gaps(wardrobe, OFFICE_HEAVY, PREFS)
    suggested = {g.suggested_subcategory for g in report.gaps if g.gap_type == "missing_versatile_item"}
    assert suggested & {"formal_shoes", "loafers"}
    coverage_gap = next(g for g in report.gaps if g.gap_type == "occasion_coverage" and g.occasion == "office")
    assert coverage_gap.evidence["needed"] >= coverage_gap.evidence["good_outfits"]


def test_gap_analysis_does_not_invent_needs_outside_lifestyle() -> None:
    report = analyze_gaps(basic_wardrobe(), contexts_from_frequencies({"college": "most_days"}), PREFS)
    assert all(g.occasion in (None, "college") for g in report.gaps)
    assert not any(g.suggested_subcategory in ("sherwani", "lehenga") for g in report.gaps)


def test_redundancy_and_balance_gaps() -> None:
    tees = [garment(f"w{i}", "tshirt", "white") for i in range(4)]
    w = tees + [garment("b1", "jeans", "denim blue"), garment("f1", "sneakers", "white"),
                garment("t9", "polo", "navy")]
    report = analyze_gaps(w, contexts_from_frequencies({"college": "most_days"}), PREFS)
    types = {g.gap_type for g in report.gaps}
    assert "redundancy" in types and "category_balance" in types


def test_marginal_gain_is_non_negative() -> None:
    w = basic_wardrobe()
    cov = evaluate_coverage(w, OFFICE_HEAVY, PREFS, neutral_feedback())
    for candidate in (garment("n1", "loafers", "brown", is_virtual=True), garment("n2", "tshirt", "white",
                                                                                is_virtual=True)):
        assert marginal_gain(w, cov, [candidate], PREFS, neutral_feedback()).gain >= 0


def _option(oid: str, sub: str, color: str, price: int, source: str = "catalog") -> PurchaseOption:
    return PurchaseOption(oid, source, f"{color} {sub}", sub, color, price, source == "catalog")


OPTIONS = [
    _option("loafers", "loafers", "brown", 1800),
    _option("formal", "formal_shoes", "black", 2400),
    _option("tees", "tshirt", "white", 500),
    _option("trousers", "trousers_formal", "navy", 1500),
    _option("shirt", "shirt_formal", "white", 1200),
    _option("expensive", "blazer", "navy", 9000),
]


def test_budget_constraint_is_never_violated() -> None:
    wardrobe = [g for g in basic_wardrobe() if g.id not in ("f2", "b3")]
    for budget in (600, 1500, 3000, 5000):
        res = optimize_purchases(wardrobe, OFFICE_HEAVY, PREFS, OPTIONS, OptimizationParams(budget=budget))
        assert res.total_cost <= budget
        assert sum(s.option.price for s in res.selected) == res.total_cost
        assert len({s.option.subcategory for s in res.selected}) == len(res.selected)  # no duplicate types
        if res.selected:
            assert res.optimized_utility > res.baseline_utility


def test_optimiser_buys_what_fills_the_office_gap() -> None:
    wardrobe = [g for g in basic_wardrobe() if g.id not in ("f2", "b3")]  # no formal shoes or trousers
    res = optimize_purchases(wardrobe, OFFICE_HEAVY, PREFS, OPTIONS, OptimizationParams(budget=4000))
    bought = {s.option.subcategory for s in res.selected}
    assert res.status in ("optimal", "feasible")
    assert bought & {"loafers", "formal_shoes", "trousers_formal"}
    assert "tshirt" not in bought  # redundant with the owned white T-shirt
    assert all(s.contexts and s.complements for s in res.selected)  # explanations are populated
    assert res.objective["comparison"]["cp_sat_objective"] >= res.objective["comparison"]["greedy_objective"] - 1e-6


def test_infeasible_budget_and_no_candidates() -> None:
    res = optimize_purchases(basic_wardrobe(), OFFICE_HEAVY, PREFS, OPTIONS, OptimizationParams(budget=100))
    assert res.status == "no_affordable_candidates" and not res.selected
    assert optimize_purchases(basic_wardrobe(), OFFICE_HEAVY, PREFS, [], OptimizationParams(budget=3000)).status == \
        "no_candidates"


def test_no_purchase_when_nothing_helps() -> None:
    duplicates = [_option("dup", "tshirt", "white", 400)]
    res = optimize_purchases(basic_wardrobe(), contexts_from_frequencies({"college": "most_days"}), PREFS, duplicates,
                             OptimizationParams(budget=3000, min_gain=0.05))
    assert res.status == "no_beneficial_purchase" and res.total_cost == 0


def test_user_candidates_are_considered() -> None:
    wardrobe = [g for g in basic_wardrobe() if g.id != "f2"]
    mine = [_option("mine", "formal_shoes", "black", 2000, source="candidate")]
    res = optimize_purchases(wardrobe, OFFICE_HEAVY, PREFS, mine, OptimizationParams(budget=2500))
    assert [s.option.id for s in res.selected] == ["mine"] and res.selected[0].option.is_demo is False
