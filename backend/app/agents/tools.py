"""Typed tools the assistant can call. Every tool runs real StyleIQ services scoped to the current user.

Security: the user id is injected by the server from the authenticated session - it is never a tool
argument, so a prompt cannot make a tool read another user's data. Arguments are validated with Pydantic
before execution. Write tools are limited to recording feedback on the user's own outfits.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domain.colors import PALETTE_HEX
from app.domain.taxonomy import OCCASIONS
from app.models import ClothingItem, OutfitItem, User
from app.schemas.insights import OptimizationRequest
from app.schemas.outfits import RecommendationRequest
from app.schemas.wardrobe import SearchQuery
from app.services import insights_service, recommendation_service, wardrobe_service

OccasionCode = Literal[tuple(OCCASIONS)]  # type: ignore[valid-type]
ColorName = Literal[tuple(PALETTE_HEX)]  # type: ignore[valid-type]


@dataclass
class ToolResult:
    name: str
    ok: bool
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    cards: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ToolContext:
    db: Session
    user: User
    session_state: dict[str, Any]


class NoArgs(BaseModel):
    pass


class WardrobeArgs(BaseModel):
    category: str | None = Field(default=None, description="upper_wear, lower_wear, footwear, ethnic_wear, ...")
    color: ColorName | None = None
    limit: int = Field(default=20, ge=1, le=60)


class SearchArgs(BaseModel):
    query: str = Field(min_length=2, max_length=120, description="e.g. 'black trousers' or 'floral kurti'")


class RecommendArgs(BaseModel):
    occasion: OccasionCode = "everyday_casual"
    count: int = Field(default=3, ge=1, le=6)
    comfortable: bool = False
    minimal: bool = False
    formal: bool = False
    color: ColorName | None = None
    temperature_c: float | None = Field(default=None, ge=-20, le=50)


class WithItemArgs(BaseModel):
    query: str = Field(min_length=2, max_length=120, description="the user's item, e.g. 'black trousers'")
    occasion: OccasionCode = "everyday_casual"
    count: int = Field(default=3, ge=1, le=6)


class PlanArgs(BaseModel):
    occasion: OccasionCode = "college"
    days: int = Field(default=5, ge=1, le=7)


class LeastWornArgs(BaseModel):
    occasion: OccasionCode = "everyday_casual"
    count: int = Field(default=3, ge=1, le=5)


class BudgetArgs(BaseModel):
    budget: int = Field(ge=100, le=500_000, description="budget in Indian rupees")
    max_items: int = Field(default=3, ge=1, le=5)


class AlternativesArgs(BaseModel):
    outfit_id: uuid.UUID | None = Field(default=None, description="defaults to the last outfit shown")
    count: int = Field(default=3, ge=1, le=5)


class FeedbackArgs(BaseModel):
    outfit_id: uuid.UUID | None = Field(default=None, description="defaults to the last outfit shown")
    kind: Literal["like", "dislike"]


class ProductArgs(BaseModel):
    subcategory: str | None = None
    max_price: int | None = Field(default=None, ge=0)
    color: ColorName | None = None


# --- Implementations -------------------------------------------------------------------------------

def _outfit_cards(outfits: list[Any]) -> list[dict[str, Any]]:
    return [{"type": "outfit", "outfit": o.model_dump(mode="json")} for o in outfits]


def _remember_outfits(ctx: ToolContext, outfits: list[Any]) -> None:
    if outfits:
        ctx.session_state["last_outfit_ids"] = [str(o.id) for o in outfits]


def _brief_outfit(o: Any) -> dict[str, Any]:
    return {"outfit_id": str(o.id), "score": o.score, "occasion": o.occasion,
            "items": [f"{i.name} ({i.subcategory_label})" for i in o.items], "why": o.explanation[:3]}


def tool_profile(ctx: ToolContext, _: NoArgs) -> ToolResult:
    from app.services.profile_service import get_profile

    p = get_profile(ctx.db, ctx.user)
    data = {"styles": p.styles, "favorite_colors": p.favorite_colors, "avoided_colors": p.avoided_colors,
            "lifestyle": p.lifestyle, "occasions": p.occasion_frequencies, "monthly_budget_inr": p.monthly_budget,
            "comfort_priority": p.comfort_priority, "wardrobe_preference": p.wardrobe_preference}
    return ToolResult("get_user_profile", True, "Loaded your style profile.", data)


def tool_wardrobe(ctx: ToolContext, args: WardrobeArgs) -> ToolResult:
    items, total = wardrobe_service.list_items(ctx.db, ctx.user, SearchQuery(category=args.category, color=args.color,
                                                                             limit=args.limit))
    outs = [wardrobe_service.item_out(i) for i in items]
    data = {"total": total, "items": [{"item_id": str(i.id), "name": i.name, "type": i.subcategory_label,
                                       "colors": [c.name for c in i.colors], "worn": i.wear_count} for i in outs]}
    summary = f"Your wardrobe has {total} matching item(s)." if total else "No matching items in your wardrobe."
    return ToolResult("get_wardrobe", True, summary, data, [{"type": "item", "item": o.model_dump(mode="json")}
                                                             for o in outs[:8]])


def tool_search(ctx: ToolContext, args: SearchArgs) -> ToolResult:
    items, _ = wardrobe_service.list_items(ctx.db, ctx.user, SearchQuery(q=args.query, limit=8))
    outs = [wardrobe_service.item_out(i) for i in items]
    data = {"matches": [{"item_id": str(i.id), "name": i.name, "type": i.subcategory_label,
                         "colors": [c.name for c in i.colors]} for i in outs]}
    summary = (f"Found {len(outs)} item(s) matching “{args.query}”." if outs
               else f"Nothing in your wardrobe matches “{args.query}”.")
    return ToolResult("search_wardrobe", True, summary, data, [{"type": "item", "item": o.model_dump(mode="json")}
                                                               for o in outs[:6]])


def _recommend(ctx: ToolContext, req: RecommendationRequest, name: str) -> ToolResult:
    response = recommendation_service.recommend(ctx.db, ctx.user, req)
    _remember_outfits(ctx, response.outfits)
    occasion = OCCASIONS[req.occasion].label.lower()
    if not response.outfits:
        return ToolResult(name, True, response.message or f"I couldn't build a {occasion} outfit from your wardrobe.",
                          {"outfits": [], "message": response.message})
    summary = f"Here {'is' if len(response.outfits) == 1 else 'are'} {len(response.outfits)} {occasion} outfit(s) " \
              f"from your wardrobe."
    if response.weather:
        summary += f" I considered the current {response.weather['apparent_temperature_c']:.0f}°C."
    return ToolResult(name, True, summary, {"outfits": [_brief_outfit(o) for o in response.outfits],
                                            "weather": response.weather}, _outfit_cards(response.outfits))


def tool_recommend(ctx: ToolContext, args: RecommendArgs) -> ToolResult:
    req = RecommendationRequest(occasion=args.occasion, count=args.count, comfortable=args.comfortable,
                                minimal=args.minimal, formal=args.formal, color=args.color,
                                temperature_c=args.temperature_c)
    return _recommend(ctx, req, "recommend_outfits")


def tool_with_item(ctx: ToolContext, args: WithItemArgs) -> ToolResult:
    items, _ = wardrobe_service.list_items(ctx.db, ctx.user, SearchQuery(q=args.query, limit=5))
    usable = [i for i in items if i.subcategory and i.status in ("ready", "needs_review")]
    if not usable:
        return ToolResult("outfits_with_item", True,
                          f"I couldn't find “{args.query}” in your wardrobe. Add it first, then ask again.",
                          {"outfits": []})
    anchor = usable[0]
    result = _recommend(ctx, RecommendationRequest(occasion=args.occasion, count=args.count,
                                                   include_item_ids=[anchor.id]), "outfits_with_item")
    result.data["anchor"] = {"item_id": str(anchor.id), "name": anchor.name}
    if result.cards:
        result.summary = f"Outfits built around your {anchor.name}: " + result.summary
    return result


def tool_plan(ctx: ToolContext, args: PlanArgs) -> ToolResult:
    days = recommendation_service.plan(ctx.db, ctx.user, args.occasion, args.days, None)
    planned = [d for d in days if d.outfit]
    _remember_outfits(ctx, [d.outfit for d in planned])
    label = OCCASIONS[args.occasion].label.lower()
    if not planned:
        return ToolResult("plan_outfits", True, f"Your wardrobe can't support a {label} plan yet.", {"days": []})
    distinct_items = {i.id for d in planned for i in d.outfit.items}  # type: ignore[union-attr]
    summary = (f"A {len(planned)}-day {label} plan with no repeated outfit, using {len(distinct_items)} different "
               f"pieces from your wardrobe.")
    if len(planned) < args.days:
        summary += f" Only {len(planned)} distinct outfits were possible for {args.days} days."
    return ToolResult("plan_outfits", True, summary,
                      {"days": [{"date": d.date.isoformat(), "outfit": _brief_outfit(d.outfit) if d.outfit else None}
                                for d in days]},
                      [{"type": "plan", "days": [d.model_dump(mode="json") for d in days]}])


def tool_least_worn(ctx: ToolContext, args: LeastWornArgs) -> ToolResult:
    rows = ctx.db.scalars(select(ClothingItem).where(
        ClothingItem.user_id == ctx.user.id, ClothingItem.status.in_(("ready", "needs_review")),
        ClothingItem.subcategory.is_not(None)).order_by(ClothingItem.wear_count, ClothingItem.last_worn_at.nulls_first())
        .limit(8)).all()
    outfits = []
    used: set[str] = set()
    for item in rows:
        if len(outfits) >= args.count:
            break
        try:
            resp = recommendation_service.recommend(ctx.db, ctx.user, RecommendationRequest(
                occasion=args.occasion, count=1, include_item_ids=[item.id]))
        except AppError:
            continue
        for o in resp.outfits:
            if str(o.id) not in used:
                used.add(str(o.id))
                outfits.append(o)
    _remember_outfits(ctx, outfits)
    if not outfits:
        return ToolResult("least_worn_outfits", True, "I couldn't build outfits around your least-worn items yet.",
                          {"outfits": []})
    return ToolResult("least_worn_outfits", True,
                      f"{len(outfits)} outfit(s) that bring your least-worn pieces back into rotation.",
                      {"outfits": [_brief_outfit(o) for o in outfits]}, _outfit_cards(outfits))


def tool_gaps(ctx: ToolContext, _: NoArgs) -> ToolResult:
    report = insights_service.run_gap_analysis(ctx.db, ctx.user)
    top = report.gaps[:4]
    data = {"utility": report.utility, "summary": report.summary,
            "gaps": [{"title": g.title, "severity": g.severity, "explanation": g.explanation} for g in top]}
    return ToolResult("analyze_wardrobe_gaps", True, report.summary, data,
                      [{"type": "gaps", "report": report.model_dump(mode="json")}])


def tool_budget(ctx: ToolContext, args: BudgetArgs) -> ToolResult:
    result = insights_service.run_optimization(ctx.db, ctx.user, OptimizationRequest(budget=args.budget,
                                                                                     max_items=args.max_items))
    data = {"status": result.status, "budget_inr": result.budget, "total_cost_inr": result.total_cost,
            "baseline_utility": result.baseline_utility, "optimized_utility": result.optimized_utility,
            "uses_demo_catalogue": result.uses_demo_data,
            "purchases": [{"title": p.title, "price_inr": p.price, "pairs_with": p.complements,
                           "occasions_improved": list(p.contexts)} for p in result.purchases]}
    summary = result.summary
    if result.uses_demo_data:
        summary += " (Prices come from the demonstration catalogue, not live listings.)"
    return ToolResult("optimize_budget", True, summary, data,
                      [{"type": "optimization", "result": result.model_dump(mode="json")}])


def tool_saved(ctx: ToolContext, _: NoArgs) -> ToolResult:
    saved = recommendation_service.list_saved(ctx.db, ctx.user)
    _remember_outfits(ctx, saved[:6])
    summary = f"You have {len(saved)} saved outfit(s)." if saved else "You haven't saved any outfits yet."
    return ToolResult("get_saved_outfits", True, summary, {"outfits": [_brief_outfit(o) for o in saved[:6]]},
                      _outfit_cards(saved[:6]))


def _resolve_outfit(ctx: ToolContext, outfit_id: uuid.UUID | None) -> uuid.UUID | None:
    if outfit_id is not None:
        return outfit_id
    last = ctx.session_state.get("last_outfit_ids") or []
    return uuid.UUID(last[0]) if last else None


def tool_alternatives(ctx: ToolContext, args: AlternativesArgs) -> ToolResult:
    outfit_id = _resolve_outfit(ctx, args.outfit_id)
    if outfit_id is None:
        return ToolResult("find_alternatives", False, "Ask me for an outfit first, then I can suggest alternatives.")
    outfit = recommendation_service.get_outfit(ctx.db, ctx.user, outfit_id)
    item_ids = list(ctx.db.scalars(select(OutfitItem.item_id).where(OutfitItem.outfit_id == outfit.id)).all())
    occasion = outfit.occasion or "everyday_casual"
    alternatives = []
    seen = {str(outfit.id)}
    for anchor in item_ids[:3]:
        resp = recommendation_service.recommend(ctx.db, ctx.user, RecommendationRequest(
            occasion=occasion, count=2, include_item_ids=[anchor], regenerate=True))
        for o in resp.outfits:
            if str(o.id) not in seen:
                seen.add(str(o.id))
                alternatives.append(o)
    alternatives = alternatives[:args.count]
    _remember_outfits(ctx, alternatives)
    if not alternatives:
        return ToolResult("find_alternatives", True, "Your wardrobe doesn't have a different combination for this yet.")
    return ToolResult("find_alternatives", True, f"{len(alternatives)} alternative(s) that keep part of that outfit.",
                      {"outfits": [_brief_outfit(o) for o in alternatives]}, _outfit_cards(alternatives))


def tool_feedback(ctx: ToolContext, args: FeedbackArgs) -> ToolResult:
    outfit_id = _resolve_outfit(ctx, args.outfit_id)
    if outfit_id is None:
        return ToolResult("record_feedback", False, "There's no outfit to give feedback on yet.")
    recommendation_service.set_feedback(ctx.db, ctx.user, outfit_id, args.kind, [])
    verb = "liked" if args.kind == "like" else "disliked"
    return ToolResult("record_feedback", True, f"Noted that you {verb} that outfit; future suggestions will adapt.",
                      {"outfit_id": str(outfit_id), "kind": args.kind})


def tool_products(ctx: ToolContext, args: ProductArgs) -> ToolResult:
    result = insights_service.search_products(ctx.db, ctx.user, subcategory=args.subcategory, max_price=args.max_price,
                                              color=args.color, gap_driven=args.subcategory is None, limit=6)
    data = {"is_demo": result.is_demo, "products": [{"title": p.title, "price_inr": p.price,
                                                     "pairs_with_items": p.compatible_items}
                                                    for p in result.products]}
    summary = f"{len(result.products)} product suggestion(s)" + (
        " from the demonstration catalogue (illustrative prices)." if result.is_demo else ".")
    return ToolResult("search_products", True, summary, data,
                      [{"type": "products", "products": [p.model_dump(mode="json") for p in result.products],
                        "notice": result.notice}])


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    run: Callable[[ToolContext, Any], ToolResult]


TOOLS: dict[str, ToolSpec] = {t.name: t for t in [
    ToolSpec("get_user_profile", "Get the user's style profile, preferred colours, occasions and budget.", NoArgs,
             tool_profile),
    ToolSpec("get_wardrobe", "List clothing items in the user's wardrobe, optionally filtered.", WardrobeArgs,
             tool_wardrobe),
    ToolSpec("search_wardrobe", "Find the user's own items matching a description.", SearchArgs, tool_search),
    ToolSpec("recommend_outfits", "Generate ranked outfits from the user's wardrobe for an occasion.",
             RecommendArgs, tool_recommend),
    ToolSpec("outfits_with_item", "Generate outfits built around a specific item the user owns.", WithItemArgs,
             tool_with_item),
    ToolSpec("plan_outfits", "Plan distinct outfits for several days (e.g. a college week).", PlanArgs, tool_plan),
    ToolSpec("least_worn_outfits", "Generate outfits that use the user's least-worn clothes.", LeastWornArgs,
             tool_least_worn),
    ToolSpec("analyze_wardrobe_gaps", "Analyse what the wardrobe is missing relative to the user's lifestyle.",
             NoArgs, tool_gaps),
    ToolSpec("optimize_budget", "Choose which purchases within a budget would improve the wardrobe most.",
             BudgetArgs, tool_budget),
    ToolSpec("get_saved_outfits", "Retrieve the user's saved outfits.", NoArgs, tool_saved),
    ToolSpec("find_alternatives", "Suggest alternatives to an outfit (defaults to the last one shown).",
             AlternativesArgs, tool_alternatives),
    ToolSpec("record_feedback", "Record that the user liked or disliked an outfit.", FeedbackArgs, tool_feedback),
    ToolSpec("search_products", "Find shopping products for wardrobe gaps, within a price.", ProductArgs,
             tool_products),
]}


def execute_tool(ctx: ToolContext, name: str, raw_args: dict[str, Any] | None) -> ToolResult:
    spec = TOOLS.get(name)
    if spec is None:
        return ToolResult(name, False, f"Unknown tool {name!r}.")
    try:
        args = spec.args.model_validate(raw_args or {})
    except ValidationError as exc:
        return ToolResult(name, False, "Invalid tool arguments.", {"errors": exc.errors(include_url=False)})
    try:
        with ctx.db.begin_nested():
            return spec.run(ctx, args)
    except AppError as exc:
        return ToolResult(name, False, exc.message, {"code": exc.code})
