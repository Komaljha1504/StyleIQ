# StyleIQ

**AI-powered personal fashion intelligence and wardrobe optimisation platform.**

StyleIQ turns the clothes you already own into a structured, searchable digital wardrobe, recommends outfits
from it for real Indian occasions (college, office, internships, weddings, festivals, travel …), finds the gaps
that matter for *your* lifestyle, and uses constraint optimisation to decide which purchase within a budget
(e.g. ₹3,000) would add the most practical value, or tells you to keep your money.

> Wardrobe-first: get more out of what you own before buying anything new.

---

## The problem
People own plenty of clothes yet struggle to decide what to wear, repeat the same combinations, buy items that
don't work with their wardrobe, and get generic advice that ignores their style, occasions and budget. Generic
chatbots can talk about fashion but don't know what you own, can't remember what you wore, and can't prove a
purchase is worth it.

## The solution
| Pillar | What StyleIQ does |
|---|---|
| Computer vision & deep learning | Photo validation, segmentation, CIELAB colour extraction, FashionSigLIP image embeddings, zero-shot category/pattern/style, OWL-ViT multi-item detection |
| ML & recommendation systems | Grammar-constrained candidate generation, 12-component explainable scoring, MMR diversity, repetition control, online per-user learning from feedback |
| Wardrobe optimisation | Lifestyle-weighted, saturating utility U(W); gap analysis; OR-Tools CP-SAT purchase selection with a greedy baseline |
| LLM & agentic AI | LangGraph workflow, Gemini function calling over 13 typed tools, grounding validator, offline deterministic planner |
| Model optimisation | ONNX export of the vision tower with measured parity and latency (PyTorch vs ONNX Runtime vs INT8) |

## Features
* **Accounts & progressive onboarding**: wardrobe type (menswear/womenswear/both), lifestyle presets that seed
  occasion frequencies, styles, favourite/avoided colours, fit, comfort, city (weather), climate, budget.
  Optional encrypted body measurements with explicit consent.
* **Digital wardrobe**: multi-image upload with previews and progress, background analysis, review & correction
  of detected attributes (corrections stored as structured, versioned data), search (semantic text-to-image when
  the model is loaded), filters, favourites, similar items, duplicate detection, wear tracking, cost-per-wear.
* **Outfit recommendations**: occasion-aware, weather-aware, comfortable/minimal/formal modes, colour and style
  direction, build-around and exclude items, alternatives, styling tips, like/dislike, save, "wear today",
  history, regenerate.
* **Occasion planner**: quick looks per occasion and multi-day plans with no repeated outfit and bounded reuse.
* **Wardrobe gap analysis**: coverage per occasion vs how often you dress for it, versatile additions with
  measured utility gain, balance, style, season, colour, redundancy, "rediscover" underused items.
* **Budget optimisation**: your own shortlist (real prices you enter) + a clearly labelled demo catalogue; exact
  CP-SAT selection with explanations (outfits enabled, items complemented, gaps fixed, coverage before → after).
* **Product discovery**: filters (category, colour, style, price, brand), "best with my wardrobe" ranking, gap-driven mode.
* **AI assistant**: natural-language requests ("₹3,000, what should I buy?", "outfits with my black trousers",
  "five outfits for my college week") answered by real tools with rendered cards; works without an API key.
* **Dashboard & analytics**: totals, category/colour/style distributions, most/never worn, recent items, wear and
  recommendation activity, acceptance rate, utility over time, budget insights. All computed from your own data.

## Screenshots
_Add screenshots here before publishing (landing, wardrobe, outfit card with score breakdown, gap analysis, budget
optimiser, assistant)._ E.g. `docs/screenshots/outfits.png`.

## Technology stack
| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, React Router, TanStack Query, React Hook Form + Zod, Recharts, vite-plugin-pwa |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| CV / DL | PyTorch (CPU), open_clip (Marqo-FashionSigLIP), transformers (OWL-ViT), OpenCV |
| Model optimisation | ONNX, ONNX Runtime (FP32 + dynamic INT8 evaluated) |
| ML / optimisation | NumPy, scikit-learn, Google OR-Tools CP-SAT |
| LLM / agents | LangGraph, Google Gemini API (`google-genai`) |
| Data | PostgreSQL 16 + pgvector, Redis (rate limiting), local or Supabase Storage, local or Supabase Auth |
| Testing / tooling | Pytest, Vitest + Testing Library, Playwright, Locust, Docker Compose |

