"""Process-wide model registry: models are loaded once, lazily or at startup, never per request."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any

from app.computer_vision.detector import GarmentDetector
from app.computer_vision.embedder import FashionEncoder
from app.computer_vision.pipeline import FallbackGarmentAnalyzer, GarmentAnalyzer, ModelGarmentAnalyzer
from app.computer_vision.zero_shot import ZeroShotClassifier
from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class ModelStatus:
    state: str = "not_loaded"  # not_loaded | loading | ready | failed | disabled
    error: str | None = None
    info: dict[str, Any] | None = None


class ModelRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._encoder: FashionEncoder | None = None
        self._classifier: ZeroShotClassifier | None = None
        self._analyzer: GarmentAnalyzer | None = None
        self._detector: GarmentDetector | None = None
        self.encoder_status = ModelStatus()
        self.detector_status = ModelStatus()
        self._fallback = FallbackGarmentAnalyzer()

    def _load_encoder(self) -> None:
        settings = get_settings()
        if not settings.cv_enabled:
            self.encoder_status = ModelStatus("disabled", "CV_ENABLED=false")
            return
        self.encoder_status = ModelStatus("loading")
        start = time.perf_counter()
        try:
            encoder = FashionEncoder(settings.cv_model_name, settings.cv_embedding_backend)
            classifier = ZeroShotClassifier(encoder, settings.model_cache_dir)
        except Exception as exc:
            logger.exception("Fashion model failed to load; using OpenCV fallback analyser")
            self.encoder_status = ModelStatus("failed", f"{type(exc).__name__}: {exc}")
            return
        self._encoder, self._classifier = encoder, classifier
        self._analyzer = ModelGarmentAnalyzer(encoder, classifier)
        self.encoder_status = ModelStatus("ready", info={
            "model": encoder.info.model_name, "image_backend": encoder.info.image_backend,
            "embedding_dim": encoder.info.embedding_dim, "load_seconds": round(time.perf_counter() - start, 1),
            "model_version": self._analyzer.model_version, "license": "Apache-2.0 (Marqo-FashionSigLIP)",
        })

    def ensure_loaded(self) -> None:
        with self._lock:
            if self.encoder_status.state == "not_loaded":
                self._load_encoder()

    @property
    def analyzer(self) -> GarmentAnalyzer:
        self.ensure_loaded()
        return self._analyzer or self._fallback

    @property
    def encoder(self) -> FashionEncoder | None:
        self.ensure_loaded()
        return self._encoder

    @property
    def classifier(self) -> ZeroShotClassifier | None:
        self.ensure_loaded()
        return self._classifier

    @property
    def embedding_model_version(self) -> str | None:
        analyzer = self.analyzer
        return analyzer.model_version if isinstance(analyzer, ModelGarmentAnalyzer) else None

    def detector(self) -> GarmentDetector | None:
        settings = get_settings()
        with self._lock:
            if self.detector_status.state == "not_loaded":
                if not (settings.cv_enabled and settings.cv_detector_enabled):
                    self.detector_status = ModelStatus("disabled", "detector disabled by configuration")
                else:
                    self.detector_status = ModelStatus("loading")
                    try:
                        self._detector = GarmentDetector(settings.cv_detector_model)
                        self.detector_status = ModelStatus("ready", info={
                            "model": settings.cv_detector_model, "license": "Apache-2.0 (OWL-ViT)"})
                    except Exception as exc:
                        logger.exception("Detector failed to load")
                        self.detector_status = ModelStatus("failed", f"{type(exc).__name__}: {exc}")
        return self._detector

    def status(self) -> dict[str, Any]:
        return {"embedding_model": vars(self.encoder_status), "detector": vars(self.detector_status)}


registry = ModelRegistry()
