from __future__ import annotations

import colorsys
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.computer_vision.registry import ModelStatus, registry
from app.services import jobs
from tests.factories import shirt_image


@pytest.fixture
def fallback_cv() -> Iterator[None]:
    """Run uploads through the real OpenCV fallback analyser (as when model weights are unavailable).

    Keeps API tests fast and independent of model accuracy; the real model is exercised in test_model_*.py."""
    saved = (registry._encoder, registry._classifier, registry._analyzer, registry.encoder_status)
    registry._encoder = registry._classifier = registry._analyzer = None
    registry.encoder_status = ModelStatus("disabled", "tests: fallback analyser")
    yield
    registry._encoder, registry._classifier, registry._analyzer, registry.encoder_status = saved


_counter = [0]


def unique_image() -> bytes:
    _counter[0] += 1
    h = (_counter[0] * 0.137) % 1.0
    r, g, b = colorsys.hsv_to_rgb(h, 0.7, 0.4 + 0.5 * ((_counter[0] * 0.31) % 1.0))
    return shirt_image((int(r * 255), int(g * 255), int(b * 255)), stripes=None if _counter[0] % 2 else (250, 250, 250))


def create_item(client: TestClient, auth: dict[str, str], subcategory: str, colors: list[str],
                **fields: Any) -> dict[str, Any]:
    r = client.post("/api/v1/wardrobe/items/upload", headers=auth,
                    files=[("files", (f"{subcategory}.png", unique_image(), "image/png"))])
    assert r.status_code == 201, r.text
    assert r.json()["items"], r.json()
    item_id = r.json()["items"][0]["id"]
    jobs.drain()
    body = {"subcategory": subcategory, "colors": colors, "pattern": fields.pop("pattern", "solid"),
            "mark_reviewed": True, **fields}
    r = client.patch(f"/api/v1/wardrobe/items/{item_id}", headers=auth, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def build_wardrobe(client: TestClient, auth: dict[str, str]) -> dict[str, str]:
    spec = {
        "white_tee": ("tshirt", ["white"]), "navy_tee": ("tshirt", ["navy"]), "blue_shirt": ("shirt_formal", ["sky blue"]),
        "olive_shirt": ("shirt_casual", ["olive"]), "jeans": ("jeans", ["denim blue"]), "chinos": ("chinos", ["beige"]),
        "trousers": ("trousers_formal", ["charcoal"]), "sneakers": ("sneakers", ["white"]),
        "formal_shoes": ("formal_shoes", ["black"]),
    }
    return {name: create_item(client, auth, sub, colors)["id"] for name, (sub, colors) in spec.items()}
