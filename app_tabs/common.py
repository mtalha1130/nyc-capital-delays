"""Shared pieces of the app: file loading, number formatting, theme colors.

The app reads only app_data/ (built by code/10_build_app_data.py), so it runs without MySQL
and can be hosted on Streamlit Community Cloud. It reuses two modules from code/: the Phase 4
optimizer, and the Phase 3 regression helpers (to rebuild the calculator's design matrix).
"""
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
APP_DATA = ROOT / "app_data"
sys.path.append(str(ROOT / "code"))
import optimizer as opt  # noqa: E402  (the Phase 4 PuLP model)
import regression as reg  # noqa: E402  (the Phase 3 normal-equation helpers)

REPO = "https://github.com/mtalha1130/nyc-capital-delays/blob/main"
BOROUGHS = opt.BOROUGHS                     # same order as the features in app_data/boroughs.geojson
OPEN, FINISHED = "open: still in progress", "finished during tracking"
GROUP_NAMES = {FINISHED: "Finished during tracking", OPEN: "Still open (slip so far)"}
DAYS_PER_MONTH = 365.25 / 12
AGENCY_NAMES = {"DPR": "Parks and Recreation", "DDC": "Design and Construction", "DEP": "Environmental Protection",
                "DCAS": "Citywide Administrative Services", "EDC": "Economic Development Corporation",
                "DOT": "Transportation", "FDNY": "Fire Department", "NYPD": "Police Department",
                "DSNY": "Sanitation", "DHS": "Homeless Services", "CUNY": "City University of New York",
                "DOC": "Correction", "DOHMH": "Health and Mental Hygiene"}

# Map colors: four slip groups. Only late projects should stand out, so on-time projects are
# grey and the delay groups get more visible as the delay grows (no green, so no red-green
# pair). The light map goes from pale to dark red; on the dark map the order is reversed in
# lightness (dim grey -> bright coral red), so the worst projects are always the most visible.
# Dark steps checked with scratch OKLab code: lightness 0.41 / 0.50 / 0.62 / 0.74, and every
# neighboring pair stays at least 9 apart (x100) under simulated color-blindness.
SLIP_GROUPS = ["On time or early", "Under 25% late", "25-100% late", "More than double"]
NOT_MEASURED = "Not measured"
CARTO = "https://basemaps.cartocdn.com/gl/{}-nolabels-gl-style/style.json"
PALETTE = {
    "light": {"slip": ["#8a8f98", "#fdd49e", "#fc8d59", "#d7301f"],
              "series": ["#2a78d6", "#eb6834"], "muted": "#898781", "axis": "#c3c2b7", "surface": "#ffffff",
              "ink": "#31333f", "basemap": CARTO.format("positron"), "line": [70, 76, 86], "line_alpha": 170,
              "label": [45, 49, 56], "halo": [255, 255, 255], "unmeasured": [120, 124, 130, 200],
              "faded": [190, 192, 196, 26]},
    "dark": {"slip": ["#464b53", "#7f5a33", "#c76a2a", "#ff7d7d"],
             "series": ["#3987e5", "#d95926"], "muted": "#898781", "axis": "#4a4a46", "surface": "#0e1117",
             "ink": "#fafafa", "basemap": CARTO.format("dark-matter"), "line": [255, 255, 255], "line_alpha": 140,
             "label": [255, 255, 255], "halo": [14, 17, 23], "unmeasured": [150, 154, 160, 190],
             "faded": [205, 207, 211, 26]},
}


# --------------------------------------------------------------- formatting
def money(v):
    if pd.isna(v):
        return "not reported"
    if abs(v) >= 1e9:
        return f"${v / 1e9:,.2f}B"
    if abs(v) >= 1e6:
        return f"${v / 1e6:,.1f}M"
    return f"${v / 1e3:,.0f}K"


def share(x):
    return "–" if pd.isna(x) else f"{100 * x:.1f}%"


def agency_label(code):
    """'DDC' -> 'Design and Construction (DDC)'; codes without a known name stay as they are."""
    return f"{AGENCY_NAMES[code]} ({code})" if code in AGENCY_NAMES else code


def rgb(hex_color):
    h = hex_color.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def slip_group(slip_pct):
    """The map's color group for a slip % (more than double = over 100% of the planned length)."""
    if pd.isna(slip_pct):
        return NOT_MEASURED
    if slip_pct <= 0:
        return SLIP_GROUPS[0]
    if slip_pct < 25:
        return SLIP_GROUPS[1]
    return SLIP_GROUPS[2] if slip_pct <= 100 else SLIP_GROUPS[3]


def chart_height(rows, row_px=28):
    """Pixel height for a chart with one row per category, plus room for legend and axis.
    Passed to st.altair_chart: Streamlit did not keep the height set inside the chart."""
    return max(220, rows * row_px + 100)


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
def load_regression():
    coefs = pd.read_csv(APP_DATA / "regression_coefficients.csv")
    fit = json.loads((APP_DATA / "regression_summary.json").read_text(encoding="utf-8"))
    return coefs, fit


@st.cache_data
def load_calculator():
    return json.loads((APP_DATA / "calculator_model.json").read_text(encoding="utf-8"))


@st.cache_data
def load_control_chart():
    return pd.read_csv(APP_DATA / "control_chart.csv", parse_dates=["release"])


def theme():
    """Colors for the active Streamlit theme (light if it can't be detected)."""
    try:
        return PALETTE["dark" if st.context.theme.type == "dark" else "light"]
    except Exception:
        return PALETTE["light"]


def keep_widget_state(defaults):
    """Streamlit forgets a widget's value when the widget is not drawn in a run, and each run
    draws only the open tab. Writing every value back into session state at the top of the
    run keeps the inputs when a visitor switches tabs and comes back (Streamlit's documented
    workaround). Widgets are then created with a key and no default of their own."""
    for key, default in defaults.items():
        st.session_state[key] = st.session_state.get(key, default)
