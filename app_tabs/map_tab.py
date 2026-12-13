"""Tab 2, Map: where projects are and how late they run.

One 3D block per project with an exact location and a measured slip: footprint = planned
length, height = budget (or planned duration, or slip days), color = slip group. The
Neighborhoods view shows one shape per community district instead. Three filters above the
map drive the map and the KPI cards; clicking a borough (or a district) sets the borough
filter and flies the camera there.
"""
import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st
from pydeck.types import String

from app_tabs import common as c
from app_tabs import oversight

FILTER_KEYS = ["f_borough", "f_agency", "f_type"]
DEFAULTS = {"f_borough": [], "f_agency": [], "f_type": [], "map_mode": "Projects", "height_by": "Budget",
            "show_picks": False, "show_unmeasured": False}
HEIGHT_CHOICES = ["Budget", "Planned duration", "Slip days"]
MAX_HEIGHT_M, MIN_HEIGHT_M = 1200, 15
SIDE_M = (60, 200)                          # block footprint: 60 m (short plan) to 200 m (10+ years)
BLOCK_ALPHA = 230                           # 90% opaque
DOT_RADIUS_M = 40                           # projects with no measured slip, when shown
DISTRICT_STOPS = [0, 15, 30]                # median slip % at the three delay colors (30% or more = the last)
DISTRICT_MAX_HEIGHT_M = 500                 # districts rise only a little, by total budget
PICK_RGB = [0, 229, 255]                    # bright cyan: oversight picks while the other projects fade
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


# ------------------------------------------------------------------ filters
def clicked_borough(state, districts):
    """Borough the user clicked on the map (a borough, or a district in the Neighborhoods
    view), or None. Both layers list their shapes in the same order every run, so the
    selected index always points at the same shape."""
    if not state:
        return None
    picked = state.get("selection", {}).get("indices", {})
    if picked.get("boroughs"):
        return c.BOROUGHS[picked["boroughs"][0]]
    if picked.get("districts"):
        return districts["features"][picked["districts"][0]]["properties"]["borough"]
    return None


def map_key():
    """The map's widget key. It changes after each borough click (see apply_map_click)."""
    return f"map-{st.session_state.get('map_version', 0)}"


def apply_map_click(districts):
    """Streamlit reruns the script after a click on the map (on_select="rerun"). If a borough
    (or a district) was clicked, copy its borough into the borough filter, so one filter
    drives the whole tab; this must run before the filter widgets are drawn. Then give the map
    a new key, which clears its selection: Streamlit draws a selected shape fully opaque,
    which would hide the streets and blocks under it, and a cleared selection also lets the
    same borough be clicked again later."""
    clicked = clicked_borough(st.session_state.get(map_key()), districts)
    if clicked:
        st.session_state["f_borough"] = [clicked]
        st.session_state["map_version"] = st.session_state.get("map_version", 0) + 1


def reset_filters():
    for key in FILTER_KEYS:
        st.session_state[key] = []


def filter_row(p):
    cols = st.columns([1, 1, 1, 0.4], vertical_alignment="bottom")
    f = {"boroughs": cols[0].multiselect("Borough", c.BOROUGHS + ["Citywide", "Unknown"], key="f_borough",
                                         placeholder="All boroughs"),
         "agencies": cols[1].multiselect("Managing agency", sorted(p["managing_agency"].unique()), key="f_agency",
                                         placeholder="All agencies", format_func=c.agency_label),
         "types": cols[2].multiselect("Project type", sorted(p["project_type"].unique()), key="f_type",
                                      placeholder="All types")}
    cols[3].button("Reset", on_click=reset_filters, width="stretch", help="Show all projects again")
    return f


def apply_filters(p, f, use_borough=True):
    keep = pd.Series(True, index=p.index)
    for column, chosen in [("borough", f["boroughs"] if use_borough else []), ("managing_agency", f["agencies"]),
                           ("project_type", f["types"])]:
        if chosen:                                   # an empty box means "all"
            keep &= p[column].isin(chosen)
    return p[keep]


