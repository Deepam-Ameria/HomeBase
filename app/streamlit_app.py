"""HomeBase frontend: renders a civic Briefing (see IDEA.md section 8 and data/sample_briefing.json).

Run:  uv run streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import html
import json
import sys
from datetime import date
from pathlib import Path

import pydeck as pdk
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SAMPLE_PATH = ROOT / "data" / "sample_briefing.json"
DEFAULT_QUESTION = (
    "I'm thinking of renting near 680 Lee St SW in West End. I have kids and no car. What should I know?"
)

st.set_page_config(page_title="HomeBase · City Hall Decoded", page_icon="📍", layout="centered")

# --------------------------------------------------------------------------- styling
st.markdown(
    """
<style>
  .block-container { max-width: 860px; padding-top: 2rem; }
  .hb-brand { font-size:13px; letter-spacing:.12em; text-transform:uppercase; color:#1f4e79; font-weight:700; }
  .hb-h1 { font-family: Georgia, serif; font-size:34px; line-height:1.15; margin:4px 0 6px; }
  .hb-sub { color:#6b6b6b; font-size:17px; margin-bottom:8px; }
  .hb-lede { font-family: Georgia, serif; font-size:20px; line-height:1.5; }
  .hb-lede mark { background:#fff3c4; }
  .hb-h2 { font-family: Georgia, serif; font-size:23px; margin:26px 0 2px; }
  .hb-why { font-size:13px; color:#6b6b6b; margin-bottom:12px; }
  .hb-via { font-size:11px; color:#1f4e79; border:1px solid #1f4e79; border-radius:4px; padding:1px 6px; margin-left:6px; vertical-align:middle; font-family:system-ui, sans-serif; }
  .hb-src { font-size:12px; color:#1f4e79; }
  .hb-tl { border-left:2px solid #e6e2da; margin-left:8px; padding-left:22px; }
  .hb-ev { position:relative; margin-bottom:16px; }
  .hb-ev::before { content:''; position:absolute; left:-29px; top:5px; width:12px; height:12px; border-radius:50%; background:#fff; border:2px solid #999; }
  .hb-ev.decided::before { background:#6b6b6b; border-color:#6b6b6b; }
  .hb-ev.funded::before { background:#2e7d4f; border-color:#2e7d4f; }
  .hb-ev.upcoming::before { background:#b3261e; border-color:#b3261e; }
  .hb-ev.planned::before { border-color:#1f4e79; }
  .hb-when { font-size:12px; font-weight:700; letter-spacing:.05em; text-transform:uppercase; color:#6b6b6b; }
  .hb-ev.upcoming .hb-when { color:#b3261e; }
  .hb-ev .t { font-family: Georgia, serif; font-size:17px; font-weight:bold; margin-top:2px; }
  .hb-ev .s { font-size:15px; line-height:1.45; margin-top:2px; }
  .hb-gap { border:1px solid #e6e2da; background:#fff; border-radius:10px; padding:14px 18px; margin-bottom:12px; }
  .hb-gap .g { font-family: Georgia, serif; font-size:18px; font-weight:bold; }
  .hb-gap .d { font-size:14px; color:#444; margin-top:4px; }
  .hb-flow { display:grid; grid-template-columns:120px 1fr; gap:6px 12px; margin-top:10px; font-size:14px; }
  .hb-flow .l { color:#6b6b6b; font-size:12px; text-transform:uppercase; letter-spacing:.05em; padding-top:2px; }
  .hb-badge { display:inline-block; font-size:11px; font-weight:700; padding:1px 7px; border-radius:4px; margin-right:6px; }
  .st-in_progress { color:#a15c00; background:#fef4e6; }
  .st-funded { color:#2e7d4f; background:#e7f6ef; }
  .st-not_planned { color:#b3261e; background:#fdecf1; }
  .hb-weak { font-size:11px; color:#6b6b6b; border:1px dashed #aaa; border-radius:4px; padding:0 6px; margin-left:6px; }
  .hb-voice { background:#1c1c1c; color:#fff; border-radius:12px; padding:18px 22px; }
  .hb-voice .hb-h2 { color:#fff; margin-top:0; }
  .hb-voice .hb-why { color:#bbb; }
  .hb-voice ul { margin:0; padding-left:18px; line-height:1.8; font-size:15px; }
  .hb-voice a { color:#9cc7ff; }
  .hb-chg { font-size:14px; margin:6px 0; }
  .hb-new { font-size:11px; font-weight:700; color:#fff; background:#b3261e; padding:1px 6px; border-radius:4px; margin-right:6px; }
  .hb-legend span { font-size:12px; margin-right:12px; white-space:nowrap; }
</style>
""",
    unsafe_allow_html=True,
)

e = html.escape  # every value from the backend/web is escaped before going into HTML

STATUS_LABEL = {"decided": "Decided", "funded": "Funded", "upcoming": "Upcoming", "planned": "Planned"}
CITY_STATUS = {"in_progress": "In progress", "funded": "Funded", "not_planned": "Not planned"}
GAP_ICON = {"groceries": "🛒", "healthcare": "🏥", "transit": "🚌", "childcare": "🧒", "retail_services": "🏪",
            "schools": "🏫", "utilities": "💧", "safety": "🚨", "housing": "🏘️"}
PIN_COLORS = {  # kind -> RGB
    "home": [28, 28, 28], "transit": [31, 78, 121], "healthcare": [46, 125, 79], "grocery": [161, 92, 0],
    "development": [120, 80, 160], "hearing": [179, 38, 30],
}


def link(url: str | None, label: str = "source") -> str:
    if not url or not str(url).startswith(("http://", "https://")):
        return ""
    return f'<a class="hb-src" href="{e(url, quote=True)}" target="_blank">[{e(label)}]</a>'


def fmt_date(s: str | None) -> str:
    if not s or s == "TBD":
        return "Date TBD"
    try:
        d = date.fromisoformat(s[:10])
        return d.strftime("%b %Y") if d.day == 1 else d.strftime("%b %d, %Y")
    except ValueError:
        return s


# --------------------------------------------------------------------------- data sources
def load_sample() -> dict:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def load_live(question: str, status) -> dict:
    """Backend contract (proposed in IDEA.md): homebase.pipeline.build_briefing(question, on_progress) -> dict."""
    from homebase.pipeline import build_briefing  # imported lazily so the app runs before the backend exists

    return build_briefing(question, on_progress=lambda msg: status.update(label=msg))


def live_available() -> bool:
    try:
        import homebase.pipeline  # noqa: F401
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------- sections
def render_short_version(b: dict) -> None:
    sv = b.get("short_version") or {}
    text = e(sv.get("text", ""))
    for h in sv.get("highlights", []):
        text = text.replace(e(h), f"<mark>{e(h)}</mark>", 1)
    geo = b.get("geo") or {}
    where = " · ".join(x for x in [geo.get("neighborhood"), f"NPU-{geo['npu']}" if geo.get("npu") else None,
                                   geo.get("city")] if x)
    st.markdown(f'<div class="hb-why">📍 {e(where)}</div>', unsafe_allow_html=True)
    n = sv.get("source_count") or len(b.get("sources", []))
    st.markdown(f'<p class="hb-lede"><b>Short version:</b> {text} <span class="hb-src">[{n} sources]</span></p>',
                unsafe_allow_html=True)


def render_map(b: dict) -> None:
    places = [p for p in b.get("places", []) if p.get("lat") is not None and p.get("lon") is not None]
    if not places:
        return
    data = [{**p, "color": PIN_COLORS.get(p.get("kind"), [100, 100, 100]),
             "radius": 70 if p.get("kind") == "home" else 45} for p in places]
    geo = b.get("geo") or {}
    view = pdk.ViewState(latitude=geo.get("lat", places[0]["lat"]), longitude=geo.get("lon", places[0]["lon"]),
                         zoom=14, pitch=0)
    layer = pdk.Layer("ScatterplotLayer", data, get_position="[lon, lat]", get_fill_color="color",
                      get_radius="radius", radius_min_pixels=6, pickable=True, stroked=True,
                      get_line_color=[255, 255, 255], line_width_min_pixels=2)
    st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view, map_style=pdk.map_styles.CARTO_LIGHT,
                             tooltip={"text": "{name}\n({kind})"}), height=320)
    kinds = sorted({p.get("kind") for p in places if p.get("kind")})
    legend = "".join(f'<span><span style="color:rgb{tuple(PIN_COLORS.get(k, [100,100,100]))}">●</span> {e(k)}</span>'
                     for k in kinds)
    st.markdown(f'<div class="hb-legend">{legend}</div>', unsafe_allow_html=True)


def render_timeline(b: dict) -> None:
    events = sorted(b.get("timeline", []), key=lambda ev: ev.get("date") or "9999")
    if not events:
        return
    st.markdown('<div class="hb-h2">The city\'s timeline for this area <span class="hb-via">research · crawl</span></div>'
                '<div class="hb-why">From council and zoning decisions, development news and city pages</div>',
                unsafe_allow_html=True)
    items = []
    for ev in events:
        status = ev.get("status", "")
        items.append(
            f'<div class="hb-ev {e(status)}"><div class="hb-when">{e(fmt_date(ev.get("date")))} · '
            f'{e(STATUS_LABEL.get(status, status))}</div><div class="t">{e(ev.get("title", ""))}</div>'
            f'<div class="s">{e(ev.get("summary", ""))} {link(ev.get("source_url"), ev.get("source_title") or "source")}</div></div>'
        )
    st.markdown(f'<div class="hb-tl">{"".join(items)}</div>', unsafe_allow_html=True)


def render_gaps(b: dict) -> None:
    gaps = b.get("gaps", [])
    if not gaps:
        return
    situation = ", ".join((b.get("query") or {}).get("situation", []))
    st.markdown('<div class="hb-h2">Gaps, and who is filling them <span class="hb-via">list · entity</span></div>'
                f'<div class="hb-why">{"For someone with: " + e(situation) + ". " if situation else ""}'
                'Each gap is matched to the office or local organization working on it.</div>',
                unsafe_allow_html=True)
    for g in gaps:
        cs = g.get("city_status") or ""
        badge = f'<span class="hb-badge st-{e(cs)}">{e(CITY_STATUS.get(cs, cs))}</span>' if cs else ""
        weak = '<span class="hb-weak">low confidence</span>' if g.get("confidence") == "weak" else ""
        orgs = " · ".join(
            (f'<a class="hb-src" href="{e(o["url"], quote=True)}" target="_blank">{e(o.get("name", ""))}</a>'
             if (o.get("url") or "").startswith("http") else e(o.get("name", "")))
            for o in g.get("orgs", []) if o.get("name")
        )
        srcs = " ".join(link(s.get("url"), s.get("title") or "source") for s in g.get("sources", []))
        rows = [("City / county", f'{badge}{e(g.get("city_action") or "No city action found.")}')]
        if orgs:
            rows.append(("Who helps", orgs))
        if g.get("user_action"):
            rows.append(("You can", e(g["user_action"])))
        if srcs:
            rows.append(("Sources", srcs))
        flow = "".join(f'<div class="l">{l}</div><div>{v}</div>' for l, v in rows)
        st.markdown(
            f'<div class="hb-gap"><div class="g">{GAP_ICON.get(g.get("category"), "•")} {e(g.get("label", ""))}{weak}</div>'
            f'<div class="d">{e(g.get("description", ""))}</div><div class="hb-flow">{flow}</div></div>',
            unsafe_allow_html=True,
        )


def render_voice(b: dict) -> None:
    v = b.get("voice") or {}
    if not v:
        return
    items = []
    cm = v.get("council_member") or {}
    if cm:
        name = cm.get("name") or "TBD"
        dist = f' (District {e(cm["district"])})' if cm.get("district") and cm["district"] != "TBD" else ""
        items.append(f'Council member: <b>{e(name)}</b>{dist} {link(cm.get("url"), "contact")}')
    npu = v.get("npu") or {}
    if npu:
        items.append(f'Your neighborhood planning unit: <b>{e(npu.get("name", ""))}</b>, meets '
                     f'{e(npu.get("meets") or "monthly")}. This is where residents weigh in on zoning. {link(npu.get("url"), "info")}')
    for m in v.get("meetings", []):
        items.append(f'{e(fmt_date(m.get("date")))}: {e(m.get("title", ""))} {link(m.get("url"), "details")}')
    for a in v.get("associations", []):
        items.append(f'{e(a.get("name", ""))} {link(a.get("url"), "site")}')
    lis = "".join(f"<li>{i}</li>" for i in items)
    st.markdown('<div class="hb-voice"><div class="hb-h2">Your voice on this area</div>'
                '<div class="hb-why">The people and meetings that decide what happens here</div>'
                f'<ul>{lis}</ul></div>', unsafe_allow_html=True)


def render_watch(b: dict) -> None:
    w = b.get("watch") or {}
    st.markdown('<div class="hb-h2">👁 Watch this area <span class="hb-via">monitor</span></div>'
                '<div class="hb-why">Re-checks agendas, zoning news and city notices, and shows only what changed</div>',
                unsafe_allow_html=True)
    changes = w.get("changes", [])
    if changes:
        st.markdown("".join(
            f'<div class="hb-chg"><span class="hb-new">NEW</span>{e(fmt_date(c.get("date")))}: '
            f'{e(c.get("summary", ""))} {link(c.get("source_url"))}</div>' for c in changes), unsafe_allow_html=True)
    else:
        st.markdown('<div class="hb-chg">No changes since the last check.</div>', unsafe_allow_html=True)
    if w.get("last_checked"):
        st.caption(f"Last checked {w['last_checked']}")


def render_sources(b: dict) -> None:
    sources = b.get("sources", [])
    if sources:
        with st.expander(f"All sources ({len(sources)})"):
            for s in sources:
                st.markdown(f"- [{s.get('title') or s.get('url')}]({s.get('url')})")


# --------------------------------------------------------------------------- page
with st.sidebar:
    st.markdown("**Data source**")
    has_live = live_available()
    mode = st.radio("Data source", ["Sample briefing", "Live (Claude + Tavily)"],
                    index=1 if has_live else 0, label_visibility="collapsed")
    if not has_live:
        st.caption("Live mode needs `homebase/pipeline.py` with `build_briefing()` (backend).")

st.markdown('<div class="hb-brand">HomeBase · City Hall Decoded · Atlanta</div>'
            '<div class="hb-h1">Know what the city has planned for a place before you commit to it.</div>'
            '<div class="hb-sub">Ask about any Atlanta address or neighborhood. We read zoning decisions, city pages, '
            'development news and local organizations, and cite every line.</div>', unsafe_allow_html=True)

with st.form("ask"):
    question = st.text_area("Your question", value=DEFAULT_QUESTION, height=80, label_visibility="collapsed")
    submitted = st.form_submit_button("Ask HomeBase", type="primary")

if submitted:
    if mode.startswith("Live"):
        with st.status("Working out the address and neighborhood…", expanded=False) as status:
            try:
                st.session_state.briefing = load_live(question, status)
                status.update(label="Briefing ready", state="complete")
            except Exception as ex:  # keep the demo alive if the backend fails
                status.update(label="Live lookup failed, showing the sample briefing", state="error")
                st.caption(f"{type(ex).__name__}: {ex}")
                st.session_state.briefing = load_sample()
    else:
        st.session_state.briefing = load_sample()

briefing = st.session_state.get("briefing")
if briefing:
    st.divider()
    render_short_version(briefing)
    render_map(briefing)
    render_timeline(briefing)
    render_gaps(briefing)
    render_voice(briefing)
    render_watch(briefing)
    render_sources(briefing)
