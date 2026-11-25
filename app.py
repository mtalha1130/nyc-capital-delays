"""NYC capital projects: why they finish late, and where extra oversight would help most.

Phase 5 (Control) of the IE 310 project: a Streamlit + pydeck dashboard. It reads only the
small files in app_data/ (built by code/10_build_app_data.py), so it runs without MySQL and
can be hosted free on Streamlit Community Cloud.

    streamlit run app.py

The page follows DMAIC: KPI cards and the 3D map (measure), slip by agency and our
regression (analyze), the PuLP optimizer (improve), and a control chart (control).
"""
import json
import sys
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st
from pydeck.types import String

ROOT = Path(__file__).parent
APP_DATA = ROOT / "app_data"
sys.path.append(str(ROOT / "code"))
import optimizer as opt  # noqa: E402  (the Phase 4 PuLP model, reused by the Run button)

REPO = "https://github.com/mtalha1130/nyc-capital-delays/blob/main"
BOROUGHS = opt.BOROUGHS                     # same order as the features in app_data/boroughs.geojson
OPEN, FINISHED = "open: still in progress", "finished during tracking"
GROUP_NAMES = {FINISHED: "Finished during tracking", OPEN: "Still open (slip so far)"}

# Map colors: four slip groups. Only late projects should stand out: grey for on time or
# early, then light orange, orange and red as the delay grows (no green, so no red-green pair).
SLIP_GROUPS = ["On time or early", "Under 25% late", "25-100% late", "More than double"]
SLIP_COLORS = ["#8a8f98", "#fdd49e", "#fc8d59", "#d7301f"]
NOT_MEASURED = "Not measured"
# Districts use the same hues, blended by value: district medians sit close together (mostly
# 0-25%), so the four groups alone would paint almost every district the same color.
DISTRICT_STOPS = [(0, "#fdd49e"), (15, "#fc8d59"), (30, "#d7301f")]   # median slip % -> color
PICK_RGB = [0, 229, 255]                    # bright cyan: oversight picks while the other projects fade
# Chart colors: the same series colors as reports/figures (code/charts.py), with separate
# steps for dark mode; "surface" is Streamlit's page background, used for the ring around dots.
# Map colors per theme: a CARTO basemap without place names (they sat on top of the blocks),
# borough lines and labels that show up on it, and faint colors for unmeasured and faded
# projects. Borough lines are white on the dark map; white would vanish on the light one.
CARTO = "https://basemaps.cartocdn.com/gl/{}-nolabels-gl-style/style.json"
PALETTE = {
    "light": {"series": ["#2a78d6", "#eb6834"], "muted": "#898781", "axis": "#c3c2b7", "surface": "#ffffff",
              "basemap": CARTO.format("positron"), "line": [70, 76, 86], "label": [45, 49, 56],
              "halo": [255, 255, 255], "unmeasured": [150, 154, 160, 70], "faded": [190, 192, 196, 26]},
    "dark": {"series": ["#3987e5", "#d95926"], "muted": "#898781", "axis": "#4a4a46", "surface": "#0e1117",
             "basemap": CARTO.format("dark-matter"), "line": [255, 255, 255], "label": [255, 255, 255],
             "halo": [14, 17, 23], "unmeasured": [150, 154, 160, 60], "faded": [205, 207, 211, 26]},
}

# Block heights: (column, cap, label). A square-root scale, capped near the 95th percentile:
# the few projects above the cap all get the same height instead of towering over the rest.
HEIGHTS = {"Budget": ("total_budget", 100e6, "$100M"),
           "Planned duration": ("planned_days", 3650, "10 years"),
           "Slip days": ("slip_days", 1095, "3 years")}
MAX_HEIGHT_M, MIN_HEIGHT_M = 1200, 15
SIDE_M = (60, 200)                          # block footprint: 60 m (short plan) to 200 m (10+ years)
BLOCK_ALPHA = 230                           # 90% opaque
DISTRICT_MAX_HEIGHT_M = 500                 # districts rise only a little, by total budget
PITCH = 40
# The five boroughs only: centered a little south of the city's middle, because with a tilted
# camera the near (bottom) edge of the map covers less ground than the far (top) edge.
CITY_VIEW = {"latitude": 40.685, "longitude": -73.975, "zoom": 9.85}
MAP_HEIGHT_PX = 600
# Streamlit escapes the values it fills into a tooltip, so the formatting lives in the
# template, and line breaks inside {body} come from white-space: pre-line.
TOOLTIP = {"html": "<b>{title}</b><br/>{body}",
           "style": {"backgroundColor": "#1f2328", "color": "#f5f6f7", "fontSize": "12px", "lineHeight": "1.45",
                     "maxWidth": "340px", "padding": "8px 10px", "whiteSpace": "pre-line"}}

# Budgets span five orders of magnitude, so the budget filter moves in uneven steps.
BUDGET_STEPS = [0, 1e6, 5e6, 10e6, 25e6, 50e6, 100e6, 250e6, 500e6, 1e9, float("inf")]
SLIP_RANGE = (-100, 300)                    # the slip slider's ends are open: 300 means "300% or more"
FILTER_KEYS = ["f_borough", "f_agency", "f_type", "f_phase", "f_budget", "f_dates", "f_slip", "f_unmeasured"]
# Optimizer inputs in slider units: staff hours, effectiveness %, minimum per borough, agency cap %
DEFAULT_RUN = (opt.DEFAULTS["staff_hours"], round(100 * opt.DEFAULTS["effectiveness"]),
               opt.DEFAULTS["min_per_borough"], round(100 * opt.DEFAULTS["agency_cap_share"]))


# --------------------------------------------------------------- formatting
def money(v):
    if pd.isna(v):
        return "not reported"
    if abs(v) >= 1e9:
        return f"${v / 1e9:,.2f}B"
    if abs(v) >= 1e6:
        return f"${v / 1e6:,.1f}M"
    return f"${v / 1e3:,.0f}K"


