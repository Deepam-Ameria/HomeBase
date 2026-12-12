"""Extra steps on top of a VendorReport dict (all cached via homebase.config.cached; HOMEBASE_NO_CACHE=1 = live).

- pin_competitors: every listed competitor gets a map pin (Esri geocoder by name, near the spot)
- short_opportunities: opportunities -> short tag + one plain line
- find_parking: street, garage, free, monthly/business-rentable parking and validation programs (Tavily + Claude)
- drive/walk estimates
"""
from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor
from typing import Literal, Optional
from urllib.parse import quote_plus

from pydantic import BaseModel, Field

from homebase.agents.claude import _tool_call
from homebase.config import cached
from homebase.geo.locate import esri_geocode
from homebase.tavily.client import search


def miles(a_lat, a_lon, b_lat, b_lon) -> float:
    r = 3958.8
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    return 2 * r * math.asin(math.sqrt(math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))


def travel(a_lat, a_lon, b_lat, b_lon) -> dict:
    """Estimates from straight-line distance: roads ~1.3x longer; city driving ~22 mph; walking 3 mph."""
    d = miles(a_lat, a_lon, b_lat, b_lon)
    road = d * 1.3
    return {"miles": round(road, 1), "drive_min": max(1, round(road / 22 * 60) + 2), "walk_min": max(1, round(road / 3 * 60))}


def google_link(name: str, area: str) -> str:
    return f"https://www.google.com/maps/search/?api=1&query={quote_plus(f'{name} {area}')}"


# ---------------------------------------------------------------- 1. pin every competitor
def pin_competitors(r: dict) -> dict[str, dict]:
    """name -> {lat, lon} for every competitor (existing pins reused, the rest geocoded by name near the spot)."""
    geo = r["geo"]
    near = (geo["lat"], geo["lon"])
    area = geo.get("neighborhood") or r["query"]["place"]
    have = {p["name"]: p for p in r["places"] if p["kind"] == "competitor"}

    def one(c):
        if c["name"] in have:
            return c["name"], {"lat": have[c["name"]]["lat"], "lon": have[c["name"]]["lon"]}
        for q in ([c["address"]] if c.get("address") else []) + [f"{c['name']}, {area}", c["name"]]:
            try:
                hit = esri_geocode(q, bias=near)
            except Exception:
                hit = None
            if hit and miles(near[0], near[1], hit["lat"], hit["lon"]) <= 15:
                return c["name"], {"lat": hit["lat"], "lon": hit["lon"]}
        return c["name"], None

    with ThreadPoolExecutor(max_workers=8) as pool:
        return {n: loc for n, loc in pool.map(one, r["competitors"]) if loc}


# ---------------------------------------------------------------- 2. short opportunities
class Opp(BaseModel):
    tag: str = Field(description="2-3 words, Title Case, e.g. 'More Variety', 'Faster Service', 'Late-Night Hours'")
    line: str = Field(description="One plain sentence, max 14 words, no jargon")


class Opps(BaseModel):
    items: list[Opp]


def short_opportunities(opps: list[str]) -> list[dict]:
    if not opps:
        return []
    def ask():
        return _tool_call("short_opps", "Rewrite each opportunity for a busy restaurant owner.", Opps,
                          system="Keep the meaning, drop the detail. Plain words a non-expert understands.",
                          user="\n".join(f"- {o}" for o in opps), max_tokens=800)["items"]
    try:
        return cached("short-opps", opps, ask)
    except Exception:
        return [{"tag": " ".join(o.split()[:3]), "line": o} for o in opps]


# ---------------------------------------------------------------- 3. parking
class ParkingOption(BaseModel):
    type: Literal["street", "garage", "surface_lot", "free", "monthly_or_business", "validation"]
    name: str
    detail: str = Field(description="One short line: price, hours, limits, or how a business can rent/validate")
    address: Optional[str] = Field(None, description="Street address or cross streets if given in the sources")
    source_url: Optional[str] = None


class ParkingList(BaseModel):
    options: list[ParkingOption] = Field(default_factory=list, description="Up to 8, closest/most useful first")


def find_parking(r: dict) -> list[dict]:
    geo, area = r["geo"], (r["geo"].get("neighborhood") or r["query"]["place"])
    addr = geo.get("matched_address") or r["query"]["place"]
    no_airport = ["triplypro.com", "parkingatlantaairport.com", "atl.com", "airportparking.com"]
    queries = [
        {"query": f"parking near {addr}", "include_domains": ["spothero.com", "parkwhiz.com", "parkmobile.io",
                                                              "parking.com", "lazparking.com", "spplus.com"]},
        {"query": f"{area} neighborhood street parking meters free parking {r['query']['place']}",
         "exclude_domains": no_airport},
        {"query": f"{area} monthly parking spaces for rent business customer validation", "exclude_domains": no_airport},
    ]

    def run(q):
        q = dict(q)
        try:
            return search(q.pop("query"), max_results=6, **q).get("results", [])
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = [x for batch in pool.map(run, queries) for x in batch]
    if not results:
        return []
    text = "\n\n".join(f"[{i}] {x.get('title')} | {x.get('url')}\n{(x.get('content') or '')[:500]}" for i, x in enumerate(results))

    def ask():
        return _tool_call("parking", "List parking options near the spot for a restaurant and its customers.", ParkingList,
                          system="Use only the evidence. Never invent prices or addresses. Include street parking, "
                                 "garages/decks, free options, spaces a business can rent monthly, and any "
                                 "validation programs. Each option cites its source_url from the evidence.",
                          user=f"Spot: {r['query']['place']} ({area})\n\n{text}", max_tokens=1800)["options"]

    try:
        options = cached("parking", {"area": area, "urls": [x.get("url") for x in results]}, ask)
    except Exception:
        return []

    def place(o):
        if o.get("address"):
            try:
                hit = esri_geocode(o["address"], bias=(geo["lat"], geo["lon"]))
                if hit and miles(geo["lat"], geo["lon"], hit["lat"], hit["lon"]) <= 5:
                    o = {**o, "lat": hit["lat"], "lon": hit["lon"]}
            except Exception:
                pass
        return o

    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(place, options))


def run_all(r: dict) -> dict:
    with ThreadPoolExecutor(max_workers=3) as pool:
        fp, fo, fk = (pool.submit(pin_competitors, r), pool.submit(short_opportunities, r["verdict"]["opportunities"]),
                      pool.submit(find_parking, r))
        return {"comp_pins": fp.result(), "opps": fo.result(), "parking": fk.result()}
