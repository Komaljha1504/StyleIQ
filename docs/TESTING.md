# Testing & quality report

Every number below was produced by actually running the suites on the development machine on 2026-11-29.
Nothing is extrapolated. Where something was not run or could not be completed, that is stated.

**Test environment:** Windows 11, Intel 8-logical-core CPU, 7.7 GB RAM, **no GPU**; Python 3.12.10, Node 24.11,
PostgreSQL 16 + pgvector and Redis 7 in Docker Desktop (WSL2). The repository lives in a OneDrive-synced folder;
during the session OneDrive (2–2.7 GB committed) plus Docker's VM (~1.8 GB) left < 0.5 GB of free RAM, which
heavily affected browser E2E and load-test timings (see below).

## Summary

| Suite | Tool | Executed | Passed | Failed | Skipped |
|---|---|---|---|---|---|
| Backend unit (engines, CV preprocessing, agents) | Pytest | 79 | 79 | 0 | 0 |
| Backend integration (real PostgreSQL + pgvector API tests) | Pytest + TestClient | 34 | 34 | 0 | 0 |
| Real-model CV (FashionSigLIP, pgvector similarity, text search, ONNX parity) | Pytest | 6 | 6 | 0 | 0 |
| Frontend component/unit | Vitest + Testing Library | 9 | 9 | 0 | 0 |
| Browser E2E | Playwright (Chromium) | 2 | 2 | 0 | 0 |
| Load | Locust | 4 measured stages (+ 3 earlier baseline stages) | see below | | |

Final run on the final code: `pytest tests` → **119 passed** (unit + integration + real model, 376 s).
Individual commands: `pytest tests/unit tests/integration` (113 passed), `pytest tests/model` (6 passed),
`npx vitest run` (9 passed), `E2E_PREVIEW=1 E2E_SLOW=8 npx playwright test` (2 passed).

## End-to-end (Playwright, real stack: production build + FastAPI + PostgreSQL)
* **Desktop journey (passed, 1.7 min)**: open the landing page → register → 4-step onboarding (menswear,
  working professional, minimalist + navy, ₹3,000 budget) → upload **6 real image files** through the file input →
  background analysis completes → open, review and **correct every item** (type + colours) → office
  recommendations contain formal pieces → like, save, open score breakdown → college recommendations differ →
  gap analysis → ₹3,000 budget optimisation → assistant answers "I need an outfit for a formal dinner" with outfit
  cards → log out, log back in → the saved outfit and analytics persist.
* **Mobile (Pixel 7) layout (passed)**: landing has no horizontal overflow, registration + onboarding,
  bottom navigation works, no overflow inside the app.
* **Important caveat**: the passing journey ran with the API in CV-fallback mode (`CV_ENABLED=false`, the real
  OpenCV analyser) because with the vision model loaded the 8 GB machine ran out of memory (OneDrive + Docker
  using ~4.5 GB) and browser steps took minutes. The journey corrects every attribute through the UI either way.
  The real-model path (upload → FashionSigLIP → pgvector → similarity/search) is verified by the 6 model tests,
  and an earlier E2E attempt with the model loaded completed upload + model analysis before timing out later.

## What the backend tests verify
* **Recommendation engine (25 tests)**: invalid pair rejection (kurta + shorts, blazer + hoodie, …), outfit
  grammar, occasion bans and formality, results changing with occasion, ethnic wear chosen for weddings, pattern
  balance, style coherence, favourite/avoided colours, weather (heavy layers removed at 36 °C), minimalist mode,
  colour constraint, exclusions, anchors, deterministic ranking, MMR diversity, no repeats of worn/disliked outfits,
  regeneration surfaces new outfits, affinity learning, learned-model threshold, incomplete wardrobes, week plans
  with bounded reuse.
* **Optimisation (13 tests)**: lifestyle weights/needs, saturation & quality threshold, accessory variants not
  counted as new outfits, utility prefers a versatile formal bottom over ten extra T-shirts, gap detection of
  missing formal footwear, no invented needs outside the lifestyle, redundancy/balance gaps, non-negative marginal
  gain, **budget never exceeded across budgets**, one item per type, CP-SAT objective ≥ greedy objective,
  infeasible budget, no-purchase outcome, user shortlist candidates.
* **Colour science (10)**: sRGB→LAB reference values, CIEDE2000 against Sharma et al. reference pairs, palette
  snapping, harmony rules.
