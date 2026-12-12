"""Site Scout ATL: should I open my business here?

    uv run streamlit run app/vendor_app.py
"""
import html
import os
import sys
import time
from pathlib import Path

import folium
import streamlit as st
from folium.plugins import Fullscreen
import streamlit.components.v1 as components

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homebase.vendor import build_vendor_report  # noqa: E402

st.set_page_config(page_title="Plot & Plate", layout="wide")
e = html.escape

EXAMPLES = {
    "Tacos in West End": "I'm thinking of opening a taco place near 680 Lee St SW in West End. Is it a good spot?",
    "Coffee on Ponce": "I want to open a specialty coffee shop near 675 Ponce de Leon Ave NE. Is this a good location?",
}

# ------------------------------------------------------------------ theme
dark = bool(getattr(st.context, "theme", None) and st.context.theme.type == "dark")
T = {
    "accent": "#8b9dff" if dark else "#4f5bd5",
    "accent2": "#3fd0c9" if dark else "#0fa3a3",
    "glass": "rgba(22, 24, 34, .55)" if dark else "rgba(255, 255, 255, .62)",
    "glass_strong": "rgba(28, 30, 42, .75)" if dark else "rgba(255, 255, 255, .82)",
    "line": "rgba(255, 255, 255, .10)" if dark else "rgba(20, 24, 40, .09)",
    "muted": "rgba(230, 232, 240, .62)" if dark else "rgba(30, 34, 50, .58)",
    "bg": "#0b0d14" if dark else "#f4f5fb",
    "blob1": "rgba(99, 102, 241, .28)" if dark else "rgba(99, 102, 241, .20)",
    "blob2": "rgba(20, 184, 166, .22)" if dark else "rgba(20, 184, 166, .16)",
    "blob3": "rgba(236, 72, 153, .14)" if dark else "rgba(244, 114, 182, .12)",
    "shadow": "0 8px 32px rgba(0,0,0,.35)" if dark else "0 8px 32px rgba(40, 50, 90, .10)",
}
SIG = {"good": ("#22c55e", "Good"), "ok": ("#eab308", "OK"), "concern": ("#ef4444", "Concern"),
       "unknown": ("#94a3b8", "Unknown")}
VERDICT = {"promising": "#22c55e", "mixed": "#eab308", "risky": "#ef4444"}
KIND = {  # map layer: (label, color, shown by default)
    "competitor": ("Competitors", "#f97316", True), "transit": ("Transit", "#3b82f6", True),
    "parking": ("Parking", "#8b5cf6", False), "housing": ("New housing", "#14b8a6", False),
    "attraction": ("Attractions", "#ec4899", False), "risk": ("Risks", "#ef4444", True),
    "other": ("Other", "#94a3b8", False),
}
BASEMAP = ("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_{s}_Gray_{p}/MapServer/tile/{{z}}/{{y}}/{{x}}")
SHADE = "Dark" if dark else "Light"

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, .stApp, .stMarkdown, button, input, textarea {{ font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'SF Pro Text', 'Helvetica Neue', 'Inter', system-ui, sans-serif !important; -webkit-font-smoothing: antialiased; }}
.stApp {{ background: {T['bg']}; }}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ max-width: 1560px; padding: 2.2rem 2.5rem 3rem; position: relative; z-index: 1; }}

/* ---------- animated background: drifting blobs + grid lines that move with scroll ---------- */
.bg {{ position: fixed; inset: 0; z-index: 0; pointer-events: none; overflow: hidden; }}
.blob {{ position: absolute; border-radius: 50%; filter: blur(70px); animation: drift 22s ease-in-out infinite alternate; }}
.b1 {{ width: 520px; height: 520px; background: {T['blob1']}; top: -120px; left: -80px; }}
.b2 {{ width: 460px; height: 460px; background: {T['blob2']}; top: 30%; right: -120px; animation-duration: 28s; }}
.b3 {{ width: 380px; height: 380px; background: {T['blob3']}; bottom: -140px; left: 30%; animation-duration: 34s; }}
@keyframes drift {{ 0% {{ transform: translate(0,0) scale(1); }} 50% {{ transform: translate(60px,40px) scale(1.08); }}
                    100% {{ transform: translate(-40px,80px) scale(.95); }} }}
.grid {{ position: absolute; inset: -50% 0 0 0; height: 200%;
         background-image: linear-gradient({T['line']} 1px, transparent 1px), linear-gradient(90deg, {T['line']} 1px, transparent 1px);
         background-size: 64px 64px;
         mask-image: radial-gradient(ellipse at 50% 20%, black 30%, transparent 75%);
         animation: gridmove linear both; animation-timeline: scroll(root); }}
@keyframes gridmove {{ from {{ transform: translateY(0); }} to {{ transform: translateY(-25%); }} }}
.lines {{ position: absolute; inset: 0; animation: linesmove linear both; animation-timeline: scroll(root); }}
@keyframes linesmove {{ from {{ transform: translateY(0) rotate(0deg); }} to {{ transform: translateY(-180px) rotate(4deg); }} }}
.lines path {{ stroke-dasharray: 8 10; animation: dash 30s linear infinite; }}
@keyframes dash {{ to {{ stroke-dashoffset: -600; }} }}