## Architecture
A modular monolith with pure domain engines. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md),
[docs/DATABASE.md](docs/DATABASE.md), [docs/AI_ML_PIPELINE.md](docs/AI_ML_PIPELINE.md), [docs/API.md](docs/API.md).

```
React PWA ─► FastAPI routers ─► services ─► engines (recommendations · optimisation · agents) ─► PostgreSQL + pgvector
                                     └─► computer vision (FashionSigLIP · OWL-ViT · OpenCV) ◄─ background job workers
```

## Recommendation methodology (short)
Outfits follow a slot grammar (top + bottom + footwear, or one-piece + footwear, plus optional layers and
accessories) and ~40 explicit incompatibility rules. Candidates are beam-searched and scored as a weighted
average of colour harmony (CIELAB/LCh rules), category compatibility, pattern balance, style consistency,
occasion suitability (formality + tradition fit), preferences, comfort, weather, image-embedding signals,
novelty and personal feedback. MMR re-ranking ensures diversity; dislikes and recently worn outfits are
excluded. Every outfit carries a score breakdown and plain-language explanation.

## Optimisation methodology (short)
`U(W) = Σ_c π_c · min(1, Q_c/need_c)`: occasions weighted by how often you dress for them, counting only good
(score ≥ 60), distinct outfits up to what a two-week rotation needs, with garment reuse caps. Purchases are chosen
by CP-SAT maximising utility gain minus redundancy and price penalties, subject to the budget, one item per type,
and a maximum number of items. A greedy baseline is reported for comparison. Details in
[docs/AI_ML_PIPELINE.md](docs/AI_ML_PIPELINE.md).

## Getting started (local)

**Prerequisites:** Docker Desktop, Python 3.12, Node.js 20+ (tested with 24). About 3 GB free RAM for the model.
Keep the repository **outside OneDrive or other cloud-synced folders**: OneDrive "Files On-Demand" turned
source files into placeholders that Node/Playwright treat as symlinks, and syncing `.venv`/`node_modules` is slow.

```bash
# 1. Configuration
cp .env.example .env            # then set JWT_SECRET (and optionally BODY_DATA_ENCRYPTION_KEY, GEMINI_API_KEY)

# 2. Infrastructure (PostgreSQL + pgvector on :5433, Redis on :6380)
docker compose up -d db redis

# 3. Backend
cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows   (source .venv/bin/activate on macOS/Linux)
pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --port 8000  # first start downloads FashionSigLIP (~0.8 GB) in the background

# 4. Frontend (new terminal)
cd frontend
npm install
npm run dev                       # http://localhost:5173 (proxies /api to :8000)
```

Optional:
* `python -m app.worker`: run image analysis in a separate process (set `CV_WORKER_THREADS=0` for the API).
* `python ../scripts/onnx_evaluate.py`: export the vision tower to ONNX and regenerate the benchmark report.
* Full containerised stack: `docker compose --profile full up -d --build` → web on http://localhost:8080.
  (The Dockerfiles are provided; the containerised build was **not** executed during development, see Known limitations.)

### Environment variables
All options are documented in [.env.example](.env.example). Key ones:

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | local compose DB | PostgreSQL with pgvector |
| `JWT_SECRET` | dev placeholder | **Required** in production (startup fails otherwise) |
| `AUTH_PROVIDER` | `local` | `supabase` needs `SUPABASE_URL`, `SUPABASE_ANON_KEY` |
| `STORAGE_BACKEND` | `local` | `supabase` needs `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` |
| `GEMINI_API_KEY` | empty | Empty → built-in assistant (same tools, rule-based understanding) |
| `BODY_DATA_ENCRYPTION_KEY` | empty | Fernet key; empty disables body-measurement storage |
| `CV_ENABLED` / `CV_EMBEDDING_BACKEND` | `true` / `auto` | `auto` uses ONNX only if parity passed **and** it was measured faster |
| `REDIS_URL` | local | Falls back to in-memory rate limiting if unavailable |

