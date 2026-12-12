"""Watch a concept in a neighborhood: "any new taco places opening (or closing) in West End?"

watch_concept(q, geo) is the vendor twin of homebase.watch.check_area: fresh (uncached) searches,
a relevance filter (must mention the neighborhood AND the concept or, for food businesses, a
food/restaurant word), syndicated stories grouped, undated pages ignored, and a per-concept
baseline in data/watch_vendor/<concept>-<neighborhood>.json so a second check is quiet.
Each change summary is prefixed with its kind: "🟢 Opening: ", "🔴 Closing: " or "• ".
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Callable

from homebase.config import DATA_DIR
from homebase.models.briefing import Change, Geo, Watch
from homebase.models.vendor import VendorQuery
from homebase.tavily.client import dedupe_results, search_fresh
from homebase.watch import _date, _load, _slug, group_stories

WATCH_VENDOR_DIR = DATA_DIR / "watch_vendor"

FOOD_NEWS_DOMAINS = [
    "whatnow.com", "atlanta.eater.com", "ajc.com", "roughdraftatlanta.com", "atlanta.urbanize.city",
    "axios.com", "bizjournals.com", "atlantamagazine.com",
]

FOOD_WORDS = (
    "restaurant", "food", "eatery", "cafe", "café", "coffee", "bar", "kitchen", "dining", "diner",
    "bakery", "taco", "pizza", "burger", "grill", "brewery", "menu", "chef", "truck", "bistro",
    "tavern", "pub", "deli", "bbq", "barbecue", "wings", "sushi", "ramen", "dessert", "ice cream",
)
# Review/listing pages carry fresh dates but aren't news.
LISTING_DOMAINS = ("yelp.com", "tripadvisor.com", "doordash.com", "ubereats.com", "grubhub.com")
_GENERIC = {"restaurant", "restaurants", "shop", "store", "place", "the", "a", "and", "of", "new"}


def _is_food(q: VendorQuery) -> bool:
    return _has_word(f"{q.business_type} {q.concept}".lower(), FOOD_WORDS)


def _concept_terms(concept: str) -> list[str]:
    """'tacos' -> ['tacos', 'taco']; multi-word concepts contribute each meaningful word."""
    terms: set[str] = set()
    for w in re.findall(r"[a-z0-9']+", concept.lower()):
        if w in _GENERIC or len(w) < 3:
            continue
        terms.add(w)
        if w.endswith("es") and len(w) > 4:
            terms.add(w[:-2])
        if w.endswith("s") and len(w) > 3:
            terms.add(w[:-1])
    return sorted(terms)


def _has_word(text: str, words) -> bool:
    """Whole-word match, allowing a plural 's'/'es' (so 'bar' doesn't match 'barbershop')."""
    return any(re.search(rf"\b{re.escape(w)}(?:s|es)?\b", text) for w in words)


def concept_queries(q: VendorQuery, geo: Geo) -> list[dict]:
    hood = geo.neighborhood or q.place
    kind = "restaurant" if _is_food(q) else "business"
    base = {"time_range": "month", "include_published_date": True}
    return [
        {"query": f"{q.concept} {kind} opening {hood} Atlanta", "include_domains": FOOD_NEWS_DOMAINS, **base},
        {"query": f"{q.concept} closing closed {hood} Atlanta", **base},
        {"query": f"new {q.business_type} {hood} Atlanta 2026", **base},
        {"query": f"{hood} Atlanta new {kind} openings closings", **base},
    ]


def is_relevant(r: dict, q: VendorQuery, geo: Geo) -> bool:
    """Must mention the neighborhood AND (the concept OR, for food businesses, a food word)."""
    text = f"{r.get('title') or ''} {r.get('content') or ''}".lower()
    hood = (geo.neighborhood or q.place or "").lower()
    if not hood or hood not in text:
        return False
    if _has_word(text, _concept_terms(q.concept)):
        return True
    return _is_food(q) and _has_word(text, FOOD_WORDS)


_OPEN = ("open", "opened", "opening", "debut", "debuted", "launched", "coming soon", "upcoming", "now serving", "grand opening", "launch",
         "new location", "to replace", "takes over", "moving into", "arrives")
_CLOSE = ("close", "closed", "closes", "closing", "closure", "shutter", "last day", "final day", "goodbye", "farewell", "shut down", "out of business")


def change_kind(title: str) -> str:
    t = title.lower()
    if _has_word(t, _CLOSE):
        return "closing"
    if _has_word(t, _OPEN):
        return "opening"
    return "other"


_PREFIX = {"opening": "🟢 Opening: ", "closing": "🔴 Closing: ", "other": "• "}


def _fetch(q: VendorQuery, geo: Geo, searcher: Callable[..., dict]) -> list[dict]:
    def run(spec: dict) -> list[dict]:
        spec = dict(spec)
        try:
            return searcher(spec.pop("query"), **spec).get("results", [])
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=4) as pool:
        batches = list(pool.map(run, concept_queries(q, geo)))
    results = dedupe_results(r for b in batches for r in b)
    return [r for r in results
            if is_relevant(r, q, geo) and not any(d in (r.get("url") or "") for d in LISTING_DOMAINS)]


def watch_concept(q: VendorQuery, geo: Geo, searcher: Callable[..., dict] = search_fresh,
                  watch_dir: Path = WATCH_VENDOR_DIR, max_changes: int = 6) -> Watch:
    """What's new for this concept in this neighborhood since the last check (and remember it)."""
    watch_dir.mkdir(parents=True, exist_ok=True)
    path = watch_dir / f"{_slug(q.concept)}-{_slug(geo.neighborhood or q.place)}.json"
    state = _load(path)
    seen = set(state["seen"])

    current = _fetch(q, geo, searcher)
    new = [r for r in current if r.get("url") not in seen and _date(r)]
    new.sort(key=lambda r: _date(r) or "", reverse=True)

    now = datetime.now().isoformat(timespec="seconds")
    changes = []
    for r, n in group_stories(new)[:max_changes]:
        title = r.get("title") or r["url"]
        summary = _PREFIX[change_kind(title)] + title + (f" ({n} sources)" if n > 1 else "")
        changes.append(Change(date=_date(r), source_url=r["url"], summary=summary))

    state["seen"] = sorted(seen | {r["url"] for r in current if r.get("url")})
    state["previous_check"] = state.get("last_checked")
    state["last_checked"] = now
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return Watch(last_checked=now, changes=changes)
