"""Demo UI for the vendor pivot.

    uv run streamlit run app/vendor_app.py
"""
import sys
import time
from pathlib import Path

import folium
import streamlit as st
from streamlit_folium import st_folium

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homebase.vendor import build_vendor_report  # noqa: E402

st.set_page_config(page_title="Site Scout ATL", page_icon="📍", layout="wide")

EXAMPLES = {
    "🌮 Tacos in West End": "I'm thinking of opening a taco place near 680 Lee St SW in West End. Is it a good spot?",
    "☕ Coffee on Ponce": "I want to open a specialty coffee shop near 675 Ponce de Leon Ave NE. Is this a good location?",
}
SIGNAL = {"good": ("🟢", "Good"), "ok": ("🟡", "OK"), "concern": ("🔴", "Concern"), "unknown": ("⚪", "Unknown")}
VERDICT = {"promising": ("🟢", "#16a34a"), "mixed": ("🟡", "#ca8a04"), "risky": ("🔴", "#dc2626")}
PIN = {  # kind -> (folium color, icon)
    "site": ("red", "star"), "competitor": ("orange", "cutlery"), "transit": ("blue", "road"),
    "parking": ("darkblue", "car"), "housing": ("green", "home"), "attraction": ("purple", "flag"),
    "risk": ("black", "warning-sign"), "other": ("gray", "info-sign"),
}

st.markdown("""
<style>
.verdict {padding: 1.1rem 1.4rem; border-radius: 12px; color: white; margin-bottom: .6rem}
.verdict h2 {margin: 0 0 .3rem 0; color: white}
.card {border: 1px solid #e5e7eb; border-radius: 10px; padding: .8rem 1rem; height: 100%; background: #fafafa}
.card h4 {margin: 0 0 .3rem 0}
.quote {border-left: 3px solid #f59e0b; padding-left: .6rem; color: #374151; font-style: italic; margin: .2rem 0}
.small {color: #6b7280; font-size: .85rem}
</style>
""", unsafe_allow_html=True)

st.title("📍 Site Scout ATL")
st.caption("Thinking of opening a business in Atlanta? Get a cited read on competitors, what customers "
           "complain about, foot traffic, transit and parking, all from live web sources.")

# ---------- Input ----------
if "question" not in st.session_state:
    st.session_state.question = EXAMPLES["🌮 Tacos in West End"]

cols = st.columns(len(EXAMPLES) + 1)
for col, (label, q) in zip(cols, EXAMPLES.items()):
    if col.button(label, use_container_width=True):
        st.session_state.question = q
        st.session_state.pop("report", None)

question = st.text_area("Describe your idea and where", key="question", height=80,
                        placeholder="e.g. I want to open a late-night taco truck near Georgia Tech")
t1, t2, t3 = st.columns(3)
deep = t1.toggle("Read competitor reviews in depth", value=True, help="Tavily search + extract on review pages (+~15 s)")
prices_on = t2.toggle("Price check on competitors", value=True, help="Menu prices for common items")
monitor_on = t3.toggle("What changed nearby", value=True, help="Tavily monitor: openings/closings, past 30 days")
go = st.button("Scout this spot →", type="primary")

if go and question.strip():
    with st.status("Scouting…", expanded=True) as status:
        t0 = time.time()
        try:
            report = build_vendor_report(question.strip(), deep=deep, prices=prices_on, monitor=monitor_on,
                                         progress=lambda m: st.write(f"`{time.time() - t0:4.0f}s` {m}"))
        except Exception as exc:
            status.update(label="Something went wrong", state="error")
            st.error(f"{type(exc).__name__}: {exc}")
            st.stop()
        status.update(label=f"Done in {time.time() - t0:.0f}s · {len(report.sources)} sources",
                      state="complete", expanded=False)
    st.session_state.report = report.model_dump()

r = st.session_state.get("report")
if not r:
    st.info("Pick an example or describe your idea, then press **Scout this spot**.")
    st.stop()

# ---------- Verdict ----------
v = r["verdict"]
emoji, color = VERDICT[v["rating"]]
geo = r["geo"]
station = r.get("nearest_station")
where = f"{geo.get('neighborhood') or r['query']['place']}" + (f" · NPU-{geo['npu']}" if geo.get("npu") else "")
st.markdown(f"""<div class="verdict" style="background:{color}">
<div class="small" style="color:#f3f4f6">{r['query']['business_type'].title()} · {where}</div>
<h2>{emoji} {v['rating'].title()}: {v['headline']}</h2>{v['summary']}</div>""", unsafe_allow_html=True)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Nearest MARTA", station["name"] if station else "n/a",
          f"{station['walk_min']} min walk" if station else None, delta_color="off")
rated = [c for c in r["competitors"] if c.get("rating")]
m2.metric("Competitors found", len(r["competitors"]),
          f"avg {sum(c['rating'] for c in rated) / len(rated):.1f}★" if rated else None, delta_color="off")
m3.metric("Customer quotes read", sum(len(c.get("review_quotes", [])) for c in r["competitors"]))
m4.metric("Sources", len(r["sources"]))