## Testing
```bash
cd backend
pytest tests/unit tests/integration        # engines + API against a real PostgreSQL test database
pytest tests/model                         # real FashionSigLIP + pgvector + ONNX parity (downloads weights)
cd ../frontend
npm test                                   # Vitest component/unit tests
npx playwright test                        # E2E against the running API (E2E_SLOW=1 on low-memory machines)
locust -f ../loadtest/locustfile.py ApiUser --headless -u 50 -r 5 -t 2m --host http://127.0.0.1:8000
```
Results from the development run, including failures and measured performance, are recorded in
[docs/TESTING.md](docs/TESTING.md).

## Deployment
Low-cost path: a single VM (2+ vCPU, 4 GB+ RAM) running `docker compose --profile full`, a managed PostgreSQL
with pgvector (e.g. Supabase), Supabase Storage for images, and HTTPS via a reverse proxy (set `COOKIE_SECURE=true`,
`ENVIRONMENT=production`, a strong `JWT_SECRET`, and `CORS_ORIGINS`). Scale image inference by running additional
`app.worker` processes; the job queue is safe for multiple consumers. StyleIQ is **not** currently deployed publicly.

## Performance & scaling
Measured on the development laptop (single process, 50 concurrently active simulated users): 0 errors, ~3 req/s;
with 3 API processes ~4.2 req/s and median latency 2.3 s. These numbers are far from production targets and are
limited by an 8 GB machine with < 0.6 GB free RAM; see [docs/TESTING.md](docs/TESTING.md) for the full tables.

Path toward large scale (e.g. 10,000 concurrently active users). This is a plan built on stated assumptions, **not
a tested result**:
* Assume ~1 request per active user every 10–15 s → roughly 700–1,000 req/s at 10k concurrent active users.
* Stateless API → run N uvicorn/gunicorn workers per instance behind a load balancer (keep-alive > client idle).
* Move gap analysis and budget optimisation to the existing job queue (async, rate-limited), so request workers
  only serve sub-second endpoints; cache recommendations per (user, occasion, wardrobe version) in Redis.
* Separate CV worker fleet (`python -m app.worker`), batch embeddings (ONNX measured 2.5× faster at batch 8),
  GPU optional.
* PostgreSQL: connection pooling (PgBouncer), read replica for analytics, partition `recommendation_events`.
* LLM: per-user quotas are already enforced; budget tokens per day; degrade to the offline planner on errors.
* Validate each step with the Locust suite on staging hardware before claiming any capacity.

## Security & privacy
Argon2id passwords; HttpOnly SameSite cookies + CSRF header; strict per-user data isolation (404 for others'
resources, covered by tests); content-based upload validation, size/pixel limits, re-encoding that strips EXIF/GPS;
images only served after ownership checks; Fernet-encrypted optional body data with consent; per-user/IP rate
limits; LLM tools cannot receive a user id; grounding validator for LLM output; no secrets in the frontend;
full account deletion including stored images.

## Known limitations
* **No accuracy claims**: there is no licensed, labelled set of real wardrobe photos, so classification accuracy
  has not been measured. Zero-shot recognition will make mistakes on real photos; the review/correction flow
  exists for that reason, and corrections are logged as future training/evaluation data.
* **Product data is demonstration data**: no live retailer integration (affiliate APIs need approved accounts).
  The provider interface is ready; all demo products/prices are labelled as illustrative.
* **Supabase Auth/Storage adapters are implemented but untested** (no credentials were available).
* **Gemini integration tested with a scripted fake client only** (no API key available); the offline assistant
  and the LangGraph workflow are tested end-to-end.
* The Docker images were written but not built/run during development (resource constraints).
* Performance numbers come from one 8 GB laptop; no claim of supporting 10,000 concurrent users is made.
  See [docs/TESTING.md](docs/TESTING.md) for measured numbers and the scaling plan.

## Future enhancements
Live affiliate catalogue providers (offline feed ingestion), richer weather (forecast-based weekly planning),
outfit calendar sync, virtual try-on (behind a provider interface with consent), body-fit/size prediction from
measurements, fine-tuning on consented correction data, GPU/batched inference workers, Kubernetes-free horizontal
scaling of API and workers.

## License
MIT (see [LICENSE](LICENSE)). Third-party models are downloaded at runtime under their own licences (Apache-2.0).
