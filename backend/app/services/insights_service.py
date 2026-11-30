"""Gap analysis, shopping discovery and budget optimisation use cases."""

from __future__ import annotations

import uuid
from dataclasses import asdict

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.domain.colors import PALETTE_HEX
from app.domain.taxonomy import OCCASIONS, SUBCATEGORIES, subcategories_for_wearer
from app.integrations.catalog import ProductFilters, get_catalog_provider
from app.models import (
    OptimizationRun,
    Outfit,
    PurchaseCandidate,
    PurchaseRecommendation,
    User,
    UserFeedback,
    WardrobeGap,
    WardrobeInsight,
)
from app.optimization.gaps import Gap, analyze_gaps
from app.optimization.purchase import OptimizationParams, PurchaseOption, optimize_purchases
from app.recommendations.color_harmony import color_harmony
from app.recommendations.scoring import pair_compatibility
from app.recommendations.types import Garment
from app.schemas.insights import (
    CandidateIn,
    CandidateOut,
    CoverageOut,
    GapOut,
    GapReportOut,
    OptimizationOut,
    OptimizationRequest,
    ProductOut,
    ProductSearchOut,
    PurchaseOut,
)
from app.services.converters import load_contexts, load_wardrobe, profile_to_preferences


def _disliked(db: Session, user: User) -> set[str]:
    return set(db.scalars(select(Outfit.signature).join(UserFeedback, UserFeedback.outfit_id == Outfit.id)
                          .where(UserFeedback.user_id == user.id, UserFeedback.kind == "dislike")).all())


# --- Gap analysis ----------------------------------------------------------------------------------

def _report_out(row: WardrobeInsight, gaps: list[WardrobeGap]) -> GapReportOut:
    payload = row.payload or {}
    return GapReportOut(
        id=row.id, utility=row.utility, summary=payload.get("summary", ""), item_count=row.item_count,
        coverage=[CoverageOut(**c) for c in payload.get("coverage", [])],
        gaps=[GapOut(gap_type=g.gap_type, severity=g.severity, title=g.title, explanation=g.explanation,
                     occasion=g.occasion, suggested_subcategory=g.suggested_subcategory, evidence=g.evidence)
              for g in gaps], created_at=row.created_at)


def run_gap_analysis(db: Session, user: User) -> GapReportOut:
    wardrobe = load_wardrobe(db, user.id)
    contexts = load_contexts(db, user.id)
    profile = user.profile
    report = analyze_gaps(wardrobe, contexts, profile_to_preferences(profile),
                          climate=profile.climate if profile else "warm", disliked=_disliked(db, user))
    coverage = [CoverageOut(occasion=c.context.occasion, label=OCCASIONS[c.context.occasion].label,
                            days_per_month=c.context.days_per_month, weight=round(c.context.weight, 3),
                            needed=c.context.need, good_outfits=len(c.selected), coverage=round(c.coverage, 3)).model_dump()
                for c in report.coverages]
    row = WardrobeInsight(user_id=user.id, utility=report.utility, item_count=len(wardrobe),
                          payload={"summary": report.summary, "coverage": coverage,
                                   "versatility": report.versatility})
    db.add(row)
    db.flush()
    gap_rows = [WardrobeGap(insight_id=row.id, user_id=user.id, **_gap_fields(g)) for g in report.gaps]
    db.add_all(gap_rows)
    db.flush()
    db.refresh(row)
    return _report_out(row, gap_rows)


def _gap_fields(g: Gap) -> dict[str, object]:
    data = asdict(g)
    data["evidence"] = _jsonable(data["evidence"])
    return data


def _jsonable(value: object) -> object:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    return value


def latest_gap_report(db: Session, user: User) -> GapReportOut | None:
    row = db.scalar(select(WardrobeInsight).where(WardrobeInsight.user_id == user.id)
                    .order_by(WardrobeInsight.created_at.desc()).limit(1))
    if row is None:
        return None
    gaps = list(db.scalars(select(WardrobeGap).where(WardrobeGap.insight_id == row.id)).all())
    order = {"high": 0, "medium": 1, "low": 2}
    gaps.sort(key=lambda g: order.get(g.severity, 3))
    return _report_out(row, gaps)


def utility_history(db: Session, user: User, limit: int = 20) -> list[dict[str, object]]:
    rows = db.execute(select(WardrobeInsight.created_at, WardrobeInsight.utility, WardrobeInsight.item_count)
                      .where(WardrobeInsight.user_id == user.id).order_by(WardrobeInsight.created_at.desc())
                      .limit(limit)).all()
    return [{"created_at": r[0].isoformat(), "utility": r[1], "item_count": r[2]} for r in reversed(rows)]


# --- Product discovery -------------------------------------------------------------------------------