/* ---------- glass surfaces ---------- */
.glass, [data-testid="stExpander"] details, div[data-baseweb="tab-list"], [data-testid="stStatusWidget"],
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"] > .stElementContainer .glass-anchor) {{
  background: {T['glass']}; backdrop-filter: blur(18px) saturate(140%); -webkit-backdrop-filter: blur(18px) saturate(140%);
  border: 1px solid {T['line']}; border-radius: 18px; box-shadow: {T['shadow']}; }}
.glass {{ padding: 18px 22px; }}
[data-testid="stExpander"] details {{ border-radius: 16px !important; }}

/* search bar + inputs */
div[data-baseweb="input"], div[data-baseweb="textarea"] {{
  background: {T['glass_strong']} !important; backdrop-filter: blur(16px); border: 1px solid {T['line']} !important;
  border-radius: 16px !important; box-shadow: {T['shadow']}; transition: box-shadow .2s, border-color .2s; }}
div[data-baseweb="input"]:focus-within {{ border-color: {T['accent']} !important; box-shadow: 0 0 0 4px {T['accent']}33, {T['shadow']}; }}
div[data-baseweb="input"] input {{ font-size: 16px !important; padding: 14px 16px !important; background: transparent !important; }}

/* buttons */
.stButton button, .stFormSubmitButton button, [data-testid="stPills"] button, .stLinkButton a {{
  border-radius: 14px !important; border: 1px solid {T['line']} !important; background: {T['glass_strong']} !important;
  backdrop-filter: blur(12px); transition: transform .15s ease, box-shadow .2s ease; }}
.stButton button:hover, .stFormSubmitButton button:hover, [data-testid="stPills"] button:hover {{ transform: translateY(-1px); box-shadow: {T['shadow']}; }}
button[kind="primary"], button[kind="primaryFormSubmit"], [data-testid="stBaseButton-primaryFormSubmit"] {{
  background: linear-gradient(135deg, {T['accent']}, {T['accent2']}) !important; color: #fff !important; border: 0 !important;
  font-weight: 600 !important; height: 52px; }}
[data-testid="stPills"] button[aria-checked="true"], [data-testid="stPills"] button[kind="pillsActive"] {{
  border-color: {T['accent']} !important; color: {T['accent']} !important; }}

/* tabs */
div[data-baseweb="tab-list"] {{ padding: 6px; gap: 4px; border-radius: 16px; width: fit-content; }}
button[data-baseweb="tab"] {{ border-radius: 12px !important; padding: 8px 16px !important; background: transparent; }}
button[data-baseweb="tab"][aria-selected="true"] {{ background: {T['accent']}22 !important; color: {T['accent']} !important; }}
div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] {{ display: none; }}

/* typography + components */
.eyebrow {{ font-size: 12px; letter-spacing: .16em; text-transform: uppercase; font-weight: 700;
            background: linear-gradient(90deg, {T['accent']}, {T['accent2']}); -webkit-background-clip: text; color: transparent; }}
.hero {{ font-size: clamp(32px, 4.4vw, 52px); font-weight: 800; line-height: 1.04; letter-spacing: -.03em; margin: 8px 0 10px; }}
.hero span {{ background: linear-gradient(90deg, {T['accent']}, {T['accent2']}); -webkit-background-clip: text; color: transparent; }}
.sub {{ color: {T['muted']}; font-size: 17px; max-width: 720px; margin-bottom: 18px; }}
.muted {{ color: {T['muted']}; font-size: 13px; }}
.verdict {{ position: relative; overflow: hidden; }}
.verdict::before {{ content: ''; position: absolute; inset: 0 auto 0 0; width: 5px; background: var(--vc); }}
.vtag {{ display: inline-flex; align-items: center; gap: 8px; font-weight: 700; font-size: 12px; letter-spacing: .1em;
         text-transform: uppercase; color: var(--vc); background: color-mix(in srgb, var(--vc) 16%, transparent);
         padding: 4px 10px; border-radius: 999px; }}
.vh {{ font-size: 26px; font-weight: 750; letter-spacing: -.02em; margin: 10px 0 6px; }}
.stats {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin: 14px 0 6px; }}
.stat .v {{ font-size: 24px; font-weight: 750; letter-spacing: -.02em; }}
.stat .k {{ font-size: 12px; color: {T['muted']}; text-transform: uppercase; letter-spacing: .08em; }}
.factor {{ height: 100%; }}
.factor .top {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }}
.factor .t {{ font-weight: 650; font-size: 16px; }}
.pill {{ font-size: 11px; font-weight: 700; padding: 3px 9px; border-radius: 999px; color: var(--c);
         background: color-mix(in srgb, var(--c) 16%, transparent); }}
