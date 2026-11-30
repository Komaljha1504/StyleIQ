from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from tests.integration.conftest import build_wardrobe, create_item

API = "/api/v1"
pytestmark = pytest.mark.usefixtures("fallback_cv")


def _item_ids(outfit: dict) -> set[str]:  # type: ignore[type-arg]
    return {i["id"] for i in outfit["items"]}


def test_recommendations_use_real_wardrobe_and_change_with_occasion(client: TestClient, auth: dict[str, str]) -> None:
    w = build_wardrobe(client, auth)
    office = client.post(f"{API}/outfits/recommendations", headers=auth, json={"occasion": "office", "count": 3})
    assert office.status_code == 200, office.text
    data = office.json()
    owned = set(w.values())
    assert data["outfits"] and all(_item_ids(o) <= owned for o in data["outfits"])
    top = data["outfits"][0]
    assert {w["blue_shirt"], w["trousers"]} <= _item_ids(top)
    assert top["explanation"] and 0 < top["score"] <= 100 and "occasion" in top["components"]
    college = client.post(f"{API}/outfits/recommendations", headers=auth, json={"occasion": "college"}).json()
    assert all(w["formal_shoes"] not in _item_ids(o) for o in college["outfits"])
    anchored = client.post(f"{API}/outfits/recommendations", headers=auth,
                           json={"occasion": "dinner", "include_item_ids": [w["chinos"]]}).json()
    assert anchored["outfits"] and all(w["chinos"] in _item_ids(o) for o in anchored["outfits"])
    assert client.post(f"{API}/outfits/recommendations", headers=auth,
                       json={"occasion": "office", "include_item_ids": ["00000000-0000-0000-0000-000000000000"]}
                       ).status_code == 422


def test_regenerate_produces_different_outfits(client: TestClient, auth: dict[str, str]) -> None:
    build_wardrobe(client, auth)
    first = client.post(f"{API}/outfits/recommendations", headers=auth, json={"occasion": "college", "count": 2}).json()
    again = client.post(f"{API}/outfits/recommendations", headers=auth,
                        json={"occasion": "college", "count": 2, "regenerate": True}).json()
    assert {o["id"] for o in first["outfits"]} != {o["id"] for o in again["outfits"]}


def test_incomplete_wardrobe_message(client: TestClient, auth: dict[str, str]) -> None:
    create_item(client, auth, "tshirt", ["white"])
    r = client.post(f"{API}/outfits/recommendations", headers=auth, json={"occasion": "college"}).json()
    assert r["outfits"] == [] and "bottoms" in r["message"] and "footwear" in r["message"]


def test_save_feedback_wear_history_flow(client: TestClient, auth: dict[str, str]) -> None:
    w = build_wardrobe(client, auth)
    outfit = client.post(f"{API}/outfits/recommendations", headers=auth, json={"occasion": "college"}).json()[
        "outfits"][0]
    oid = outfit["id"]
    assert client.post(f"{API}/outfits/{oid}/save", headers=auth, json={"note": "Monday"}).json()["saved"] is True
    assert [o["id"] for o in client.get(f"{API}/outfits/saved", headers=auth).json()] == [oid]
    assert client.post(f"{API}/outfits/{oid}/feedback", headers=auth, json={"kind": "like"}).json()["feedback"] == "like"
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    entry = client.post(f"{API}/outfits/{oid}/wear", headers=auth, json={"worn_on": yesterday}).json()
    assert entry["worn_on"] == yesterday
    client.post(f"{API}/outfits/{oid}/wear", headers=auth, json={"worn_on": yesterday})  # idempotent per day
    history = client.get(f"{API}/outfits/history", headers=auth).json()
    assert len(history) == 1 and history[0]["outfit"]["id"] == oid
    worn_item = client.get(f"{API}/wardrobe/items/{next(iter(_item_ids(outfit)))}", headers=auth).json()
    assert worn_item["wear_count"] == 1 and worn_item["last_worn_at"] == yesterday
    future = (date.today() + timedelta(days=2)).isoformat()
    assert client.post(f"{API}/outfits/{oid}/wear", headers=auth, json={"worn_on": future}).status_code == 422
    # A recently worn outfit is not recommended again immediately.
    nxt = client.post(f"{API}/outfits/recommendations", headers=auth, json={"occasion": "college", "count": 6}).json()
    assert oid not in {o["id"] for o in nxt["outfits"]}
    # Disliked outfits are excluded.
    target = nxt["outfits"][0]["id"]
    client.post(f"{API}/outfits/{target}/feedback", headers=auth, json={"kind": "dislike", "reasons": ["colours"]})
    later = client.post(f"{API}/outfits/recommendations", headers=auth, json={"occasion": "college", "count": 6}).json()
    assert target not in {o["id"] for o in later["outfits"]}
    assert client.delete(f"{API}/outfits/{oid}/save", headers=auth).status_code == 204
    assert client.get(f"{API}/outfits/saved", headers=auth).json() == []
    assert w


