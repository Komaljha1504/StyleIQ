# Architecture

StyleIQ is a **modular monolith**: one FastAPI codebase with clear internal boundaries, plus a React PWA.
Microservices would add deployment, tracing and consistency cost with no matching benefit at this scale. The
only component with a genuinely different scaling profile (image inference) already runs as a separate
worker role (`python -m app.worker`), sharing code but not process.

```
 React PWA (Vite, TS, Tailwind)  ──/api (same origin via Vite proxy / nginx)──►  FastAPI (app.main)
                                                                                     │
   api/v1 routers ──► services (use cases) ──► domain engines (pure Python, no web/ORM imports)
        │                   │                     ├─ recommendations/  (grammar, scoring, MMR, personalisation)
        │                   │                     ├─ optimization/     (utility U(W), gaps, CP-SAT purchases)
        │                   │                     └─ agents/           (LangGraph workflow, typed tools, LLM client)
        │                   ├─ computer_vision/   (preprocessing, segmentation, colour, FashionSigLIP, OWL-ViT)
        │                   └─ integrations/      (storage, auth providers, weather, catalogue)
        ▼
 PostgreSQL 16 + pgvector  ◄── SQLAlchemy 2 / Alembic        Redis (rate limiting)
        ▲
 jobs table ◄── background workers (threads in the API process, or a separate `app.worker` process)
```

## Layers and responsibilities

| Layer | Package | Responsibility |
|---|---|---|
| API | `app/api/v1` | HTTP routing, request validation (Pydantic), auth dependencies, rate limits. No business logic. |
| Services | `app/services` | Use cases: load data, call engines, persist results, serialise responses. |
| Domain engines | `app/recommendations`, `app/optimization` | Pure, deterministic algorithms on plain dataclasses. Unit-tested without a database. |
| Computer vision | `app/computer_vision` | Image validation, segmentation, colours, embeddings, zero-shot attributes, detection, ONNX runtime. |
| Agentic AI | `app/agents` | LangGraph workflow, typed tools wrapping services, Gemini client, grounding validator, offline planner. |
| Integrations | `app/integrations` | Storage (local / Supabase), auth providers (local / Supabase), weather (Open-Meteo), catalogue providers. |
| Data | `app/models`, `alembic/` | ORM models, migrations, reference-data seeding. |
| Core | `app/core` | Settings, security (Argon2id, JWT, Fernet), errors, logging, rate limiter, dependencies. |

## Key flows

**Image upload → structured wardrobe item**
1. `POST /wardrobe/items/upload` validates each file by content (not extension), caps size and pixel count,
   applies EXIF orientation, **re-encodes to JPEG (stripping all metadata incl. GPS)**, computes a perceptual hash
   plus mean colour (duplicate check), stores original + thumbnail, creates the item as `processing` and enqueues a job.
2. A worker claims the job (`SELECT … FOR UPDATE SKIP LOCKED`), optionally splits multi-item photos with OWL-ViT,
   then runs segmentation → colour extraction → FashionSigLIP embedding → zero-shot category/pattern/style.
3. Results are written as structured attributes with confidence and model version; low-confidence items become
   `needs_review`. User corrections are stored separately and never overwritten by re-analysis.

**Recommendation request**: services load the wardrobe (+ embeddings), weather (if available), feedback signals
(likes, dislikes, saves, wear history, recent impressions) and precomputed occasion text embeddings, then call
the pure `generate_outfits` engine and persist outfits + impression events.

**Assistant message**: the LangGraph graph plans (Gemini function calling, or the deterministic planner when no
key is configured / the LLM fails), executes validated tools inside a DB savepoint, then validates the LLM's final
text against tool outputs before persisting the message with structured cards.

## Design decisions (and why)

| Decision | Reason |
|---|---|
| DB-backed job queue instead of Celery | One less moving part for a student budget; durable, retryable, concurrency-safe via `SKIP LOCKED`. Swappable later. |
| Sessions commit **before** the response (`Depends(get_db, scope="function")`) | Found in E2E testing: committing after the response let a client's next request (profile right after register) race the commit. |
| HttpOnly cookie + custom header CSRF defence (Bearer also accepted) | No tokens in JS-readable storage; API clients/load tests use Bearer. |
| Images served via ownership-checked endpoint | Private photos are never publicly addressable. |
| Recommendation/optimisation engines independent of the LLM | Deterministic, explainable, testable; the LLM only orchestrates and explains. |
| Exact per-user vector scans (no ANN index on wardrobe embeddings) | Wardrobes are small; filtered ANN can silently miss rows. |
| Precomputed label/occasion text embeddings | Request handling never waits on the encoder lock held by background inference (found under load). |
| ONNX used only when parity passed **and** measured faster | Measured: ONNX was slower at batch 1 on the dev machine, faster at batch 8. |
