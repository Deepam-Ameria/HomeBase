"""Plot & Plate, design A: calm card list for non-technical restaurant owners.

    uv run streamlit run app/ui_plotplate_a.py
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
ACC = "#0a84ff" if dark else "#0071e3"
GLASS = "rgba(30,30,34,.55)" if dark else "rgba(255,255,255,.65)"
LINE = "rgba(255,255,255,.12)" if dark else "rgba(0,0,0,.08)"
MUTED = "rgba(235,235,245,.6)" if dark else "rgba(60,60,67,.6)"
BG = ("radial-gradient(1200px 600px at 10% -10%, #1c2a4a 0%, transparent 60%), #0d0d10" if dark
      else "radial-gradient(1200px 600px at 10% -10%, #e6f0ff 0%, transparent 60%), #f5f5f7")
VC = {"promising": "#34c759", "mixed": "#ff9f0a", "risky": "#ff3b30"}
VWORD = {"promising": "Looks promising", "mixed": "Could work, with care", "risky": "Risky spot"}
PIN = {"competitor": "#ff9f0a", "transit": "#0a84ff", "parking": "#af52de", "attraction": "#ff2d55",
       "risk": "#ff3b30", "other": "#8e8e93"}
TILES = ("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_{s}_Gray_{p}/MapServer/tile/{{z}}/{{y}}/{{x}}")
SHADE = "Dark" if dark else "Light"
LOGO = f"""<svg width="34" height="34" viewBox="0 0 34 34" fill="none"><circle cx="17" cy="19" r="13" stroke="{ACC}" stroke-width="2.2"/>
<circle cx="17" cy="19" r="8" stroke="{ACC}" stroke-opacity=".45" stroke-width="1.6"/>
<path d="M17 4c-3 0-5.2 2.3-5.2 5.1 0 3.8 5.2 8.9 5.2 8.9s5.2-5.1 5.2-8.9C22.2 6.3 20 4 17 4z" fill="{ACC}"/>
<circle cx="17" cy="9.2" r="1.9" fill="#fff"/></svg>"""

st.markdown(f"""<style>
html, body, .stApp, button, input, textarea, .stMarkdown {{ font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display",
  "SF Pro Text", "Helvetica Neue", Inter, sans-serif !important; -webkit-font-smoothing: antialiased; }}
.stApp {{ background: {BG}; }}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ max-width: 1500px; padding: 2rem 3rem 4rem; }}
.glass, div[data-baseweb="tab-list"] {{ background: {GLASS}; backdrop-filter: blur(20px) saturate(180%);
  -webkit-backdrop-filter: blur(20px) saturate(180%); border: 1px solid {LINE}; border-radius: 20px; }}
div[data-baseweb="input"] {{ background: {GLASS} !important; backdrop-filter: blur(20px); border: 1px solid {LINE} !important;
  border-radius: 16px !important; }}
div[data-baseweb="input"] input {{ font-size: 19px !important; padding: 16px 18px !important; background: transparent !important; }}
.stButton button, .stFormSubmitButton button, [data-testid="stPills"] button {{ border-radius: 999px !important;
  background: {GLASS} !important; backdrop-filter: blur(16px); border: 1px solid {LINE} !important; font-size: 15px !important; }}