def step_label(v):
    """Labels for the budget slider: $0, $1M, ... $1B, no limit."""
    if v == float("inf"):
        return "no limit"
    if v >= 1e9:
        return f"${v / 1e9:g}B"
    return f"${v / 1e6:g}M" if v >= 1e6 else f"${v:g}"


def share(x):
    return "–" if pd.isna(x) else f"{100 * x:.1f}%"


def rgb(hex_color):
    h = hex_color.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


GROUP_RGB = {group: rgb(c) for group, c in zip(SLIP_GROUPS, SLIP_COLORS)}


def district_color(median):
    """Grey for on time or early; above 0%, blend between the stops (30% or more = red)."""
    if median <= 0:
        return GROUP_RGB[SLIP_GROUPS[0]]
    stops = [(x, rgb(c)) for x, c in DISTRICT_STOPS]
    for (x0, c0), (x1, c1) in zip(stops, stops[1:]):
        if median <= x1:
            t = (median - x0) / (x1 - x0)
            return [round(a + t * (b - a)) for a, b in zip(c0, c1)]
    return stops[-1][1]


def slip_group(slip_pct):
    """The map's color group for a slip % (more than double = over 100% of the planned length)."""
    if pd.isna(slip_pct):
        return NOT_MEASURED
    if slip_pct <= 0:
        return SLIP_GROUPS[0]
    if slip_pct < 25:
        return SLIP_GROUPS[1]
    return SLIP_GROUPS[2] if slip_pct <= 100 else SLIP_GROUPS[3]


# --------------------------------------------------------------------- data
@st.cache_data
def load_projects():
    p = pd.read_parquet(APP_DATA / "projects.parquet")
    p["borough"] = p["borough"].fillna("Unknown")
    p["phase"] = p["phase"].fillna("Unknown")
    p["slip_group"] = p["slip_pct"].map(slip_group)
    return p


@st.cache_data
def load_boroughs():
    return json.loads((APP_DATA / "boroughs.geojson").read_text(encoding="utf-8"))


@st.cache_data
def load_districts():
    return json.loads((APP_DATA / "community_districts.geojson").read_text(encoding="utf-8"))


@st.cache_data
def district_budget_cap():
    """Total budget at which a district reaches full height: the 95th percentile across
    districts with every project included, so heights compare across filter settings."""
    p = load_projects()
    return float(p[p["district"].notna()].groupby("district")["total_budget"].sum().quantile(0.95))


@st.cache_data
def load_regression():
    coefs = pd.read_csv(APP_DATA / "regression_coefficients.csv")
    fit = json.loads((APP_DATA / "regression_summary.json").read_text(encoding="utf-8"))
    return coefs, fit


@st.cache_data
def load_control_chart():
    return pd.read_csv(APP_DATA / "control_chart.csv", parse_dates=["release"])


def theme():
    """Chart colors for the active Streamlit theme (light if it can't be detected)."""
    try:
        return PALETTE["dark" if st.context.theme.type == "dark" else "light"]
    except Exception:
        return PALETTE["light"]


# ------------------------------------------------------------------ filters
def clicked_borough(state, districts):
    """Borough the user clicked on the map (a borough, or a district in the Neighborhoods
    view), or None. Both layers list their shapes in the same order every run, so the
    selected index always points at the same shape."""
    if not state:
        return None
    picked = state.get("selection", {}).get("indices", {})
    if picked.get("boroughs"):
        return BOROUGHS[picked["boroughs"][0]]
    if picked.get("districts"):
        return districts["features"][picked["districts"][0]]["properties"]["borough"]
    return None


def map_key():
    """The map's widget key. It changes after each borough click (see apply_map_click)."""
    return f"map-{st.session_state.get('map_version', 0)}"


def apply_map_click(districts):
    """Streamlit reruns the whole script after a click on the map (on_select="rerun").
    If a borough (or a district) was clicked, copy its borough into the sidebar's borough
    filter, so one filter drives the whole page; this must run before the sidebar widgets
    are drawn. Then give the map a new key, which clears its selection: Streamlit draws a
    selected shape fully opaque, which would hide the streets and blocks under it, and a
    cleared selection also lets the same borough be clicked again later."""
    clicked = clicked_borough(st.session_state.get(map_key()), districts)
    if clicked:
        st.session_state["f_borough"] = [clicked]
        st.session_state["map_version"] = st.session_state.get("map_version", 0) + 1


def reset_filters():
    for key in FILTER_KEYS:
        st.session_state.pop(key, None)
    st.session_state["f_borough"] = []


def sidebar_filters(p):
    sb = st.sidebar
    sb.header("Filters")
    sb.caption("An empty box means all. Clicking a borough on the map sets the borough filter.")
    f = {"boroughs": sb.multiselect("Borough", BOROUGHS + ["Citywide", "Unknown"], key="f_borough",
                                    placeholder="All boroughs"),
         "agencies": sb.multiselect("Managing agency", sorted(p["managing_agency"].unique()), key="f_agency",
                                    placeholder="All agencies"),
         "types": sb.multiselect("Project type", sorted(p["project_type"].unique()), key="f_type",
                                 placeholder="All types"),
         "phases": sb.multiselect("Current phase", sorted(p["phase"].unique()), key="f_phase",
                                  placeholder="All phases")}
    f["budget"] = sb.select_slider("Budget", BUDGET_STEPS, value=(BUDGET_STEPS[0], BUDGET_STEPS[-1]),
                                   format_func=step_label, key="f_budget")
    first, last = p["latest_finish"].min().date(), p["latest_finish"].max().date()
    f["dates"] = sb.slider("Completion date (latest forecast or actual)", first, last, (first, last),
                           format="MMM YYYY", key="f_dates")
    f["slip"] = sb.slider("Slip, % of planned length", *SLIP_RANGE, SLIP_RANGE, step=5, format="%d%%",
                          key="f_slip", help="The ends are open: 300% includes everything above it.")
    f["keep_unmeasured"] = sb.checkbox(
        "Include projects with no measured slip", value=True, key="f_unmeasured",
        help="Projects that finished before tracking began, have only one forecast so far, or lack a usable "
             "planned start or completion date. They have no slip % (and some no date) to filter on.")
    sb.button("Reset filters", on_click=reset_filters, width="stretch")
    return f