* **CV preprocessing (15)**: JPEG/PNG/WebP accepted and re-encoded, **EXIF/GPS stripped**, empty/garbage/GIF/
  oversized/tiny rejected, pHash stability, colour-aware duplicate check, segmentation ignores background,
  two-colour garments, fallback analyser.
* **Agents (16)**: intent planner on the 11 example requests from the brief, schema validity of planned calls,
  tool-schema conversion, grounding validator (invented ids/prices), offline answer composition.
* **API integration (34)**: registration/login/logout, Argon2id hashing, password policy, CSRF header on cookie
  writes, tampered tokens, progressive onboarding, profile validation, encrypted body measurements, password change,
  account deletion with cascade; uploads (multi-file, invalid files, duplicates, limits), corrections stored with
  original predictions, re-analysis never overwrites corrections, type change resets type-dependent attributes,
  search/filter/sort, deletion removes images, **cross-user isolation (404 for another user's items, images,
  similarity, sessions)**; recommendations from the real wardrobe, regenerate, save/feedback/wear/history, plans,
  custom outfits, gap analysis, demo-labelled products, candidates, optimisation within budget, dashboard numbers
  equal to the data; assistant offline mode with real tools, LangGraph + scripted LLM tool loop, grounding validator
  replacing hallucinated prices, LLM failure fallback, invalid tool arguments, rate limiting (429).
* **Real model (6)**: 768-d normalised deterministic embeddings, sensible visual similarity ordering, valid
  zero-shot distributions, analyser reads a drawn T-shirt as an upper-body garment with red colour, full upload →
  worker → pgvector pipeline with embedding-based similar items and text-to-image search ("trousers" → the navy
  trousers first), ONNX Runtime output parity with PyTorch (> 0.9999 cosine).

## Bugs found by testing and fixed
| Bug | Found by | Fix |
|---|---|---|
| Duplicate-photo check used greyscale pHash only: a red and a blue shirt shot the same way were rejected as duplicates | Writing API tests | Duplicate requires same pHash **and** similar mean colour; regression test |
| Custom outfits could contain two pairs of shoes | Integration test | Outfit grammar enforced inside `score_outfit` for every path |
| Accessory variants counted as new outfits, inflating purchase value (a belt "raised" college coverage) | Optimiser smoke run | Rotations and CP-SAT treat variants of the same core outfit as one |
| Greedy baseline reported on a different objective than CP-SAT | Optimiser smoke run | Both evaluated on the same model; objectives reported |
| Optimisation took 13.5 s | Profiling | Model built once (assumptions for evaluation), grouped identical options, plain-Python hot paths → 2.2 s |
| `CORS_ORIGINS` from `.env` crashed startup | Starting the server | `NoDecode` + comma splitting |
| Assistant page crashed (blank screen): effect returned a Promise from `scrollIntoView` | Playwright mobile test | Effect body fixed; app-wide error boundaries added |
| Correcting the type kept the old type's formality (formal shirt kept T-shirt formality, so no office outfits) | Playwright journey | Type change resets type-dependent attributes unless explicitly set; UI updates sliders; regression test |
| DB commit happened **after** the response was sent; an immediate follow-up request could 401 | Playwright journey logs | `Depends(get_db, scope="function")` via `DbSession`; regression test |
| Recommendation requests waited on the encoder lock held by background image analysis | Request latency logs | Occasion text embeddings precomputed at model load |
| Rate-limiter singleton race (two Redis clients created) | Server logs | Double-checked locking |
| Recommendation request made ~80 sequential DB round trips (persisting 12 outfits one by one) | Profiling under load | Batched upsert/insert/serialisation: **80 → 19 statements**, best-case 0.75 s → 0.17 s |
| Connection resets under load (6/14/23 failures at 10/25/50 VUs) | Locust | Uvicorn closed idle keep-alive connections after 5 s while clients reused them; `--timeout-keep-alive 75` → **0 failures** |
| Budget optimisation took 60 s for a 15-item wardrobe | Profiling | Cached unit style vectors, bounded variant search in utility pools, cheap compatibility pre-filter → **14–16 s**, same objective |
| Preference bonus (β = 0.03) let the solver pick items for colour/style match while utility rose only 0.3 points | Inspecting objective vs utility | β = 0.005 (tie-breaker); the same case now finds the max-utility set, where CP-SAT beat greedy (0.8456 vs 0.8430) |
| Load script kept running users whose login failed (hundreds of meaningless 401s) | Locust 50-VU run | Retry login, then `StopUser`; that run is excluded from results |

