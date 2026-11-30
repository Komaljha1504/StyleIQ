"""Deterministic natural-language intent parser.

Used when no LLM is configured (or the LLM is unavailable). It maps a request to the same typed tools the
LLM would call, so the assistant remains useful offline. It is rule-based by design: transparent, fast,
testable, and free.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.domain.colors import PALETTE_HEX

OCCASION_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("wedding", ("wedding", "shaadi", "sangeet", "mehendi", "mehndi", "reception", "haldi", "engagement")),
    ("festive", ("festival", "festive", "diwali", "pooja", "puja", "eid", "navratri", "holi", "onam", "pongal",
                 "durga", "ganesh", "rakhi")),
    ("formal_meeting", ("formal meeting", "interview", "client meeting", "presentation", "board meeting",
                        "formal dinner", "formal event")),
    ("internship", ("internship", "intern ")),
    ("office", ("office", "work", "workplace", "corporate")),
    ("college", ("college", "class", "campus", "university", "lecture", "uni ")),
    ("party", ("party", "club", "clubbing", "night out", "birthday")),
    ("dinner", ("dinner", "date", "restaurant", "brunch")),
    ("travel", ("travel", "trip", "flight", "vacation", "holiday", "airport", "journey")),
    ("gym", ("gym", "workout", "exercise", "yoga", "run ")),
    ("special_event", ("event", "function", "ceremony", "concert")),
    ("everyday_casual", ("casual", "weekend", "everyday", "hangout", "chill", "errand")),
]
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "a couple of": 2}
_BUDGET_RE = re.compile(r"(?:₹|rs\.?|inr|rupees?)\s*([\d][\d,]*(?:\.\d+)?)\s*(k)?|([\d][\d,]*)\s*(k)?\s*(?:₹|rs\b|"
                        r"rupees|inr)|budget\s*(?:of|is)?\s*([\d][\d,]*)\s*(k)?", re.IGNORECASE)
_WITH_ITEM_RE = re.compile(r"(?:with|around|match(?:es)?|pair(?:s)? with|goes with|style)\s+(?:my|the)\s+"
                           r"([a-z][a-z \-]{2,40}?)(?:\?|\.|,|$| for | to | in )", re.IGNORECASE)


@dataclass
class PlannedCall:
    name: str
    args: dict[str, Any] = field(default_factory=dict)


def _number(text: str, default: int) -> int:
    m = re.search(r"\b(\d{1,2})\s*(?:outfits?|looks?|days?|options?|ideas?)", text)
    if m:
        return int(m.group(1))
    for word, value in NUMBER_WORDS.items():
        if re.search(rf"\b{word}\s+(?:outfits?|looks?|days?|options?|ideas?)", text):
            return value
    return default


def extract_budget(text: str) -> int | None:
    m = _BUDGET_RE.search(text)
    if not m:
        return None
    raw = next(g for g in (m.group(1), m.group(3), m.group(5)) if g)
    value = float(raw.replace(",", ""))
    if any(m.group(i) for i in (2, 4, 6)):
        value *= 1000
    return int(value)


def extract_occasion(text: str) -> str | None:
    padded = f" {text} "
    for code, words in OCCASION_KEYWORDS:
        if any(w in padded for w in words):
            return code
    return None


def extract_color(text: str) -> str | None:
    for name in sorted(PALETTE_HEX, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", text):
            return name
    return None


def plan(message: str, session_state: dict[str, Any] | None = None) -> list[PlannedCall]:
    text = message.lower().strip()
    state = session_state or {}
    occasion = extract_occasion(text)
    temperature = 35.0 if re.search(r"\b(hot|summer|heat|humid|sunny)\b", text) else (
        12.0 if re.search(r"\b(cold|winter|chilly|freezing)\b", text) else None)
    flags = {"comfortable": bool(re.search(r"\bcomf(ortable|y)\b", text)),
             "minimal": bool(re.search(r"\bminimal(ist)?\b", text)),
             "formal": bool(re.search(r"\bformal\b", text))}

    if re.search(r"\b(saved|favourite outfits|favorite outfits|bookmarked)\b", text):
        return [PlannedCall("get_saved_outfits")]
    budget = extract_budget(text)
    if budget is not None or re.search(r"\b(spend|budget|what should i buy|worth buying)\b", text):
        if budget is None:
            return [PlannedCall("analyze_wardrobe_gaps")]
        return [PlannedCall("optimize_budget", {"budget": max(100, budget)})]
    if re.search(r"\b(missing|gap|gaps|lack|lacking|what do i need|incomplete)\b", text):
        return [PlannedCall("analyze_wardrobe_gaps")]
    if re.search(r"\b(least[- ]worn|haven'?t worn|never worn|unworn|rarely wear|underused)\b", text):
        return [PlannedCall("least_worn_outfits", {"occasion": occasion or "everyday_casual"})]
    if re.search(r"\b(alternative|alternatives|instead|something else|different option|other option)\b", text) \
            and state.get("last_outfit_ids"):
        return [PlannedCall("find_alternatives")]
    if re.search(r"\b(i (?:really )?(?:like|love)d? (?:it|that|this))\b", text) and state.get("last_outfit_ids"):
        return [PlannedCall("record_feedback", {"kind": "like"})]
    if re.search(r"\b(i (?:don'?t|didn'?t|do not) like|i hate|not for me)\b", text) and state.get("last_outfit_ids"):
        return [PlannedCall("record_feedback", {"kind": "dislike"})]
    if re.search(r"\b(week|days|plan)\b", text):
        days = _number(text, 5 if "week" in text else 3)
        return [PlannedCall("plan_outfits", {"occasion": occasion or "college", "days": min(7, max(1, days))})]
    with_item = _WITH_ITEM_RE.search(text)
    if with_item:
        query = with_item.group(1).strip()
        return [PlannedCall("outfits_with_item", {"query": query, "occasion": occasion or "everyday_casual",
                                                  "count": min(6, _number(text, 3))})]
    if re.search(r"\b(buy|shop|shopping|products?|purchase)\b", text):
        return [PlannedCall("search_products", {"color": extract_color(text)})]
    if re.search(r"\b(my wardrobe|what do i own|my clothes|list my)\b", text):
        return [PlannedCall("get_wardrobe", {"color": extract_color(text)})]
    args: dict[str, Any] = {"occasion": occasion or ("formal_meeting" if flags["formal"] else "everyday_casual"),
                            "count": min(6, _number(text, 3)), **flags}
    colour = extract_color(text)
    if colour:
        args["color"] = colour
    if temperature is not None:
        args["temperature_c"] = temperature
    return [PlannedCall("recommend_outfits", args)]
