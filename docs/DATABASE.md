# Database

PostgreSQL 16 with the `pgvector` extension. Schema managed by Alembic (`backend/alembic/versions/0001_initial_schema.py`).
Image bytes live in object storage (local disk or Supabase Storage); PostgreSQL stores only references and metadata.

## Entity overview

```
users 1─1 user_profiles            users 1─* occasion_preferences       users 1─0..1 body_measurements (encrypted)
users 1─* clothing_items ─* clothing_images | clothing_item_colors | clothing_attributes | clothing_embeddings
clothing_items *─1 clothing_subcategories (taxonomy, seeded)      clothing_items 1─* attribute_corrections
users 1─* outfits 1─* outfit_items *─1 clothing_items
outfits 1─* saved_outfits | outfit_history | user_feedback | recommendation_events
users 1─* wardrobe_insights 1─* wardrobe_gaps
users 1─* purchase_candidates     catalog_products (provider data, `is_demo`)
users 1─* optimization_runs 1─* purchase_recommendations
users 1─* chat_sessions 1─* chat_messages        users 1─* llm_usage        jobs (durable background queue)
```

## Tables

| Table | Purpose / notable constraints |
|---|---|
| `users` | Unique email; Argon2id hash (local auth) or `(auth_provider, external_id)` for Supabase users. |
| `user_profiles` | Preferences used by every engine (styles, colours, fits, sizes JSONB, comfort 1–3, climate, budget ≥ 0, onboarding state). |
| `occasion_preferences` | `(user, occasion) → frequency`; drives lifestyle weights π_c. |
| `body_measurements` | Fernet-encrypted JSON blob; only exists with explicit consent. |
| `clothing_subcategories` | Taxonomy seeded from `app/domain/taxonomy.py` (code is the source of truth; table enforces FKs). |
| `clothing_items` | Structured garment data; CHECKs on formality 1–5, warmth 0–3, comfort 1–3, status enum, price ≥ 0. Indexes `(user_id, status)`, `(user_id, category)`. |
| `clothing_images` | Storage key (unique), dimensions, size, pHash, mean LAB; original + thumbnail. |
| `clothing_item_colors` | Ranked colours with palette name, hex, LAB and area ratio. |
| `clothing_attributes` | Current value per attribute with source (model/fallback/user), confidence, model alternatives, original prediction. |
| `attribute_corrections` | Append-only log of user corrections (future labelled dataset). |
| `clothing_embeddings` | `vector(768)` per `(item, model_version)`; `user_id` indexed for exact per-user scans. |
| `outfits` / `outfit_items` | Unique `(user_id, signature)` where signature = SHA-256 of sorted item ids; score, components, explanation. |
| `saved_outfits`, `outfit_history`, `user_feedback` | Saves; wear log (unique per outfit per day); like/dislike with component snapshot (training data). |
| `recommendation_events` | Impression log (rank, score, context) for diversity, analytics and offline evaluation. |
| `wardrobe_insights`, `wardrobe_gaps` | Persisted gap-analysis runs (utility history). |
| `catalog_products`, `purchase_candidates` | Shopping options; catalogue rows carry `is_demo`. |
| `optimization_runs`, `purchase_recommendations` | Budget runs with solver status, utilities, objective comparison and explanations. |
| `chat_sessions`, `chat_messages`, `llm_usage` | Assistant conversations (with tool calls and cards) and token accounting. |
| `jobs` | Background queue: status, attempts (max 3), error; index `(status, created_at)`. |

## Ownership and isolation
Every user-owned row carries `user_id` with `ON DELETE CASCADE`. Every query in the service layer filters by
the authenticated user's id; lookups of another user's resource return **404** (not 403) so existence is not
leaked. Integration tests cover cross-user access for items, images, similarity, outfits and chat sessions.
Account deletion removes all rows by cascade and deletes stored image objects.

## Design notes
* pgvector is used only for image embeddings. Per-user similarity is an exact scan restricted by `user_id`.
* Derived data (colours, embeddings, attributes) can be recomputed from the original images.
* Outfit identity by signature lets feedback, saves and history refer to the same combination across requests.