.dot {{ width: 8px; height: 8px; border-radius: 50%; background: var(--c); display: inline-block; box-shadow: 0 0 0 4px color-mix(in srgb, var(--c) 22%, transparent); }}
.src a, a.src {{ color: {T['accent']} !important; text-decoration: none; font-size: 12.5px; margin-right: 10px; }}
.quote {{ border-left: 3px solid {T['accent']}; padding: 4px 0 4px 12px; margin: 8px 0; font-style: italic; opacity: .92; }}
.legend {{ display: flex; flex-wrap: wrap; gap: 14px; font-size: 12.5px; color: {T['muted']}; margin-top: 8px; }}
.legend i {{ display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px; }}
.opp {{ display: flex; gap: 12px; align-items: flex-start; padding: 10px 0; border-bottom: 1px solid {T['line']}; }}
.opp:last-child {{ border-bottom: 0; }}
.opp b {{ color: {T['accent']}; font-size: 13px; min-width: 22px; }}
.fade {{ animation: fadeup .5s ease both; }}
@keyframes fadeup {{ from {{ opacity: 0; transform: translateY(10px); }} to {{ opacity: 1; transform: none; }} }}
iframe {{ border-radius: 18px; }}
@media (max-width: 800px) {{ .stats {{ grid-template-columns: repeat(2, 1fr); }} }}
</style>
<div class="bg">
  <div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div>
  <div class="grid"></div>
  <svg class="lines" width="100%" height="140%" viewBox="0 0 1200 1400" preserveAspectRatio="none" fill="none">
    <path d="M-50 220 C 300 120, 600 380, 1250 200" stroke="{T['accent']}" stroke-opacity=".35" stroke-width="1.2"/>
    <path d="M-50 620 C 400 520, 700 820, 1250 600" stroke="{T['accent2']}" stroke-opacity=".30" stroke-width="1.2"/>
    <path d="M-50 1040 C 350 940, 800 1200, 1250 980" stroke="{T['accent']}" stroke-opacity=".22" stroke-width="1"/>
  </svg>
</div>
""", unsafe_allow_html=True)

# ------------------------------------------------------------------ layout additions (investor view)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from transit import nearby_transit, summarize  # noqa: E402

st.markdown(f"""<style>
.blob {{ opacity: .75; }} .grid {{ opacity: .55; }}
.topbar {{ display:flex; justify-content:space-between; align-items:center; margin-bottom: 26px; }}
.brand {{ font-weight: 800; font-size: 18px; letter-spacing: -.02em; }}
.brand b {{ background: linear-gradient(90deg, {T['accent']}, {T['accent2']}); -webkit-background-clip: text; color: transparent; }}
.chip {{ font-size: 12px; color: {T['muted']}; border: 1px solid {T['line']}; border-radius: 999px; padding: 5px 12px;
         background: {T['glass']}; backdrop-filter: blur(10px); }}
.sec {{ font-size: 13px; font-weight: 700; letter-spacing: .14em; text-transform: uppercase; color: {T['muted']};
        margin: 34px 0 12px; display:flex; align-items:center; gap:12px; }}
.sec::after {{ content:''; flex:1; height:1px; background: {T['line']}; }}
.tr {{ display:flex; justify-content:space-between; align-items:center; padding: 11px 0; border-bottom: 1px solid {T['line']}; }}
.tr:last-child {{ border-bottom: 0; }}
.tr .m {{ font-size: 11px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--c); }}
.tr .n {{ font-weight: 600; font-size: 15px; }}
.tr .w {{ font-weight: 750; font-size: 20px; letter-spacing: -.02em; text-align:right; }}
.tr .w small {{ display:block; font-size: 11px; font-weight: 500; color: {T['muted']}; letter-spacing: 0; }}
.comp {{ height: 100%; }}
.comp .h {{ display:flex; justify-content:space-between; align-items:baseline; gap: 10px; }}
.comp .nm {{ font-weight: 700; font-size: 16.5px; }}
.comp .rt {{ font-weight: 750; font-size: 18px; white-space: nowrap; }}
.comp .rt small {{ font-size: 11.5px; font-weight: 500; color: {T['muted']}; }}
.comp ul {{ margin: 6px 0 0 0; padding-left: 18px; font-size: 13.5px; line-height: 1.55; }}
.lbl {{ font-size: 11px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; margin-top: 10px; }}
.noreviews {{ opacity: .62; }}
div[data-baseweb="input"] > div, div[data-baseweb="input"] input, div[data-baseweb="base-input"], div[data-baseweb="base-input"] input {{ background: transparent !important; background-color: transparent !important; color: inherit !important; }}
div[data-baseweb="input"] {{ background: {T['glass_strong']} !important; }}
div[data-testid="stPopover"] button {{ justify-content: flex-start !important; text-align: left; min-height: 52px; border-radius: 14px !important;
  background: {T['glass']} !important; backdrop-filter: blur(14px); border: 1px solid {T['line']} !important; }}
div[data-testid="stPopover"] button:hover {{ border-color: {T['accent']} !important; box-shadow: {T['shadow']}; transform: translateY(-1px); }}
div[data-testid="stPopoverBody"] {{ background: {T['glass_strong']} !important; backdrop-filter: blur(20px) saturate(140%);
  border: 1px solid {T['line']} !important; border-radius: 16px !important; min-width: 380px; max-width: 520px; }}
