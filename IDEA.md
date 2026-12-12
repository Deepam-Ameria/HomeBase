# HomeBase: project idea

> **Working name:** HomeBase (the product in the mockups is called "Site Scout"; we'll settle on one name later)
> **Event:** Claude × Tavily Build Day, **City Hall Decoded** track. Build ends at **4:00 PM**.
> **This doc is shared.** Both teammates (and their Claude Code sessions) can edit it. See [How to edit this doc](#how-to-edit-this-doc) at the bottom.

---

## 1. One-line pitch

**Listing sites show you the house. HomeBase shows you what the city has planned around it, what's missing, who is fixing it, and how to have a say.**

## 2. The problem

When someone is about to buy a house or plot, rent an apartment, or has just moved somewhere, the most important information about that place is buried in city government:

- **Decisions already made:** council votes, adopted neighborhood plans, zoning changes
- **Things coming:** upcoming hearings, funded projects (transit, clinics, roads), proposed rezonings next door
- **Gaps:** no urgent care nearby, no car-free route to a grocery store, no city sewer
- **Who can help:** the city or county office responsible, local nonprofits already filling the gap
- **How to have a say:** your council member, which meetings decide things, how to submit a public comment

This lives in PDFs of agendas and minutes, capital budgets, planning files and scattered nonprofit sites. Ordinary residents never read it, and listing sites (Zillow and similar) don't show it.

## 3. Who it's for

**Primary:** someone deciding whether to commit to a place, such as a house buyer, a renter or someone buying a plot.
**Secondary:** someone who just moved in and wants to know what's going on and who to contact (the "After you move in" view).

## 4. What it is **not** (the anti-Zillow rule)

We are **not** building a real-estate app. No prices, no property scores or ratings, no listing photos, no "homes near you."
Every feature should answer one of: *what did the city decide, what's coming, what's missing, who's fixing it, how do I have a say?*

## 5. User flow

1. The user types a question in plain English, e.g.
   *"I'm thinking of buying a lot at 1420 Oak Ridge Rd. I have kids and no car. What should I know?"*
2. HomeBase works out the address or neighborhood, the city, and the user's situation (kids, no car, seniors, pets, vacant plot…).
3. It returns a **civic briefing** with five sections:

| # | Section | What it shows |
|---|---|---|
| A | **Short version** | 2–3 sentences with the key facts highlighted, plus a source count |
| B | **The city's timeline for this area** | Decided → funded → upcoming hearing → planned, each item cited (minutes, agendas, budget) |
| C | **Gaps, and who is filling them** | Each gap → what the city or county is doing (in progress / funded / not planned) → local organizations helping → one action the user can take |
| D | **Your voice** | Council member and district, upcoming meetings, neighborhood association. Buttons: *Draft my public comment*, *Add hearings to calendar* |
| E | **Watch this area** | Re-checks agendas, budgets and notices and shows only what changed |

**Every claim must link to a source.** That's the trust story for judges.

## 6. How Tavily is used (aim: every skill, each for a real reason)

| Feature | Tavily endpoint / skill pattern | Notes |
|---|---|---|
| A. Short version + C. gap assessment | **research** (with `output_schema` for structured gaps) | Slowest call (tens of seconds or more), so show progress or stream it |
| B. Timeline | **map + crawl** on the city's agenda / planning / budget pages, then **extract** with a `query` to get relevant chunks | Highest-risk feature: depends on whether the city's portal can be extracted |
| C. Local organizations and agencies | **list** pattern: several searches, then remove duplicates | e.g. "community health nonprofits Eastside <city>" |
| C/D. Offices, council member, organizations | **entity** pattern: search to identify, then extract from the official page | Name, role, contact, URL |
| Specific facts | **search** (`include_domains` = city/county `.gov`, `time_range` where useful) + **extract** | |
| E. Watch this area | **monitor** pattern: re-run search/extract, diff against a saved JSON baseline | For the demo, a "Check now" button is enough; no scheduler needed |

`tavily-list`, `tavily-entity` and `tavily-monitor` are **Claude Code skills that describe workflows**, not separate API endpoints. In our app, each becomes a small Python function built on search and extract. Use the skills (and `tavily-sdk`) as guidance when writing those functions.

Claude's role in the app: understanding the question, planning queries, judging gaps, summarizing minutes into plain language, drafting public comments.

## 7. Known limits and risks

- **City portals** (Legistar, Granicus, CivicPlus) are often PDFs or JavaScript-heavy. Test extraction **first**. If it fails, fall back to search results and news coverage of meetings.
- **Tavily returns text, not maps.** There's no real distance calculation. If we need "X miles away," add a free geocoder (OpenStreetMap Nominatim, about 20 minutes of work) or label distances as estimates.
- **Public web only:** nothing behind logins, forms or paywalls.
- **Freshness:** search can lag behind very recent posts. For "what's new," extract known pages directly.
- **Credits and rate limits:** cache every result during development (`data/cache/`), and pre-run the demo addresses.

## 8. Proposed stack and repo layout

- **Python + Streamlit** (fastest UI to build), `anthropic` + `tavily-python`, managed with `uv`
- Base the Claude + Tavily loop on the event starter's `quickstart/claude.py` (tavily-hackathon-starter)

```
app/               Streamlit UI (one page, matching the mockup)
homebase/tavily/   search, extract, crawl, research wrappers + list/entity/monitor functions
homebase/agents/   Claude orchestration and prompts (understand question, plan queries, write briefing)
homebase/models/   data shapes: TimelineEvent, Gap, Org/Office, Briefing
data/cache/        cached API results for dev and demo (git-ignored)
docs/mockups/      HTML mockup (git-ignored for now; ask Deepam for it)
scripts/           one-off tests, e.g. "can we extract this city's agendas?"
tests/
```

Secrets go in `.env` (git-ignored): `ANTHROPIC_API_KEY`, `TAVILY_API_KEY`.

### Draft data shapes (to be refined)
- **TimelineEvent:** `date`, `status` (decided | funded | upcoming | planned), `summary`, `source_url`
- **Gap:** `category`, `description`, `city_status` (in_progress | funded | not_planned), `city_action`, `orgs[]`, `user_action`, `sources[]`
- **Org/Office:** `name`, `type` (agency | nonprofit | council | association), `contact`, `url`
- **Briefing:** `short_version`, `timeline[]`, `gaps[]`, `voice{council_member, meetings[], associations[]}`, `sources[]`

## 9. Scope and timeline (build ends 4:00 PM)

| By | Must be working |
|---|---|
| ~1:45 | City picked, keys in `.env`, **extraction test on the city's agendas/minutes** |
| **2:45** | Question → **Short version + Gaps** (research + list) rendered in Streamlit, with sources |
| **3:20** | **Timeline** (crawl/extract) + **Your voice** (entity) |
| **3:40** | **Watch this area** (monitor, "Check now" diff) |
| 3:40–4:00 | Pre-run and cache 2–3 demo questions, rehearse, take a backup screenshot or recording |

**Cut first if behind:** Watch this area → Draft public comment button → Timeline (fall back to news-based "recent decisions").

## 10. Open questions

- [ ] **Which city?** (Everything depends on its portals.)
- [ ] Demo address(es) / neighborhood(s)?
- [ ] Final name: HomeBase vs Site Scout vs other?
- [ ] Who builds what? (Suggestion: one person on `homebase/` (Tavily + Claude pipeline), one on `app/` (UI) + demo data.)
- [ ] Geocoding for distances: yes or no?

> **Proposal (backend teammate, from Tavily feasibility tests, 2026-12-12):**
> - **City: Atlanta.** Tested with real Tavily queries on West End, Old Fourth Ward, Summerhill and Decatur.
> - **Geocoding: yes, already working.** The US Census Bureau geocoder (free, no key) matched "675 Ponce de Leon Ave NE" exactly. Nominatim works for rough area names (send a User-Agent, max 1 request/s).
> - **Neighborhood → NPU is free and official.** `data/atlanta_neighborhoods.geojson` holds all 248 Atlanta neighborhoods with their NPU (City of Atlanta GIS, `gis.atlantaga.gov/dpcd/rest/services/AdministrativeArea/GeopoliticalArea/MapServer/1`). A point-in-polygon check on the geocoded address gives the neighborhood and NPU, which is the backbone of **D. Your voice**: NPUs are how Atlanta residents weigh in on zoning.
> - **Timeline (B):** NPU minutes did **not** show up in search, so start with the news + `.gov` search fallback. A real demo-worthy case surfaced: a proposed data center on Ralph David Abernathy Blvd, held 6-1 by the Council Zoning Committee and opposed by the NPU and the Atlanta Planning Advisory Board.
> - **Gaps (C):** proven for West End. It's a food desert, a grocery at One West End is expected around 2028, and 325 Beltline apartments are already delivering. A new Grady clinic is an example of a gap being filled. Summerhill's grocery gap was closed by a Publix in 2023, a good "already filled" example.
> - **What didn't work:** Reddit via Tavily returned nothing, so don't promise a "resident voice" feature. Parcel-level zoning and traffic counts were unreliable. `research` takes ~35–45 s, so show progress.
> - **Map:** fine to show pins for gaps, services and hearings (CARTO tiles work; OSM tiles block pages opened as local files). No Walk Score or property scores (anti-Zillow rule).
> - **Sample data for the frontend:** `data/sample_briefing.json` follows the `Briefing` shape in section 8, plus `query`, `geo` (lat/lon, neighborhood, NPU), `places[]` (map pins with a `kind`) and `watch`. Fields marked TBD are placeholders.
> - **Split:** backend teammate builds `homebase/`; frontend teammate builds `app/` against the sample JSON.

> **Proposal (frontend teammate, 2:15 PM): backend ↔ frontend contract**
> - The frontend (`app/streamlit_app.py`, branch `frontend`) calls exactly one function:
>   ```python
>   from homebase.pipeline import build_briefing
>   briefing: dict = build_briefing(question: str, on_progress: Callable[[str], None] | None = None)
>   ```
>   It returns a dict with the **same shape as `data/sample_briefing.json`**. Missing sections are fine (they are just hidden). Call `on_progress("Searching zoning news…")` etc. during the slow steps; the UI shows each message as a live status line.
> - **Please also add `homebase/__init__.py`.** The app shows a "Live (Claude + Tavily)" option as soon as `homebase.pipeline` can be imported, and falls back to the sample if `build_briefing` raises.
> - Enum values the UI styles: timeline `status` ∈ decided | funded | upcoming | planned; gap `city_status` ∈ in_progress | funded | not_planned; gap `confidence` = "weak" shows a "low confidence" tag; `places[].kind` ∈ home | transit | healthcare | grocery | development | hearing (others render grey).
> - **Project setup:** `pyproject.toml` + `uv.lock` (Python 3.12, deps: streamlit, anthropic, tavily-python, python-dotenv) are on the `frontend` branch. Add backend deps with `uv add <pkg>` after that merges, to avoid lockfile conflicts. Run the app with `uv run streamlit run app/streamlit_app.py`.

## 11. Decisions log

| Decision | Why |
|---|---|
| City Hall Decoded track, not a real-estate app | Anti-Zillow positioning; judges reward local-government angle |
| Question box → civic briefing (not a scorecard) | Feels like decoding the city, not rating a house |
| Use every Tavily skill, each for a real reason | The event starter's `IDEAS.md` says the best projects stack 2–3 skills |
| Python + Streamlit | Fastest path to a demo in ~2 hours |

---

## How to edit this doc

So we converge instead of overwriting each other:

1. **Pull before editing, push right after.** Keep edits small and commit often (`docs: ...` in the commit message).
2. **Don't rewrite another person's section silently.** To propose a change, add it under **Open questions** or put `> **Proposal (name):** ...` right under the relevant section.
3. **Once something is agreed,** update the section and add one line to the **Decisions log**.
4. **For Claude Code sessions:** read this whole file before writing code. Treat sections 4 (anti-Zillow rule) and 9 (scope) as constraints. Add new ideas as proposals rather than changing the plan directly.
