"""Address / area name -> lat/lon -> Atlanta neighborhood, NPU and council district.

- Street addresses: US Census Bureau geocoder (free, no key).
- Rough area names ("West End"): exact match against the city's neighborhood
  file first, then Nominatim (OpenStreetMap) as a fallback.
- Neighborhood/NPU/district: point-in-polygon on official City of Atlanta GIS files in data/.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

import requests
from shapely.geometry import Point, shape

from homebase.config import DATA_DIR, USER_AGENT, cached
from homebase.models.briefing import Geo

CENSUS_URL = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
PHOTON_URL = "https://photon.komoot.io/api/"
ATL_CENTER = (33.749, -84.388)
_FILLER = re.compile(r"^(near|around|by|close to|next to|in|at|off of|off|the area (near|around))\s+", re.I)


def clean_place(place: str) -> str:
    """'near Georgia Tech' -> 'Georgia Tech' (geocoders choke on the filler words)."""
    return _FILLER.sub("", (place or "").strip()).strip(" ,.")


def photon_geocode(query: str, bias: tuple[float, float] = ATL_CENTER) -> Optional[dict]:
    """OpenStreetMap-based geocoder that understands landmarks and business names. Free, no key.

    Results are biased toward `bias` and must fall inside metro Atlanta.
    """
    def call():
        r = requests.get(PHOTON_URL, params={"q": query, "lat": bias[0], "lon": bias[1], "limit": 5},
                         headers={"User-Agent": USER_AGENT}, timeout=15)
        r.raise_for_status()
        for f in r.json().get("features", []):
            lon, lat = f["geometry"]["coordinates"]
            if 33.4 < lat < 34.2 and -84.8 < lon < -84.0:
                pr = f.get("properties", {})
                label = ", ".join(x for x in [pr.get("name"), pr.get("street"), pr.get("city")] if x)
                return {"lat": lat, "lon": lon, "matched": label or query}
        return None
    return cached("photon", {"q": query, "b": [round(bias[0], 3), round(bias[1], 3)]}, call)
NEIGHBORHOODS_FILE = DATA_DIR / "atlanta_neighborhoods.geojson"
COUNCIL_FILE = DATA_DIR / "atlanta_council_districts.geojson"


@lru_cache(maxsize=4)
def _load_polygons(path: str) -> list[tuple[dict, object]]:
    p = Path(path)
    if not p.exists():
        return []
    features = json.loads(p.read_text(encoding="utf-8"))["features"]
    return [(f["properties"], shape(f["geometry"])) for f in features if f.get("geometry")]


def find_polygon(lat: float, lon: float, path: Path) -> Optional[dict]:
    """Return the properties of the polygon containing (lat, lon), or None."""
    pt = Point(lon, lat)
    for props, geom in _load_polygons(str(path)):
        if geom.contains(pt):
            return props
    return None


def neighborhood_centroid(name: str, path: Path = NEIGHBORHOODS_FILE) -> Optional[tuple[float, float, dict]]:
    """If `name` is an Atlanta neighborhood (case-insensitive), return (lat, lon, props) of a point inside it."""
    wanted = name.strip().lower()
    for props, geom in _load_polygons(str(path)):
        if str(props.get("NAME", "")).lower() == wanted:
            pt = geom.representative_point()
            return pt.y, pt.x, props
    return None


def census_geocode(address: str) -> Optional[dict]:
    def call():
        r = requests.get(CENSUS_URL, params={"address": address, "benchmark": "Public_AR_Current",
                                             "format": "json"}, timeout=20)
        r.raise_for_status()
        matches = r.json()["result"]["addressMatches"]
        if not matches:
            return None
        m = matches[0]
        return {"lat": m["coordinates"]["y"], "lon": m["coordinates"]["x"], "matched": m["matchedAddress"]}
    return cached("census", address, call)


def nominatim_geocode(query: str) -> Optional[dict]:
    def call():
        r = requests.get(NOMINATIM_URL, params={"q": query, "format": "json", "limit": 1,
                                                "countrycodes": "us"},
                         headers={"User-Agent": USER_AGENT}, timeout=20)
        r.raise_for_status()
        res = r.json()
        if not res:
            return None
        return {"lat": float(res[0]["lat"]), "lon": float(res[0]["lon"]), "matched": res[0]["display_name"]}
    return cached("nominatim", query, call)


def _with_city(text: str) -> str:
    low = text.lower()
    return text if ("atlanta" in low or " ga" in low or "georgia" in low) else f"{text}, Atlanta, GA"


def _district_label(props: Optional[dict]) -> Optional[str]:
    if not props:
        return None
    for key in ("DISTRICT", "District", "NAME", "Name", "COUNCIL_DI", "DIST_NUM"):
        if props.get(key) not in (None, ""):
            return str(props[key])
    return None


def locate(place: str) -> Geo:
    """Resolve an address or area name to a Geo. Never raises for 'not found'; returns a Geo with None fields."""
    lat = lon = None
    matched = None

    place = clean_place(place) or place
    hood = neighborhood_centroid(place)
    if hood:
        lat, lon, _ = hood
        matched = hood[2].get("NAME")
    else:
        for geocoder in (census_geocode, photon_geocode, nominatim_geocode):
            try:
                hit = geocoder(_with_city(place) if geocoder is not photon_geocode else place)
            except requests.RequestException:
                hit = None
            if hit:
                lat, lon, matched = hit["lat"], hit["lon"], hit["matched"]
                break

    geo = Geo(lat=lat, lon=lon, matched_address=matched)
    if lat is None:
        return geo
    props = find_polygon(lat, lon, NEIGHBORHOODS_FILE)
    if props:
        geo.neighborhood = props.get("NAME")
        geo.npu = props.get("NPU")
    geo.council_district = _district_label(find_polygon(lat, lon, COUNCIL_FILE))
    return geo