.oppgrid {{ display:grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }}
.oppc {{ border: 1px solid {T['line']}; border-radius: 14px; padding: 12px 14px; background: color-mix(in srgb, {T['accent']} 7%, transparent); }}
.oppc .ot {{ font-weight: 700; font-size: 15px; color: {T['accent']}; }}
.oppc .ol {{ font-size: 13.5px; line-height: 1.45; margin-top: 3px; }}
</style>""", unsafe_allow_html=True)

# ------------------------------------------------------------------ hero + search
st.markdown('<div class="topbar"><div class="brand">' + '<svg width="30" height="30" viewBox="0 0 32 32" style="vertical-align:-8px;margin-right:10px"><defs><linearGradient id="pp" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient></defs><circle cx="16" cy="16" r="14" fill="none" stroke="url(#pp)" stroke-width="2.5"/><circle cx="16" cy="16" r="8.5" fill="none" stroke="url(#pp)" stroke-width="1.5" opacity=".6"/><path d="M16 9.5c-2.6 0-4.5 1.9-4.5 4.4 0 3.2 4.5 8.1 4.5 8.1s4.5-4.9 4.5-8.1c0-2.5-1.9-4.4-4.5-4.4z" fill="url(#pp)"/><circle cx="16" cy="13.9" r="1.6" fill="#fff"/></svg>'.format(a=T['accent'], b=T['accent2']) + 'Plot <b>&amp;</b> Plate</div>'
            '<div class="chip">Claude + Tavily · live, cited web research</div></div>'
            '<div class="hero">Should your restaurant open <span>right here?</span></div>'
            '<div class="sub">For restaurants, cafes, food trucks and bakeries across metro Atlanta. Tell us the food and the spot: '
            'in about a minute you get a cited verdict on nearby food competitors and what their diners complain about, '
            'foot traffic, every transit option, parking and risks.</div>',
            unsafe_allow_html=True)

with st.form("scout", border=False):
    c1, c2 = st.columns([7, 1.4], vertical_alignment="bottom")
    question = c1.text_input("Your idea", key="q", label_visibility="collapsed",
                             placeholder="e.g. An Indian restaurant in Suwanee, or a taco truck near Georgia Tech")
    go = c2.form_submit_button("Scout this spot", type="primary", use_container_width=True)
o1, o2, o3 = st.columns([4, 1.7, 1.9], vertical_alignment="center")
pick = o1.pills("Examples", list(EXAMPLES), selection_mode="single", key="pick", label_visibility="collapsed")
deep = o2.toggle("Read reviews in depth", value=True, help="Slower, but quotes real diners from readable review pages.")
replay = o3.toggle("Instant replay", value=st.query_params.get("replay") == "1",
                   help="Off: every search runs live against the web. On: reuse results saved from earlier runs (backup for bad Wi-Fi).")
os.environ["HOMEBASE_NO_CACHE"] = "0" if replay else "1"

if "demo" in st.query_params and "report" not in st.session_state:  # ?demo=<example name or question>
    _d = st.query_params["demo"]
    pick = _d if _d in EXAMPLES else None
    if not pick:
        question, go = _d, True
run_q = question.strip() if go and question.strip() else (
    EXAMPLES[pick] if pick and pick != st.session_state.get("last_pick") else None)
if pick:
    st.session_state.last_pick = pick
if run_q:
    with st.status("Scouting the spot…", expanded=True) as status:
        t0 = time.time()
        try:
            report = build_vendor_report(run_q, deep=deep, prices=False, monitor=True,
                                         progress=lambda m: st.write(f"`{time.time() - t0:4.0f}s` {m}"))
            st.session_state.report = report.model_dump()
            status.update(label=f"Done in {time.time() - t0:.0f}s · {len(report.sources)} sources",
                          state="complete", expanded=False)
        except Exception as exc:
            status.update(label="Couldn't scout that spot", state="error")
            st.error(f"{type(exc).__name__}: {exc}. Try a street address, landmark, neighborhood or city in Georgia.")

r = st.session_state.get("report")
if not r:
    st.stop()

v, geo, station = r["verdict"], r["geo"], r.get("nearest_station")
has_geo = geo.get("lat") is not None
approx = None  # set when we could not pin the exact spot and show the surrounding area instead
if not has_geo:
    from homebase.geo.locate import esri_geocode
    hit = None
    try:
        hit = esri_geocode(r["query"]["place"])
    except Exception:
        pass
    pins = [p for p in r["places"] if p["kind"] != "site"]
    if hit:
        geo = {**geo, "lat": hit["lat"], "lon": hit["lon"]}
        approx = f"Showing the {hit.get('type', 'area').lower() if hit.get('type') else 'area'} around {hit['matched']}"
    elif pins:
        geo = {**geo, "lat": sum(p["lat"] for p in pins) / len(pins), "lon": sum(p["lon"] for p in pins) / len(pins)}
        approx = "Exact spot not found; centered on the competitors we found"
    else:
        geo = {**geo, "lat": 33.749, "lon": -84.388}
        approx = "Exact spot not found; showing Atlanta"
    has_geo = True
vc = VERDICT.get(v["rating"], "#94a3b8")
where = f"{geo.get('neighborhood') or r['query']['place']}" + (f" · NPU-{geo['npu']}" if geo.get("npu") else "")

# transit: every mode from OpenStreetMap; MARTA rail list as fallback
stops = nearby_transit(geo["lat"], geo["lon"], 1600) if has_geo else []
tsum = summarize(stops)
if "Rail" not in tsum["nearest"] and station:
    tsum["nearest"]["Rail"] = {"mode": "Rail", "name": station["name"], "routes": "MARTA", "lat": station["lat"],
                               "lon": station["lon"], "miles": station["distance_mi"], "walk_min": station["walk_min"]}
best = min(tsum["nearest"].values(), key=lambda s: s["walk_min"]) if tsum["nearest"] else None

# competitors: ones with real review signal first, no-review ones last
def comp_key(c):
    signal = bool(c.get("rating") or c.get("review_count") or c.get("review_quotes") or c.get("praised") or c.get("complaints"))
    return (not signal, -(c.get("review_count") or 0), -(c.get("rating") or 0))
comps = sorted(r["competitors"], key=comp_key)
rated = [c for c in comps if c.get("rating")]

from extras import google_link, run_all, travel  # noqa: E402
_xkey = (r["query"]["question"], geo["lat"], geo["lon"])
if st.session_state.get("_xkey") != _xkey:
    with st.spinner("Pinning every competitor and checking parking…"):
        st.session_state._x = run_all({**r, "geo": geo})
    st.session_state._xkey = _xkey
X = st.session_state._x
area_name = geo.get("neighborhood") or r["query"]["place"]
PARK_LABEL = {"street": "Street parking", "garage": "Garage / deck", "surface_lot": "Parking lot", "free": "Free parking",
              "monthly_or_business": "Rent spaces for your business", "validation": "Customer validation"}

# ------------------------------------------------------------------ verdict + KPIs
st.markdown('<div class="sec">The verdict</div>', unsafe_allow_html=True)
st.markdown(f'<div class="glass verdict fade" style="--vc:{vc};padding:26px 30px">'
            f'<span class="vtag"><span class="dot" style="--c:{vc}"></span>{e(v["rating"])}</span>'
            f'<span class="muted" style="margin-left:10px">{e(r["query"]["business_type"].title())} · {e(where)}</span>'
            f'<div class="vh" style="font-size:30px">{e(v["headline"])}</div>'
            f'<div style="font-size:16px;line-height:1.65;max-width:980px">{e(v["summary"])}</div></div>',
            unsafe_allow_html=True)
kpis = [("Closest transit", f"{best['walk_min']} min walk" if best else "n/a",
         f"{best['mode']} · {best['name']}" if best else "no stops found nearby"),
        ("Bus stops", str(tsum["bus_10min"]), "within a 10-minute walk"),
        ("Competitors", str(len(comps)), f"avg {sum(c['rating'] for c in rated) / len(rated):.1f} stars" if rated else "no ratings found"),
        ("Sources", str(len(r["sources"])), "every claim cited")]
st.markdown('<div class="stats fade">' + "".join(
    f'<div class="glass stat"><div class="k">{k}</div><div class="v">{e(val)}</div><div class="muted">{e(sub)}</div></div>'
    for k, val, sub in kpis) + "</div>", unsafe_allow_html=True)


def build_map() -> folium.Map:
    m = folium.Map(location=[geo["lat"], geo["lon"]], zoom_start=13 if approx else 15, tiles=None, control_scale=True,
                   scrollWheelZoom=True)
    folium.TileLayer(BASEMAP.format(s=SHADE, p="Base"), attr="Tiles &copy; Esri · &copy; OpenStreetMap",
                     name="Clean map", max_zoom=19, max_native_zoom=16).add_to(m)
    folium.TileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", attr="&copy; OpenStreetMap contributors",
                     name="Detailed streets", max_zoom=19, show=False).add_to(m)
    folium.TileLayer(BASEMAP.format(s=SHADE, p="Reference"), attr="&copy; Esri", name="Street names",
                     overlay=True, show=True, max_zoom=19, max_native_zoom=16).add_to(m)
    folium.Circle([geo["lat"], geo["lon"]], radius=2400 if approx else 805, color=T["accent"], weight=1.5,
                  dash_array="6 8", fill=True, fill_opacity=0.04,
                  tooltip="Search area" if approx else "Half-mile walk").add_to(m)
    if station and not approx:
        folium.PolyLine([[geo["lat"], geo["lon"]], [station["lat"], station["lon"]]], color="#3b82f6", weight=3,
                        dash_array="2 8", tooltip=f"{station['walk_min']} min walk to {station['name']}").add_to(m)
    groups = {}
    for p in r["places"]:
        if p["kind"] in ("site", "housing", "competitor"):
            continue
        label, col, show = KIND.get(p["kind"], KIND["other"])
        if p["kind"] not in groups:
            n = sum(1 for x in r["places"] if x["kind"] == p["kind"])
            groups[p["kind"]] = folium.FeatureGroup(
                name=f'<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:{col};margin-right:6px"></span>{label} ({n})',
                show=show).add_to(m)
        tv = travel(geo["lat"], geo["lon"], p["lat"], p["lon"])
        note = (f'<div style="margin-top:4px;color:#555">{e(p["note"])}</div>' if p.get("note") else "") + \
               f'<div style="margin-top:4px;color:#555">{tv["miles"]} mi · ~{tv["drive_min"]} min drive · ~{tv["walk_min"]} min walk</div>'
        folium.CircleMarker([p["lat"], p["lon"]], radius=8, color="#fff", weight=2, fill=True, fill_color=col,
                            fill_opacity=.95, tooltip=p["name"],
                            popup=folium.Popup(f'<div style="font-family:Inter,system-ui;font-size:13px;max-width:240px">'
                                               f'<b>{e(p["name"])}</b><div style="color:{col};font-size:11px;font-weight:700;'
                                               f'text-transform:uppercase;margin-top:2px">{label}</div>{note}</div>',
                                               max_width=260)).add_to(groups[p["kind"]])
    cg = folium.FeatureGroup(name='<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#f97316;'
                                  f'margin-right:6px"></span>Competitors ({len(X["comp_pins"])} of {len(comps)})', show=True).add_to(m)
    for c in comps:
        loc = X["comp_pins"].get(c["name"])
        if not loc:
            continue
        tv = travel(geo["lat"], geo["lon"], loc["lat"], loc["lon"])
        stars = f'{c["rating"]} stars' + (f' · {c["review_count"]:,} reviews' if c.get("review_count") else "") if c.get("rating") else "No rating found"
        folium.CircleMarker([loc["lat"], loc["lon"]], radius=8, color="#fff", weight=2, fill=True, fill_color="#f97316",
                            fill_opacity=.95, tooltip=c["name"],
                            popup=folium.Popup(f'<div style="font-family:-apple-system,system-ui;font-size:13px;max-width:240px"><b>{e(c["name"])}</b>'
                                               f'<div style="color:#f97316;font-size:11px;font-weight:700;margin-top:2px">COMPETITOR · {e(stars)}</div>'
                                               f'<div style="margin-top:4px;color:#555">{tv["miles"]} mi · ~{tv["drive_min"]} min drive</div>'
                                               f'<a href="{google_link(c["name"], area_name)}" target="_blank">Open in Google Maps</a></div>',
                                               max_width=260)).add_to(cg)
    pk = [o for o in X["parking"] if o.get("lat")]
    if pk:
        pg = folium.FeatureGroup(name='<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#8b5cf6;'
                                      f'margin-right:6px"></span>Parking ({len(pk)})', show=True).add_to(m)
        for o in pk:
            folium.CircleMarker([o["lat"], o["lon"]], radius=7, color="#fff", weight=2, fill=True, fill_color="#8b5cf6",
                                fill_opacity=.95, tooltip=o["name"],
                                popup=folium.Popup(f'<div style="font-family:-apple-system,system-ui;font-size:13px;max-width:240px"><b>{e(o["name"])}</b>'
                                                   f'<div style="color:#8b5cf6;font-size:11px;font-weight:700;margin-top:2px">{e(PARK_LABEL.get(o["type"], "Parking").upper())}</div>'
                                                   f'<div style="margin-top:4px;color:#555">{e(o["detail"])}</div></div>', max_width=260)).add_to(pg)
    folium.CircleMarker([geo["lat"], geo["lon"]], radius=11, color="#fff", weight=3, fill=True,
                        fill_color=T["accent"], fill_opacity=1, tooltip=approx or "Your spot").add_to(m)
    Fullscreen(position="topleft").add_to(m)
    if dark:
        m.get_root().header.add_child(folium.Element("""<style>
          .leaflet-control-layers, .leaflet-bar a, .leaflet-popup-content-wrapper, .leaflet-popup-tip,
          .leaflet-control-attribution, .leaflet-control-scale-line {
            background: rgba(22,24,34,.92) !important; color: #e6e8f0 !important; border-color: rgba(255,255,255,.15) !important; }
          .leaflet-control-attribution a, .leaflet-popup-content a { color: #8b9dff !important; }
          .leaflet-popup-content div { color: #c9ccd6 !important; }
          .leaflet-bar a:hover { background: rgba(40,44,60,.95) !important; }
          .leaflet-control-fullscreen a, .leaflet-control-fullscreen-button { filter: invert(1) hue-rotate(180deg); background-color: #e6e8f0 !important; }
        </style>"""))
    else:
        m.get_root().header.add_child(folium.Element(
            "<style>.leaflet-control-layers{border-radius:12px!important;box-shadow:0 6px 20px rgba(40,50,90,.12)!important}</style>"))
    return m



# ------------------------------------------------------------------ map + getting here
def build_map2() -> folium.Map:
    m = build_map()
    fg = folium.FeatureGroup(name='<span style="display:inline-block;width:9px;height:9px;border-radius:50%;'
                                  f'background:#3b82f6;margin-right:6px"></span>All transit stops ({len(stops)})', show=True)
    for s_ in stops:
        col = {"Rail": "#2563eb", "Streetcar": "#0ea5e9", "Bus": "#60a5fa"}[s_["mode"]]
        folium.CircleMarker([s_["lat"], s_["lon"]], radius=7 if s_["mode"] != "Bus" else 4, color="#fff", weight=1.5,
                            fill=True, fill_color=col, fill_opacity=.95,
                            tooltip=f"{s_['mode']}: {s_['name']} {('· ' + s_['routes']) if s_['routes'] else ''} · {s_['walk_min']} min").add_to(fg)
    fg.add_to(m)
    folium.LayerControl(collapsed=False, position="topright").add_to(m)
    return m


st.markdown('<div class="sec">The location</div>', unsafe_allow_html=True)
mcol, tcol = st.columns([7, 3], gap="large")
with mcol:
    if has_geo:
        if approx:
            st.caption(approx + ". Add a street address for walking distances.")
        components.html(build_map2().get_root().render(), height=560)
        kinds = sorted({p["kind"] for p in r["places"] if p["kind"] not in ("site", "housing", "competitor")} | {"competitor"})
        st.markdown('<div class="legend"><span><i style="background:' + T["accent"] + '"></i>Your spot</span>' +
                    "".join(f'<span><i style="background:{KIND.get(k, KIND["other"])[1]}"></i>{KIND.get(k, KIND["other"])[0]}</span>'
                            for k in kinds) + '<span><i style="background:#3b82f6"></i>Transit stops</span>'
                    '<span>Layers and map style: top right · Fullscreen: top left</span></div>', unsafe_allow_html=True)
    else:
        st.warning("Couldn't place this spot on the map. Try a street address, a landmark or a neighborhood name.")
with tcol:
    rows = []
    for mode, col in [("Rail", "#2563eb"), ("Streetcar", "#0ea5e9"), ("Bus", "#60a5fa")]:
        s_ = tsum["nearest"].get(mode)
        if s_:
            rows.append(f'<div class="tr" style="--c:{col}"><div><div class="m">{mode}</div><div class="n">{e(s_["name"])}</div>'
                        f'<div class="muted">{e(s_["routes"]) if s_["routes"] else ""}</div></div>'
                        f'<div class="w">{s_["walk_min"]} min<small>walk · ~{travel(geo["lat"], geo["lon"], s_["lat"], s_["lon"])["drive_min"]} min drive</small></div></div>')
    if not rows:
        rows.append('<div class="muted">No transit stops found within a mile.</div>')
    st.markdown('<div class="glass fade" style="height:100%"><div class="eyebrow" style="margin-bottom:4px">Getting here</div>'
                + "".join(rows) + f'<div class="muted" style="margin-top:12px">{tsum["bus_10min"]} bus stops within a '
                '10-minute walk. Transit stops from OpenStreetMap.</div></div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ site factors + competitors as chips (click for details)
SIG_MD = {"good": "green", "ok": "orange", "concern": "red", "unknown": "gray"}


def chip_row(items, per_row):
    for row in range(0, len(items), per_row):
        yield st.columns(per_row, gap="small"), items[row:row + per_row]


st.markdown('<div class="sec">Site factors · click any for details</div>', unsafe_allow_html=True)
for cols, chunk in chip_row(r["factors"], 3):
    for col, f in zip(cols, chunk):
        _, word = SIG.get(f["signal"], SIG["unknown"])
        colr = SIG_MD.get(f["signal"], "gray")
        with col.popover(f":{colr}[●]  **{f['label']}**  ·  :{colr}[{word}]", use_container_width=True):
            st.markdown(f"#### {f['label']}")
            st.markdown(f":{colr}-badge[{word}]")
            st.markdown(f["finding"])
            if f.get("details"):
                st.markdown("\n".join(f"- {d}" for d in f["details"]))
            if f.get("sources"):
                st.markdown("**Sources**  \n" + "  \n".join(f"[{s_.get('title') or s_['url']}]({s_['url']})" for s_ in f["sources"][:4]))

st.markdown(f'<div class="sec">Competitors · {len(comps)} · click any for details</div>', unsafe_allow_html=True)
for cols, chunk in chip_row(comps, 3):
    for col, c in zip(cols, chunk):
        has = not comp_key(c)[0]
        rating = f"{c['rating']} stars" if c.get("rating") else "no rating"
        label = f":orange[●]  **{c['name']}**  ·  {rating}" if has else f":gray[○]  {c['name']}  ·  no reviews"
        with col.popover(label, use_container_width=True):
            st.markdown(f"#### {c['name']}")
            meta = [rating] + ([f"{c['review_count']:,} reviews"] if c.get("review_count") else [])
            loc = X["comp_pins"].get(c["name"])
            if loc:
                tv = travel(geo["lat"], geo["lon"], loc["lat"], loc["lon"])
                meta.append(f"{tv['miles']} mi away · ~{tv['drive_min']} min drive")
            else:
                meta.append("not on map")
            st.caption(" · ".join(meta))
            if c.get("praised"):
                st.markdown("**:green[Diners like]**\n" + "\n".join(f"- {x}" for x in c["praised"][:4]))
            if c.get("complaints"):
                st.markdown("**:red[Diners complain about]**\n" + "\n".join(f"- {x}" for x in c["complaints"][:4]))
            for q in c.get("review_quotes", [])[:2]:
                st.markdown(f'> "{q}"')
            if not has:
                st.caption("No public reviews found.")
            st.link_button("Open in Google Maps", google_link(c["name"], area_name), use_container_width=True)
            refs = [u for u in ([c.get("source_url")] + c.get("review_sources", [])) if u]
            if refs:
                st.markdown("  ".join(f"[Source {i + 1}]({u})" for i, u in enumerate(dict.fromkeys(refs))))

# ------------------------------------------------------------------ opportunities + next steps side by side
st.markdown('<div class="sec">The opportunity</div>', unsafe_allow_html=True)
a, b = st.columns(2, gap="medium")
a.markdown('<div class="glass fade" style="height:100%"><div class="eyebrow" style="margin-bottom:12px">What diners want and nobody offers</div>'
           '<div class="oppgrid">' + "".join(f'<div class="oppc"><div class="ot">{e(o["tag"])}</div><div class="ol">{e(o["line"])}</div></div>'
                                             for o in X["opps"]) + '</div></div>', unsafe_allow_html=True)
b.markdown('<div class="glass fade" style="height:100%"><div class="eyebrow" style="margin-bottom:6px">Next steps</div>' +
           "".join(f'<div class="opp"><b>{i + 1:02d}</b><div>{e(s_)}</div></div>' for i, s_ in enumerate(v.get("next_steps", []))) +
           "</div>", unsafe_allow_html=True)

rc = r.get("recent_changes") or {}
from homebase.tavily.client import ATL_NEWS_DOMAINS, ATL_GOV_DOMAINS  # noqa: E402
_ATL_HINTS = tuple(ATL_NEWS_DOMAINS + ATL_GOV_DOMAINS) + ("atlanta", "atl", "georgia", "gwinnett", "fulton", "dekalb", "cobb")
changes = [c for c in (rc.get("changes") or [])  # drop same-named places in other cities (e.g. Boston's West End)
           if any(h in f'{c.get("source_url") or ""} {c.get("summary") or ""}'.lower() for h in _ATL_HINTS)]
st.markdown(f'<div class="sec">What changed nearby · last 30 days</div>', unsafe_allow_html=True)
if changes:
    st.markdown('<div class="glass fade">' + "".join(
        f'<div class="opp"><b style="min-width:96px">{e(c.get("date") or "Recent")}</b><div>{e(c.get("summary", ""))} '
        + (f'<a class="src" href="{e(c["source_url"], quote=True)}" target="_blank">Source</a>' if c.get("source_url") else "")
        + '</div></div>' for c in changes) +
        f'<div class="muted" style="margin-top:10px">Tavily monitor: openings, closings and news for {e(r["query"]["concept"])} '
        f'in {e(area_name)}{" · checked " + e(rc["last_checked"].replace("T", " ")[:16]) if rc.get("last_checked") else ""}</div></div>',
        unsafe_allow_html=True)
else:
    st.markdown('<div class="muted">No relevant openings or closings found nearby in the past 30 days.</div>', unsafe_allow_html=True)

st.markdown(f'<div class="sec">Parking · {len(X["parking"])} options</div>', unsafe_allow_html=True)
if X["parking"]:
    pcols = st.columns(3, gap="medium")
    for i, o in enumerate(X["parking"]):
        src = f'<a class="src" href="{e(o["source_url"], quote=True)}" target="_blank">Source</a>' if o.get("source_url") else ""
        pcols[i % 3].markdown(f'<div class="glass fade" style="margin-bottom:14px"><div class="lbl" style="color:#8b5cf6;margin-top:0">'
                              f'{e(PARK_LABEL.get(o["type"], "Parking"))}</div><div style="font-weight:650;margin:4px 0">{e(o["name"])}</div>'
                              f'<div style="font-size:14px;line-height:1.5">{e(o["detail"])}</div><div style="margin-top:8px">{src}</div></div>',
                              unsafe_allow_html=True)
else:
    st.markdown('<div class="muted">No parking details found in public sources for this spot.</div>', unsafe_allow_html=True)

with st.expander(f"All {len(r['sources'])} sources"):
    for i, s_ in enumerate(r["sources"]):
        st.markdown(f"{i + 1}. [{s_['title']}]({s_['url']})")

st.markdown('<div class="muted" style="margin:34px 0 10px;text-align:center">Built with Claude + Tavily (search, extract) · '
            'Transit and map data © OpenStreetMap · Reviews from publicly readable pages: review-site snippets, food guides, local press.</div>',
            unsafe_allow_html=True)
