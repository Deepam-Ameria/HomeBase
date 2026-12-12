"""Thin, cached wrappers around tavily-python, plus the list / monitor skill patterns.

`tavily-list` and `tavily-monitor` are workflows, not endpoints; here they are small
functions built on search + extract (see IDEA.md section 6).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Any, Iterable, Optional
from urllib.parse import urlparse

from tavily import TavilyClient

from homebase.config import cached

# Local sources that returned good Atlanta results in feasibility tests.
ATL_NEWS_DOMAINS = [
    "atlanta.urbanize.city", "ajc.com", "atlantaciviccircle.org", "capitalbnews.org",
    "roughdraftatlanta.com", "axios.com", "saportareport.com", "atlantapresscollective.com",
    "11alive.com", "wsbtv.com", "fox5atlanta.com", "atlantanewsfirst.com", "whatnow.com",
    "decaturish.com", "bizjournals.com",
]
ATL_GOV_DOMAINS = [
    "atlantaga.gov", "citycouncil.atlantaga.gov", "investatlanta.com", "beltline.org",
    "itsmarta.com", "atlantaregional.org", "fultoncountyga.gov", "atlantapublicschools.us",
]


@lru_cache(maxsize=1)
def client() -> TavilyClient:
    return TavilyClient()


def search(query: str, **kwargs: Any) -> dict:
    """Cached tavily search. kwargs pass straight to TavilyClient.search."""
    params = {"max_results": 6, "search_depth": "advanced", **kwargs}
    return cached("search", {"q": query, **params}, lambda: client().search(query=query, **params))


def search_fresh(query: str, **kwargs: Any) -> dict:
    """Uncached search, for monitoring (a cached result would never show anything new)."""
    params = {"max_results": 8, "search_depth": "advanced", "include_published_date": True, **kwargs}
    return client().search(query=query, **params)


def extract(urls: list[str], query: Optional[str] = None, **kwargs: Any) -> dict:
    params = {"extract_depth": "basic", **kwargs}
    if query:
        params.update(query=query, chunks_per_source=3)
    return cached("extract", {"urls": urls, **params}, lambda: client().extract(urls=urls, **params))


def _domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def dedupe_results(results: Iterable[dict]) -> list[dict]:
    """Drop duplicate URLs and duplicate titles (syndicated press releases), keeping the highest score."""
    best: dict[str, dict] = {}
    seen_titles: set[str] = set()
    for r in sorted(results, key=lambda r: r.get("score", 0), reverse=True):
        url = r.get("url")
        title = (r.get("title") or "").strip().lower()
        if not url or url in best or (title and title in seen_titles):
            continue
        best[url] = r
        if title:
            seen_titles.add(title)
    return list(best.values())


def search_many(queries: list[dict], max_workers: int = 6) -> list[dict]:
    """tavily-list pattern: run several searches in parallel, tag each result with its query label, dedupe.

    queries: [{"label": "groceries", "query": "...", **search_kwargs}, ...]
    """
    def run(q: dict) -> list[dict]:
        q = dict(q)
        label = q.pop("label", q["query"])
        query = q.pop("query")
        try:
            resp = search(query, **q)
        except Exception as exc:  # one failing search shouldn't sink the briefing
            return [{"label": label, "error": str(exc)}]
        return [{**r, "label": label} for r in resp.get("results", [])]

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        batches = list(pool.map(run, queries))
    flat = [r for batch in batches for r in batch if "error" not in r]
    return dedupe_results(flat)


def independent_domains(results: Iterable[dict]) -> int:
    return len({_domain(r["url"]) for r in results if r.get("url")})


def diff_results(baseline: list[dict], current: list[dict]) -> list[dict]:
    """tavily-monitor pattern: return results in `current` whose URL wasn't in `baseline`."""
    old = {r.get("url") for r in baseline}
    return [r for r in current if r.get("url") not in old]