# --------------------------------------------------------------------- KPIs
def kpi_row(view, total):
    measured = view[view["slip_pct"].notna()]
    open_slip = measured.loc[measured["status"] == c.OPEN, "slip_pct"]
    done = measured[measured["status"] == c.FINISHED]
    cards = st.columns(5)
    cards[0].metric("Projects in view", f"{len(view):,}", border=True,
                    help=f"Of {total:,} projects with a schedule; {view['exact_location'].sum():,} of these have "
                         "an exact map location.")
    cards[1].metric("Finishing late", c.share((measured["slip_days"] > 0).mean()) if len(measured) else "–",
                    border=True,
                    help=f"Share of the {len(measured):,} projects with a measured slip whose latest finish date "
                         "(forecast or actual) is later than the first one reported.")
    cards[2].metric("Median slip so far, open", f"{open_slip.median():.1f}%" if len(open_slip) else "–",
                    border=True, help=f"Slip as a share of planned length, n = {len(open_slip):,}. A lower "
                                      "bound: these projects have not finished yet.")
    cards[3].metric("Finished late", c.share((done["slip_days"] > 0).mean()) if len(done) else "–",
                    border=True, help=finished_help(done))
    cards[4].metric("Budget in view", c.money(view["total_budget"].sum()), border=True,
                    help="Total budget of the projects in view.")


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
@st.cache_data
def height_scales():
    """(column, cap, legend text) for each block-height choice. The caps come from every project
    with an exact location, so heights compare across filter settings. Square-root scale."""
    drawn = c.load_projects().query("exact_location")
    biggest = float(drawn["total_budget"].max())
    slip_cap = float(drawn["slip_days"].quantile(0.99))
    return {"Budget": ("total_budget", biggest,
                       f"the tallest block is the largest budget ({c.money(biggest)}), so nothing is capped"),
            "Planned duration": ("planned_days", 15 * 365.25, "everything at 15 years or more gets the same height"),
            "Slip days": ("slip_days", slip_cap, f"everything at {slip_cap / 365.25:.1f} years or more (the top 1%) "
                                                 "gets the same height")}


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
             f"Budget: {c.money(r.total_budget)} · Planned length: {planned}",
             f"Slip: {slip} ({r.slip_group.lower()}) · Model prediction: {predicted}"]
    if others_here:
        lines.append(f"{others_here} other project{'s' if others_here > 1 else ''} in view sit on this exact spot")
    if is_pick:
        lines.append("Chosen for extra oversight")
    return "\n".join(lines)


def project_layers(view, height_by, picks, highlight, show_unmeasured, colors):
    """Blocks for projects with an exact location and a measured slip; projects with no measured
    slip as small grey dots, only when asked for. With the oversight highlight on, the picks
    turn cyan (and stand up even without a measured slip) and everything else fades."""
    m = view[view["exact_location"]].copy()
    m["is_pick"] = m["pid"].isin(picks)
    spot = m["lat"].round(5).astype(str) + "," + m["lon"].round(5).astype(str)
    others_here = m.groupby(spot)["pid"].transform("size") - 1      # e.g. several jobs at one plant
    m["title"] = m["project_name"].astype(str)
    m["body"] = [project_tip(r, pick, n) for r, pick, n in zip(m.itertuples(), m["is_pick"], others_here)]
    standing = m["slip_pct"].notna() | (highlight & m["is_pick"])
    blocks = m[standing].copy()
    side = SIDE_M[0] + (SIDE_M[1] - SIDE_M[0]) * scaled(blocks["planned_days"], 3650)
    blocks["polygon"] = squares(blocks["lon"], blocks["lat"], side)
    column, cap, _ = height_scales()[height_by]
    blocks["height"] = MIN_HEIGHT_M + MAX_HEIGHT_M * scaled(blocks[column], cap)
    if highlight:
        blocks["color"] = [PICK_RGB + [255] if pick else colors["faded"] for pick in blocks["is_pick"]]
    else:
        group_rgb = dict(zip(c.SLIP_GROUPS, (c.rgb(h) for h in colors["slip"])))
        blocks["color"] = [group_rgb[g] + [BLOCK_ALPHA] for g in blocks["slip_group"]]
    layers = [pdk.Layer("PolygonLayer", data=blocks[["pid", "polygon", "height", "color", "title", "body"]],
                        id="projects", get_polygon="polygon", extruded=True, get_elevation="height",
                        get_fill_color="color", pickable=True, auto_highlight=True)]
    dots = m[~standing]
    if show_unmeasured and len(dots):
        dots = dots.assign(color=[colors["faded"] if highlight else colors["unmeasured"]] * len(dots))
        layers.append(pdk.Layer("ScatterplotLayer", data=dots[["pid", "lon", "lat", "color", "title", "body"]],
                                id="unmeasured", get_position=["lon", "lat"], get_fill_color="color",
                                get_radius=DOT_RADIUS_M, radius_min_pixels=2, pickable=True, auto_highlight=True))
    counts = {"blocks": len(blocks), "unmeasured": len(dots), "picks_drawn": int(m["is_pick"].sum())}
    return layers, counts


