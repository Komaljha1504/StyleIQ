"""Recommendation engine tests: verify scoring, rules, ranking, diversity and repetition logic directly."""

from datetime import date, timedelta

import pytest

from app.domain.taxonomy import OCCASIONS, Slot
from app.recommendations.generator import RecommendationError, generate_outfits, mmr_select, plan_days
from app.recommendations.personalization import FeedbackEvent, build_feedback_profile, train_like_model
from app.recommendations.scoring import (
    occasion_component,
    pair_compatibility,
    pattern_component,
    preference_component,
    score_outfit,
    style_component,
    weather_component,
)
from app.recommendations.types import FeedbackProfile, RequestContext, ScoredOutfit, UserPreferences, outfit_signature
from tests.factories import basic_wardrobe, garment

pytestmark = pytest.mark.no_db
NEUTRAL = FeedbackProfile()
PREFS = UserPreferences()


def _ids(outfit: ScoredOutfit) -> set[str]:
    return set(outfit.item_ids)


# --- Category compatibility -----------------------------------------------------------------------

def test_invalid_combinations_are_rejected() -> None:
    assert pair_compatibility(garment("a", "kurta", "white"), garment("b", "shorts", "khaki"))[0] is False
    assert pair_compatibility(garment("a", "blazer", "navy"), garment("b", "hoodie", "grey"))[0] is False
    assert pair_compatibility(garment("a", "formal_shoes", "black"), garment("b", "joggers", "black"))[0] is False
    assert pair_compatibility(garment("a", "tshirt", "black"), garment("b", "dhoti", "cream"))[0] is False


def test_classic_pairs_score_higher_than_fusion_defaults() -> None:
    _, classic = pair_compatibility(garment("a", "shirt_formal", "white"), garment("b", "trousers_formal", "navy"))
    _, fusion = pair_compatibility(garment("a", "kurta", "white"), garment("b", "chinos", "beige"))
    assert classic > fusion


def test_score_outfit_rejects_incompatible_outfit() -> None:
    result = score_outfit([garment("a", "kurta", "white"), garment("b", "shorts"), garment("c", "sandals")],
                          RequestContext(occasion="everyday_casual"), PREFS, NEUTRAL)
    assert not result.valid and result.reject_reason == "incompatible garment combination"


# --- Occasion suitability -------------------------------------------------------------------------

def test_occasion_bans_and_formality() -> None:
    gym_items = [garment("a", "sports_top"), garment("b", "track_pants"), garment("c", "sports_shoes")]
    office = OCCASIONS["office"]
    allowed, _, _ = occasion_component(gym_items, office, want_formal=False)
    assert allowed is False
    formal = [garment("a", "shirt_formal", "white"), garment("b", "trousers_formal"), garment("c", "formal_shoes")]
    ok, office_score, formality = occasion_component(formal, office, False)
    ok2, college_score, _ = occasion_component(formal, OCCASIONS["college"], False)
    assert ok and formality >= 4
    assert not ok2 or office_score > college_score


def test_results_change_with_occasion() -> None:
    w = basic_wardrobe()
    office = generate_outfits(w, RequestContext(occasion="office"), PREFS, NEUTRAL, n=3)
    college = generate_outfits(w, RequestContext(occasion="college"), PREFS, NEUTRAL, n=3)
    assert office.outfits and college.outfits
    assert {"t3", "b3"} <= _ids(office.outfits[0])  # formal shirt + formal trousers lead for office
    assert "f2" not in _ids(college.outfits[0])  # formal shoes are banned for college
    assert all("f2" not in _ids(o) for o in college.outfits)


def test_ethnic_wear_preferred_for_weddings() -> None:
    w = basic_wardrobe() + [garment("k1", "kurta", "maroon", styles=["traditional"]),
                            garment("k2", "churidar", "cream", styles=["traditional"]),
                            garment("k3", "juttis", "tan", styles=["traditional"])]
    wedding = generate_outfits(w, RequestContext(occasion="wedding"), PREFS, NEUTRAL, n=3)
    assert {"k1", "k2", "k3"} <= _ids(wedding.outfits[0])


# --- Components -------------------------------------------------------------------------------------

def test_pattern_balance() -> None:
    assert pattern_component([garment("a", "shirt_casual", pattern="striped"), garment("b", "jeans")]) == 1.0
    assert pattern_component([garment("a", "shirt_casual", pattern="checked"),
                              garment("b", "skirt", pattern="floral")]) < 0.5


def test_style_consistency_and_alignment() -> None:
    coherent = style_component([garment("a", "tshirt", styles=["minimalist"]),
                                garment("b", "jeans", styles=["minimalist"])], ["minimalist"])
    mixed = style_component([garment("a", "tshirt", styles=["sporty"]),
                             garment("b", "trousers_formal", styles=["formal"])], ["minimalist"])
    assert coherent is not None and mixed is not None and coherent > mixed