def apply_filters(p, f, use_borough=True):
    keep = pd.Series(True, index=p.index)
    for column, chosen in [("borough", f["boroughs"] if use_borough else []), ("managing_agency", f["agencies"]),
                           ("project_type", f["types"]), ("phase", f["phases"])]:
        if chosen:                                   # an empty box means "all"
            keep &= p[column].isin(chosen)
    low, high = f["budget"]
    keep &= p["total_budget"].fillna(0).between(low, high)
    start, end = (pd.Timestamp(d) for d in f["dates"])
    in_dates = p["latest_finish"].between(start, end)
    slip_low, slip_high = f["slip"]
    in_slip = p["slip_pct"].notna()
    if slip_low > SLIP_RANGE[0]:                     # the slider's ends are open-ended
        in_slip &= p["slip_pct"] >= slip_low
    if slip_high < SLIP_RANGE[1]:
        in_slip &= p["slip_pct"] <= slip_high
    if f["keep_unmeasured"]:                         # never drop them silently: the box keeps them
        in_dates |= p["latest_finish"].isna()
        in_slip |= p["slip_pct"].isna()
    return p[keep & in_dates & in_slip]


# --------------------------------------------------------------------- KPIs
def kpi_row(view, total):
    measured = view[view["slip_pct"].notna()]
    open_slip = measured.loc[measured["status"] == OPEN, "slip_pct"]
    done = measured[measured["status"] == FINISHED]
    cards = st.columns(5)
    cards[0].metric("Projects in view", f"{len(view):,}", border=True,
                    help=f"Of {total:,} projects with a schedule; {view['exact_location'].sum():,} of these have "
                         "an exact map location.")
    cards[1].metric("Finishing late", share((measured["slip_days"] > 0).mean()) if len(measured) else "–",
                    border=True,
                    help=f"Share of the {len(measured):,} projects with a measured slip whose latest finish date "
                         "(forecast or actual) is later than the first one reported.")
    cards[2].metric("Median slip so far, open", f"{open_slip.median():.1f}%" if len(open_slip) else "–",
                    border=True, help=f"Slip as a share of planned length, n = {len(open_slip):,}. A lower "
                                      "bound: these projects have not finished yet.")
    cards[3].metric("Finished late", share((done["slip_days"] > 0).mean()) if len(done) else "–",
                    border=True, help=finished_help(done))
    cards[4].metric("Budget in view", money(view["total_budget"].sum()), border=True)


def finished_help(done):
    """Tooltip for the finished-projects card: why it shows a share, not a median."""
    if done.empty:
        return "No projects in view finished during tracking."
    late, early, same = ((done["slip_days"] > 0).mean(), (done["slip_days"] < 0).mean(),
                         (done["slip_days"] == 0).mean())
    return (f"Of the {len(done):,} projects in view that finished during tracking, {late:.1%} finished after "
            f"their first reported date, {early:.1%} before it and {same:.1%} on it, so their median slip "
            f"({done['slip_pct'].median():.1f}%) says little. Many were first reported less than a year before "
            "their planned finish, which leaves little time to slip, and final forecasts are often stale (Phase 2).")


# ---------------------------------------------------------------------- map
def squares(lon, lat, side_m):
    """Corners of a square (in lon/lat) centered on each project. A degree of latitude
    is about 111.32 km; a degree of longitude shrinks with cos(latitude)."""
    half_lat = side_m / 2 / 111_320
    half_lon = side_m / 2 / (111_320 * np.cos(np.radians(lat)))
    return [[[x - dx, y - dy], [x + dx, y - dy], [x + dx, y + dy], [x - dx, y + dy]]
            for x, y, dx, dy in zip(lon, lat, half_lon, half_lat)]


def scaled(values, cap):
    """0 to 1 on a square-root scale; negative or missing values count as 0."""
    return np.sqrt((values.clip(lower=0) / cap).clip(upper=1).fillna(0))


def project_tip(r, is_pick, others_here):
    """Tooltip body (plain text, one fact per line); the title is the project name."""
    slip = "not measured" if pd.isna(r.slip_pct) else f"{r.slip_pct:+.0f}% of plan ({r.slip_days:+,.0f} days)"
    planned = "unknown" if pd.isna(r.planned_days) or r.planned_days <= 0 else f"{r.planned_days / 365.25:.1f} years"
    predicted = "–" if pd.isna(r.predicted_slip_pct) else f"{r.predicted_slip_pct:.0f}%"
    lines = [f"{r.managing_agency} · {r.borough} · {r.project_type}",
             f"Phase: {r.phase} · {r.status}",
             f"Budget: {money(r.total_budget)} · Planned length: {planned}",
             f"Slip: {slip} ({r.slip_group.lower()}) · Model prediction: {predicted}"]
    if others_here:
        lines.append(f"{others_here} other project{'s' if others_here > 1 else ''} in view sit on this exact spot")
    if is_pick:
        lines.append("Chosen for extra oversight")
    return "\n".join(lines)