def test_week_plan_and_custom_outfit(client: TestClient, auth: dict[str, str]) -> None:
    w = build_wardrobe(client, auth)
    plan = client.post(f"{API}/outfits/plan", headers=auth, json={"occasion": "college", "days": 5}).json()
    outfits = [d["outfit"] for d in plan if d["outfit"]]
    assert len(plan) == 5 and len({o["id"] for o in outfits}) == len(outfits) >= 4
    custom = client.post(f"{API}/outfits/custom", headers=auth,
                         json={"item_ids": [w["white_tee"], w["jeans"], w["sneakers"]], "occasion": "college"})
    assert custom.status_code == 201 and custom.json()["score"] > 50
    bad = client.post(f"{API}/outfits/custom", headers=auth,
                      json={"item_ids": [w["trousers"], w["sneakers"], w["formal_shoes"]], "occasion": "office"})
    assert bad.status_code == 422


def test_gap_analysis_and_budget_optimisation(client: TestClient, auth: dict[str, str]) -> None:
    client.patch(f"{API}/profile", headers=auth, json={"wardrobe_preference": "menswear",
                                                     "occasion_frequencies": {"office": "most_days",
                                                                              "everyday_casual": "weekly"}})
    w = build_wardrobe(client, auth)
    client.delete(f"{API}/wardrobe/items/{w['formal_shoes']}", headers=auth)
    report = client.post(f"{API}/insights/gaps", headers=auth).json()
    assert 0 < report["utility"] < 1 and report["coverage"][0]["occasion"] == "office"
    assert any(g["gap_type"] == "occasion_coverage" and g["occasion"] == "office" for g in report["gaps"])
    assert client.get(f"{API}/insights/gaps/latest", headers=auth).json()["id"] == report["id"]

    products = client.get(f"{API}/shopping/products?subcategory=loafers&max_price=2500", headers=auth).json()
    assert products["is_demo"] is True and products["notice"]
    assert products["products"] and all(p["price"] <= 2500 and p["is_demo"] for p in products["products"])
    assert all(p["compatible_items"] is not None for p in products["products"])

    cand = client.post(f"{API}/shopping/candidates", headers=auth, json={
        "title": "Black oxfords I saw", "subcategory": "formal_shoes", "color_name": "black", "price": 1900})
    assert cand.status_code == 201
    run = client.post(f"{API}/optimization/runs", headers=auth, json={"budget": 3000}).json()
    assert run["status"] in ("optimal", "feasible") and run["total_cost"] <= 3000
    assert run["remaining_budget"] == 3000 - run["total_cost"]
    assert run["optimized_utility"] > run["baseline_utility"]
    assert {p["subcategory"] for p in run["purchases"]} & {"formal_shoes", "loafers"}
    for p in run["purchases"]:
        assert p["contexts"] and p["enabled_outfits"] and p["complements"]
    assert run["objective"]["constraints"] and run["uses_demo_data"] in (True, False)
    assert client.get(f"{API}/optimization/runs", headers=auth).json()[0]["id"] == run["id"]
    broke = client.post(f"{API}/optimization/runs", headers=auth, json={"budget": 150}).json()
    assert broke["status"] == "no_affordable_candidates" and broke["purchases"] == []
    assert client.delete(f"{API}/shopping/candidates/{cand.json()['id']}", headers=auth).status_code == 204


def test_dashboard_reflects_actual_data(client: TestClient, auth: dict[str, str]) -> None:
    empty = client.get(f"{API}/analytics/dashboard", headers=auth).json()
    assert empty["totals"]["items"] == 0 and empty["gap_insights"] is None
    w = build_wardrobe(client, auth)
    client.patch(f"{API}/wardrobe/items/{w['jeans']}", headers=auth, json={"purchase_price": 2000})
    outfit = client.post(f"{API}/outfits/recommendations", headers=auth, json={"occasion": "college"}).json()[
        "outfits"][0]
    client.post(f"{API}/outfits/{outfit['id']}/save", headers=auth)
    client.post(f"{API}/outfits/{outfit['id']}/wear", headers=auth)
    client.post(f"{API}/outfits/{outfit['id']}/feedback", headers=auth, json={"kind": "like"})
    d = client.get(f"{API}/analytics/dashboard", headers=auth).json()
    assert d["totals"]["items"] == 9 and d["totals"]["saved_outfits"] == 1 and d["totals"]["outfits_worn"] == 1
    assert d["totals"]["wardrobe_value"] == 2000
    assert sum(c["count"] for c in d["category_distribution"]) == 9
    assert d["recommendation_activity"]["likes"] == 1
    assert d["recommendation_activity"]["recommended_outfits_worn"] == 1
    assert d["most_worn"] and d["most_worn"][0]["wear_count"] == 1
    assert d["never_worn_count"] == 9 - len(outfit["items"])