def test_preference_alignment_uses_favourite_and_avoided_colours() -> None:
    items = [garment("a", "tshirt", "mustard"), garment("b", "jeans", "denim blue")]
    liked, reasons = preference_component(items, UserPreferences(favorite_colors=["mustard"]))
    disliked, _ = preference_component(items, UserPreferences(avoided_colors=["mustard"]))
    assert liked > disliked and reasons


def test_weather_penalises_heavy_layers_in_heat() -> None:
    light = [garment("a", "tshirt"), garment("b", "shorts"), garment("c", "sandals")]
    heavy = [garment("a", "sweater"), garment("b", "jeans"), garment("c", "boots")]
    assert weather_component(light, 35)[0] > weather_component(heavy, 35)[0]
    assert weather_component(heavy, 8)[0] > weather_component(light, 8)[0]


def test_hot_weather_changes_ranking() -> None:
    w = basic_wardrobe() + [garment("s1", "sweater", "navy", styles=["classic"])]
    hot = generate_outfits(w, RequestContext(occasion="everyday_casual", temperature_c=36), PREFS, NEUTRAL, n=6)
    assert all("s1" not in _ids(o) for o in hot.outfits)
    assert all("weather" in o.components for o in hot.outfits)


def test_minimal_request_prefers_solid_neutral_outfits() -> None:
    w = [garment("t1", "tshirt", "white"), garment("t2", "shirt_casual", "hot pink", pattern="floral"),
         garment("b1", "jeans", "denim blue"), garment("f1", "sneakers", "white")]
    res = generate_outfits(w, RequestContext(occasion="everyday_casual", want_minimal=True), PREFS, NEUTRAL, n=2)
    assert "t1" in _ids(res.outfits[0]) and res.outfits[0].components["minimal"] >= 0.9


def test_specific_colour_and_exclusions() -> None:
    w = basic_wardrobe()
    res = generate_outfits(w, RequestContext(occasion="college", color="olive"), PREFS, NEUTRAL, n=3)
    assert res.outfits and all("t4" in _ids(o) for o in res.outfits)
    excl = generate_outfits(w, RequestContext(occasion="college", exclude_item_ids=["b1"]), PREFS, NEUTRAL, n=5)
    assert all("b1" not in _ids(o) for o in excl.outfits)


def test_anchor_item_is_always_included() -> None:
    res = generate_outfits(basic_wardrobe(), RequestContext(occasion="dinner", include_item_ids=["b2"]), PREFS,
                           NEUTRAL, n=4)
    assert res.outfits and all("b2" in _ids(o) for o in res.outfits)
    assert res.outfits[0].explanation[0].startswith("Built around")


def test_conflicting_anchors_raise() -> None:
    with pytest.raises(RecommendationError):
        generate_outfits(basic_wardrobe(), RequestContext(occasion="college", include_item_ids=["t1", "t2"]), PREFS,
                         NEUTRAL)


# --- Ranking, diversity, repetition -----------------------------------------------------------------

def test_rankings_are_deterministic_and_sorted_by_relevance_with_diversity() -> None:
    w = basic_wardrobe()
    a = generate_outfits(w, RequestContext(occasion="college"), PREFS, NEUTRAL, n=4)
    b = generate_outfits(w, RequestContext(occasion="college"), PREFS, NEUTRAL, n=4)
    assert [o.signature for o in a.outfits] == [o.signature for o in b.outfits]
    assert a.outfits[0].score == max(o.score for o in a.outfits)
    assert len({o.signature for o in a.outfits}) == len(a.outfits)  # no duplicates


def test_mmr_trades_relevance_for_diversity() -> None:
    w = {g.id: g for g in basic_wardrobe()}

    def outfit(ids: list[str], score: float) -> ScoredOutfit:
        return ScoredOutfit([w[i] for i in ids], "separates", score, {}, [], "college")

    near_dupe = [outfit(["t1", "b1", "f1"], 90), outfit(["t1", "b1", "f2"], 89), outfit(["t2", "b2", "f1"], 80)]
    chosen = mmr_select(near_dupe, 2)
    assert {o.signature for o in chosen} == {near_dupe[0].signature, near_dupe[2].signature}


def test_recently_worn_outfit_is_not_repeated_and_items_get_novelty_penalty() -> None:
    w = basic_wardrobe()
    first = generate_outfits(w, RequestContext(occasion="college"), PREFS, NEUTRAL, n=1).outfits[0]
    worn = FeedbackProfile(recently_worn_signatures={first.signature})
    again = generate_outfits(w, RequestContext(occasion="college"), PREFS, worn, n=5)
    assert first.signature not in {o.signature for o in again.outfits}
    for g in w:
        if g.id in first.item_ids:
            g.last_worn = date.today() - timedelta(days=1)
    fresh = generate_outfits(w, RequestContext(occasion="college"), PREFS, NEUTRAL, n=1).outfits[0]
    assert fresh.components["novelty"] < 1.0 or set(fresh.item_ids) != set(first.item_ids)