def project_blocks(view, height_by, picks, fade, colors):
    """One extruded square per project with an exact location: footprint = planned duration,
    height = the chosen measure, color = slip group. Projects without a measured slip lie flat
    and faint. With fading on, the oversight picks turn cyan and everything else nearly vanishes."""
    m = view[view["exact_location"]].copy()
    side = SIDE_M[0] + (SIDE_M[1] - SIDE_M[0]) * scaled(m["planned_days"], 3650)
    m["polygon"] = squares(m["lon"], m["lat"], side)
    column, cap, _ = HEIGHTS[height_by]
    m["height"] = MIN_HEIGHT_M + MAX_HEIGHT_M * scaled(m[column], cap)
    is_pick = m["pid"].isin(picks)
    highlight = fade and len(picks) > 0
    flat = (m["slip_group"] == NOT_MEASURED) & ~(is_pick & highlight)   # no slip to show
    m.loc[flat, "height"] = MIN_HEIGHT_M
    if highlight:
        m["color"] = [PICK_RGB + [255] if pick else colors["faded"] for pick in is_pick]
    else:
        m["color"] = [GROUP_RGB[g] + [BLOCK_ALPHA] if g in GROUP_RGB else colors["unmeasured"]
                      for g in m["slip_group"]]
    spot = m["lat"].round(5).astype(str) + "," + m["lon"].round(5).astype(str)
    others_here = m.groupby(spot)["pid"].transform("size") - 1      # e.g. several jobs at one plant
    m["title"] = m["project_name"].astype(str)
    m["body"] = [project_tip(r, pick, n) for r, pick, n in zip(m.itertuples(), is_pick, others_here)]
    return m[["pid", "polygon", "height", "color", "title", "body"]], int(is_pick.sum())


def borough_layers(geo, counts, selected, colors):
    """Borough outlines as thin lines on the ground, clickable (a near-invisible fill makes
    the whole borough clickable), plus a thicker outline around the selected borough. Line
    widths are in meters with a pixel minimum: with deck.gl's pixel units, these GeoJSON
    outlines covered the whole map."""
    for feature in geo["features"]:
        props = feature["properties"]
        props["fill"] = colors["line"] + [24 if props["borough"] in selected else 8]
        props["title"] = props["borough"]
        props["body"] = (f"{counts.get(props['borough'], 0):,} projects match the other filters\n"
                         f"Click to show only {props['borough']}")
    chosen = {"type": "FeatureCollection",
              "features": [f for f in geo["features"] if f["properties"]["borough"] in selected]}
    return [pdk.Layer("GeoJsonLayer", data=geo, id="boroughs", pickable=True, stroked=True, filled=True,
                      get_fill_color="properties.fill", get_line_color=colors["line"] + [210], get_line_width=20,
                      line_width_min_pixels=1),
            pdk.Layer("GeoJsonLayer", data=chosen, id="selected-borough", pickable=False, stroked=True,
                      filled=False, get_line_color=colors["line"] + [255], get_line_width=60,
                      line_width_min_pixels=2.5)]


def borough_labels(geo, colors):
    """Each borough's name on its main landmass, drawn over everything else (a depth test
    that always passes), with a halo so it reads on top of blocks."""
    rows = [{"name": f["properties"]["borough"], "lon": f["properties"]["label_lon"],
             "lat": f["properties"]["label_lat"]} for f in geo["features"]]
    return pdk.Layer("TextLayer", data=rows, id="borough-labels", get_position=["lon", "lat"], get_text="name",
                     get_size=15, get_color=colors["label"] + [255],
                     font_family=String("Helvetica, Arial, sans-serif"),   # String(): plain text, not an expression
                     font_weight=700, font_settings={"sdf": True},
                     outline_width=4, outline_color=colors["halo"] + [255], get_text_anchor=String("middle"),
                     get_alignment_baseline=String("center"), pickable=False,
                     parameters={"depthCompare": "always"})


def district_layer(districts, view, budget_cap, colors):
    """Neighborhoods view: one shape per community district, colored by the median slip of
    its measured projects and raised a little by their total budget. Projects without an
    exact location count when the City's data names their district."""
    stats = (view[view["district"].notna()].groupby("district")
             .agg(projects=("pid", "size"), approximate=("exact_location", lambda s: int((~s).sum())),
                  budget=("total_budget", "sum"), measured=("slip_pct", "count"), median=("slip_pct", "median")))
    for feature in districts["features"]:
        props = feature["properties"]
        s = stats.loc[props["district"]] if props["district"] in stats.index else None
        measured = s is not None and s["measured"] > 0
        props["fill"] = district_color(s["median"]) + [215] if measured else colors["unmeasured"]
        budget = 0.0 if s is None else float(s["budget"])
        props["height"] = DISTRICT_MAX_HEIGHT_M * float(np.sqrt(min(budget / budget_cap, 1.0)))
        props["title"] = props["name"]
        if s is None:
            lines = ["No projects in view"]
        else:
            approx = f" ({int(s['approximate'])} without an exact location)" if s["approximate"] else ""
            median = ("no measured projects" if s["measured"] == 0 else
                      f"{s['median']:+.1f}% (median of {int(s['measured'])} measured projects)")
            lines = [f"{int(s['projects']):,} projects in view{approx}", f"Total budget: {money(budget)}",
                     f"Median slip: {median}"]
        props["body"] = "\n".join(lines + [f"Click to show only {props['borough']}"])
    return pdk.Layer("GeoJsonLayer", data=districts, id="districts", pickable=True, filled=True, extruded=True,
                     wireframe=True, get_fill_color="properties.fill", get_elevation="properties.height",
                     get_line_color=colors["line"] + [90])


def view_state(geo, selected):
    """Fly to a borough when exactly one is selected; otherwise show the five boroughs."""
    if len(selected) == 1 and selected[0] in BOROUGHS:
        props = geo["features"][BOROUGHS.index(selected[0])]["properties"]
        return pdk.ViewState(latitude=props["center_lat"], longitude=props["center_lon"], zoom=props["zoom"],
                             pitch=PITCH)
    return pdk.ViewState(**CITY_VIEW, pitch=PITCH)