def borough_layers(geo, counts, selected, colors):
    """Borough outlines as thin (1 px) lines on the ground, clickable (a near-invisible fill
    makes the whole borough clickable), plus a 2 px outline around the selected borough.
    Widths are in meters with a pixel minimum and maximum: with deck.gl's pixel units these
    GeoJSON outlines covered the whole map. Rounded joints avoid spikes at sharp corners."""
    for feature in geo["features"]:
        props = feature["properties"]
        props["fill"] = colors["line"] + [24 if props["borough"] in selected else 8]
        props["title"] = props["borough"]
        props["body"] = (f"{counts.get(props['borough'], 0):,} projects match the other filters\n"
                         f"Click to show only {props['borough']}")
    chosen = {"type": "FeatureCollection",
              "features": [f for f in geo["features"] if f["properties"]["borough"] in selected]}
    return [pdk.Layer("GeoJsonLayer", data=geo, id="boroughs", pickable=True, stroked=True, filled=True,
                      get_fill_color="properties.fill", get_line_color=colors["line"] + [colors["line_alpha"]],
                      get_line_width=1, line_width_min_pixels=1, line_width_max_pixels=1, line_joint_rounded=True),
            pdk.Layer("GeoJsonLayer", data=chosen, id="selected-borough", pickable=False, stroked=True,
                      filled=False, get_line_color=colors["line"] + [255], get_line_width=1,
                      line_width_min_pixels=2, line_width_max_pixels=2, line_joint_rounded=True)]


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


def district_color(median, colors):
    """Grey for on time or early; above 0%, blend between the three delay colors (30% or more = the last)."""
    if median <= 0:
        return c.rgb(colors["slip"][0])
    stops = list(zip(DISTRICT_STOPS, (c.rgb(h) for h in colors["slip"][1:])))
    for (x0, c0), (x1, c1) in zip(stops, stops[1:]):
        if median <= x1:
            t = (median - x0) / (x1 - x0)
            return [round(a + t * (b - a)) for a, b in zip(c0, c1)]
    return stops[-1][1]


@st.cache_data
def district_budget_cap():
    """Total budget at which a district reaches full height: the 95th percentile across
    districts with every project included, so heights compare across filter settings."""
    p = c.load_projects()
    return float(p[p["district"].notna()].groupby("district")["total_budget"].sum().quantile(0.95))


