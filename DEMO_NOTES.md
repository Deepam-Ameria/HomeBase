# Site Scout ATL: demo notes

**Track:** Main Street (helping locals open a business) · **Run:** `uv run streamlit run app/vendor_app.py`

**One-liner:** *"Thinking of opening a taco place? Type the idea and the address. In about 35 seconds you get a cited verdict on the spot: competitors and what their customers complain about, foot traffic, transit, parking and risks, plus the gaps a new business could fill."*

---

## 1. Script (about 3 minutes)

| Time | Say / do |
|---|---|
| 0:00 | **Problem.** "Someone opening a taco shop in Atlanta has to piece this together from Yelp, Google, news, MARTA maps and gut feel. Most don't, and they guess." |
| 0:20 | **Saved example.** Click **🌮 Tacos in West End**, then **Scout this spot**. It's instant because it's a saved run. |
| 0:30 | **Verdict banner.** "🟢 Promising: strong transit and foot traffic, beatable taco competition." Read the summary sentence. |
| 0:45 | **Opportunities** (scroll to *What's missing*). "These come from real customer complaints: El Tesoro has long lines and food called 'very mid'. Tacos Acapulco's carne asada is called salty and overcooked, it's kiosk-only, and it's praised for still being good *after 1:30 am*. So the opportunity is **late-night tacos with fast, friendly ordering**." |
| 1:10 | **Competitors.** Open one and show the quotes with their source links. "Every quote links to the page it came from." |
| 1:20 | **Map + factors.** Point at your spot, the MARTA station (West End, 2 min walk, calculated from MARTA's official data), the competitors, and the factor cards with their 🟢/🟡/🔴 and sources. |
| 1:35 | **Go live.** "Let's try one we've never run." Type the live question (section 4) and press Scout. |
| 1:40–2:15 | **Narrate the steps as they appear** (section 2). This is where you explain the Tavily usage. |
| 2:15 | **Live result.** Read the verdict and one opportunity. |
| 2:35 | **Close.** "Live web data from Tavily, reasoning and citations from Claude, official city and MARTA data underneath. A verdict a small-business owner can act on, in about 35 seconds." |

**Backup:** if the live run fails or takes more than about 60 s, say "here's one we ran earlier" and click **☕ Coffee on Ponce** (verdict 🟡 Mixed: crowded market; the opportunity is real indoor seating, because Dancing Goats has "nowhere to sit inside").

---

## 2. Where Tavily is used (what to say while the live run's progress steps appear)

| Progress step on screen | What's happening | Tavily | Code |
|---|---|---|---|
| "Understanding your business idea…" | Claude pulls out the business type, the search term (e.g. "tacos") and the address | none (Claude) | `homebase/vendor.py:62` `parse_vendor_question` |
| "Locating…" | Address → coordinates (US Census) → neighborhood + NPU (City of Atlanta GIS) → nearest MARTA station (official feed of 38 stations) | none (official data) | `homebase/geo/locate.py:95`, `homebase/vendor.py:85` |
| "Searching competitors, reviews, foot traffic and parking…" | **9 Tavily searches run at the same time**: competitors (×2, one limited to review sites), demand (×2), foot traffic (×2), parking, transit, risks. Demand, foot traffic and risks are limited to the past **year**, and risks to **local news** sites. Results are merged and duplicates removed. | **search** + **list pattern** | `homebase/vendor.py:98` `plan_vendor_queries`; `homebase/tavily/client.py:74` `search_many` |
| "Reading N sources…" | Two Claude calls run at the same time: (a) competitors + demand, (b) transit, foot traffic, parking, risks. Each must use only the search results and cite their URLs. | none (Claude) | `homebase/vendor.py:158`, `:168` |
| "Finding readable reviews for each competitor…" | **One Tavily search per competitor** for review pages Tavily can read (it skips Yelp, Google, Facebook and delivery apps, which block reading) | **search** (domain exclusion) | `homebase/vendor.py:204` `find_review_pages` |
| "Reading N review pages…" | **One Tavily extract** reads up to 20 review pages, focused on "what people love, complaints, rating, number of reviews". Claude then fills in ratings, complaints and short verbatim quotes, and rewrites the opportunities around them. | **extract** (query-focused, advanced) + **entity pattern** (one record per competitor) | `homebase/vendor.py:221` `read_reviews`, `:234` `enrich_competitors` |
| "Writing the verdict and mapping competitors…" | Claude writes the verdict (promising / mixed / risky), and competitor addresses are placed on the map | none (Claude + US Census) | `homebase/vendor.py:179`, `:288` |

**Per report:** 12–15 Tavily searches + 1 Tavily extract + 5 Claude calls · **~30–40 s live**, instant when saved (results are cached in `data/cache/`).

**Tavily features in Site Scout:** **search**, **extract**, plus the **list** and **entity** patterns built on them.
**Also built today** (other branches, if a judge asks "what else"): **monitor** ("Watch this area": new zoning votes and openings since the last check, `homebase/watch.py`) and **research** (deep dive on one gap, `exp/deep-dive`).

---

## 2b. Optional features (integration switches)

```python
from homebase.vendor import build_vendor_report

report = build_vendor_report(question, progress=print,
                             deep=True,      # read competitor review pages: ratings, complaints, quotes (+~15 s)
                             prices=True,    # 💵 price check on competitors -> report.price_comparison
                             monitor=True)   # 📡 what changed nearby (Tavily monitor) -> report.recent_changes
```

- All three default to **on**. Switch one off and its field stays empty (`price_comparison=None`, `recent_changes=None`, competitors without quotes), so the UI just hides that section.
- None of them can fail the report: if one errors, its field is left empty.
- **Price check:** one Tavily search per competitor for menu prices. Claude builds a table of 3–4 common items (e.g. single taco, quesadilla) with the source type (restaurant site / menu site / delivery app) and a suggested price point. Delivery-app prices run higher than in-store.
- **What changed nearby (Tavily monitor):** live searches for openings and closings from the past 30 days, kept only if they mention the neighborhood **and** the business type. Tagged 🟢 opening / 🔴 closing. Always fetched live (2–5 s), so even saved examples show today's news. Stronger for coffee / Old Fourth Ward than for tacos / West End.

---

## 3. Can you trust it? (sources and checks)

| What | Source | Trust |
|---|---|---|
| Location | US Census Bureau address lookup | Official |
| Neighborhood + NPU | City of Atlanta GIS (248 neighborhoods) | Official |
| Nearest MARTA + walking time | MARTA's official GTFS station feed (38 rail stations); distance calculated | Official. Walking time is an estimate (straight line × 1.3, 20 min per mile) |
| Competitors + ratings | Yelp snippets in search results, review sites (The Infatuation, joe.coffee, Atlanta Eats), business pages | Ratings copied as printed, e.g. Condesa: "4.5 / 5 based on 694 Google reviews" |
| Customer quotes | Review pages read with Tavily extract | **9 of 10 quotes found word for word** on the page they cite (tacos 5/6, coffee 4/4) |
| Foot traffic, demand, risks | Local news (Urbanize Atlanta, AJC, Rough Draft…) from the past year | Each factor card links its sources |

**Instructions given to Claude:** use only the search results provided · cite a URL for every claim · never invent names, ratings, numbers or dates · ignore anything more than about 1 mile away.

**Related check (civic briefing version, same approach):** re-reading every cited page with Tavily extract found **0 unsupported claims** out of 29 checked (15 supported, 8 partial, 6 unreachable).

### Demo numbers
| | 🌮 Tacos, West End | ☕ Coffee, Ponce |
|---|---|---|
| Verdict | 🟢 Promising | 🟡 Mixed |
| Sources | 18 | 23 |
| Competitors | 3 | 6 |
| Customer quotes | 6 | 4 |
| Nearest MARTA | West End, 2 min walk | North Avenue, 33 min walk |
| Best line | Late-night tacos: "still good after 1:30 am" | "Nowhere to sit inside" at Dancing Goats → room for a café with seating |

---

## 4. Live run checklist

- **5 minutes before:** run a *different* question once to confirm the keys, Tavily and Claude work. **Don't** pre-run the exact live question, or it comes back instantly from the cache.
- **Live question ideas** (not landmarks):
  - "I'm thinking of opening a ramen shop near 1100 Ralph David Abernathy Blvd SW. Is it a good spot?"
  - "I want to open a late-night taco truck near Georgia Tech. Is there demand?"
- **Safer option:** turn off *Read competitor reviews in depth*. It's faster (~20 s) and skips the step most likely to fail, but there are no quotes on that run.
- **Known risk:** if the review-reading step errors (Claude overloaded, reply cut off), the whole report fails. Backup: the saved coffee example.

---

## 5. Be upfront about these (judges respect it)

- **Yelp and Google review pages block reading.** We use Yelp snippets, review sites and business pages: "we read what's publicly readable."
- **Some quotes come from food critics or menus,** not only customers.
- **Parking prices are often missing** from public sources.
- **680 Lee St SW is the MARTA station itself,** hence the 2-minute walk.
- **Known glitches in the coffee example:** one map pin was placed in Macon, GA (don't zoom the map out), and "$" prices may display garbled. Both are known, small fixes.

---

## 6. Likely judge questions

- **"Couldn't I just ask Claude?"** Claude alone doesn't have today's reviews, local news or exact distances. This runs 12–15 live Tavily searches, reads the review pages, calculates the MARTA distance from official data, and cites every claim.
- **"How do you avoid hallucinations?"** Claude only sees the Tavily results and must cite them. Quotes were checked word for word (9 of 10 found). Ratings are copied as printed.
- **"Why not Google reviews?"** They can't be read by search tools. We say so instead of pretending.
- **"What's next?"** Watching the area for new openings and rezonings (already built: Tavily monitor), deep dives with Tavily research, and other cities.
