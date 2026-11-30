import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core.config import get_settings
from app.database.session import session_scope
from app.models import AttributeCorrection, ClothingAttribute, ClothingImage
from app.services import jobs
from tests.conftest import register
from tests.factories import shirt_image
from tests.integration.conftest import create_item, unique_image

API = "/api/v1"
pytestmark = pytest.mark.usefixtures("fallback_cv")


def test_upload_multiple_with_validation_and_processing(client: TestClient, auth: dict[str, str]) -> None:
    buf = io.BytesIO()
    Image.new("RGB", (80, 80)).save(buf, format="GIF")
    r = client.post(f"{API}/wardrobe/items/upload", headers=auth, files=[
        ("files", ("a.png", unique_image(), "image/png")),
        ("files", ("b.jpg", shirt_image((20, 120, 60), fmt="JPEG"), "image/jpeg")),
        ("files", ("c.gif", buf.getvalue(), "image/gif")),
        ("files", ("d.png", b"\x89PNG not really", "image/png")),
    ])
    assert r.status_code == 201, r.text
    body = r.json()
    assert len(body["items"]) == 2 and {x["filename"] for x in body["rejected"]} == {"c.gif", "d.png"}
    assert all(i["status"] == "processing" for i in body["items"])
    assert jobs.drain() == 2
    for item in body["items"]:
        detail = client.get(f"{API}/wardrobe/items/{item['id']}", headers=auth).json()
        assert detail["status"] == "needs_review"  # fallback analyser cannot determine the clothing type
        assert detail["analysis_source"] == "fallback" and detail["colors"]
        assert "subcategory" in detail["needs_review_fields"]
        assert client.get(detail["image_url"], headers=auth).headers["content-type"] == "image/jpeg"


def test_duplicate_photo_is_rejected(client: TestClient, auth: dict[str, str]) -> None:
    img = shirt_image((90, 30, 140))
    assert len(client.post(f"{API}/wardrobe/items/upload", headers=auth,
                           files=[("files", ("x.png", img, "image/png"))]).json()["items"]) == 1
    r = client.post(f"{API}/wardrobe/items/upload", headers=auth, files=[("files", ("y.png", img, "image/png"))])
    assert r.json()["items"] == [] and r.json()["rejected"][0]["code"] == "duplicate_image"


def test_upload_limits(client: TestClient, auth: dict[str, str]) -> None:
    too_many = [("files", (f"{i}.png", unique_image(), "image/png"))
                for i in range(get_settings().max_files_per_upload + 1)]
    assert client.post(f"{API}/wardrobe/items/upload", headers=auth, files=too_many).status_code == 422
    big = b"\x89PNG" + b"0" * (get_settings().max_upload_bytes + 10)
    r = client.post(f"{API}/wardrobe/items/upload", headers=auth, files=[("files", ("big.png", big, "image/png"))])
    assert r.json()["rejected"][0]["code"] == "file_too_large"


def test_corrections_are_stored_as_structured_training_data(client: TestClient, auth: dict[str, str]) -> None:
    item = create_item(client, auth, "kurta", ["maroon", "gold"], pattern="embroidered", fit="regular",
                       occasions=["wedding", "festive"], purchase_price=1499)
    assert item["status"] == "ready" and item["category"] == "ethnic_wear" and item["slot"] == "top"
    assert [c["name"] for c in item["colors"]] == ["maroon", "gold"]
    attrs = {a["attribute"]: a for a in item["attributes"]}
    assert attrs["subcategory"]["source"] == "user" and attrs["subcategory"]["value"] == "kurta"
    r = client.patch(f"{API}/wardrobe/items/{item['id']}", headers=auth, json={"pattern": "solid"})
    assert r.json()["pattern"] == "solid"
    with session_scope() as db:
        corrections = db.scalars(select(AttributeCorrection).where(AttributeCorrection.attribute == "pattern")).all()
        assert [c.new_value for c in corrections][-1] == "solid"
        pattern_attr = db.scalar(select(ClothingAttribute).where(ClothingAttribute.attribute == "pattern"))
        assert pattern_attr is not None and pattern_attr.source == "user"
        assert pattern_attr.predicted_value is not None  # original model/fallback value retained


def test_reanalysis_never_overwrites_user_corrections(client: TestClient, auth: dict[str, str]) -> None:
    item = create_item(client, auth, "jeans", ["black"])
    client.post(f"{API}/wardrobe/items/{item['id']}/reanalyze", headers=auth)
    jobs.drain()
    after = client.get(f"{API}/wardrobe/items/{item['id']}", headers=auth).json()
    assert after["subcategory"] == "jeans" and [c["name"] for c in after["colors"]] == ["black"]