def test_regeneration_penalty_surfaces_new_outfits() -> None:
    w = basic_wardrobe()
    first = generate_outfits(w, RequestContext(occasion="college"), PREFS, NEUTRAL, n=2).outfits
    shown = FeedbackProfile(recently_shown={o.signature: 3 for o in first})
    second = generate_outfits(w, RequestContext(occasion="college"), PREFS, shown, n=2).outfits
    assert {o.signature for o in first} != {o.signature for o in second}


def test_disliked_outfits_are_excluded_and_liked_items_boosted() -> None:
    w = basic_wardrobe()
    top = generate_outfits(w, RequestContext(occasion="college"), PREFS, NEUTRAL, n=1).outfits[0]
    profile = build_feedback_profile([FeedbackEvent(top.item_ids, "dislike", top.signature, top.components)],
                                     set(), {})
    after = generate_outfits(w, RequestContext(occasion="college"), PREFS, profile, n=4)
    assert top.signature not in {o.signature for o in after.outfits}
    liked = build_feedback_profile([FeedbackEvent(["t2", "b2", "f1"], "like", outfit_signature(["t2", "b2", "f1"]),
                                                  {})], set(), {})
    assert liked.item_affinity["t2"] > 0 and liked.pair_affinity[frozenset({"t2", "b2"})] > 0
    boosted = score_outfit([w[1], w[5], w[7]], RequestContext(occasion="college"), PREFS, liked)
    plain = score_outfit([w[1], w[5], w[7]], RequestContext(occasion="college"), PREFS, NEUTRAL)
    assert boosted.score > plain.score and "personal" in boosted.components


def test_learned_model_requires_enough_labelled_feedback() -> None:
    few = [FeedbackEvent(["a"], "like", "s1", {"color": 0.9})] * 3
    assert train_like_model(few) == (None, 0.0)
    events = ([FeedbackEvent(["a"], "like", f"l{i}", {"color": 0.9, "occasion": 0.8}) for i in range(6)]
              + [FeedbackEvent(["b"], "dislike", f"d{i}", {"color": 0.2, "occasion": 0.3}) for i in range(6)])
    model, weight = train_like_model(events)
    assert model is not None and 0 < weight <= 0.4
    from app.recommendations.personalization import predict_like_probability

    assert predict_like_probability(model, {"color": 0.95, "occasion": 0.9}) > \
        predict_like_probability(model, {"color": 0.1, "occasion": 0.2})  # type: ignore[operator]


# --- Incomplete wardrobes and planning ---------------------------------------------------------------

def test_incomplete_wardrobe_returns_explanatory_message() -> None:
    res = generate_outfits([garment("t1", "tshirt"), garment("b1", "jeans")], RequestContext(occasion="college"),
                           PREFS, NEUTRAL)
    assert not res.outfits and "footwear" in (res.message or "")
    assert generate_outfits([], RequestContext(occasion="office"), PREFS, NEUTRAL).outfits == []


def test_outfits_respect_slot_grammar() -> None:
    w = basic_wardrobe() + [garment("o1", "blazer", "navy"), garment("a1", "watch", "silver")]
    for occ in ("office", "formal_meeting", "dinner"):
        for o in generate_outfits(w, RequestContext(occasion=occ), PREFS, NEUTRAL, n=6).outfits:
            slots = [g.slot for g in o.items]
            assert slots.count(Slot.FOOTWEAR) == 1
            assert slots.count(Slot.TOP) <= 1 and slots.count(Slot.BOTTOM) <= 1
            assert (Slot.TOP in slots and Slot.BOTTOM in slots) or Slot.ONE_PIECE in slots


def test_week_plan_has_no_repeats_and_bounded_reuse() -> None:
    w = basic_wardrobe() + [garment("t5", "polo", "navy"), garment("b4", "jeans", "black")]
    contexts = [RequestContext(occasion="college", today=date.today() + timedelta(days=i)) for i in range(5)]
    plan = plan_days(w, contexts, PREFS, NEUTRAL)
    picked = [p for p in plan if p is not None]
    assert len(picked) == 5
    assert len({p.signature for p in picked}) == 5
    core_usage: dict[str, int] = {}
    for p in picked:
        for g in p.items:
            if g.slot not in (Slot.FOOTWEAR, Slot.ACCESSORY):
                core_usage[g.id] = core_usage.get(g.id, 0) + 1
    assert max(core_usage.values()) <= 2


def test_grammar_rules() -> None:
    from app.recommendations.scoring import grammar_violation

    top, bottom, shoe = garment("a", "tshirt"), garment("b", "jeans"), garment("c", "sneakers")
    assert grammar_violation([top, bottom, shoe]) is None
    assert grammar_violation([top, bottom, shoe, garment("d", "formal_shoes")])
    assert grammar_violation([top, shoe])
    assert grammar_violation([garment("e", "saree"), garment("f", "heels")]) is None
    assert grammar_violation([garment("e", "saree"), top, garment("f", "heels")])
    assert grammar_violation([top, top, bottom, shoe])
