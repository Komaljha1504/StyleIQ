"""Dashboard analytics computed from the user's own data (no mock numbers)."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.domain.taxonomy import CATEGORY_LABELS, Category
from app.models import (
    ClothingItem,
    OptimizationRun,
    OutfitHistory,
    RecommendationEvent,
    SavedOutfit,
    User,
    UserFeedback,
)
from app.services.insights_service import latest_gap_report, utility_history
from app.services.wardrobe_service import item_out


def dashboard(db: Session, user: User) -> dict[str, Any]:
    items = list(db.scalars(select(ClothingItem).options(selectinload(ClothingItem.images),
                                                         selectinload(ClothingItem.colors),
                                                         selectinload(ClothingItem.attributes))
                            .where(ClothingItem.user_id == user.id)).all())
    today = date.today()
    categories = Counter(i.category or "unclassified" for i in items)
    colors = Counter(i.colors[0].name for i in items if i.colors)
    color_hex = {i.colors[0].name: i.colors[0].hex for i in items if i.colors}
    styles = Counter(s for i in items for s in (i.styles or [])[:1])
    statuses = Counter(i.status for i in items)
    worn = sorted((i for i in items if i.wear_count > 0), key=lambda i: -i.wear_count)
    never_worn = [i for i in items if i.wear_count == 0 and i.status in ("ready", "needs_review")]
    priced = [i for i in items if i.purchase_price]
    cost_per_wear = sorted(
        ({"item": item_out(i).model_dump(mode="json"), "cost_per_wear": round(i.purchase_price / max(1, i.wear_count))}
         for i in priced), key=lambda d: d["cost_per_wear"])

    since = datetime.now(UTC) - timedelta(days=14)
    rec_by_day = dict(db.execute(
        select(func.date(RecommendationEvent.created_at), func.count(func.distinct(RecommendationEvent.request_id)))
        .where(RecommendationEvent.user_id == user.id, RecommendationEvent.created_at >= since)
        .group_by(func.date(RecommendationEvent.created_at))).all())
    feedback = dict(db.execute(select(UserFeedback.kind, func.count()).where(UserFeedback.user_id == user.id)
                               .group_by(UserFeedback.kind)).all())
    shown_outfits = db.scalar(select(func.count(func.distinct(RecommendationEvent.outfit_id)))
                              .where(RecommendationEvent.user_id == user.id)) or 0
    worn_recommended = db.scalar(
        select(func.count(func.distinct(OutfitHistory.outfit_id)))
        .where(OutfitHistory.user_id == user.id,
               OutfitHistory.outfit_id.in_(select(RecommendationEvent.outfit_id)
                                           .where(RecommendationEvent.user_id == user.id)))) or 0
    wears_by_day = dict(db.execute(select(OutfitHistory.worn_on, func.count()).where(
        OutfitHistory.user_id == user.id, OutfitHistory.worn_on >= today - timedelta(days=30))
        .group_by(OutfitHistory.worn_on)).all())
    occasions_worn = Counter(o for (o,) in db.execute(select(OutfitHistory.occasion)
                                                      .where(OutfitHistory.user_id == user.id)).all() if o)
    saved_count = db.scalar(select(func.count()).select_from(SavedOutfit).where(SavedOutfit.user_id == user.id)) or 0
    last_run = db.scalar(select(OptimizationRun).where(OptimizationRun.user_id == user.id)
                         .order_by(OptimizationRun.created_at.desc()).limit(1))
    report = latest_gap_report(db, user)
    profile = user.profile

    def _label(code: str) -> str:
        try:
            return CATEGORY_LABELS[Category(code)]
        except ValueError:
            return "Needs review" if code == "unclassified" else code

    return {
        "totals": {"items": len(items), "ready": statuses.get("ready", 0),
                   "needs_review": statuses.get("needs_review", 0), "processing": statuses.get("processing", 0),
                   "failed": statuses.get("failed", 0), "saved_outfits": saved_count,
                   "outfits_worn": sum(occasions_worn.values()), "favorites": sum(i.favorite for i in items),
                   "wardrobe_value": sum(i.purchase_price or 0 for i in items)},
        "category_distribution": [{"category": c, "label": _label(c), "count": n} for c, n in categories.most_common()],
        "color_distribution": [{"color": c, "hex": color_hex[c], "count": n} for c, n in colors.most_common(10)],
        "style_distribution": [{"style": s, "count": n, "preferred": s in (profile.styles if profile else [])}
                               for s, n in styles.most_common()],
        "most_worn": [item_out(i).model_dump(mode="json") for i in worn[:5]],
        "never_worn": [item_out(i).model_dump(mode="json") for i in never_worn[:6]],
        "never_worn_count": len(never_worn),
        "recently_added": [item_out(i).model_dump(mode="json")
                           for i in sorted(items, key=lambda i: i.created_at, reverse=True)[:6]],
        "cost_per_wear": cost_per_wear[:5],
        "recommendation_activity": {
            "requests_by_day": [{"date": (today - timedelta(days=d)).isoformat(),
                                 "requests": int(rec_by_day.get(today - timedelta(days=d), 0))} for d in range(13, -1, -1)],
            "likes": int(feedback.get("like", 0)), "dislikes": int(feedback.get("dislike", 0)),
            "outfits_shown": int(shown_outfits), "recommended_outfits_worn": int(worn_recommended),
            "acceptance_rate": round(worn_recommended / shown_outfits, 3) if shown_outfits else None,
        },
        "wear_activity": [{"date": (today - timedelta(days=d)).isoformat(),
                           "wears": int(wears_by_day.get(today - timedelta(days=d), 0))} for d in range(29, -1, -1)],
        "occasions_worn": [{"occasion": o, "count": n} for o, n in occasions_worn.most_common()],
        "gap_insights": ({"utility": report.utility, "summary": report.summary, "created_at": report.created_at,
                          "top_gaps": [g.model_dump() for g in report.gaps[:3]]} if report else None),
        "utility_history": utility_history(db, user),
        "budget": {"monthly_budget": profile.monthly_budget if profile else None,
                   "last_optimization": ({"budget": last_run.budget, "status": last_run.status,
                                          "total_cost": last_run.total_cost, "summary": last_run.summary,
                                          "baseline_utility": last_run.baseline_utility,
                                          "optimized_utility": last_run.optimized_utility,
                                          "created_at": last_run.created_at} if last_run else None)},
    }
