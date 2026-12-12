"""E. Watch this area: the tavily-monitor pattern.

check_area(geo) runs fresh (uncached) searches on agendas, zoning and development news for the
neighborhood, diffs them against a saved baseline of URLs already seen, and returns only what changed.
The baseline lives in data/watch/<neighborhood>.json and is updated after each check, so pressing
"Check now" twice shows nothing new the second time — that's the point.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from homebase.config import DATA_DIR
from homebase.models.briefing import Change, Geo, Watch
from homebase.tavily.client import ATL_GOV_DOMAINS, ATL_NEWS_DOMAINS, dedupe_results, search_fresh

WATCH_DIR = DATA_DIR / "watch"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "unknown"


def watch_queries(geo: Geo) -> list[dict]:
    area = f"{geo.neighborhood or ''} Atlanta".strip()
    npu = f"NPU-{geo.npu}" if geo.npu else ""
    return [
        {"query": f"{area} {npu} zoning rezoning council vote", "include_domains": ATL_NEWS_DOMAINS,
         "time_range": "month"},
        {"query": f"{area} development project announced opening closing", "time_range": "month"},
        {"query": f"{area} {npu} agenda hearing public meeting", "include_domains": ATL_GOV_DOMAINS,
         "time_range": "month"},
    ]


def _fetch(geo: Geo, searcher: Callable[..., dict]) -> list[dict]:
    def run(q: dict) -> list[dict]:
        q = dict(q)
        try:
            return searcher(q.pop("query"), **q).get("results", [])
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        batches = list(pool.map(run, watch_queries(geo)))
    results = dedupe_results(r for b in batches for r in b)
    # Keep items that actually mention the neighborhood, to avoid drift to other areas.
    name = (geo.neighborhood or "").lower()
    if name:
        results = [r for r in results if name in f"{r.get('title', '')} {r.get('content', '')}".lower()]
    return results


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"seen": [], "last_checked": None}


def _date(r: dict) -> Optional[str]:
    """Tavily dates look like 'Wed, 05 Aug 2026 14:00:00 GMT' or ISO; return YYYY-MM-DD or None."""
    raw = (r.get("published_date") or "").strip()
    if re.match(r"\d{4}-\d{2}-\d{2}", raw):
        return raw[:10]
    try:
        return datetime.strptime(raw, "%a, %d %b %Y %H:%M:%S %Z").date().isoformat()
    except ValueError:
        return None


_STOP = {"the", "a", "an", "of", "for", "in", "on", "to", "and", "is", "be", "being", "atlanta", "atlanta's", "-", "|"}
SKIP_DOMAINS = ("youtube.com", "facebook.com", "instagram.com", "tiktok.com")


def _words(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9$']+", title.lower()) if w not in _STOP}


def group_stories(results: list[dict], threshold: float = 0.4) -> list[tuple[dict, int]]:
    """Collapse syndicated / repeat coverage of the same story. Returns (representative, n_sources)."""
    groups: list[tuple[dict, set[str], int]] = []
    for r in results:
        if any(d in (r.get("url") or "") for d in SKIP_DOMAINS):
            continue
        w = _words(r.get("title") or "")
        for i, (rep, rw, n) in enumerate(groups):
            if w and rw and len(w & rw) / len(w | rw) >= threshold:
                groups[i] = (rep, rw | w, n + 1)
                break
        else:
            groups.append((r, w, 1))
    return [(rep, n) for rep, _, n in groups]


def check_area(geo: Geo, searcher: Callable[..., dict] = search_fresh, watch_dir: Path = WATCH_DIR,
               max_changes: int = 6) -> Watch:
    """Return what's new for this neighborhood since the last check, and remember it."""
    watch_dir.mkdir(parents=True, exist_ok=True)
    path = watch_dir / f"{_slug(geo.neighborhood or geo.matched_address or 'unknown')}.json"
    state = _load(path)
    seen = set(state["seen"])

    current = _fetch(geo, searcher)
    # Only dated items count as "news"; undated pages (maps, directories) are just remembered.
    new = [r for r in current if r.get("url") not in seen and _date(r)]
    new.sort(key=lambda r: _date(r) or "", reverse=True)

    now = datetime.now().isoformat(timespec="seconds")
    changes = [Change(date=_date(r), source_url=r["url"],
                      summary=(r.get("title") or r["url"]) + (f" ({n} sources)" if n > 1 else ""))
               for r, n in group_stories(new)[:max_changes]]

    state["seen"] = sorted(seen | {r["url"] for r in current if r.get("url")})
    state["previous_check"] = state.get("last_checked")
    state["last_checked"] = now
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return Watch(last_checked=now, changes=changes)


def check_now(place: str) -> Watch:
    """Frontend "Check now" button: address or area name -> what changed since the last check."""
    from homebase.geo.locate import locate
    return check_area(locate(place))
