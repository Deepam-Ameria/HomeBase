"""Plot & Plate, design B: map-first split view for non-technical restaurant owners.

    uv run streamlit run app/ui_plotplate_b.py
"""
import html
import os
import sys
import time
from pathlib import Path
from urllib.parse import quote_plus

import folium
import streamlit as st
import streamlit.components.v1 as components

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homebase.vendor import build_vendor_report  # noqa: E402

st.set_page_config(page_title="Plot & Plate", layout="wide")
e = html.escape

EXAMPLES = {
    "Tacos in West End": "I'm thinking of opening a taco place near 680 Lee St SW in West End. Is it a good spot?",
    "Coffee on Ponce": "I want to open a specialty coffee shop near 675 Ponce de Leon Ave NE. Is this a good location?",
}

dark = bool(getattr(st.context, "theme", None) and st.context.theme.type == "dark")
ACC = "#ff6b4a" if dark else "#e4572e"          # warm "plate" orange
ACC2 = "#34c38f" if dark else "#1f9d6b"         # "plot" green
GLASS = "rgba(30,30,34,.55)" if dark else "rgba(255,255,255,.6)"
LINE = "rgba(255,255,255,.12)" if dark else "rgba(0,0,0,.08)"
MUTED = "rgba(235,235,245,.6)" if dark else "rgba(60,60,67,.6)"
BG = ("radial-gradient(1200px 600px at 10% -10%, rgba(255,107,74,.18), transparent 60%),"
      "radial-gradient(1000px 600px at 110% 10%, rgba(52,195,143,.16), transparent 60%), #0e0e11") if dark else \
     ("radial-gradient(1200px 600px at 10% -10%, rgba(228,87,46,.12), transparent 60%),"
      "radial-gradient(1000px 600px at 110% 10%, rgba(31,157,107,.12), transparent 60%), #f5f5f7")
VERDICT = {"promising": ("#34c759", "Looks promising"), "mixed": ("#ff9f0a", "Could work, with care"),
           "risky": ("#ff3b30", "Risky spot")}
KIND = {"competitor": ("Competitors", "#ff6b4a"), "transit": ("Transit", "#0a84ff"),
        "parking": ("Parking", "#bf5af2"), "attraction": ("Places people visit", "#ffd60a"),
        "risk": ("Things to watch", "#ff3b30"), "other": ("Other", "#8e8e93")}
TILES = ("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_{s}_Gray_{p}/MapServer/tile/{{z}}/{{y}}/{{x}}")
SHADE = "Dark" if dark else "Light"

LOGO = f"""<svg width="34" height="34" viewBox="0 0 34 34" fill="none" aria-label="Plot & Plate">
<path d="M17 32s11-10.2 11-18A11 11 0 0 0 6 14c0 7.8 11 18 11 18z" fill="{ACC2}"/>
<circle cx="17" cy="14" r="7" fill="#fff"/><circle cx="17" cy="14" r="4.6" fill="none" stroke="{ACC}" stroke-width="1.6"/>
<path d="M15.2 10.6v2.6M17 10.6v2.6M18.8 10.6v2.6M15.2 13.2h3.6M17 13.2v4.4" stroke="{ACC}" stroke-width="1.2" stroke-linecap="round"/></svg>"""

