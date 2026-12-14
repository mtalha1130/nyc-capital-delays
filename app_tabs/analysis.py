"""Tab 4, What's linked to delays: which agencies' projects run latest, and what our regression
associates with more delay. These are associations in past data, not causes.
"""
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from app_tabs import common as c

DEFAULTS = {"coef_group": "Type & management"}
MIN_PROJECTS = 5            # a median of fewer than 5 projects is noise, so it gets no bar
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


# ------------------------------------------------------------------ agencies
def agency_medians(p):
    """Median slip of each agency's finished and still-open projects (a bar needs 5+ projects),
    with agencies sorted from most to least slip by their still-open median."""
    d = p[p["slip_pct"].notna() & p["status"].isin(c.GROUP_NAMES)]
    g = d.groupby(["managing_agency", "status"])["slip_pct"].agg(median="median", n="size").reset_index()
    g = g[g["n"] >= MIN_PROJECTS].copy()
    g["group"] = g["status"].map(c.GROUP_NAMES)
    g["agency"] = g["managing_agency"].map(c.agency_label)
    g["label"] = g["median"].map(lambda v: f"{v:.1f}%")
    open_median = g[g["status"] == c.OPEN].set_index("agency")["median"]
    finished_median = g[g["status"] == c.FINISHED].set_index("agency")["median"]
    order = sorted(g["agency"].unique(),
                   key=lambda a: (-open_median.get(a, -np.inf), -finished_median.get(a, -np.inf)))
    return g, order


def agency_chart(p, colors):
    """Horizontal grouped bars, the value written at the end of each bar (left of a negative bar)."""
    g, order = agency_medians(p)
    low, high = min(0.0, g["median"].min()), g["median"].max()
    pad = 0.18 * (high - low)                       # room for the labels at the bar ends
    y = alt.Y("agency:N", sort=order, title=None, axis=alt.Axis(labelLimit=300))
    offset = alt.YOffset("group:N", sort=list(c.GROUP_NAMES.values()))
    x = alt.X("median:Q", title="median slip, % of planned length", axis=alt.Axis(tickCount=8),
              scale=alt.Scale(domain=[low - (pad if low < 0 else 0), high + pad]))
    color = alt.Color("group:N", scale=alt.Scale(domain=list(c.GROUP_NAMES.values()), range=colors["series"]),
                      legend=alt.Legend(orient="top", title=None))
    base = alt.Chart(g).encode(y=y, yOffset=offset, x=x)
    bars = base.mark_bar(cornerRadiusEnd=3).encode(
        color=color,
        tooltip=[alt.Tooltip("agency:N", title="Agency"), alt.Tooltip("group:N", title="Projects"),
                 alt.Tooltip("median:Q", title="Median slip %", format=".1f"), alt.Tooltip("n:Q", title="n")])
    right_labels = base.transform_filter("datum.median >= 0").mark_text(
        align="left", dx=4, fontSize=11, color=colors["ink"]).encode(text="label:N")
    left_labels = base.transform_filter("datum.median < 0").mark_text(
        align="right", dx=-4, fontSize=11, color=colors["ink"]).encode(text="label:N")
    return bars + right_labels + left_labels, c.chart_height(len(order), row_px=46)


# ---------------------------------------------------------------- regression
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
    return zero + whisker + dots, c.chart_height(len(rows))


def accuracy_row(fit, held_out_n):
    """How well the regression predicts projects it never saw (the 80/20 split of Phase 3)."""
    left, middle, right = st.columns(3)
    left.metric("Held-out R²", f"{fit['test_r2']:.2f}", border=True,
                help=f"Share of the variation in slip the model explains on {held_out_n} projects it never saw "
                     "(the 20% held out in the 80/20 split).")
    middle.metric("Average miss", f"{fit['test_mae']:.1f} points", border=True,
                  help="Mean absolute error on those held-out projects, in percentage points of planned length.")
    right.metric("Always guessing the average", f"{fit['baseline_mae']:.1f} points", border=True,
                 help=f"The same test for a rule that always predicts the training average. The model's miss is "
                      f"{1 - fit['test_mae'] / fit['baseline_mae']:.1%} smaller.")


# --------------------------------------------------------------------- tab
def render(p, calc, colors):
    coefs, fit = c.load_regression()
    st.subheader("Which agencies' projects run latest")
    st.caption("Slip = how much later than planned a project finishes (or is now expected to finish), as a % of "
               "its planned length.")
    chart, height = agency_chart(p, colors)
    st.altair_chart(chart, width="stretch", height=height)
    st.caption(f"Median slip of each managing agency's projects; a bar needs at least {MIN_PROJECTS} projects. "
               "Sorted by the still-open bar. Still-open projects show slip so far, a lower bound. All projects, "
               "not filtered.")

    st.subheader("What's linked to more delay")
    st.caption("A dot further right means more delay; the line shows how sure we are (95% interval).")
    accuracy_row(fit, calc["holdout"]["n"])
    group = st.segmented_control("Terms", list(COEF_GROUPS), required=True, key="coef_group",
                                 label_visibility="collapsed")
    chart, height = regression_chart(coefs, group, colors)
    st.altair_chart(chart, width="stretch", height=height)
    st.caption(f"{COEF_GROUPS[group][2]} Our own normal-equation regression on all {fit['n']:,} measured projects. "
               "Associations, not causes.")