def legend_html(mode, height_by, highlight, colors):
    """One line of color keys, plus a line on what the size of each shape means."""
    chip = ('<span style="display:inline-flex;align-items:center;margin-left:12px">'
            '<span style="width:11px;height:11px;border-radius:3px;background:{};{}margin-right:5px"></span>'
            '{}</span>')
    if highlight:
        keys = [chip.format("rgb(0,229,255)", "", "chosen for oversight"),
                chip.format("rgba(190,192,196,0.45)", "", "everything else (faded)")]
    elif mode == "Projects":
        keys = [chip.format(c, "", g.lower()) for g, c in zip(SLIP_GROUPS, SLIP_COLORS)]
        keys.append(chip.format("transparent", f"border:1px solid {colors['muted']};", "not measured (flat)"))
    else:
        ramp = ", ".join(c for _, c in DISTRICT_STOPS)
        keys = [chip.format(SLIP_COLORS[0], "", "on time or early"),
                '<span style="display:inline-flex;align-items:center;margin-left:12px">0%<span style="width:110px;'
                f'height:11px;border-radius:3px;margin:0 6px;background:linear-gradient(to right, {ramp})"></span>'
                f'{DISTRICT_STOPS[-1][0]}% or more</span>',
                chip.format("transparent", f"border:1px solid {colors['muted']};", "no measured projects")]
    label = "Slip, % of planned length:" if mode == "Projects" else "Median slip of the district's projects:"
    if mode == "Projects":
        _, _, cap = HEIGHTS[height_by]
        sizes = (f"Footprint = planned duration (60 to 200 m across). Height = {height_by.lower()} on a "
                 f"square-root scale; everything at {cap} or more gets the same height.")
    else:
        sizes = "Each community district rises a little with the total budget of its projects in view."
    return (f'<div style="font-size:0.8rem;line-height:1.6"><div style="white-space:nowrap;overflow-x:auto">'
            f'<b>{label}</b>{"".join(keys)}</div><div style="opacity:0.75">{sizes}</div></div>')


def map_section(view, others, geo, districts, f, picks, colors):
    controls = st.columns([1.4, 2, 1.8])
    mode = controls[0].segmented_control("Map", ["Projects", "Neighborhoods"], default="Projects",
                                         required=True, key="map_mode")
    projects_mode = mode == "Projects"
    height_by = controls[1].segmented_control("Block height", list(HEIGHTS), default="Budget", required=True,
                                              key="height_by", disabled=not projects_mode)
    fade = controls[2].toggle("Fade projects not chosen for oversight", value=False, key="fade",
                              disabled=not projects_mode)
    if projects_mode:
        blocks, picks_drawn = project_blocks(view, height_by, picks, fade, colors)
        layers = borough_layers(geo, others["borough"].value_counts().to_dict(), f["boroughs"], colors) + [
            pdk.Layer("PolygonLayer", data=blocks, id="projects", get_polygon="polygon", extruded=True,
                      get_elevation="height", get_fill_color="color", pickable=True, auto_highlight=True)]
    else:   # the raised districts cover the borough shapes, so only the labels go on top
        layers = [district_layer(districts, view, district_budget_cap(), colors)]
    layers.append(borough_labels(geo, colors))
    deck = pdk.Deck(layers=layers, initial_view_state=view_state(geo, f["boroughs"]), map_provider="carto",
                    map_style=colors["basemap"], tooltip=TOOLTIP)
    event = st.pydeck_chart(deck, on_select="rerun", selection_mode="single-object", key=map_key(),
                            height=MAP_HEIGHT_PX)
    st.markdown(legend_html(mode, height_by, projects_mode and fade and len(picks) > 0, colors),
                unsafe_allow_html=True)
    approximate = int((view["lat"].notna() & ~view["exact_location"]).sum())
    no_point = int(view["lat"].isna().sum())
    if projects_mode:
        picks_text = (f"{picks_drawn} of {len(picks)} oversight picks have an exact location and are shown in cyan."
                      if fade else "Turn on the fade switch to see the oversight picks.")
        st.caption(f"{len(blocks):,} of {len(view):,} projects in view have an exact location and are drawn. "
                   f"{approximate:,} more are mapped only to the middle of sites over 1 km apart (or of a whole large "
                   f"park) and {no_point:,} have no location; the Neighborhoods view counts them when the City's data "
                   f"names their district. {picks_text} Hover for details; click a borough to show only it.")
    else:
        placed = view[view["district"].notna()]
        st.caption(f"{len(placed):,} of {len(view):,} projects in view fall in a known community district "
                   f"({int((~placed['exact_location']).sum()):,} of them without an exact location, placed by the "
                   "district the City lists). The rest are citywide, borough-wide or unplaced. Hover over a district "
                   "for details; click one to show only its borough.")
    show_selected_project(event, view)


def show_selected_project(event, view):
    objects = event.get("selection", {}).get("objects", {}).get("projects", []) if event else []
    if not objects:
        return
    row = view[view["pid"] == objects[0].get("pid")]
    if row.empty:
        return
    r = row.iloc[0]
    slip = "not measured" if pd.isna(r["slip_pct"]) else f"{r['slip_pct']:+.0f}% of plan"
    st.info(f"**{r['project_name']}** · {r['managing_agency']}, {r['borough']} · {r['project_type']} · "
            f"budget {money(r['total_budget'])} · slip {slip} · {r['status']}", icon=":material/location_on:")


# ---------------------------------------------------------------- optimizer
@st.cache_data(show_spinner="Solving with PuLP...")
def run_optimizer(staff_hours, effectiveness_pct, min_per_borough, agency_cap_pct):
    """Solve the Phase 4 model, plus its LP relaxation at H and H + 1 for the value of
    one more staff hour (the shadow price, measured directly so no sign convention matters)."""
    pool = opt.candidate_pool(load_projects())
    args = {"staff_hours": staff_hours, "effectiveness": effectiveness_pct / 100,
            "min_per_borough": min_per_borough, "agency_cap_share": agency_cap_pct / 100}
    best = opt.solve(pool, **args)
    result = {"status": best["status"], "feasible": best["has_solution"], "pool": len(pool), "chosen": []}
    if not best["has_solution"]:
        return result
    lp = opt.solve(pool, **args, relax=True)
    lp_plus = opt.solve(pool, **{**args, "staff_hours": staff_hours + 1}, relax=True)
    chosen = pool[pool["pid"].isin(best["chosen"])]
    result.update(objective=best["objective"], gap=best["gap_rel"], chosen=[int(x) for x in best["chosen"]],
                  hours_used=float(chosen["hours"].sum()), shadow_price=lp_plus["objective"] - lp["objective"])
    return result