st.markdown(f"""<style>
html, body, .stApp, .stMarkdown, button, input, textarea, [data-baseweb="tab"] {{
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Helvetica Neue", Inter, sans-serif !important; }}
.stApp {{ background: {BG}; background-attachment: fixed; }}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ max-width: none !important; padding: 1.4rem 2rem 2rem 2rem !important; }}
div[data-baseweb="input"] {{ background: {GLASS} !important; backdrop-filter: blur(20px) saturate(160%);
  -webkit-backdrop-filter: blur(20px) saturate(160%); border: 1px solid {LINE} !important; border-radius: 14px !important; }}
div[data-baseweb="input"] input {{ font-size: 17px !important; padding: 14px 16px !important; background: transparent !important; }}
.stButton button, .stFormSubmitButton button, [data-testid="stPills"] button {{
  background: {GLASS} !important; backdrop-filter: blur(20px); border: 1px solid {LINE} !important; border-radius: 12px !important; }}
button[kind="primaryFormSubmit"], [data-testid="stBaseButton-primaryFormSubmit"] {{
  background: {ACC} !important; color: #fff !important; border: 0 !important; height: 50px; font-weight: 600 !important; }}
div[data-baseweb="tab-list"] {{ background: {GLASS}; backdrop-filter: blur(20px); border: 1px solid {LINE};
  border-radius: 12px; padding: 4px; gap: 2px; }}
button[data-baseweb="tab"] {{ border-radius: 9px !important; padding: 6px 14px !important; }}
button[data-baseweb="tab"][aria-selected="true"] {{ background: {ACC}22 !important; color: {ACC} !important; }}
div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] {{ display: none; }}
.top {{ display:flex; align-items:center; gap:10px; margin-bottom: 14px; }}
.top b {{ font-size: 21px; letter-spacing: -.02em; }}
.top span {{ color: {MUTED}; font-size: 14px; margin-left: 6px; }}
.ask {{ font-size: clamp(26px, 3vw, 38px); font-weight: 700; letter-spacing: -.025em; margin: 6px 0 10px; }}
.card {{ background: {GLASS}; backdrop-filter: blur(20px) saturate(160%); -webkit-backdrop-filter: blur(20px) saturate(160%);
  border: 1px solid {LINE}; border-radius: 18px; padding: 18px 20px; margin-bottom: 12px; }}
.badge {{ display:inline-block; font-weight: 700; font-size: 13px; padding: 4px 12px; border-radius: 999px; color: #fff; }}
.big {{ font-size: 22px; font-weight: 700; letter-spacing: -.02em; margin: 10px 0 6px; line-height: 1.25; }}
.chips {{ display:flex; flex-wrap: wrap; gap: 8px; margin-top: 6px; }}
.chip {{ background: {ACC2}1f; color: {ACC2}; font-weight: 600; font-size: 14px; padding: 7px 12px; border-radius: 999px; }}
.row {{ display:flex; justify-content: space-between; align-items: center; gap: 10px; padding: 12px 0; border-bottom: 1px solid {LINE}; }}
.row:last-child {{ border-bottom: 0; }}
.row .n {{ font-weight: 600; font-size: 16px; }}
.row .s {{ color: {MUTED}; font-size: 13.5px; }}
.look {{ white-space: nowrap; font-weight: 600; font-size: 14px; color: {ACC} !important; text-decoration: none;
  border: 1px solid {ACC}55; padding: 6px 12px; border-radius: 10px; }}
.muted {{ color: {MUTED}; font-size: 13.5px; }}
iframe {{ border-radius: 20px; }}
</style>""", unsafe_allow_html=True)

st.markdown(f'<div class="top">{LOGO}<b>Plot &amp; Plate</b><span>Find out if your food business fits the spot</span></div>',
            unsafe_allow_html=True)

with st.form("ask", border=False):
    c1, c2 = st.columns([8, 1.3], vertical_alignment="bottom")
    question = c1.text_input("What and where", key="q", label_visibility="collapsed",
                             placeholder="What food, and where? e.g. Indian restaurant in Suwanee")
    go = c2.form_submit_button("Check this spot", type="primary", use_container_width=True)
o1, o2 = st.columns([6, 2], vertical_alignment="center")
pick = o1.pills("Try one", list(EXAMPLES), selection_mode="single", key="pick", label_visibility="collapsed")
replay = o2.toggle("Use saved results", value=st.query_params.get("replay") == "1")
os.environ["HOMEBASE_NO_CACHE"] = "0" if replay else "1"

if "demo" in st.query_params and "report" not in st.session_state:
    _d = st.query_params["demo"]
    pick = _d if _d in EXAMPLES else None
    if not pick:
        question, go = _d, True
run_q = question.strip() if go and question.strip() else (
    EXAMPLES[pick] if pick and pick != st.session_state.get("last_pick") else None)
if pick:
    st.session_state.last_pick = pick
if run_q:
    with st.status("Checking the spot. This takes about a minute…", expanded=True) as status:
        t0 = time.time()
        try:
            rep = build_vendor_report(run_q, deep=True, progress=lambda m: st.write(m))
            st.session_state.report = rep.model_dump()
            status.update(label=f"Done in {time.time() - t0:.0f} seconds", state="complete", expanded=False)
        except Exception as exc:
            status.update(label="We couldn't check that spot", state="error")
            st.error(f"Try a street address, a landmark or a town name. ({type(exc).__name__})")

r = st.session_state.get("report")
if not r:
    st.markdown('<div class="ask">Thinking of opening a restaurant, cafe or food truck?<br>'
                'Tell us the food and the spot.</div>', unsafe_allow_html=True)
    st.stop()