def district_layer(districts, view, colors):
    """Neighborhoods view: one shape per community district, colored by the median slip of
    its measured projects and raised a little by their total budget. Projects without an
    exact location count when the City's data names their district."""
    budget_cap = district_budget_cap()
    stats = (view[view["district"].notna()].groupby("district")
             .agg(projects=("pid", "size"), approximate=("exact_location", lambda s: int((~s).sum())),
                  budget=("total_budget", "sum"), measured=("slip_pct", "count"), median=("slip_pct", "median")))
    for feature in districts["features"]:
        props = feature["properties"]
        s = stats.loc[props["district"]] if props["district"] in stats.index else None
        measured = s is not None and s["measured"] > 0
        props["fill"] = district_color(s["median"], colors) + [215] if measured else colors["unmeasured"][:3] + [60]
        budget = 0.0 if s is None else float(s["budget"])
        props["height"] = DISTRICT_MAX_HEIGHT_M * float(np.sqrt(min(budget / budget_cap, 1.0)))
        props["title"] = props["name"]
        if s is None:
            lines = ["No projects in view"]
        else:
            approx = f" ({int(s['approximate'])} without an exact location)" if s["approximate"] else ""
            median = ("no measured projects" if s["measured"] == 0 else
                      f"{s['median']:+.1f}% (median of {int(s['measured'])} measured projects)")
            lines = [f"{int(s['projects']):,} projects in view{approx}", f"Total budget: {c.money(budget)}",
                     f"Median slip: {median}"]
        props["body"] = "\n".join(lines + [f"Click to show only {props['borough']}"])
    return pdk.Layer("GeoJsonLayer", data=districts, id="districts", pickable=True, filled=True, extruded=True,
                     wireframe=True, get_fill_color="properties.fill", get_elevation="properties.height",
                     get_line_color=colors["line"] + [90])


def view_state(geo, selected):
    """Fly to a borough when exactly one is selected; otherwise show the five boroughs."""
    if len(selected) == 1 and selected[0] in c.BOROUGHS:
        props = geo["features"][c.BOROUGHS.index(selected[0])]["properties"]
        return pdk.ViewState(latitude=props["center_lat"], longitude=props["center_lon"], zoom=props["zoom"],
                             pitch=PITCH)
    return pdk.ViewState(**CITY_VIEW, pitch=PITCH)


def legend_html(mode, height_by, highlight, show_unmeasured, colors):
    """One line of color keys, plus a line on what the size of each shape means."""
    chip = ('<span style="display:inline-flex;align-items:center;margin-left:12px">'
            '<span style="width:11px;height:11px;border-radius:{};background:{};margin-right:5px"></span>'
            '{}</span>')
    if highlight:
        keys = [chip.format("3px", "rgb(0,229,255)", "chosen for oversight"),
                chip.format("3px", "rgba(190,192,196,0.45)", "everything else (faded)")]
    elif mode == "Projects":
        keys = [chip.format("3px", color, group.lower()) for group, color in zip(c.SLIP_GROUPS, colors["slip"])]
        if show_unmeasured:
            dot = "rgba({},{},{},0.8)".format(*colors["unmeasured"][:3])
            keys.append(chip.format("50%", dot, "no measured slip yet (dot)"))
    else:
        ramp = ", ".join(colors["slip"][1:])
        keys = [chip.format("3px", colors["slip"][0], "on time or early"),
                '<span style="display:inline-flex;align-items:center;margin-left:12px">0%<span style="width:110px;'
                f'height:11px;border-radius:3px;margin:0 6px;background:linear-gradient(to right, {ramp})"></span>'
                f'{DISTRICT_STOPS[-1]}% or more</span>']
    label = "Slip, % of planned length:" if mode == "Projects" else "Median slip of the district's projects:"
    if mode == "Projects":
        _, _, scale_text = height_scales()[height_by]
        sizes = (f"Footprint = planned length (60 to 200 m across). Height = {height_by.lower()} on a square-root "
                 f"scale; {scale_text}.")
    else:
        sizes = "Each community district rises a little with the total budget of its projects in view."
    return (f'<div style="font-size:0.8rem;line-height:1.6"><div style="white-space:nowrap;overflow-x:auto">'
            f'<b>{label}</b>{"".join(keys)}</div><div style="opacity:0.75">{sizes}</div></div>')