def optimizer_panel():
    with st.container(border=True):
        st.markdown("**Where would extra oversight help most?**")
        st.caption("PuLP picks open projects predicted to slip at least 25% of their planned length, to avoid "
                   "the most budget-weighted delay with the staff hours available.")
        hours = st.slider("Staff hours available (H)", 500, 10_000, DEFAULT_RUN[0], step=100, key="o_hours")
        effect = st.slider("Effectiveness (e): share of predicted delay avoided", 5, 50, DEFAULT_RUN[1], step=5,
                           format="%d%%", key="o_effect")
        with st.expander("More assumptions"):
            min_borough = st.slider("Minimum projects per borough (m)", 0, 5, DEFAULT_RUN[2], key="o_min")
            cap = st.slider("Max share of hours for one agency (c)", 20, 100, DEFAULT_RUN[3], step=5,
                            format="%d%%", key="o_cap")
            st.caption("Review hours per project: 40 / 80 / 120 / 200 for budgets under $5M / $5-25M / "
                       "$25-100M / over $100M. All inputs are assumptions, not measured values.")
        if st.button("Run optimizer", type="primary", width="stretch", icon=":material/play_arrow:"):
            st.session_state["opt_run"] = (hours, effect, min_borough, cap)
        run = st.session_state.get("opt_run", DEFAULT_RUN)
        result = run_optimizer(*run)
        if (hours, effect, min_borough, cap) != run:
            st.caption(":material/info: The sliders changed: press Run to update.")
        show_optimizer_result(result, run)
    return result, run


def show_optimizer_result(r, run):
    if not r["feasible"]:
        st.warning(f"No feasible plan ({r['status']}): {run[2]} projects in each borough need more than "
                   f"{run[0]:,} staff hours. Add hours or lower the minimum.")
        return
    left, right = st.columns(2)
    left.metric("Projects chosen", f"{len(r['chosen'])}")
    right.metric("Hours used", f"{r['hours_used']:,.0f}", help=f"of {run[0]:,} available")
    st.metric("Budget-weighted delay avoided", money(r["objective"]),
              help="Sum over chosen projects of e x predicted slip % x budget: the dollars of budget whose "
                   "delay oversight would avoid.")
    st.metric("Value of one more staff hour", f"${r['shadow_price']:,.0f}",
              help="Shadow price of the staff-hours constraint in the LP relaxation, measured by re-solving "
                   "with one more hour.")
    st.caption(f"Chosen from {r['pool']:,} at-risk open projects; solver status {r['status']} (optimality gap "
               f"{r['gap']:.0e}). Effectiveness scales the dollars but never changes which projects are chosen. "
               "The model always plans citywide, whatever the filters. To see the picks on the map, turn on "
               "\"Fade projects not chosen for oversight\": they turn cyan.")


def picks_table(p, result, run):
    chosen = p[p["pid"].isin(result["chosen"])].copy()
    if chosen.empty:
        return
    chosen["value"] = run[1] / 100 * chosen["predicted_slip_pct"] / 100 * chosen["total_budget"]
    chosen = chosen.sort_values("value", ascending=False)
    table = pd.DataFrame({
        "Project": chosen["project_name"], "Agency": chosen["managing_agency"], "Borough": chosen["borough"],
        "Type": chosen["project_type"], "Phase": chosen["phase"], "Budget": chosen["total_budget"].map(money),
        "Predicted slip": chosen["predicted_slip_pct"].map(lambda v: f"{v:.0f}%"),
        "Review hours": chosen["total_budget"].map(opt.oversight_hours),
        "Delay avoided": chosen["value"].map(money),
        "Exact location": np.where(chosen["exact_location"], "yes", "no")})
    with st.expander(f"The {len(chosen)} projects chosen for extra oversight"):
        st.dataframe(table, hide_index=True, width="stretch")