v, geo, station = r["verdict"], r["geo"], r.get("nearest_station")
place = r["query"]["place"]
places = [p for p in r["places"] if p["kind"] not in ("housing", "site")]
lat, lon = geo.get("lat"), geo.get("lon")
if lat is None and places:
    lat, lon = sum(p["lat"] for p in places) / len(places), sum(p["lon"] for p in places) / len(places)
if lat is None:
    lat, lon = 33.749, -84.388

left, right = st.columns([3, 2], gap="medium")

with left:
    m = folium.Map(location=[lat, lon], zoom_start=15 if geo.get("lat") else 13, tiles=None, control_scale=True)
    folium.TileLayer(TILES.format(s=SHADE, p="Base"), attr="Tiles &copy; Esri", name="Map", max_zoom=19,
                     max_native_zoom=16).add_to(m)
    folium.TileLayer(TILES.format(s=SHADE, p="Reference"), attr="&copy; Esri", name="Street names", overlay=True,
                     max_zoom=19, max_native_zoom=16).add_to(m)
    groups = {}
    for p in places:
        label, col = KIND.get(p["kind"], KIND["other"])
        if p["kind"] not in groups:
            groups[p["kind"]] = folium.FeatureGroup(name=label).add_to(m)
        folium.CircleMarker([p["lat"], p["lon"]], radius=9, color="#fff", weight=2, fill=True, fill_color=col,
                            fill_opacity=.95, tooltip=f"{p['name']} ({label})").add_to(groups[p["kind"]])
    folium.CircleMarker([lat, lon], radius=12, color="#fff", weight=3, fill=True, fill_color=ACC2, fill_opacity=1,
                        tooltip="Your spot").add_to(m)
    folium.LayerControl(collapsed=False, position="topright").add_to(m)
    components.html(m.get_root().render(), height=640)

with right:
    col, word = VERDICT.get(v["rating"], ("#8e8e93", v["rating"].title()))
    chips = "".join(f'<span class="chip">{e(" ".join(o.split()[:4]).rstrip(".,;:"))}</span>' for o in v["opportunities"][:5])
    st.markdown(f'<div class="card"><span class="badge" style="background:{col}">{word}</span>'
                f'<div class="big">{e(v["headline"])}</div>'
                f'<div class="muted">{e(r["query"]["business_type"].title())} · {e(geo.get("neighborhood") or place)}</div></div>',
                unsafe_allow_html=True)
    t1, t2, t3 = st.tabs(["Summary", f"Competitors ({len(r['competitors'])})", "Getting there"])
    with t1:
        st.markdown(f'<div class="card"><div style="font-size:15.5px;line-height:1.6">{e(v["summary"])}</div></div>'
                    f'<div class="card"><b>What diners are missing</b><div class="chips">{chips}</div></div>',
                    unsafe_allow_html=True)
    with t2:
        rows = []
        for c in sorted(r["competitors"], key=lambda c: (not (c.get("rating") or c.get("review_count")), -(c.get("review_count") or 0))):
            url = "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{c['name']} {place}")
            stars = f"{c['rating']} stars" if c.get("rating") else "No rating found"
            cnt = f" · {c['review_count']:,} reviews" if c.get("review_count") else ""
            gripe = f'<div class="s">Diners complain: {e(c["complaints"][0])}</div>' if c.get("complaints") else ""
            rows.append(f'<div class="row"><div><div class="n">{e(c["name"])}</div><div class="s">{stars}{cnt}</div>{gripe}</div>'
                        f'<a class="look" href="{url}" target="_blank">Look it up</a></div>')
        st.markdown(f'<div class="card">{"".join(rows) or "No competitors found."}</div>', unsafe_allow_html=True)
    with t3:
        tr = ""
        if station:
            tr = (f'<div class="row"><div><div class="n">{e(station["name"])}</div><div class="s">Nearest train station</div></div>'
                  f'<div class="n">{station["walk_min"]} min walk</div></div>')
        parking = [p for p in places if p["kind"] == "parking"]
        tr += "".join(f'<div class="row"><div><div class="n">{e(p["name"])}</div><div class="s">Parking</div></div></div>' for p in parking)
        st.markdown(f'<div class="card">{tr or "No transit or parking details found."}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="muted">{len(r["sources"])} sources checked. Everything above links back to where we found it.</div>',
                unsafe_allow_html=True)
