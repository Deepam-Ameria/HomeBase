"""HomeBase frontend: ask about any Atlanta address, get a cited civic briefing.

Run:  uv run streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import html
import json
import sys
from datetime import date
from pathlib import Path

import folium
import streamlit as st
from streamlit_folium import st_folium

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from enrich import ATL311, enrich, neighborhood_shapes  # noqa: E402

st.set_page_config(page_title="HomeBase · Atlanta", layout="wide")
e = html.escape

DEMOS = {  # label -> pre-run briefing file (instant, offline-safe)
    "West End · retired homeowner, rising taxes": "demo_stay_west_end_owner.json",
    "Adair Park · renter with two kids": "demo_stay_adair_park_renter.json",
    "Vine City · senior, house needs repairs": "demo_stay_vine_city_senior.json",
}

# ------------------------------------------------------------------ theme
dark = (getattr(st.context, "theme", None) and st.context.theme.type == "dark") or False
ACCENT = "#7aa7ff" if dark else "#1f4e79"
# Basemaps that need no API key (CARTO now returns an "API key required" placeholder tile).
ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_{shade}_Gray_{part}/MapServer/tile/{{z}}/{{y}}/{{x}}"
ESRI_ATTR = "Tiles &copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors"
SHADE = "Dark" if dark else "Light"
OSM_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
OSM_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
# One palette used by CSS, map layers and badges. Mid-tones read on both light and dark backgrounds.
C = {"decided": "#8a8f98", "funded": "#2e9e6a", "upcoming": "#e0533d", "planned": "#4f86e8",
     "in_progress": "#d98a1c", "not_planned": "#e0533d",
     "healthcare": "#2e9e6a", "schools": "#9b6bd6", "groceries": "#d98a1c", "transit": "#4f86e8",
     "briefing": "#8a8f98", "home": "#f4f4f4" if dark else "#1c1c1c"}

st.markdown(f"""
<style>
  .block-container {{ max-width: 1180px; padding-top: 1.6rem; }}
  :root {{ --hb-accent: {ACCENT}; --hb-line: rgba(128,128,128,.22); --hb-soft: rgba(128,128,128,.07);
           --hb-muted: rgba(128,128,128,1); }}
  .hb-brand {{ font-size:12px; letter-spacing:.14em; text-transform:uppercase; color:var(--hb-accent); font-weight:700; }}
  .hb-h1 {{ font-family: Georgia, 'Times New Roman', serif; font-size:36px; line-height:1.12; margin:6px 0 4px; }}
  .hb-sub {{ color:var(--hb-muted); font-size:16px; margin-bottom:14px; max-width:760px; }}
  .hb-card {{ border:1px solid var(--hb-line); background:var(--hb-soft); border-radius:14px; padding:18px 22px; }}
  .hb-lede {{ font-family: Georgia, serif; font-size:19px; line-height:1.55; margin:0; }}
  .hb-lede mark {{ background: rgba(255, 196, 0, .28); color: inherit; padding: 0 2px; border-radius:3px; }}
  .hb-facts {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:14px; }}
  .hb-fact {{ border:1px solid var(--hb-line); border-radius:999px; padding:4px 12px; font-size:13px; }}
  .hb-fact b {{ font-weight:600; }}
  .hb-label {{ font-size:11px; letter-spacing:.08em; text-transform:uppercase; color:var(--hb-muted); }}
  .hb-src {{ font-size:12.5px; color:var(--hb-accent) !important; text-decoration:none; }}
  .hb-src:hover {{ text-decoration:underline; }}
  .hb-badge {{ display:inline-block; font-size:11px; font-weight:700; letter-spacing:.04em; text-transform:uppercase;
               padding:2px 8px; border-radius:5px; margin-right:8px; vertical-align:2px; }}
  .hb-dot {{ display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:6px; vertical-align:0; }}
  .hb-tl {{ border-left:2px solid var(--hb-line); margin-left:6px; padding-left:22px; }}
  .hb-ev {{ position:relative; padding-bottom:18px; }}
  .hb-ev .pin {{ position:absolute; left:-29px; top:4px; width:12px; height:12px; border-radius:50%; }}
  .hb-ev .t {{ font-family: Georgia, serif; font-size:17px; font-weight:700; margin:2px 0; }}
  .hb-ev .s {{ font-size:14.5px; line-height:1.5; }}
  .hb-onmap {{ font-size:11px; color:var(--hb-muted); border:1px solid var(--hb-line); border-radius:4px; padding:0 6px; margin-left:6px; }}
  .hb-g {{ font-family: Georgia, serif; font-size:18px; font-weight:700; margin:2px 0 4px; }}
  .hb-gd {{ font-size:14.5px; line-height:1.5; opacity:.9; }}
  .hb-flow {{ display:grid; grid-template-columns:110px 1fr; gap:6px 14px; margin-top:10px; font-size:14px; line-height:1.45; }}
  .hb-weak {{ font-size:11px; color:var(--hb-muted); border:1px dashed var(--hb-line); border-radius:4px; padding:0 6px; margin-left:6px; }}
  .hb-row {{ padding:10px 0; border-bottom:1px solid var(--hb-line); font-size:14.5px; }}
  .hb-row:last-child {{ border-bottom:0; }}
  .hb-new {{ font-size:10.5px; font-weight:700; color:#fff; background:{C['upcoming']}; padding:1px 6px; border-radius:4px; margin-right:8px; }}
  div[data-testid="stPopoverBody"] {{ min-width: 420px; }}
</style>
""", unsafe_allow_html=True)


def badge(text: str, color: str) -> str:
    return f'<span class="hb-badge" style="color:{color};background:{color}26">{e(text)}</span>'


def link(url, label="source") -> str:
    if not url or not str(url).startswith(("http://", "https://")):
        return ""
    return f'<a class="hb-src" href="{e(url, quote=True)}" target="_blank">{e(label)}</a>'


def fmt_date(s) -> str:
    if not s or s == "TBD":
        return "Date TBD"
    try:
        d = date.fromisoformat(str(s)[:10])
        return d.strftime("%b %Y") if d.day == 1 else d.strftime("%b %-d, %Y" if sys.platform != "win32" else "%b %#d, %Y")
    except ValueError:
        return str(s)


STATUS = {"decided": "Decided", "funded": "Funded", "upcoming": "Upcoming", "planned": "Planned"}
CITY_STATUS = {"in_progress": "In progress", "funded": "Funded", "not_planned": "Not planned"}


# ------------------------------------------------------------------ data
def run_briefing(question: str) -> dict:
    from homebase.briefing import build_briefing
    with st.status("Understanding your question…", expanded=False) as status:
        b = build_briefing(question, progress=lambda m: status.update(label=m)).model_dump()
        status.update(label="Mapping events and finding officials to contact…")
        b["_enrich"] = enrich(b)
        status.update(label="Briefing ready", state="complete")
    return b


def load_demo(file: str) -> dict:
    b = json.loads((ROOT / "data" / file).read_text(encoding="utf-8"))
    if not b.get("_enrich"):
        with st.spinner("Loading map layers and contacts…"):
            b["_enrich"] = enrich(b)
    return b


# ------------------------------------------------------------------ header + ask
st.markdown('<div class="hb-brand">HomeBase · City Hall Decoded · Atlanta</div>'
            '<div class="hb-h1">Your neighborhood is changing. Here\'s how to stay in it.</div>'
            '<div class="hb-sub">For long-time Atlanta residents facing new development, rising property taxes and rents. '
            'HomeBase reads council and zoning decisions, city programs and local news, shows what is changing around '
            'your home, which protections you may qualify for, and exactly who to call. Every line is cited.</div>',
            unsafe_allow_html=True)

with st.form("ask", border=False):
    c1, c2 = st.columns([6, 1], vertical_alignment="bottom")
    question = c1.text_input("Question", placeholder="e.g. I've rented near 1015 Ralph David Abernathy Blvd for 12 years. "
                             "Is my building at risk, and what protects me?", label_visibility="collapsed")
    asked = c2.form_submit_button("Ask", type="primary", use_container_width=True)
demo = st.pills("Or try a pre-run example", list(DEMOS), selection_mode="single", key="demo_pick")

if asked and question.strip():
    try:
        st.session_state.briefing = run_briefing(question.strip())
        st.session_state.last_demo = None
    except Exception as ex:
        st.error(f"Couldn't build a briefing for that question ({type(ex).__name__}: {ex}). "
                 "Try naming an Atlanta street address or neighborhood.")
elif demo and demo != st.session_state.get("last_demo"):
    st.session_state.briefing = load_demo(DEMOS[demo])
    st.session_state.last_demo = demo

b = st.session_state.get("briefing")
if not b:
    st.stop()

geo, voice, extra = b.get("geo") or {}, b.get("voice") or {}, b.get("_enrich") or {}
locs = extra.get("timeline_locations") or []
events = b.get("timeline", [])
cm = voice.get("council_member") or {}

# ------------------------------------------------------------------ summary
sv = b.get("short_version") or {}
text = e(sv.get("text", ""))
for h in sv.get("highlights", []):
    text = text.replace(e(h), f"<mark>{e(h)}</mark>", 1)
facts = [("Neighborhood", geo.get("neighborhood")), ("NPU", geo.get("npu")),
         ("Council", f"{cm.get('district') or ''} {('· ' + cm['name']) if cm.get('name') else ''}".strip()),
         ("Sources", str(sv.get("source_count") or len(b.get("sources", []))))]
facts_html = "".join(f'<span class="hb-fact"><span class="hb-label">{k}</span>&nbsp; <b>{e(str(v))}</b></span>'
                     for k, v in facts if v)
st.markdown(f'<div class="hb-card"><div class="hb-label">What this means for you · {e(geo.get("matched_address") or "")}</div>'
            f'<p class="hb-lede" style="margin-top:6px">{text}</p><div class="hb-facts">{facts_html}</div></div>',
            unsafe_allow_html=True)
st.write("")


# ------------------------------------------------------------------ map
def popup(title: str, lines: list[str]) -> folium.Popup:
    body = "".join(f'<div style="margin-top:4px">{ln}</div>' for ln in lines if ln)
    return folium.Popup(f'<div style="font-family:system-ui,sans-serif;font-size:13px;max-width:280px">'
                        f'<div style="font-weight:700;font-size:14px">{e(title)}</div>{body}</div>', max_width=300)


def legend(name: str, color: str, n: int | None = None) -> str:
    count = f" ({n})" if n is not None else ""
    return f'<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:{color};margin-right:6px"></span>{name}{count}'


def build_map() -> folium.Map:
    m = folium.Map(location=[geo.get("lat", 33.749), geo.get("lon", -84.388)], zoom_start=15, tiles=None,
                   control_scale=True)
    folium.TileLayer(ESRI.format(shade=SHADE, part="Base"), attr=ESRI_ATTR, name="Map: Simple", max_zoom=19,
                     max_native_zoom=16).add_to(m)
    folium.TileLayer(OSM_URL, attr=OSM_ATTR, name="Map: Streets (OpenStreetMap)", max_zoom=19).add_to(m)
    folium.TileLayer(ESRI.format(shade=SHADE, part="Reference"), attr=ESRI_ATTR, name="Street labels", overlay=True,
                     control=True, max_zoom=19, max_native_zoom=16).add_to(m)
    hood = neighborhood_shapes().get((geo.get("neighborhood") or "").lower())
    if hood:
        folium.GeoJson(hood, name="neighborhood", control=False,
                       style_function=lambda _: {"color": ACCENT, "weight": 2, "dashArray": "6 6", "fillOpacity": 0.03},
                       tooltip=f"{hood['properties']['NAME']} (NPU-{hood['properties'].get('NPU', '')})").add_to(m)

    # City timeline: highlight where each event applies
    located = [(ev, loc) for ev, loc in zip(events, locs) if loc]
    tl = folium.FeatureGroup(name=legend("City timeline", C["upcoming"], len(located)), show=True)
    for ev, loc in located:
        col = C.get(ev.get("status"), C["decided"])
        pp = popup(ev.get("title", ""), [f'<b style="color:{col}">{e(STATUS.get(ev.get("status"), ""))}</b> · '
                                         f'{e(fmt_date(ev.get("date")))}', e(ev.get("summary", "")),
                                         link(ev.get("source_url"), ev.get("source_title") or "Source")])
        if loc["kind"] == "area":
            folium.GeoJson(loc["geojson"], style_function=lambda _, c=col: {"color": c, "weight": 2, "fillColor": c,
                                                                            "fillOpacity": 0.22},
                           tooltip=ev.get("title"), popup=pp).add_to(tl)
        else:
            folium.Circle([loc["lat"], loc["lon"]], radius=160, color=col, weight=2, fill=True, fill_color=col,
                          fill_opacity=0.25, tooltip=ev.get("title"), popup=pp).add_to(tl)
            folium.CircleMarker([loc["lat"], loc["lon"]], radius=5, color=col, fill=True, fill_opacity=1,
                                tooltip=ev.get("title")).add_to(tl)
    tl.add_to(m)

    pois = extra.get("pois") or {}
    for key, name, show in [("healthcare", "Healthcare", True), ("schools", "Schools & childcare", True),
                            ("groceries", "Groceries", False), ("transit", "Transit stations", False)]:
        items = pois.get(key, [])
        fg = folium.FeatureGroup(name=legend(name, C[key], len(items)), show=show)
        for p in items:
            folium.CircleMarker([p["lat"], p["lon"]], radius=6, color="#ffffff", weight=1.5, fill=True,
                                fill_color=C[key], fill_opacity=0.95, tooltip=p["name"],
                                popup=popup(p["name"], [e(p["type"].title()), e(p["phone"] or ""),
                                                        link(p.get("url"), "Website")])).add_to(fg)
        fg.add_to(m)

    mentioned = [p for p in b.get("places", []) if p.get("kind") != "home"]
    if mentioned:
        fg = folium.FeatureGroup(name=legend("Mentioned in briefing", C["briefing"], len(mentioned)), show=False)
        for p in mentioned:
            folium.CircleMarker([p["lat"], p["lon"]], radius=6, color="#ffffff", weight=1.5, fill=True,
                                fill_color=C["briefing"], fill_opacity=0.95, tooltip=p["name"]).add_to(fg)
        fg.add_to(m)

    if geo.get("lat"):
        folium.CircleMarker([geo["lat"], geo["lon"]], radius=9, color=C["home"], weight=3, fill=True,
                            fill_color=ACCENT, fill_opacity=1,
                            tooltip=f"You: {geo.get('matched_address') or geo.get('neighborhood')}").add_to(m)
    folium.LayerControl(collapsed=False, position="topright").add_to(m)
    return m


st_folium(build_map(), height=520, use_container_width=True, returned_objects=[], key=f"map-{dark}")
if not (extra.get("pois") or {}).get("healthcare") and not (extra.get("pois") or {}).get("schools"):
    st.caption("Nearby-places layers are unavailable right now (OpenStreetMap did not respond).")

# ------------------------------------------------------------------ sections
gaps = b.get("gaps", [])
contacts = extra.get("gap_contacts") or []
t_tl, t_gaps, t_voice, t_watch, t_src = st.tabs(
    [f"City timeline ({len(events)})", f"Risks & who can help ({len(gaps)})", "Your voice", "Watch this area",
     f"Sources ({len(b.get('sources', []))})"])

with t_tl:
    st.caption("From council and zoning decisions, city pages and local news. Highlighted areas on the map show where each applies.")
    rows = []
    for ev, loc in zip(events, locs + [None] * (len(events) - len(locs))):
        col = C.get(ev.get("status"), C["decided"])
        onmap = f'<span class="hb-onmap">on map · {e(loc.get("label", ""))}</span>' if loc else ""
        rows.append(f'<div class="hb-ev"><span class="pin" style="background:{col}"></span>'
                    f'{badge(STATUS.get(ev.get("status"), ev.get("status", "")), col)}'
                    f'<span class="hb-label">{e(fmt_date(ev.get("date")))}</span>{onmap}'
                    f'<div class="t">{e(ev.get("title", ""))}</div>'
                    f'<div class="s">{e(ev.get("summary", ""))} {link(ev.get("source_url"), ev.get("source_title") or "Source")}</div></div>')
    st.markdown(f'<div class="hb-tl">{"".join(rows)}</div>', unsafe_allow_html=True)


def contact_block(c: dict) -> str:
    parts = [f"**{c['name']}**  \n{c.get('role') or ''}"]
    reach = []
    if c.get("phone"):
        reach.append(f"[{c['phone']}](tel:{''.join(ch for ch in c['phone'] if ch.isdigit() or ch == '+')})")
    if c.get("email"):
        reach.append(f"[{c['email']}](mailto:{c['email']})")
    if c.get("url"):
        reach.append(f"[Website]({c['url']})")
    if reach:
        parts.append(" · ".join(reach))
    if c.get("why"):
        parts.append(f"_{c['why']}_")
    return "  \n".join(parts)


with t_gaps:
    situation = ", ".join((b.get("query") or {}).get("situation", []))
    st.caption(("Checked for: " + situation + ". " if situation else "") +
               "Each risk shows what the city is doing, which programs help, and the officials to contact.")
    for i, g in enumerate(gaps):
        cs = g.get("city_status") or ""
        with st.container(border=True):
            left, right = st.columns([5, 2], vertical_alignment="top")
            weak = '<span class="hb-weak">low confidence</span>' if g.get("confidence") == "weak" else ""
            orgs = " · ".join(link(o["url"], o["name"]) if (o.get("url") or "").startswith("http") else e(o.get("name", ""))
                              for o in g.get("orgs", []) if o.get("name"))
            srcs = " · ".join(link(s.get("url"), s.get("title") or "Source") for s in g.get("sources", []))
            flow = [("City action", e(g.get("city_action") or "No city action found in public sources."))]
            if orgs:
                flow.append(("Who helps", orgs))
            if g.get("user_action"):
                flow.append(("You can", e(g["user_action"])))
            if srcs:
                flow.append(("Sources", srcs))
            left.markdown(f'{badge(CITY_STATUS.get(cs, cs), C.get(cs, C["decided"]))}'
                          f'<span class="hb-label">{e(g.get("category", "").replace("_", " "))}</span>'
                          f'<div class="hb-g">{e(g.get("label", ""))}{weak}</div>'
                          f'<div class="hb-gd">{e(g.get("description", ""))}</div>'
                          f'<div class="hb-flow">{"".join(f"<div class=hb-label>{k}</div><div>{v}</div>" for k, v in flow)}</div>',
                          unsafe_allow_html=True)
            found = contacts[i] if i < len(contacts) else []
            people = list(found)
            if cm.get("name"):
                people.append({"name": cm["name"], "role": f"City Council, {cm.get('district') or ''}", "url": cm.get("url"),
                               "why": "Your district council member; can raise this with city departments."})
            people.append({**ATL311, "why": "Logs a service request and routes it to the right department."})
            with right.popover(f"Contact officials ({len(people)})", use_container_width=True):
                st.markdown(f"**Who to contact about:** {g.get('label', '')}")
                for c in people:
                    st.markdown(contact_block(c))
                    st.divider()
                st.markdown("**Message you can send**")
                st.code(f"Hello,\n\nI live near {geo.get('matched_address') or geo.get('neighborhood')} in "
                        f"{geo.get('neighborhood') or 'Atlanta'}{' (NPU-' + geo['npu'] + ')' if geo.get('npu') else ''}. "
                        f"I'm writing about: {g.get('label', '')}.\n\n{g.get('description', '')}\n\n"
                        f"I'm a long-time resident and I want to be able to stay in my neighborhood. Could you tell me "
                        f"which programs I may qualify for, what the city is doing about this, and how to apply?"
                        f"\n\nThank you,", language=None, wrap_lines=True)

with t_voice:
    v1, v2 = st.columns(2)
    with v1:
        with st.container(border=True):
            st.markdown('<div class="hb-label">Your council member</div>', unsafe_allow_html=True)
            st.markdown(f"### {cm.get('name') or 'Not found'}\n{cm.get('district') or ''}")
            if cm.get("url"):
                st.link_button("Contact the council office", cm["url"])
        npu = voice.get("npu") or {}
        with st.container(border=True):
            st.markdown('<div class="hb-label">Neighborhood Planning Unit</div>', unsafe_allow_html=True)
            st.markdown(f"### {npu.get('name') or 'NPU'}\nMeets: {npu.get('meets') or 'monthly'}  \n"
                        "NPUs are where Atlanta residents vote on zoning, land use and liquor licenses before Council.")
            if npu.get("url"):
                st.link_button("NPU contacts and calendar", npu["url"])
    with v2:
        with st.container(border=True):
            st.markdown('<div class="hb-label">Upcoming meetings</div>', unsafe_allow_html=True)
            for mt in voice.get("meetings", []):
                st.markdown(f'<div class="hb-row"><b>{e(mt.get("title", ""))}</b><br>'
                            f'<span class="hb-label">{e(fmt_date(mt.get("date")))}</span> {link(mt.get("url"), "Details")}</div>',
                            unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown('<div class="hb-label">Community groups</div>', unsafe_allow_html=True)
            for a in voice.get("associations", []):
                st.markdown(f'<div class="hb-row"><b>{e(a.get("name", ""))}</b> {link(a.get("url"), "Website")}'
                            f'<br><span style="font-size:13px;opacity:.8">{e(a.get("contact") or "")}</span></div>',
                            unsafe_allow_html=True)

with t_watch:
    w = b.get("watch") or {}
    st.caption("Re-checks zoning news, agendas and development announcements for this neighborhood and shows only what's new.")
    if st.button("Check now", type="secondary"):
        try:
            from homebase.watch import check_now
            with st.spinner("Checking for changes…"):
                w = check_now(geo.get("matched_address") or geo.get("neighborhood") or "").model_dump()
            b["watch"] = w
        except Exception as ex:
            st.warning(f"Couldn't check right now ({type(ex).__name__}).")
    changes = w.get("changes", [])
    if changes:
        st.markdown("".join(f'<div class="hb-row"><span class="hb-new">NEW</span><span class="hb-label">'
                            f'{e(fmt_date(c.get("date")))}</span><br>{e(c.get("summary", ""))} {link(c.get("source_url"))}</div>'
                            for c in changes), unsafe_allow_html=True)
    else:
        st.markdown("Nothing new since the last check.")
    if w.get("last_checked"):
        st.caption(f"Last checked {w['last_checked'].replace('T', ' ')}")

with t_src:
    for s in b.get("sources", []):
        st.markdown(f"- [{s.get('title') or s.get('url')}]({s.get('url')})")
