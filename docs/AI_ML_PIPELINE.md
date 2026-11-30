# AI / ML pipeline

Everything below runs locally on CPU. No model was trained or fine-tuned in this project: all learned
components are pretrained models used for inference, plus a small per-user logistic-regression model that is
trained online from each user's own feedback.

## Models, roles and licences

| Model | Source | Licence | Role in StyleIQ |
|---|---|---|---|
| Marqo-FashionSigLIP (ViT-B-16-SigLIP) | `hf-hub:Marqo/marqo-fashionSigLIP` via `open_clip` | Apache-2.0 | 768-d image & text embeddings; zero-shot category / pattern / style / formality; visual similarity; text search; occasion alignment signal |
| OWL-ViT base patch32 | `google/owlvit-base-patch32` via `transformers` | Apache-2.0 | Open-vocabulary detection to split multi-item photos (loaded lazily, only when requested) |
| OpenCV | `opencv-python-headless` | Apache-2.0 | Decoding, segmentation (border colour model / GrabCut), pHash, texture cues |
| scikit-learn | | BSD-3 | k-means colour clustering; per-user LogisticRegression on feedback |

Weights are downloaded on first use into the Hugging Face cache (`~/.cache/huggingface`) and are **not** part
of the repository. Exported ONNX files live in `MODEL_CACHE_DIR` (default `~/.cache/styleiq`).

### Why not YOLO / EfficientNet / plain CLIP?
* **YOLO (Ultralytics)**: its pretrained COCO weights have no garment classes (only person/tie/handbag/…), so it
  would need fine-tuning on a licensed clothing dataset; Ultralytics code and weights are AGPL-3.0, which would
  impose AGPL on this whole public repository. OWL-ViT detects garments from text queries with no training.
* **EfficientNet / ImageNet classifiers**: ImageNet labels are not a fashion taxonomy; a classifier head would need
  labelled data we do not have. Zero-shot FashionSigLIP covers the full (Western + Indian) taxonomy without training.
* **Generic CLIP**: FashionSigLIP is a fashion-domain fine-tune of SigLIP with the same interface. Marqo reports
  better fashion retrieval than FashionCLIP (vendor-reported; not re-measured here).

## Image pipeline (`app/computer_vision`)
1. **Validation & normalisation** (`preprocessing.py`): content-sniffed format (JPEG/PNG/WebP only), ≤ 10 MB,
   ≤ 40 MP (decompression-bomb guard), EXIF transpose, alpha flattened, resized to ≤ 1600 px, re-encoded to JPEG
   (all metadata incl. GPS removed), 480 px thumbnail, 64-bit DCT pHash and centre mean LAB (duplicate check
   requires same structure **and** colour).
2. **Segmentation** (`segmentation.py`): background modelled from the image border in CIELAB; falls back to GrabCut
   with a centred rectangle on cluttered backgrounds; largest connected component kept.
3. **Colour** (`color.py`): masked pixels → CIELAB → k-means (k ≤ 5) → clusters merged when CIEDE2000 < 9 → tiny
   clusters dropped → snapped to a 40-colour fashion palette (navy, maroon, mustard, olive …). Colour is measured
   from pixels because vision-language models are unreliable at fine colour distinctions.
4. **Embedding** (`embedder.py`): FashionSigLIP image tower (PyTorch, or ONNX Runtime when enabled), L2-normalised.
5. **Zero-shot attributes** (`zero_shot.py`): prompt ensembles per label; label embeddings cached on disk keyed by
   model + prompt hash; softmax(logit_scale × cosine). Category is restricted to the user's wardrobe preference.
   Confidence < 0.45 → `needs_review`. A "not clothing" prompt set flags non-garment photos.
6. **Fallback** (`pipeline.py`): if the model cannot load, the OpenCV analyser still extracts colours and a
   texture-based pattern estimate and asks the user for the type (`analysis_source = "fallback"`).

Every prediction is stored with source (`model`/`fallback`/`user`), confidence, top-3 alternatives and model
version. Corrections are logged in `attribute_corrections`, a labelled dataset for future evaluation or fine-tuning.

## Recommendation engine (`app/recommendations`)
* **Grammar**: separates (top + bottom + footwear) or one-piece (dress/saree/lehenga/anarkali + footwear), plus at
  most one outer layer, one ethnic layer (dupatta) and two accessories. Enforced as a hard rule everywhere.
* **Hard rules**: ~40 incompatible pairs (kurta + shorts, blazer + hoodie, formal shoes + joggers, western top +
  dhoti …), occasion bans, formality bounds, heavy layers above 32 °C.
* **Candidate generation**: top×bottom pairs pre-scored (compatibility + colour) and beam-limited (45), best 3
  footwear per base, then the 30 best cores extended with the best-matching extras.
