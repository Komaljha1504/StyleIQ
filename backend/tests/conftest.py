"""Shared fixtures. Integration tests run against a real PostgreSQL + pgvector test database (styleiq_test).

Environment is configured BEFORE the app is imported so settings pick up the test values.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="styleiq-test-"))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://styleiq:styleiq_dev_password@localhost:5433/styleiq_test")
os.environ["ENVIRONMENT"] = "test"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["STORAGE_LOCAL_ROOT"] = str(_TMP / "uploads")
os.environ["CV_WARMUP_ON_STARTUP"] = "false"
os.environ["CV_WORKER_THREADS"] = "0"  # tests process jobs synchronously with jobs.drain()
os.environ["REDIS_URL"] = ""
os.environ["WEATHER_ENABLED"] = "false"
os.environ["GEMINI_API_KEY"] = ""
os.environ["RATE_LIMIT_AUTH_PER_MINUTE"] = "1000"
os.environ["RATE_LIMIT_UPLOAD_PER_HOUR"] = "1000"
os.environ["RATE_LIMIT_ASSISTANT_PER_HOUR"] = "1000"
os.environ.setdefault("CV_ENABLED", "true")
os.environ["BODY_DATA_ENCRYPTION_KEY"] = "q9H7m1p0kSx3YQ0bWm1vVZ7N9wq8u2n6Kq3VZ2m1C0s="

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import BACKEND_ROOT, get_settings  # noqa: E402
from app.database.session import get_engine, session_scope  # noqa: E402

PRESERVED_TABLES = {"clothing_subcategories", "catalog_products", "alembic_version"}


@pytest.fixture(scope="session", autouse=True)
def _database() -> Iterator[None]:
    get_settings.cache_clear()
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    command.upgrade(cfg, "head")
    from app.database.seed import seed_reference_data

    with session_scope() as db:
        seed_reference_data(db)
    yield
    get_engine().dispose()
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture(autouse=True)
def _clean_tables(request: pytest.FixtureRequest) -> Iterator[None]:
    yield
    if "no_db" in request.keywords:
        return
    with get_engine().begin() as conn:
        tables = [r[0] for r in conn.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).all() if r[0] not in PRESERVED_TABLES]
        if tables:
            conn.execute(text(f"TRUNCATE {', '.join(tables)} CASCADE"))


@pytest.fixture(scope="session")
def app():  # type: ignore[no-untyped-def]
    from app.main import app as fastapi_app

    return fastapi_app


@pytest.fixture
def client(app) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    with TestClient(app) as c:
        yield c


def register(client: TestClient, email: str | None = None, password: str = "Wardrobe123") -> dict[str, str]:
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": password, "display_name": "Test"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client: TestClient) -> dict[str, str]:
    return register(client)


def model_available() -> bool:
    from app.computer_vision.registry import registry

    registry.ensure_loaded()
    return registry.encoder_status.state == "ready"
