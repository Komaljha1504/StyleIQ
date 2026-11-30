"""Fashion image/text encoders built on Marqo-FashionSigLIP (open_clip, Apache-2.0).

Two interchangeable image backends share one interface:
* ``torch`` - the original open_clip PyTorch model.
* ``onnx``  - the vision tower exported to ONNX and executed with ONNX Runtime (CPU).
The text tower always runs in PyTorch (it is used for cached label prompts and search queries).
ONNX is only used when an exported model exists AND its recorded parity check passed.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from app.core.config import get_settings

logger = logging.getLogger(__name__)

ONNX_FILENAME = "fashion_siglip_vision.onnx"
ONNX_META_FILENAME = "fashion_siglip_vision.meta.json"


@dataclass(frozen=True)
class EncoderInfo:
    model_name: str
    image_backend: str
    embedding_dim: int
    device: str
    load_seconds: float

    @property
    def version(self) -> str:
        return f"{self.model_name.split('/')[-1]}"


class FashionEncoder:
    """Thread-safe wrapper; load once per process and reuse for every request."""

    def __init__(self, model_name: str, backend: str = "auto") -> None:
        import open_clip
        import torch

        start = time.perf_counter()
        torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
        self._torch = torch
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(model_name)
        self.model.eval()
        self.tokenizer = open_clip.get_tokenizer(model_name)
        self._lock = threading.Lock()
        self.model_name = model_name
        logit_scale = getattr(self.model, "logit_scale", None)
        self.logit_scale = float(logit_scale.exp().item()) if logit_scale is not None else 100.0
        self._ort_session: Any = None
        image_backend = "torch"
        if backend in ("auto", "onnx"):
            image_backend = self._try_load_onnx(required=(backend == "onnx"))
        with torch.inference_mode():
            dim = int(self.model.encode_text(self.tokenizer(["a shirt"])).shape[-1])
        self.info = EncoderInfo(model_name, image_backend, dim, "cpu", round(time.perf_counter() - start, 2))
        logger.info("Fashion encoder ready: %s", self.info)

    # -- ONNX -------------------------------------------------------------------------------------
    @staticmethod
    def onnx_dir() -> Path:
        return get_settings().model_cache_dir / "onnx"

    def _try_load_onnx(self, required: bool) -> str:
        path = self.onnx_dir() / ONNX_FILENAME
        meta_path = self.onnx_dir() / ONNX_META_FILENAME
        if not path.exists() or not meta_path.exists():
            if required:
                raise FileNotFoundError(f"ONNX model not found at {path}; run scripts/onnx_evaluate.py")
            return "torch"
        meta = json.loads(meta_path.read_text())
        if not meta.get("parity_passed"):
            logger.warning("ONNX export exists but parity check did not pass; using PyTorch")
            if required:
                raise RuntimeError("ONNX parity check failed")
            return "torch"
        # In auto mode ONNX is chosen only if it was *measured* faster for single-image inference (the worker's
        # workload). Set CV_EMBEDDING_BACKEND=onnx to force it (e.g. for batched re-embedding jobs).
        if not required and not meta.get("faster_at_batch1", False):
            logger.info("ONNX parity passed but it was not faster at batch size 1 on the benchmark machine; "
                        "using PyTorch (set CV_EMBEDDING_BACKEND=onnx to override)")
            return "torch"
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._ort_session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        return "onnx"

    # -- Encoding ---------------------------------------------------------------------------------
    def _pixel_batch(self, images: list[Image.Image]) -> Any:
        return self._torch.stack([self.preprocess(img.convert("RGB")) for img in images])

    def encode_images(self, images: list[Image.Image]) -> np.ndarray:
        if not images:
            return np.zeros((0, self.info.embedding_dim if hasattr(self, "info") else 768), np.float32)
        pixels = self._pixel_batch(images)
        if self._ort_session is not None:
            feats = self._ort_session.run(None, {"pixel_values": pixels.numpy().astype(np.float32)})[0]
        else:
            with self._lock, self._torch.inference_mode():
                feats = self.model.encode_image(pixels).float().numpy()
        return _l2_normalise(feats)

    def encode_images_torch(self, images: list[Image.Image]) -> np.ndarray:
        """Always use the PyTorch tower (used for ONNX parity evaluation)."""
        with self._lock, self._torch.inference_mode():
            return _l2_normalise(self.model.encode_image(self._pixel_batch(images)).float().numpy())

    def encode_texts(self, texts: list[str]) -> np.ndarray:
        with self._lock, self._torch.inference_mode():
            feats = self.model.encode_text(self.tokenizer(texts)).float().numpy()
        return _l2_normalise(feats)


def _l2_normalise(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float32)
    norms = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.clip(norms, 1e-12, None)