* **Scoring**: weighted mean of components in [0, 1]: category compatibility, colour harmony (LCh rules),
  pattern balance, style consistency/alignment, occasion fit, preference alignment, comfort, weather, visual
  (FashionSigLIP item↔occasion similarity and similarity to liked items), novelty (recency decay + impression
  penalty), personal (item/pair affinities), minimalism (when requested). Missing signals are dropped and weights
  renormalise. Weights live in `ScoringWeights`.
* **Learning**: once a user has ≥ 8 likes/dislikes (≥ 3 of each), a LogisticRegression over the component vector is
  trained and blended in with weight min(0.4, n/50).
* **Diversity**: MMR re-ranking (λ = 0.72) over item-set Jaccard similarity; best variant per core outfit.
* **Repetition**: disliked outfits and outfits worn in the last 10 days are excluded; regeneration penalises the
  outfits shown in the previous request.
* **Explanations & tips**: generated from component values and rules, never by the LLM.

## Wardrobe utility, gaps and budget optimisation (`app/optimization`)
* **Utility** `U(W) = Σ_c π_c · min(1, Q_c/need_c)` where π_c is the share of the user's dressing days spent in
  occasion c (from onboarding frequencies), need_c the distinct outfits a two-week rotation needs, and Q_c the
  summed quality of at most need_c distinct good outfits (score ≥ 60), with per-garment reuse caps and accessory
  variants counted once. This avoids rewarding theoretical combinations.
* **Gaps**: occasion coverage deficits (with bottleneck slot), archetype marginal-utility probes (≥ +2 points),
  slot balance, style coverage vs stated preferences, seasonal layers vs climate, colour favourites, underused
  versatile items (only once wear history exists) and redundancy clusters.
* **Purchase optimisation**: candidates (user shortlist + catalogue) → group identical options, keep cheapest →
  cheap compatibility pre-filter (top 28 catalogue options; the user's own shortlist is always kept) →
  shortlist by single-item marginal gain → OR-Tools CP-SAT over buy variables x_j and outfit variables y_o with
  budget, one-per-subcategory, max-items, saturation (Σy ≤ need_c), reuse caps and one-variant-per-core constraints;
  objective = utility − redundancy/price penalties + a small preference tie-breaker (β = 0.005; testing showed
  β = 0.03 let colour/style preference outweigh real utility). Pair outfits that need two new items are
  included, so complementary purchases are captured. A cost-benefit greedy baseline is evaluated on the same model
  (solver assumptions, no rebuild) and both objectives are reported. Gains below 2 points → "keep your money".

## Agentic assistant (`app/agents`)
* **Graph** (LangGraph): `plan → tools → plan … → respond`, max 4 tool rounds.
* **Planner**: Gemini function calling (`google-genai`) with tool schemas generated from Pydantic models; or the
  deterministic intent parser (offline mode / LLM failure).
* **Tools** (13): profile, wardrobe, search, recommend, outfits-with-item, plan days, least-worn, gaps, budget
  optimisation, saved outfits, alternatives, record feedback, product search. The user id is injected server-side.
  Each tool runs inside a DB savepoint; invalid arguments return a structured error to the model.
* **Grounding validator**: LLM text mentioning ids or ₹ amounts not present in tool data is replaced by a
  deterministic summary of the tool results.
* **Cost control**: timeout (25 s), bounded steps, per-user hourly rate limit, token usage logged in `llm_usage`.

## ONNX evaluation
See [benchmarks/ONNX_RESULTS.md](benchmarks/ONNX_RESULTS.md) (measured). Summary on the development laptop
(Intel i5-class, 8 logical CPUs, no GPU): parity passed (min cosine 0.9999999, max |Δ| 4.3e-6, 24/24 identical
zero-shot labels); ONNX Runtime was **slower at batch 1** (1087 ms vs 881 ms) but **2.5× faster at batch 8**;
dynamic INT8 was 2.6× faster than PyTorch at batch 1 but changed 4/24 zero-shot labels, so it is not used. Because the worker embeds one image at
a time, `CV_EMBEDDING_BACKEND=auto` keeps PyTorch; `onnx` can be forced for batch re-embedding.
Measurements were taken on a memory-constrained laptop with other workloads running; treat them as indicative.

## What has *not* been done (honest limitations)
* No accuracy numbers are claimed: there is no licensed, labelled evaluation set of real wardrobe photos. Tests
  check behaviour and structure on self-generated images. The correction log is designed to become that dataset.
* Zero-shot classification on real, cluttered phone photos will make mistakes; the review/correction UX exists
  for that reason.
* The scoring weights and style rules are hand-tuned heuristics, not learned from a large dataset.
