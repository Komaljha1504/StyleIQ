"""Durable background jobs on PostgreSQL (no extra broker needed for a student-budget deployment).

Jobs are rows in ``jobs``. Workers claim one atomically with ``FOR UPDATE SKIP LOCKED`` so several
worker threads or processes can run safely. Failed jobs are retried with a bounded attempt count; jobs
left 'running' by a crashed process are re-queued on startup. Workers run inside the API process by
default and can also run standalone (``python -m app.worker``).
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.session import session_scope
from app.models import Job

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
Handler = Callable[[uuid.UUID, dict[str, Any]], None]
_handlers: dict[str, Handler] = {}


def register_handler(kind: str, handler: Handler) -> None:
    _handlers[kind] = handler


def enqueue(db: Session, kind: str, payload: dict[str, Any], user_id: uuid.UUID | None = None) -> Job:
    job = Job(kind=kind, payload=payload, user_id=user_id, status="queued")
    db.add(job)
    db.flush()
    _wake.set()
    return job


def _claim(db: Session) -> tuple[uuid.UUID, str, dict[str, Any]] | None:
    row = db.execute(text("""
        UPDATE jobs SET status = 'running', started_at = now(), attempts = attempts + 1
        WHERE id = (
            SELECT id FROM jobs WHERE status = 'queued' ORDER BY created_at
            FOR UPDATE SKIP LOCKED LIMIT 1)
        RETURNING id, kind, payload""")).first()
    return (row[0], row[1], row[2]) if row else None


def run_one() -> bool:
    """Claim and execute a single job. Returns False when the queue is empty."""
    with session_scope() as db:
        claimed = _claim(db)
    if claimed is None:
        return False
    job_id, kind, payload = claimed
    handler = _handlers.get(kind)
    try:
        if handler is None:
            raise RuntimeError(f"No handler registered for job kind {kind!r}")
        handler(job_id, payload)
    except Exception as exc:
        logger.exception("Job %s (%s) failed", job_id, kind)
        with session_scope() as db:
            job = db.get(Job, job_id)
            if job is not None:
                job.error = f"{type(exc).__name__}: {exc}"[:2000]
                job.status = "queued" if job.attempts < MAX_ATTEMPTS else "failed"
                if job.status == "failed":
                    job.finished_at = _now(db)
                    on_fail = _failure_hooks.get(kind)
                    if on_fail:
                        on_fail(db, payload, job.error)
        return True
    with session_scope() as db:
        job = db.get(Job, job_id)
        if job is not None:
            job.status, job.finished_at, job.error = "succeeded", _now(db), None
    return True


def _now(db: Session) -> Any:
    return db.execute(text("SELECT now()")).scalar_one()


_failure_hooks: dict[str, Callable[[Session, dict[str, Any], str], None]] = {}


def register_failure_hook(kind: str, hook: Callable[[Session, dict[str, Any], str], None]) -> None:
    _failure_hooks[kind] = hook


def requeue_stale() -> int:
    with session_scope() as db:
        result = db.execute(text("UPDATE jobs SET status = 'queued' WHERE status = 'running'"))
        return int(result.rowcount or 0)


def drain(max_jobs: int = 1000) -> int:
    """Process jobs synchronously until the queue is empty (used by tests and scripts)."""
    count = 0
    while count < max_jobs and run_one():
        count += 1
    return count


_wake = threading.Event()
_stop = threading.Event()
_threads: list[threading.Thread] = []


def _loop() -> None:
    while not _stop.is_set():
        try:
            worked = run_one()
        except Exception:
            logger.exception("Worker loop error; backing off")
            worked = False
            time.sleep(2)
        if not worked:
            _wake.wait(timeout=2.0)
            _wake.clear()


def start_workers(count: int) -> None:
    if _threads:
        return
    _stop.clear()
    for i in range(max(0, count)):
        thread = threading.Thread(target=_loop, name=f"styleiq-worker-{i}", daemon=True)
        thread.start()
        _threads.append(thread)


def stop_workers() -> None:
    _stop.set()
    _wake.set()
    for thread in _threads:
        thread.join(timeout=5)
    _threads.clear()
