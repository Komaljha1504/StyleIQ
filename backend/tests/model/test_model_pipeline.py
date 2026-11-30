"""Tests that run the REAL FashionSigLIP model (no mocks). They validate behaviour and output structure on
self-generated images; they do NOT measure accuracy (no labelled evaluation dataset is bundled)."""

from __future__ import annotations

import io
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.computer_vision.embedder import FashionEncoder
from app.computer_vision.registry import registry
from app.database.session import session_scope
from app.domain.taxonomy import SUBCATEGORIES, Slot
from app.models import ClothingEmbedding
from app.services import jobs
from tests.conftest import model_available
from tests.factories import shirt_image, trousers_image

pytestmark = pytest.mark.model
API = "/api/v1"


@pytest.fixture(scope="module", autouse=True)
def _require_model() -> None:
    if not model_available():
        pytest.skip(f"FashionSigLIP unavailable: {registry.encoder_status.error}")


def _img(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGB")


def test_embeddings_are_normalised_and_deterministic() -> None:
    enc = registry.encoder
    assert enc is not None and enc.info.embedding_dim == 768
    a = enc.encode_images([_img(shirt_image())])
    b = enc.encode_images([_img(shirt_image())])
    assert a.shape == (1, 768) and np.allclose(np.linalg.norm(a, axis=1), 1, atol=1e-5)
    assert np.allclose(a, b, atol=1e-5)
    t = enc.encode_texts(["a photo of a shirt", "a photo of shoes"])
    assert t.shape == (2, 768) and np.allclose(np.linalg.norm(t, axis=1), 1, atol=1e-5)


def test_visual_similarity_orders_sensibly() -> None:
    enc = registry.encoder
    assert enc is not None
    shirt, shirt_small, trousers = enc.encode_images([
        _img(shirt_image((200, 30, 40))), _img(shirt_image((200, 30, 40))).resize((300, 300)),
        _img(trousers_image((200, 30, 40)))])
    assert float(shirt @ shirt_small) > 0.95
    assert float(shirt @ shirt_small) > float(shirt @ trousers)


def test_zero_shot_outputs_valid_distribution() -> None:
    clf = registry.classifier
    enc = registry.encoder
    assert clf is not None and enc is not None
    emb = enc.encode_images([_img(shirt_image())])[0]
    pred = clf.predict(emb, "subcategory")
    assert pred.label in SUBCATEGORIES and 0 < pred.confidence <= 1
    assert [p for _, p in pred.ranking] == sorted((p for _, p in pred.ranking), reverse=True)
    full = clf.predict_aggregated(emb, "pattern")
    assert sum(full.values()) == pytest.approx(1.0, abs=1e-3)
    womens_only = clf.predict(emb, "subcategory", allowed={"dress_casual", "saree", "skirt"})
    assert womens_only.label in {"dress_casual", "saree", "skirt"}


def test_analyzer_sanity_on_synthetic_garments() -> None:
    """Sanity check (not an accuracy claim): a drawn T-shirt should be read as an upper-body garment."""
    analysis = registry.analyzer.analyze(_img(shirt_image((200, 30, 40))))
    assert analysis.source == "model" and analysis.embedding is not None
    assert analysis.subcategory is not None and SUBCATEGORIES[analysis.subcategory.value].slot == Slot.TOP
    assert analysis.colors[0].name == "red"
    assert analysis.timings_ms["embedding"] > 0


def test_full_upload_pipeline_with_model(client: TestClient, auth: dict[str, str]) -> None:
    files = [("files", ("red.png", shirt_image((200, 30, 40)), "image/png")),
             ("files", ("navy.png", trousers_image((30, 40, 80)), "image/png")),
             ("files", ("green.png", shirt_image((40, 140, 70), stripes=(240, 240, 240)), "image/png"))]
    r = client.post(f"{API}/wardrobe/items/upload", headers=auth, files=files)
    assert r.status_code == 201 and len(r.json()["items"]) == 3
    assert jobs.drain() == 3
    items = client.get(f"{API}/wardrobe/items", headers=auth).json()["items"]
    assert all(i["analysis_source"] == "model" and i["subcategory"] for i in items)
    assert all(i["status"] in ("ready", "needs_review") for i in items)
    with session_scope() as db:
        embeddings = db.scalars(select(ClothingEmbedding)).all()
        assert len(embeddings) == 3 and all(len(e.embedding) == 768 for e in embeddings)
    red = next(i for i in items if i["colors"][0]["name"] == "red")
    sims = client.get(f"{API}/wardrobe/items/{red['id']}/similar", headers=auth).json()
    assert sims and sims[0]["method"] == "embedding" and -1 <= sims[0]["similarity"] <= 1
    # Text-to-image semantic search over pgvector embeddings.
    found = client.get(f"{API}/wardrobe/items?q=trousers", headers=auth).json()["items"]
    assert found and found[0]["colors"][0]["name"] == "navy"
    assert client.get(f"{API}/system/models").json()["embedding_model"]["state"] == "ready"


@pytest.mark.onnx
def test_onnx_runtime_matches_pytorch() -> None:
    meta_path = FashionEncoder.onnx_dir() / "fashion_siglip_vision.meta.json"
    if not meta_path.exists():
        pytest.skip("ONNX model not exported; run scripts/onnx_evaluate.py")
    import onnxruntime as ort

    enc = registry.encoder
    assert enc is not None
    session = ort.InferenceSession(str(FashionEncoder.onnx_dir() / "fashion_siglip_vision.onnx"),
                                   providers=["CPUExecutionProvider"])
    images = [_img(shirt_image((20, 160, 200))), _img(trousers_image())]
    pixels = enc._pixel_batch(images).numpy()
    onnx_out = session.run(None, {"pixel_values": pixels})[0]
    onnx_out /= np.linalg.norm(onnx_out, axis=1, keepdims=True)
    torch_out = enc.encode_images_torch(images)
    assert np.min(np.sum(onnx_out * torch_out, axis=1)) > 0.9999
    assert json.loads(meta_path.read_text())["parity_passed"] is True