def _wearers(user: User) -> list[str]:
    pref = user.profile.wardrobe_preference if user.profile else "both"
    return ["unisex", "menswear", "womenswear"] if pref == "both" else ["unisex", pref]


def _compatibility(product_garment: Garment, wardrobe: list[Garment]) -> tuple[float | None, int]:
    scores = []
    for g in wardrobe:
        if g.slot == product_garment.slot:
            continue
        ok, compat = pair_compatibility(product_garment, g)
        if not ok:
            continue
        harmony, _ = color_harmony([product_garment, g])
        scores.append(0.5 * compat + 0.5 * harmony)
    good = [s for s in scores if s >= 0.7]
    return (round(sum(scores) / len(scores), 3) if scores else None), len(good)


def search_products(db: Session, user: User, *, subcategory: str | None = None, category: str | None = None,
                    max_price: int | None = None, min_price: int | None = None, color: str | None = None,
                    brand: str | None = None, style: str | None = None, sort: str = "compatibility",
                    gap_driven: bool = False, limit: int = 40) -> ProductSearchOut:
    provider = get_catalog_provider()
    subs: list[str] | None = [subcategory] if subcategory else None
    if gap_driven and not subs:
        report = latest_gap_report(db, user)
        subs = [g.suggested_subcategory for g in (report.gaps if report else []) if g.suggested_subcategory] or None
    category_subs = None
    if category and not subs:
        category_subs = [s.code for s in SUBCATEGORIES.values() if s.category.value == category]
    products = provider.search(db, ProductFilters(subcategories=subs, category_subcategories=category_subs,
                                                  max_price=max_price, min_price=min_price, color=color, brand=brand,
                                                  style=style, wearers=_wearers(user), limit=200))
    wardrobe = load_wardrobe(db, user.id, with_embeddings=False)
    out = []
    for p in products:
        option = PurchaseOption(str(p.id), "catalog", p.title, p.subcategory, p.color_name, p.price, p.is_demo,
                                p.pattern, tuple(p.styles or []), p.url)
        compat, count = _compatibility(option.as_garment(), wardrobe) if wardrobe else (None, None)
        out.append(ProductOut(id=p.id, provider=p.provider, title=p.title, brand=p.brand, subcategory=p.subcategory,
                              subcategory_label=SUBCATEGORIES[p.subcategory].label, color_name=p.color_name,
                              color_hex=PALETTE_HEX.get(p.color_name, "#999999"), pattern=p.pattern, price=p.price,
                              currency=p.currency, url=p.url, is_demo=p.is_demo, compatibility=compat,
                              compatible_items=count))
    if sort == "compatibility":
        out.sort(key=lambda p: (-(p.compatible_items or 0), -(p.compatibility or 0), p.price))
    elif sort == "price_desc":
        out.sort(key=lambda p: -p.price)
    else:
        out.sort(key=lambda p: p.price)
    return ProductSearchOut(products=out[:limit], provider=provider.name, is_demo=provider.is_demo,
                            notice=provider.notice)


# --- Purchase candidates -----------------------------------------------------------------------------

def list_candidates(db: Session, user: User) -> list[CandidateOut]:
    rows = db.scalars(select(PurchaseCandidate).where(PurchaseCandidate.user_id == user.id)
                      .order_by(PurchaseCandidate.created_at.desc())).all()
    return [CandidateOut(id=r.id, title=r.title, subcategory=r.subcategory, color_name=r.color_name,
                         pattern=r.pattern, price=r.price, url=r.url) for r in rows]


def add_candidate(db: Session, user: User, data: CandidateIn) -> CandidateOut:
    row = PurchaseCandidate(user_id=user.id, **data.model_dump())
    db.add(row)
    db.flush()
    return CandidateOut(id=row.id, **data.model_dump())


def delete_candidate(db: Session, user: User, candidate_id: uuid.UUID) -> None:
    result = db.execute(delete(PurchaseCandidate).where(PurchaseCandidate.id == candidate_id,
                                                        PurchaseCandidate.user_id == user.id))
    if not result.rowcount:
        raise NotFoundError("Candidate not found")


# --- Budget optimisation -----------------------------------------------------------------------------

def _options(db: Session, user: User, req: OptimizationRequest) -> list[PurchaseOption]:
    options: list[PurchaseOption] = []
    if req.include_candidates:
        for c in db.scalars(select(PurchaseCandidate).where(PurchaseCandidate.user_id == user.id)).all():
            options.append(PurchaseOption(str(c.id), "candidate", c.title, c.subcategory, c.color_name, c.price,
                                          False, c.pattern, (), c.url))
    if req.include_catalog:
        wearer_subs = {s.code for s in subcategories_for_wearer(user.profile.wardrobe_preference
                                                                if user.profile else "both")}
        for p in get_catalog_provider().search(db, ProductFilters(max_price=req.budget, wearers=_wearers(user),
                                                                 limit=400)):
            if p.subcategory in wearer_subs:
                options.append(PurchaseOption(str(p.id), "catalog", p.title, p.subcategory, p.color_name, p.price,
                                              p.is_demo, p.pattern, tuple(p.styles or []), p.url))
    return options


