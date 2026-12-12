"""Nearest public transit of every kind (MARTA rail, Atlanta Streetcar, bus stops) from OpenStreetMap.

Free, no key. Cached; falls through Overpass mirrors because the main server is often at capacity.
"""
from __future__ import annotations

import math

import requests

from homebase.config import USER_AGENT, cached

MIRRORS = ["https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass-api.de/api/interpreter",
           "https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]


def _mi(a_lat, a_lon, b_lat, b_lon) -> float:
    r = 3958.8
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    return 2 * r * math.asin(math.sqrt(math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))


def nearby_transit(lat: float, lon: float, radius_m: int = 1200) -> list[dict]:
    """All transit stops within radius, nearest first: {mode, name, routes, lat, lon, miles, walk_min}."""
    q = (f'[out:json][timeout:25];('
         f'nwr["railway"~"^(station|halt|tram_stop)$"](around:{radius_m},{lat},{lon});'
         f'nwr["public_transport"="station"](around:{radius_m},{lat},{lon});'
         f'node["highway"="bus_stop"](around:{radius_m},{lat},{lon});'
         f');out center tags;')

    def call():
        last = None
        for url in MIRRORS:
            try:
                r = requests.post(url, data={"data": q}, headers={"User-Agent": USER_AGENT}, timeout=18)
                r.raise_for_status()
                return r.json()["elements"]
            except Exception as ex:
                last = ex
        raise RuntimeError(f"Overpass unavailable: {last}")

    try:
        els = cached("transit", {"lat": round(lat, 4), "lon": round(lon, 4), "r": radius_m}, call)
    except Exception:
        return []
    out, seen = [], set()
    for el in els:
        t = el.get("tags", {})
        y = el.get("lat") or el.get("center", {}).get("lat")
        x = el.get("lon") or el.get("center", {}).get("lon")
        if y is None:
            continue
        rail = t.get("railway")
        mode = ("Streetcar" if rail == "tram_stop" or "streetcar" in (t.get("network", "") + t.get("name", "")).lower()
                else "Rail" if rail in ("station", "halt") or t.get("public_transport") == "station"
                else "Bus")
        name = t.get("name") or ("Bus stop" if mode == "Bus" else "Station")
        key = (mode, name)
        if key in seen:
            continue
        seen.add(key)
        miles = _mi(lat, lon, y, x)
        out.append({"mode": mode, "name": name, "routes": t.get("route_ref") or t.get("ref") or "",
                    "lat": y, "lon": x, "miles": round(miles, 2), "walk_min": max(1, round(miles * 20))})
    return sorted(out, key=lambda s: s["miles"])


def summarize(stops: list[dict]) -> dict:
    """Nearest stop per mode + bus stop count within a 10-minute walk."""
    nearest = {}
    for s in stops:
        nearest.setdefault(s["mode"], s)
    return {"nearest": nearest, "bus_10min": sum(1 for s in stops if s["mode"] == "Bus" and s["walk_min"] <= 10)}
