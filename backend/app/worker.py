"""Standalone background worker: ``python -m app.worker`` (scale image analysis separately from the API)."""

from __future__ import annotations

import logging
import signal
import time

from app.computer_vision.registry import registry
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.services import (
    analysis_service,  # noqa: F401 - registers job handlers
    jobs,
)


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    log = logging.getLogger("styleiq.worker")
    registry.ensure_loaded()
    log.info("Model status: %s", registry.status())
    jobs.requeue_stale()
    jobs.start_workers(max(1, settings.cv_worker_threads))
    stopping = False

    def _stop(*_: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    while not stopping:
        time.sleep(0.5)
    jobs.stop_workers()


if __name__ == "__main__":
    main()