def _run_out(run: OptimizationRun, recs: list[PurchaseRecommendation]) -> OptimizationOut:
    params = run.params or {}
    purchases = [PurchaseOut(title=r.title, source=r.source, subcategory=r.subcategory,
                             subcategory_label=SUBCATEGORIES[r.subcategory].label, color_name=r.color_name,
                             color_hex=PALETTE_HEX.get(r.color_name, "#999999"), price=r.price, is_demo=r.is_demo,
                             url=r.url, contexts=r.explanation.get("contexts", {}),
                             enabled_outfits=r.explanation.get("enabled_outfits", []),
                             complements=r.explanation.get("complements", []),
                             gaps_addressed=r.explanation.get("gaps_addressed", []),
                             redundancy=r.explanation.get("redundancy", 0.0)) for r in recs]
    total = run.total_cost or 0
    return OptimizationOut(id=run.id, status=run.status, solver_status=run.solver_status, budget=run.budget,
                           total_cost=total, remaining_budget=run.budget - total,
                           baseline_utility=run.baseline_utility or 0.0,
                           optimized_utility=run.optimized_utility or 0.0, greedy_utility=run.greedy_utility,
                           candidates_considered=run.candidates_considered, duration_ms=run.duration_ms or 0,
                           summary=run.summary or "", purchases=purchases, coverage=params.get("coverage", {}),
                           objective=params.get("objective", {}), uses_demo_data=any(r.is_demo for r in recs)
                           or bool(params.get("catalog_is_demo")), created_at=run.created_at)


def run_optimization(db: Session, user: User, req: OptimizationRequest) -> OptimizationOut:
    wardrobe = load_wardrobe(db, user.id)
    contexts = load_contexts(db, user.id)
    prefs = profile_to_preferences(user.profile)
    report = latest_gap_report(db, user)
    gaps = [Gap(g.gap_type, g.severity, g.title, g.explanation, g.occasion, g.suggested_subcategory, g.evidence)
            for g in (report.gaps if report else [])]
    options = _options(db, user, req)
    result = optimize_purchases(wardrobe, contexts, prefs, options,
                                OptimizationParams(budget=req.budget, max_items=req.max_items), gaps,
                                disliked=_disliked(db, user))
    run = OptimizationRun(user_id=user.id, budget=req.budget, status=result.status,
                          solver_status=result.solver_status, baseline_utility=result.baseline_utility,
                          optimized_utility=result.optimized_utility, greedy_utility=result.greedy_utility,
                          total_cost=result.total_cost, candidates_considered=result.candidates_considered,
                          duration_ms=result.duration_ms, summary=result.summary,
                          params={"max_items": req.max_items, "include_catalog": req.include_catalog,
                                  "include_candidates": req.include_candidates, "coverage": result.context_coverage,
                                  "objective": result.objective, "greedy_selection": result.greedy_selection,
                                  "catalog_is_demo": req.include_catalog and get_catalog_provider().is_demo})
    db.add(run)
    db.flush()
    recs = []
    for rank, sel in enumerate(result.selected):
        o = sel.option
        recs.append(PurchaseRecommendation(
            run_id=run.id, user_id=user.id, source=o.source, source_id=uuid.UUID(o.id), title=o.title,
            subcategory=o.subcategory, color_name=o.color_name, price=o.price, is_demo=o.is_demo, url=o.url,
            rank=rank, explanation={"contexts": {k: list(v) for k, v in sel.contexts.items()},
                                    "enabled_outfits": sel.enabled_outfits, "complements": sel.complements,
                                    "gaps_addressed": sel.gaps_addressed, "redundancy": sel.redundancy}))
    db.add_all(recs)
    db.flush()
    db.refresh(run)
    return _run_out(run, recs)


def list_runs(db: Session, user: User, limit: int = 10) -> list[OptimizationOut]:
    runs = db.scalars(select(OptimizationRun).where(OptimizationRun.user_id == user.id)
                      .order_by(OptimizationRun.created_at.desc()).limit(limit)).all()
    out = []
    for run in runs:
        recs = list(db.scalars(select(PurchaseRecommendation).where(PurchaseRecommendation.run_id == run.id)
                               .order_by(PurchaseRecommendation.rank)).all())
        out.append(_run_out(run, recs))
    return out