def test_search_filter_sort_and_favourites(client: TestClient, auth: dict[str, str]) -> None:
    a = create_item(client, auth, "tshirt", ["white"], styles=["minimalist"])
    b = create_item(client, auth, "jeans", ["denim blue"], brand="Levis")
    create_item(client, auth, "saree", ["maroon"], occasions=["wedding"])
    client.patch(f"{API}/wardrobe/items/{a['id']}", headers=auth, json={"favorite": True})

    def ids(params: str) -> set[str]:
        return {i["id"] for i in client.get(f"{API}/wardrobe/items?{params}", headers=auth).json()["items"]}

    assert ids("category=lower_wear") == {b["id"]}
    assert ids("color=white") == {a["id"]}
    assert ids("favorite=true") == {a["id"]}
    assert ids("style=minimalist") == {a["id"]}
    assert len(ids("occasion=wedding")) == 1
    assert ids("q=levis") == {b["id"]}  # keyword fallback when the model is not loaded
    assert client.get(f"{API}/wardrobe/items?sort=name", headers=auth).json()["total"] == 3


def test_delete_removes_item_images_and_outfits(client: TestClient, auth: dict[str, str]) -> None:
    item = create_item(client, auth, "polo", ["navy"])
    with session_scope() as db:
        keys = db.scalars(select(ClothingImage.storage_key)).all()
    root = get_settings().storage_local_root
    assert all((root / k).exists() for k in keys)
    assert client.delete(f"{API}/wardrobe/items/{item['id']}", headers=auth).status_code == 204
    assert client.get(f"{API}/wardrobe/items/{item['id']}", headers=auth).status_code == 404
    assert not any((root / k).exists() for k in keys)


def test_users_cannot_access_each_others_wardrobe(client: TestClient) -> None:
    alice = register(client)
    item = create_item(client, alice, "blazer", ["navy"])
    bob = register(client)
    client.cookies.clear()
    assert client.get(f"{API}/wardrobe/items", headers=bob).json()["total"] == 0
    assert client.get(f"{API}/wardrobe/items/{item['id']}", headers=bob).status_code == 404
    assert client.patch(f"{API}/wardrobe/items/{item['id']}", headers=bob, json={"name": "mine"}).status_code == 404
    assert client.delete(f"{API}/wardrobe/items/{item['id']}", headers=bob).status_code == 404
    assert client.get(item["image_url"], headers=bob).status_code == 404
    assert client.get(f"{API}/wardrobe/items/{item['id']}/similar", headers=bob).status_code == 404
    assert client.get(f"{API}/wardrobe/items/{item['id']}", headers=alice).status_code == 200


def test_similar_items_without_embeddings_uses_attributes(client: TestClient, auth: dict[str, str]) -> None:
    navy = create_item(client, auth, "tshirt", ["navy"])
    create_item(client, auth, "tshirt", ["black"])
    create_item(client, auth, "polo", ["navy"])
    sims = client.get(f"{API}/wardrobe/items/{navy['id']}/similar", headers=auth).json()
    assert sims and all(s["method"] == "attributes" for s in sims)
    assert sims == sorted(sims, key=lambda s: -s["similarity"])


def test_invalid_item_updates_rejected(client: TestClient, auth: dict[str, str]) -> None:
    item = create_item(client, auth, "tshirt", ["white"])
    for bad in ({"subcategory": "spacesuit"}, {"colors": ["ultraviolet"]}, {"formality": 9}, {"colors": []},
                {"occasions": ["mars"]}):
        assert client.patch(f"{API}/wardrobe/items/{item['id']}", headers=auth, json=bad).status_code == 422, bad


def test_changing_type_resets_type_dependent_attributes(client: TestClient, auth: dict[str, str]) -> None:
    item = create_item(client, auth, "tshirt", ["navy"])
    assert item["formality"] == 1
    # Client re-sends the old (T-shirt) formality while correcting the type: it must not stick.
    fixed = client.patch(f"{API}/wardrobe/items/{item['id']}", headers=auth,
                         json={"subcategory": "shirt_formal", "formality": 1, "warmth": 1, "comfort": 3}).json()
    assert fixed["formality"] == 4 and fixed["comfort"] == 2
    # An explicit user choice in the same request is respected.
    custom = client.patch(f"{API}/wardrobe/items/{item['id']}", headers=auth,
                          json={"subcategory": "polo", "formality": 3}).json()
    assert custom["formality"] == 3