button[kind="primaryFormSubmit"], [data-testid="stBaseButton-primaryFormSubmit"] {{ background: {ACC} !important;
  color: #fff !important; border: 0 !important; height: 56px; font-size: 17px !important; font-weight: 600 !important; }}
.brand {{ display:flex; align-items:center; gap:10px; font-size: 22px; font-weight: 700; letter-spacing: -.02em; }}
.brand span {{ color: {ACC}; }}
.h1 {{ font-size: clamp(34px, 4vw, 56px); font-weight: 700; letter-spacing: -.035em; line-height: 1.05; margin: 28px 0 10px; }}
.sub {{ font-size: 20px; color: {MUTED}; max-width: 860px; line-height: 1.45; margin-bottom: 22px; }}
.verdict {{ font-size: clamp(26px, 2.6vw, 38px); font-weight: 700; letter-spacing: -.02em; display:flex; align-items:center; gap:14px; }}
.dot {{ width: 18px; height: 18px; border-radius: 50%; flex: none; }}
.lead {{ font-size: 18px; line-height: 1.55; color: {MUTED}; margin-top: 8px; max-width: 1100px; }}
.col h3 {{ font-size: 15px; font-weight: 600; letter-spacing: .02em; text-transform: uppercase; margin: 0 0 10px; }}
.col ul {{ margin: 0; padding-left: 20px; font-size: 17px; line-height: 1.6; }}
.card .n {{ font-size: 19px; font-weight: 650; }}
.card .r {{ font-size: 15px; color: {MUTED}; margin: 2px 0 10px; }}
.card .s {{ font-size: 15.5px; line-height: 1.55; }}
.card a {{ display:inline-block; margin-top: 12px; color: {ACC} !important; font-weight: 600; text-decoration: none; font-size: 15px; }}
.sec {{ font-size: 26px; font-weight: 700; letter-spacing: -.02em; margin: 40px 0 14px; }}
iframe {{ border-radius: 20px; }}
</style>""", unsafe_allow_html=True)

st.markdown(f'<div class="brand">{LOGO}Plot <span>&amp;</span> Plate</div>'
            '<div class="h1">Thinking of opening a restaurant?<br>Check the spot first.</div>'
            '<div class="sub">Type what you want to open and where. We look at nearby restaurants, what their customers say, '
            'and how easy it is to get there, then tell you in plain words.</div>', unsafe_allow_html=True)

with st.form("ask", border=False):
    a, b = st.columns([6, 1.3], vertical_alignment="bottom")
    q = a.text_input("What and where", label_visibility="collapsed",
                     placeholder="e.g. An Indian restaurant in Suwanee")
    go = b.form_submit_button("Check this spot", type="primary", use_container_width=True)
pick = st.pills("Try an example", list(EXAMPLES), selection_mode="single", key="pick")

replay = st.query_params.get("replay") == "1"
os.environ["HOMEBASE_NO_CACHE"] = "0" if replay else "1"
if "demo" in st.query_params and "report" not in st.session_state:
    d = st.query_params["demo"]
    if d in EXAMPLES:
        pick = d
    else:
        q, go = d, True
run = q.strip() if go and q.strip() else (EXAMPLES[pick] if pick and pick != st.session_state.get("last_pick") else None)
if pick:
    st.session_state.last_pick = pick
if run:
    with st.status("Checking the spot. This takes about a minute…", expanded=True) as status:
        t0 = time.time()
        try:
            st.session_state.report = build_vendor_report(
                run, deep=True, progress=lambda m: st.write(m)).model_dump()
            status.update(label=f"Done in {time.time() - t0:.0f} seconds", state="complete", expanded=False)
        except Exception as ex:
            status.update(label="We couldn't check that spot", state="error")
            st.error(f"Try adding a street address or city. ({type(ex).__name__})")

r = st.session_state.get("report")
if not r:
    st.stop()

v, geo, place = r["verdict"], r["geo"], r["query"]["place"]
c = VC.get(v["rating"], "#8e8e93")
st.markdown(f'<div class="glass" style="padding:28px 32px;margin-top:18px">'
            f'<div class="verdict"><span class="dot" style="background:{c}"></span>{VWORD.get(v["rating"], "")}: {e(v["headline"])}</div>'
            f'<div class="lead">{e(v["summary"])}</div></div>', unsafe_allow_html=True)

good = [f["finding"] for f in r["factors"] if f["signal"] == "good"]
watch = [f["finding"] for f in r["factors"] if f["signal"] in ("concern", "ok")]
opps = v.get("opportunities", [])
cols = st.columns(3, gap="medium")
for col, title, color, items in [(cols[0], "Good", "#34c759", good), (cols[1], "Watch out", "#ff9f0a", watch),
                                  (cols[2], "Opportunity", ACC, opps)]:
    lis = "".join(f"<li>{e(x)}</li>" for x in items[:4]) or "<li>Nothing stood out.</li>"
    col.markdown(f'<div class="glass col" style="padding:22px 24px;margin-top:16px;height:100%">'
                 f'<h3 style="color:{color}">{title}</h3><ul>{lis}</ul></div>', unsafe_allow_html=True)

st.markdown('<div class="sec">On the map</div>', unsafe_allow_html=True)
if geo.get("lat") is not None:
    m = folium.Map(location=[geo["lat"], geo["lon"]], zoom_start=15, tiles=None, control_scale=True)
    folium.TileLayer(TILES.format(s=SHADE, p="Base"), attr="Tiles &copy; Esri", name="Map", max_zoom=19,
                     max_native_zoom=16).add_to(m)
    folium.TileLayer(TILES.format(s=SHADE, p="Reference"), attr="&copy; Esri", name="Street names", overlay=True,
                     max_zoom=19, max_native_zoom=16).add_to(m)
    folium.Circle([geo["lat"], geo["lon"]], radius=805, color=ACC, weight=1.5, fill=True, fill_opacity=.05,
                  tooltip="About a 10-minute walk").add_to(m)
    for p in r["places"]:
        if p["kind"] in ("site", "housing"):
            continue
        folium.CircleMarker([p["lat"], p["lon"]], radius=9, color="#fff", weight=2, fill=True,
                            fill_color=PIN.get(p["kind"], PIN["other"]), fill_opacity=1,
                            tooltip=f'{p["name"]} ({p["kind"]})').add_to(m)
    folium.CircleMarker([geo["lat"], geo["lon"]], radius=12, color="#fff", weight=3, fill=True, fill_color=ACC,
                        fill_opacity=1, tooltip="Your spot").add_to(m)
    components.html(m.get_root().render(), height=520)
    st.markdown(f'<div style="color:{MUTED};font-size:15px">Blue: your spot · Orange: other restaurants · '
                'Light blue: transit · Purple: parking · Red: risks</div>', unsafe_allow_html=True)
else:
    st.info("We couldn't find that exact spot on the map. Try adding a street address.")

st.markdown(f'<div class="sec">Restaurants nearby ({len(r["competitors"])})</div>', unsafe_allow_html=True)
comps = sorted(r["competitors"], key=lambda x: (not (x.get("rating") or x.get("review_count")), -(x.get("review_count") or 0)))
for row in range(0, len(comps), 3):
    cols = st.columns(3, gap="medium")
    for col, x in zip(cols, comps[row:row + 3]):
        stars = f'{x["rating"]} stars' if x.get("rating") else "No rating found"
        cnt = f' · {x["review_count"]:,} reviews' if x.get("review_count") else ""
        like = x["praised"][0] if x.get("praised") else None
        gripe = x["complaints"][0] if x.get("complaints") else None
        said = "".join([f"<div>People like: {e(like)}</div>" if like else "",
                        f"<div>People complain: {e(gripe)}</div>" if gripe else ""]) or "<div>No reviews found.</div>"
        url = "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f'{x["name"]} {place}')
        col.markdown(f'<div class="glass card" style="padding:22px 24px;height:100%"><div class="n">{e(x["name"])}</div>'
                     f'<div class="r">{stars}{cnt}</div><div class="s">{said}</div>'
                     f'<a href="{e(url, quote=True)}" target="_blank">Look it up &rarr;</a></div>', unsafe_allow_html=True)
    st.write("")

st.markdown(f'<div style="color:{MUTED};font-size:14px;text-align:center;margin-top:30px">Plot &amp; Plate · '
            'Built with Claude and Tavily. Reviews come from publicly readable pages.</div>', unsafe_allow_html=True)