# ---------- Factors + map ----------
left, right = st.columns([3, 2], gap="large")

with left:
    st.subheader("Site factors")
    factors = r["factors"]
    for row in range(0, len(factors), 2):
        c1, c2 = st.columns(2)
        for col, f in zip((c1, c2), factors[row:row + 2]):
            e, word = SIGNAL[f["signal"]]
            links = " ".join(f"[↗]({s['url']})" for s in f["sources"][:3])
            col.markdown(f"""<div class="card"><h4>{e} {f['label']}</h4>{f['finding']}
<div class="small">{word}</div></div>""", unsafe_allow_html=True)
            if links:
                col.caption(f"Sources: {links}")

with right:
    st.subheader("Map")
    if geo.get("lat") is not None:
        fmap = folium.Map(location=[geo["lat"], geo["lon"]], zoom_start=15, tiles=None)
        folium.TileLayer(tiles="https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",
                         attr="&copy; OpenStreetMap contributors &copy; CARTO", subdomains="abcd",
                         max_zoom=19, name="CARTO light").add_to(fmap)
        for p in r["places"]:
            color_, icon = PIN.get(p["kind"], PIN["other"])
            tip = p["name"] + (f" · {p['note']}" if p.get("note") else "")
            folium.Marker([p["lat"], p["lon"]], tooltip=tip,
                          icon=folium.Icon(color=color_, icon=icon)).add_to(fmap)
        folium.Circle([geo["lat"], geo["lon"]], radius=800, color="#ef4444", fill=False, weight=1,
                      tooltip="~0.5 mile").add_to(fmap)
        st_folium(fmap, height=430, use_container_width=True, returned_objects=[])
        st.caption("⭐ your spot · 🍴 competitors · 🛣 MARTA · 🚗 parking · 🏠 housing · 🚩 attractions")
    else:
        st.warning("Couldn't place this address on the map.")

# ---------- Opportunities ----------
st.subheader("💡 What's missing: opportunities from customer reviews")
for o in v["opportunities"]:
    st.markdown(f"- {o}")
if v.get("next_steps"):
    with st.expander("Next steps"):
        for s in v["next_steps"]:
            st.markdown(f"- {s}")

# ---------- Recent changes (Tavily monitor) ----------
rc = r.get("recent_changes")
if rc is not None:  # None = feature switched off -> hide the section
    st.subheader(f"📡 What changed nearby: {r['query']['concept']} openings and closings, past 30 days")
    if rc.get("changes"):
        for c in rc["changes"]:
            link = f" · [source ↗]({c['source_url']})" if c.get("source_url") else ""
            st.markdown(f"- **{c.get('date') or ''}** {c['summary'].replace('$', chr(92) + '$')}{link}")
        st.caption(f"Checked live with Tavily at {rc.get('last_checked', '')}.")
    else:
        st.caption("No relevant openings or closings found in the past month.")

# ---------- Price comparison ----------
pc = r.get("price_comparison")
if pc and pc.get("rows"):
    st.subheader("💵 Price check: what competitors charge")
    table = []
    for row in pc["rows"]:
        cells = {c["item"]: c["price"] for c in row["prices"]}
        line = {"Competitor": row["competitor"]}
        for item in pc["items"]:
            line[item] = f"${cells[item]:.2f}" if cells.get(item) is not None else "–"
        line["Source"] = row["source_type"]
        line["Link"] = row.get("source_url")
        table.append(line)
    st.dataframe(table, hide_index=True, use_container_width=True,
                 column_config={"Link": st.column_config.LinkColumn("Link", display_text="menu ↗")})
    if pc.get("insight"):
        st.info("💡 " + pc["insight"].replace("$", "\\$"))
    st.caption("Prices as printed on menus, menu sites and delivery apps. Delivery-app prices are often higher than in-store.")

# ---------- Competitors ----------
st.subheader("🍴 Competitors and what customers say")
for c in r["competitors"]:
    stars = f"{c['rating']}★" if c.get("rating") else "no rating found"
    count = f" · {c['review_count']} reviews" if c.get("review_count") else ""
    with st.expander(f"**{c['name']}**: {stars}{count}", expanded=bool(c.get("review_quotes"))):
        a, b = st.columns(2)
        a.markdown("**👍 Praised**\n" + ("\n".join(f"- {x}" for x in c["praised"]) or "_nothing found_"))
        b.markdown("**👎 Complaints**\n" + ("\n".join(f"- {x}" for x in c["complaints"]) or "_nothing found_"))
        for q in c.get("review_quotes", []):
            st.markdown(f'<div class="quote">"{q}"</div>', unsafe_allow_html=True)
        refs = [u for u in ([c.get("source_url")] + c.get("review_sources", [])) if u]
        if refs:
            st.caption("From: " + " · ".join(f"[{i + 1}]({u})" for i, u in enumerate(dict.fromkeys(refs))))

with st.expander(f"All {len(r['sources'])} sources"):
    for s in r["sources"]:
        st.markdown(f"- [{s['title']}]({s['url']})")

st.caption("Built with Claude + Tavily (search, extract). Reviews come from publicly readable pages; "
           "Yelp and Google review pages can't be read directly.")