def map_section(view, others, geo, districts, f, picks, colors):
    controls = st.columns([1.3, 1.9, 1.3, 1.6], vertical_alignment="bottom")
    mode = controls[0].segmented_control("Map", ["Projects", "Neighborhoods"], required=True, key="map_mode")
    projects_mode = mode == "Projects"
    height_by = controls[1].segmented_control("Block height", HEIGHT_CHOICES, required=True, key="height_by",
                                              disabled=not projects_mode)
    highlight = controls[2].toggle("Show oversight picks", key="show_picks", disabled=not projects_mode,
                                   help="Color the projects chosen on the 'Where to step in' tab cyan and fade "
                                        "the rest.") and projects_mode and len(picks) > 0
    show_unmeasured = controls[3].toggle("Show projects with no measured slip", key="show_unmeasured",
                                         disabled=not projects_mode,
                                         help="Projects with an exact location but only one forecast so far (or no "
                                              "usable dates), drawn as small grey dots.") and projects_mode
    if projects_mode:
        project, counts = project_layers(view, height_by, picks, highlight, show_unmeasured, colors)
        layers = borough_layers(geo, others["borough"].value_counts().to_dict(), f["boroughs"], colors) + project
    else:   # the raised districts cover the borough shapes, so only the labels go on top
        layers = [district_layer(districts, view, colors)]
    layers.append(borough_labels(geo, colors))
    deck = pdk.Deck(layers=layers, initial_view_state=view_state(geo, f["boroughs"]), map_provider="carto",
                    map_style=colors["basemap"], tooltip=TOOLTIP)
    event = st.pydeck_chart(deck, on_select="rerun", selection_mode="single-object", key=map_key(),
                            height=MAP_HEIGHT_PX)
    st.markdown(legend_html(mode, height_by, highlight, show_unmeasured, colors), unsafe_allow_html=True)
    if projects_mode:
        st.caption(map_caption(view, counts, show_unmeasured, highlight, picks))
    else:
        placed = view[view["district"].notna()]
        st.caption(f"{len(placed):,} of {len(view):,} projects in view fall in a known community district "
                   f"({int((~placed['exact_location']).sum()):,} of them without an exact location, placed by the "
                   "district the City lists). The rest are citywide, borough-wide or unplaced. Hover over a district "
                   "for details; click one to show only its borough.")
    show_selected_project(event, view)


def map_caption(view, counts, show_unmeasured, highlight, picks):
    exact = view["exact_location"]
    measured = int((exact & view["slip_pct"].notna()).sum())
    unmeasured = int((exact & view["slip_pct"].isna()).sum())
    approximate = int((view["lat"].notna() & ~exact).sum())
    no_point = int(view["lat"].isna().sum())
    text = (f"{measured:,} of the {len(view):,} projects in view have an exact location and a measured slip, and "
            f"are drawn as blocks. {unmeasured:,} more have an exact location but no measured slip yet "
            + ("(the grey dots). " if show_unmeasured else "(switch on 'Show projects with no measured slip' to see "
                                                           "them as dots). ")
            + f"{approximate:,} are mapped only to the middle of sites over 1 km apart (or of a whole large park) and "
              f"{no_point:,} have no location; the Neighborhoods view counts them when the City's data names their "
              "district. ")
    if highlight:
        text += (f"{counts['picks_drawn']} of the {len(picks)} oversight picks are in view with an exact location "
                 "and are cyan (picks with no measured slip stand up too). ")
    return text + "Hover for details; click a borough to show only it."


def show_selected_project(event, view):
    objects = event.get("selection", {}).get("objects", {}) if event else {}
    clicked = objects.get("projects", []) or objects.get("unmeasured", [])
    if not clicked:
        return
    row = view[view["pid"] == clicked[0].get("pid")]
    if row.empty:
        return
    r = row.iloc[0]
    slip = "not measured" if pd.isna(r["slip_pct"]) else f"{r['slip_pct']:+.0f}% of plan"
    st.info(f"**{r['project_name']}** · {r['managing_agency']}, {r['borough']} · {r['project_type']} · "
            f"budget {c.money(r['total_budget'])} · slip {slip} · {r['status']}".replace("$", "\\$"),
            icon=":material/location_on:")


# --------------------------------------------------------------------- tab
def render(p, colors):
    geo, districts = c.load_boroughs(), c.load_districts()
    apply_map_click(districts)                       # before the filter widgets are drawn
    f = filter_row(p)
    view = apply_filters(p, f)
    others = apply_filters(p, f, use_borough=False)  # for the borough tooltips
    kpi_row(view, len(p))
    picks = oversight.current_plan()["chosen"]
    map_section(view, others, geo, districts, f, picks, colors)
