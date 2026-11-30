from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from sqlalchemy import text

from app.api.v1 import assistant, auth, insights, outfits, profile, wardrobe
from app.computer_vision.registry import registry
from app.core.rate_limit import get_rate_limiter
from app.database.session import session_scope
from app.integrations.storage import get_storage

api_router = APIRouter()
for module in (auth, profile, wardrobe, outfits, insights, assistant):
    api_router.include_router(module.router)


@api_router.get("/health", tags=["system"])
def health() -> dict[str, Any]:
    db_ok = True
    try:
        with session_scope() as db:
            db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database": db_ok,
        "rate_limiter": get_rate_limiter().backend,
        "storage": get_storage().name,
    }


@api_router.get("/system/models", tags=["system"])
def models() -> dict[str, Any]:
    """Which ML models are loaded and with which runtime (PyTorch or ONNX Runtime)."""
    return registry.status()