# ------------------------------------------------------------------- charts
def agency_chart(view, colors):
    """Median slip by managing agency: open (slip so far) vs finished during tracking."""
    d = view[view["slip_pct"].notna() & view["status"].isin(GROUP_NAMES)]
    g = d.groupby(["managing_agency", "status"])["slip_pct"].agg(median="median", n="size").reset_index()
    g = g[g["n"] >= 5]                                     # a median of fewer than 5 projects is noise
    if g.empty:
        return None
    g["group"] = g["status"].map(GROUP_NAMES)
    open_median = g[g["status"] == OPEN].set_index("managing_agency")["median"]
    order = sorted(g["managing_agency"].unique(), key=lambda a: -open_median.get(a, -1e9))
    span = g.groupby("managing_agency")["median"].agg(low="min", high="max").reset_index()
    title = "median slip, % of planned length"
    y = alt.Y("managing_agency:N", sort=order, title=None, axis=alt.Axis(labelLimit=200))
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color=colors["axis"]).encode(
        x=alt.X("zero:Q", title=title))
    rule = alt.Chart(span).mark_rule(color=colors["axis"], strokeWidth=2).encode(
        y=y, x=alt.X("low:Q", title=title), x2="high:Q")
    dots = alt.Chart(g).mark_circle(size=110, opacity=1, stroke=colors["surface"], strokeWidth=2).encode(
        y=y, x=alt.X("median:Q", title=title),
        color=alt.Color("group:N", scale=alt.Scale(domain=list(GROUP_NAMES.values()), range=colors["series"]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=[alt.Tooltip("managing_agency:N", title="Agency"), alt.Tooltip("group:N", title="Projects"),
                 alt.Tooltip("median:Q", title="Median slip %", format=".1f"), alt.Tooltip("n:Q", title="n")])
    return zero + rule + dots, chart_height(len(order))


def chart_height(rows, row_px=28):
    """Pixel height for a chart with one row per category, plus room for legend and axis.
    Passed to st.altair_chart: Streamlit did not keep the height set inside the chart."""
    return max(220, rows * row_px + 100)


NUMERIC_KEYS = ["bad_weather_share", "cost_supply_pressure", "employment_yoy", "dot_permits_per_yr",
                "dob_permits_per_yr", "log_budget", "budget_growth_pct", "noncity_share", "log_planned_years"]
COEF_GROUPS = {  # which regression terms each view shows: (rule, axis title, what each term is compared with)
    "Type & management": (
        lambda k: k.startswith("type_group = ") or k in ("ddc_managed = 1", "is_open = True"),
        "extra slip (percentage points)",
        "Each type is compared with a similar Parks & recreation project, DDC with the other managing agencies, "
        "and open with finished projects, other factors held fixed."),
    "Size, funding & exposures": (
        lambda k: k in NUMERIC_KEYS, "change in slip per one-standard-deviation increase (points)",
        "Each factor's change in slip for a one-standard-deviation increase, other factors held fixed. Weather, "
        "prices and jobs are citywide series that differ between projects only through timing."),
    "Borough": (
        lambda k: k.startswith("borough_group = "), "extra slip (percentage points)",
        "Each borough is compared with a similar Manhattan project, other factors held fixed."),
}


def coef_label(row):
    key = row["key"]
    if key == "ddc_managed = 1":
        return "Managed by DDC (any type)"
    if key == "is_open = True":
        return "Still open (slip so far)"
    return key.split(" = ")[1] if " = " in key else row["feature"]


def regression_chart(coefs, group, colors):
    keep, title, _ = COEF_GROUPS[group]
    rows = coefs[coefs["key"].map(keep)].copy()
    rows["label"] = rows.apply(coef_label, axis=1)
    rows["low"] = rows["coef"] - 1.96 * rows["se_robust"]       # 95% interval, robust standard errors
    rows["high"] = rows["coef"] + 1.96 * rows["se_robust"]
    rows["signal"] = np.where(rows["p"] < 0.05, "p < 0.05", "not significant")
    y = alt.Y("label:N", sort=rows.sort_values("coef", ascending=False)["label"].tolist(), title=None,
              axis=alt.Axis(labelLimit=260))
    color = alt.Color("signal:N", scale=alt.Scale(domain=["p < 0.05", "not significant"],
                                                  range=[colors["series"][0], colors["muted"]]),
                      legend=alt.Legend(orient="top", title=None))
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color=colors["axis"]).encode(
        x=alt.X("zero:Q", title=title))
    whisker = alt.Chart(rows).mark_rule(strokeWidth=2).encode(y=y, x=alt.X("low:Q", title=title), x2="high:Q",
                                                              color=color)
    dots = alt.Chart(rows).mark_circle(size=90, opacity=1, stroke=colors["surface"], strokeWidth=2).encode(
        y=y, x=alt.X("coef:Q", title=title), color=color,
        tooltip=[alt.Tooltip("label:N", title="Term"), alt.Tooltip("coef:Q", title="Coefficient", format="+.2f"),
                 alt.Tooltip("low:Q", title="95% low", format="+.2f"),
                 alt.Tooltip("high:Q", title="95% high", format="+.2f"), alt.Tooltip("p:Q", title="p", format=".2g")])
    return zero + whisker + dots, chart_height(len(rows))


def control_chart(c, colors):
    """p-chart of the share of open projects that slipped at each release, with classic
    3-sigma limits (dotted) and Laney p' limits (shaded band)."""
    top = max(c["p"].max(), c["ucl_laney"].max()) * 1.1
    c = c.assign(label=c["release"].dt.strftime("%b %Y"))      # one tick per release, nothing in between
    x = alt.X("label:O", sort=list(c["label"]), title="dashboard release", axis=alt.Axis(labelAngle=0))

    def y(field):   # every layer shares one y-axis with one title
        return alt.Y(f"{field}:Q", title="share of open projects that slipped",
                     scale=alt.Scale(domain=[0, top]), axis=alt.Axis(format="%"))

    band = alt.Chart(c).mark_area(opacity=0.14, color=colors["muted"]).encode(x=x, y=y("lcl_laney"), y2="ucl_laney")
    classic = [alt.Chart(c).mark_line(strokeDash=[2, 3], color=colors["muted"]).encode(x=x, y=y(limit))
               for limit in ("ucl", "lcl")]
    center = alt.Chart(c).mark_line(color=colors["axis"], strokeWidth=1.5).encode(x=x, y=y("center"))
    line = alt.Chart(c).mark_line(color=colors["series"][0], strokeWidth=2).encode(x=x, y=y("p"))
    dots = alt.Chart(c).mark_circle(size=90, opacity=1, color=colors["series"][0], stroke=colors["surface"],
                                    strokeWidth=2).encode(
        x=x, y=y("p"),
        tooltip=[alt.Tooltip("label:O", title="Release"),
                 alt.Tooltip("projects:Q", title="Open projects compared", format=","),
                 alt.Tooltip("slipped:Q", title="Slipped", format=","),
                 alt.Tooltip("p:Q", title="Share slipped", format=".1%"),
                 alt.Tooltip("lcl:Q", title="Classic limits from", format=".1%"),
                 alt.Tooltip("ucl:Q", title="Classic limits to", format=".1%"),
                 alt.Tooltip("lcl_laney:Q", title="Laney limits from", format=".1%"),
                 alt.Tooltip("ucl_laney:Q", title="Laney limits to", format=".1%")])
    return alt.layer(band, *classic, center, line, dots)


def control_summary(c):
    outside_classic = int(((c["p"] > c["ucl"]) | (c["p"] < c["lcl"])).sum())
    outside_laney = c[(c["p"] > c["ucl_laney"]) | (c["p"] < c["lcl_laney"])]
    laney_text = ("no release stands out, so the swings are the system's normal (common-cause) behavior: "
                  "reducing slip means changing the process, such as targeted oversight, not chasing one bad "
                  "release." if outside_laney.empty else
                  "these releases still stand out: " + ", ".join(outside_laney["release"].dt.strftime("%b %Y")) + ".")
    return (f"At each release, on average **{c['center'].iloc[0]:.1%}** of open projects show a later finish date "
            f"than at their previous report (from {c['p'].min():.1%} to {c['p'].max():.1%}, about "
            f"{c['projects'].mean():,.0f} projects compared per release). **{outside_classic} of {len(c)}** releases "
            "fall outside the classic p-chart limits (dotted), which are only a few points wide with this many "
            "projects: releases differ by more than chance alone. Laney's p' chart (shaded band) widens the limits "
            f"for that extra variation, and {laney_text}")


# --------------------------------------------------------------------- page
def about_section(fit, p):
    exact, mapped = int(p["exact_location"].sum()), int(p["lat"].notna().sum())
    with st.expander("About the data, definitions and limitations"):
        st.markdown(f"""
- **Projects:** 3,668 City capital projects (agency project IDs) with a schedule in the NYC Capital Projects
  Dashboard, 10 releases from May 2023 to May 2026, joined in MySQL with budgets, locations and the older OMB data.
  The dashboard covers about 47% of capital budget IDs
  ([NYC Comptroller, Dec 2025](https://comptroller.nyc.gov/reports/flying-blind-on-billions-how-weak-capital-data-undermines-new-york-citys-infrastructure-investments));
  schools (SCA) are not in it.
- **Slip %** = (latest forecast or actual finish - first reported finish) / (first reported finish - planned
  start). It is a **lower bound**: tracking starts in May 2023, and schedules appear only once design begins.
  Open and finished projects are shown separately; none are dropped.
- **Map:** {exact:,} projects have an exact location in the City's Capital Projects Database and are drawn as
  blocks. {mapped - exact:,} more are mapped only to the middle of sites more than 1 km apart (or of a whole large
  park), and {len(p) - mapped:,} have no location. Those are not drawn; the Neighborhoods view counts them when the
  City's data names a single community district
  ([district shapes: NYC Department of City Planning](https://data.cityofnewyork.us/d/5crt-au7u)).
- **Regression:** our own normal-equation fit on {fit['n']:,} measured projects (R² {fit['r2_train']:.2f};
  on held-out projects its mean error is {fit['test_mae']:.1f} points vs {fit['baseline_mae']:.1f} for always
  guessing the average). It shows what slip is **associated with**, not what causes it.
- **Optimizer:** staff hours, effectiveness, review hours, borough minimums and the agency cap are assumptions.
  Weighting delay by budget favors large projects.
- Full method and sources: [analysis]({REPO}/docs/analysis_report.md),
  [optimization]({REPO}/docs/optimization_report.md), [data sources]({REPO}/docs/data_sources.md).
""")


def main():
    st.set_page_config(page_title="NYC Capital Project Delays", page_icon=":material/apartment:", layout="wide")
    p = load_projects()
    geo = load_boroughs()
    districts = load_districts()
    coefs, fit = load_regression()
    control = load_control_chart()
    colors = theme()

    st.session_state.setdefault("f_borough", [])
    apply_map_click(districts)
    f = sidebar_filters(p)
    view = apply_filters(p, f)
    others = apply_filters(p, f, use_borough=False)      # for the borough tooltips

    st.title("Why NYC capital projects finish late")
    st.caption("City capital projects in the NYC Capital Projects Dashboard, May 2023 to May 2026. Slip = how far "
               "the finish date moved past the first reported finish, as a share of the planned length. "
               "IE 310 project (DMAIC) · data from NYC Open Data.")
    st.subheader("Measure: where schedules slip")
    kpi_row(view, len(p))
    map_column, optimizer_column = st.columns([3, 1], gap="medium")
    with optimizer_column:
        result, run = optimizer_panel()
    with map_column:
        map_section(view, others, geo, districts, f, result["chosen"], colors)
        picks_table(p, result, run)

    st.subheader("Analyze: what slip is associated with")
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**Median slip by managing agency**")
        chart = agency_chart(view, colors)
        if chart is None:
            st.caption("No agency has 5 or more measured projects in the current filters.")
        else:
            st.altair_chart(chart[0], width="stretch", height=chart[1])
            st.caption("Agencies with at least 5 measured projects in each group; follows the filters. Open "
                       "projects show slip so far, a lower bound.")
    with right:
        st.markdown("**Regression: slip associated with each factor, others held fixed**")
        group = st.segmented_control("Terms", list(COEF_GROUPS), default="Type & management", required=True,
                                     key="coef_group", label_visibility="collapsed")
        chart, height = regression_chart(coefs, group, colors)
        st.altair_chart(chart, width="stretch", height=height)
        st.caption(f"{COEF_GROUPS[group][2]} Our normal-equation fit on all {fit['n']:,} measured projects (not "
                   "filtered); lines are 95% intervals. Associations, not causes.")

    st.subheader("Control: is the slip rate stable from release to release?")
    st.markdown(control_summary(control))
    st.altair_chart(control_chart(control, colors), width="stretch", height=360)
    st.caption("Citywide (not filtered). Each point compares projects that were open at their previous report. "
               "Solid gray line = average; dotted = classic 3-sigma limits; shaded = Laney p' limits.")
    about_section(fit, p)


main()
