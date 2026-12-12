# Plot & Plate

**Should your restaurant open right here?**

Plot & Plate helps anyone opening a restaurant, cafe, food truck or bakery in metro Atlanta judge a location before committing. Describe the food and the spot. In about a minute, Claude and Tavily read the live web and return a cited verdict covering:

- nearby food competitors and what their diners complain about
- foot traffic
- every transit option nearby
- parking
- recent openings and closings
- risks

Everything is shown on an interactive map, with a link to every source.

Built at the Claude × Tavily Build Day (Main Street track).

## Run it

You need [uv](https://docs.astral.sh/uv/) and a `.env` file in the repo root:

```
ANTHROPIC_API_KEY=...
TAVILY_API_KEY=...
```

Then:

```bash
uv sync
uv run streamlit run app/vendor_app.py
```

The app opens at http://localhost:8501. Try one of the examples, or type something like *"An Indian restaurant in Suwanee"*.

- `?demo=Tacos%20in%20West%20End` loads an example directly from the URL.
- The **Instant replay** switch reuses saved results. Turn it on if the network is unreliable.

Two alternative layouts are also available: `app/ui_plotplate_a.py` (calm card list) and `app/ui_plotplate_b.py` (map-first split view).

## How it works

| Step | Tools |
|---|---|
| Understand the question (food type, place) | Claude |
| Locate the spot (address, landmark, city) | US Census, Esri and OpenStreetMap geocoders |
| Competitors, demand, foot traffic and risks | Tavily search (list pattern), with Claude writing the structured analysis |
| Readable competitor reviews | Tavily search + extract |
| What changed nearby, last 30 days | Tavily monitor pattern (`homebase/vendor_watch.py`) |
| Parking (street, garages, free, monthly/business, validation) | Tavily search, with Claude extracting the options |
| Every transit stop (rail, streetcar, bus) | OpenStreetMap Overpass, with a MARTA station list as fallback |
| Map | Folium on an Esri basemap, with OpenStreetMap streets as an option |

Reviews come from publicly readable pages: review-site snippets, food guides and local press. Google and Reddit don't allow third-party tools to read their reviews.

## Layout

```
app/vendor_app.py        main Plot & Plate page
app/extras.py            pin every competitor, short opportunities, parking, drive/walk estimates
app/transit.py           nearest rail / streetcar / bus from OpenStreetMap
homebase/vendor.py       report pipeline (build_vendor_report)
homebase/vendor_watch.py monitor: concept-relevant changes nearby
homebase/geo/locate.py   geocoding + Atlanta neighborhood / NPU lookup
data/                    Atlanta boundaries, MARTA stations, demo outputs
slides/, DEMO_NOTES.md   pitch deck and demo script
tests/                   uv run python -m pytest -q
```

The repo also contains the earlier civic-briefing prototype (`app/streamlit_app.py`, `homebase/briefing.py`). See `IDEA.md` for how the idea evolved.