## ONNX
Measured results and environment: [benchmarks/ONNX_RESULTS.md](benchmarks/ONNX_RESULTS.md). Parity passed; ONNX
Runtime slower at batch 1, 2.5× faster at batch 8; INT8 rejected (label agreement 20/24).

## Model accuracy
**Not measured.** There is no licensed, labelled dataset of real wardrobe photos in this project, and
self-generated drawings are not a valid accuracy benchmark. Methodology for future evaluation: collect consented
photos through the app; use the `attribute_corrections` log as ground truth; report per-class precision/recall
and top-1/top-3 accuracy for subcategory, pattern and colour, plus Precision@K for similar-item retrieval.

## Performance & load testing (Locust)
**Setup.** API in a single uvicorn process (or 3 where stated) on the same laptop as Locust and PostgreSQL;
`CV_ENABLED=false` (the workload does not upload images; it frees RAM); 100 seeded users with 15-item wardrobes
(`loadtest/seed_users.py`); auth rate limit raised for the test only. Workload per virtual user (VU): think time
2–8 s; task weights wardrobe list 30, recommendations 20, dashboard 10, profile 8, search 8, feedback 8, gap
analysis 3, budget optimisation 2. Ramp 2 VUs/s, 150 s per stage. Raw CSVs in `loadtest/results/`.

**Terminology.** A VU is a simulated person with think time, so 50 VUs ≈ 50 *concurrently active users*, which
produce far fewer *simultaneous requests* (throughput × latency, Little's law). Registered users are unrelated.

| Stage | Workers | Requests | Failures | Throughput (req/s) | p50 | p95 | p99 | Recommendations p50 / p95 | Optimisation p50 |
|---|---|---|---|---|---|---|---|---|---|
| 10 VUs (before fixes) | 1 | 208 | 6 (resets) | 1.42 | 0.9 s | 6.2 s | 35 s | 1.8 s / 5.2 s | 42 s |
| 25 VUs (before fixes) | 1 | 310 | 14 (resets) | 2.10 | 4.5 s | 14 s | 23 s | 7.7 s / 14 s | 61 s |
| 50 VUs (before fixes) | 1 | 325 | 23 (resets) | 2.19 | 11 s | 38 s | 50 s | 12 s / 44 s | 72 s |
| 10 VUs | 1 | 179 | **0** | 1.24 | 1.8 s | 11 s | 33 s | 2.8 s / 9.7 s | 28 s |
| 25 VUs | 1 | 317 | **0** | 2.23 | 5.0 s | 14 s | 20 s | 8.6 s / 13 s | 15 s |
| 50 VUs | 1 | 449 | **0** | 3.05 | 7.7 s | 24 s | 32 s | 10 s / 26 s | 48 s |
| 50 VUs | **3** | 620 | **0** | **4.21** | **2.3 s** | 19 s | 40 s | 3.3 s / 23 s | 41 s |

Unloaded single requests on the same machine: wardrobe list 0.09–0.3 s, dashboard 0.1–0.3 s, recommendations
0.17–0.7 s, budget optimisation 14–16 s (15-item wardrobe, 182 catalogue options).

**Interpretation (honest).**
* These latencies do **not** meet production targets. The laptop had < 0.6 GB free RAM throughout (OneDrive and
  Docker's VM held ~4.5 GB), Locust/PostgreSQL/API shared 8 logical cores, and the API ran as 1–3 processes.
* **Bottleneck 1: CPU-bound Python per process.** Recommendation scoring and gap/optimisation runs are pure Python,
  so one process saturates around 3 req/s here. Adding processes helped (+38 % throughput, p50 7.7 s → 2.3 s).
* **Bottleneck 2: budget optimisation is heavy** (seconds of CPU per run). It should be an asynchronous job with
  polling (the job queue already exists) and rate-limited per user, so it never blocks request workers.
* **Bottleneck 3: Argon2id** (64 MiB per hash) makes login bursts memory-hungry; keep it (security) but size
  instances for it, or offload auth to Supabase Auth.
* No 10,000-concurrent-user claim is made. The design scales horizontally (stateless API, DB-backed queue,
  Redis rate limits), and the next steps toward that target are listed in the README's scaling section.

**Recommended targets for a staging environment** (to verify on dedicated hardware, not yet met here): reads
p95 < 300 ms, recommendations p95 < 1.5 s, error rate < 0.5 %, CPU < 70 % at target load, optimisation as an
async job completing p95 < 30 s.
