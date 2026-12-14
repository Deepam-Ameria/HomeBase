# Plot & Plate

**Should your restaurant open right here?**

Plot & Plate helps anyone opening a restaurant, cafe, food truck or bakery in metro Atlanta judge a location before signing a lease. Describe the food and the spot in plain English. In about a minute, Claude and Tavily read the live web and return a cited verdict: nearby competitors and what their diners complain about, foot traffic, transit, parking, recent openings and closings, and risks, all on one interactive map.

Built at the Claude × Tavily Build Day (Main Street track).

![Verdict](docs/screenshots/verdict.png)

![Map and getting here](docs/screenshots/map.png)

![Site factors, competitors, opportunities and recent changes](docs/screenshots/details.png)

<details>
<summary>Parking and dark mode</summary>

![Parking](docs/screenshots/parking.png)

![Dark mode](docs/screenshots/verdict_dark.png)

</details>

## How it works

| Step | Tools |
|---|---|
| Understand the question (food type, place) | Claude |
| Locate the spot (address, landmark or town) | US Census, Esri and OpenStreetMap geocoders |
| Competitors, demand, foot traffic, risks | Tavily **search** (9 parallel queries), analyzed by Claude |
| Competitor reviews | Tavily **search** + **extract**, summarized by Claude with word-for-word quotes |
| What changed nearby, last 30 days | Tavily **monitor** pattern: fresh, uncached searches for openings and closings |
| Parking (street, garages, free, monthly, validation) | Tavily **search**, sorted by Claude |
| Transit (rail, streetcar, bus) | OpenStreetMap Overpass, with MARTA stations as fallback |
| Map pins and drive/walk estimates | Esri geocoding, Folium on an Esri basemap |

Every claim links to its source. Reviews come from publicly readable pages (review-site snippets, food guides, local press). Google, Yelp and Reddit don't allow automated readers.

## Run it

Requires [uv](https://docs.astral.sh/uv/) and a `.env` file in the repo root:

```
ANTHROPIC_API_KEY=...
TAVILY_API_KEY=...
```

```bash
uv sync
uv run streamlit run app/vendor_app.py
```

Open http://localhost:8501 and try an example, or type something like *"An Indian restaurant in Suwanee"*. The **Instant replay** switch reuses results from your earlier runs (stored in `data/cache/`).

Tests: `uv run python -m pytest -q`

## Layout

```
app/vendor_app.py         the Plot & Plate page
app/extras.py             competitor pins, parking, opportunity tags, drive/walk estimates
app/transit.py            nearest rail, streetcar and bus stops (OpenStreetMap)
homebase/vendor.py        report pipeline (build_vendor_report)
homebase/vendor_watch.py  "what changed nearby" monitor
homebase/geo/locate.py    geocoding and Atlanta neighborhood lookup
homebase/tavily/          Tavily client
data/                     Atlanta boundaries and MARTA stations
slides/index.html         pitch deck
tests/
```

`homebase/briefing.py`, `voice.py` and `watch.py` are from an earlier civic-briefing version of the project; the monitor and geocoding code is shared with it.
