"""Tab 3, Where to step in: which projects should get extra oversight first?

Runs the Phase 4 PuLP model (code/optimizer.py) with the staff hours chosen here. The model
picks open, at-risk projects to maximize budget-weighted predicted delay (predicted slip % x
budget, times an assumed effectiveness that is the same for every project, so it never changes
the picks). That weighted score is not money saved, so the results are shown in plain units:
the share of at-risk delay covered, the picks' predicted delay in project-months, and what 100
more staff hours would add. The tab ends with the control chart: the evidence that slipping is
the system's normal behavior, which is why a process change such as targeted oversight is needed.
"""
import altair as alt
import pandas as pd
import streamlit as st

from app_tabs import common as c

opt = c.opt
DEFAULTS = {"o_hours": opt.DEFAULTS["staff_hours"], "o_min": opt.DEFAULTS["min_per_borough"],
            "o_cap": round(100 * opt.DEFAULTS["agency_cap_share"])}
EFFECT = opt.DEFAULTS["effectiveness"]      # assumed share of a project's predicted delay that oversight trims
EXTRA_HOURS = 100
AT_RISK = opt.DEFAULTS["at_risk_min_slip_pct"]


# --------------------------------------------------------------------- model
@st.cache_data(show_spinner="Solving with PuLP...")
def run_plan(staff_hours, min_per_borough, agency_cap_pct):
    """Solve the Phase 4 model, then twice more: with 100 more hours (what extra time would
    add) and with no borough minimum (which picks are there only because of that rule)."""
    pool = opt.candidate_pool(c.load_projects())
    args = {"staff_hours": staff_hours, "min_per_borough": min_per_borough, "agency_cap_share": agency_cap_pct / 100}
    best = opt.solve(pool, **args)
    plan = {"feasible": best["has_solution"], "status": best["status"], "pool": len(pool), "chosen": [],
            "staff_hours": staff_hours, "min_per_borough": min_per_borough}
    if not best["has_solution"]:
        return plan
    more = opt.solve(pool, **{**args, "staff_hours": staff_hours + EXTRA_HOURS})
    free = opt.solve(pool, **{**args, "min_per_borough": 0}) if min_per_borough else best
    # budget-weighted predicted delay: the model's objective without the assumed effectiveness,
    # which multiplies every project the same and cancels out of any share
    weight = pool["predicted_slip_pct"] / 100 * pool["total_budget"]
    pool = pool.assign(weight=weight, months=pool["predicted_slip_days"] / c.DAYS_PER_MONTH,
                       value_rank=(weight / pool["hours"]).rank(ascending=False, method="min").astype(int),
                       for_minimum=~pool["pid"].isin(free["chosen"]))
    picks = pool[pool["pid"].isin(best["chosen"])].sort_values("value_rank")
    covered = lambda pids: float(pool.loc[pool["pid"].isin(pids), "weight"].sum() / pool["weight"].sum())  # noqa: E731
    plan.update(chosen=[int(x) for x in picks["pid"]], picks=picks.reset_index(drop=True), gap=best["gap_rel"],
                hours_used=float(picks["hours"].sum()), coverage=covered(best["chosen"]),
                coverage_more=covered(more["chosen"]) if more["has_solution"] else None,
                months=float(picks["months"].sum()))
    return plan


def current_plan():
    """The plan for the inputs on this tab (kept in session state, so the header and the Map
    tab show the same picks)."""
    s = st.session_state
    return run_plan(s.get("o_hours", DEFAULTS["o_hours"]), s.get("o_min", DEFAULTS["o_min"]),
                    s.get("o_cap", DEFAULTS["o_cap"]))


# -------------------------------------------------------------------- panels
def inputs_panel():
    st.markdown("**Staff time for extra oversight**")
    st.slider("Staff hours available", 500, 10_000, step=100, key="o_hours",
              help="2,000 hours is about 1.25 full-time analysts for a year (our default assumption).")
    with st.expander("More assumptions"):
        st.slider("Minimum projects per borough", 0, 5, key="o_min", help="So no borough is left out.")
        st.slider("Max share of hours for one agency", 20, 100, step=5, format="%d%%", key="o_cap")
        st.caption("Review hours per project: 40 / 80 / 120 / 200 for budgets under \\$5M / \\$5-25M / "
                   "\\$25-100M / over \\$100M.")
    st.caption(f"We assume oversight trims {EFFECT:.0%} of a project's predicted delay. That is an assumption, not "
               "a measurement: it sets the months avoided below, but not which projects are picked. Every input "
               "on this tab is an assumption.")


def results_panel(plan):
    n = len(plan["chosen"])
    st.markdown(f"### {n} projects to watch first")
    st.caption(f"Using {plan['hours_used']:,.0f} of {plan['staff_hours']:,} staff hours. Chosen by our PuLP model from "
               f"the {plan['pool']:,} open projects predicted to slip at least {AT_RISK}% of their planned length.")
    left, middle, right = st.columns(3)
    left.metric("Share of at-risk delay covered", f"{plan['coverage']:.1%}", border=True,
                help=f"These {n} projects' share of the predicted delay of all {plan['pool']:,} at-risk projects, with "
                     "each project's delay weighted by its budget (predicted slip % x budget, the quantity the "
                     "model maximizes).")
    middle.metric("Their predicted delay, project-months", f"{plan['months']:,.0f}", border=True,
                  help="Predicted slip % x planned length, added up over the picks (predictions from our Phase 3 "
                       "regression).")
    gain = None if plan["coverage_more"] is None else plan["coverage_more"] - plan["coverage"]
    right.metric(f"With {EXTRA_HOURS} more staff hours", "–" if gain is None else f"+{100 * gain:.1f} points",
                 border=True,
                 help=f"Share covered with {plan['staff_hours'] + EXTRA_HOURS:,} hours minus the share with "
                      f"{plan['staff_hours']:,}, from solving the model again.")
    st.caption(f"If oversight trims {EFFECT:.0%} of their predicted delay, about {EFFECT * plan['months']:,.0f} "
               "project-months of delay would be avoided.")


def why_short(r):
    return f"{r.borough} minimum" if r.for_minimum else f"Value per hour (#{r.value_rank})"


def why_panel(r, plan):
    """r: one pick, as a row from itertuples()."""
    if r.for_minimum:
        reason = (f"Added to give {r.borough} its minimum of {plan['min_per_borough']} projects. Without that rule, "
                  "the model would spend these hours on other projects.")
    else:
        reason = (f"Picked on value: it ranks #{r.value_rank} of {plan['pool']:,} at-risk projects by budget-weighted "
                  "predicted delay per review hour.")
    budget = c.money(r.total_budget).replace("$", "\\$")       # "$" would start a math formula in markdown
    with st.container(border=True):
        st.markdown(f"**Why this project?** {r.project_name.replace('$', '')}")
        st.markdown(f"- **Predicted slip:** {r.predicted_slip_pct:.0f}% of its planned length, about {r.months:.0f} "
                    "months (our Phase 3 regression; this is the optimizer's input).\n"
                    f"- **Budget:** {budget} · **review time:** {r.hours} hours · "
                    f"{c.agency_label(r.managing_agency)}, {r.borough}, {r.phase} phase.\n"
                    f"- **Why:** {reason}")


def picks_section(p, plan):
    picks = plan["picks"]
    st.markdown("**The projects, best value per staff hour first.** Select a row to see why it was picked.")
    table = pd.DataFrame({
        "Project": picks["project_name"], "Why picked": [why_short(r) for r in picks.itertuples()],
        "Agency": picks["managing_agency"], "Borough": picks["borough"],
        "Budget": picks["total_budget"].map(c.money),
        "Predicted slip": picks["predicted_slip_pct"].map(lambda v: f"{v:.0f}%"),
        "Months": picks["months"].map(lambda v: f"{v:.0f}"), "Review hours": picks["hours"],
        "Phase": picks["phase"], "Type": picks["project_type"]})
    event = st.dataframe(table, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                         key="picks_table")
    rows = event.selection.rows if event is not None else []
    chosen_row = picks.iloc[[rows[0] if rows else 0]]              # the selected row, or the first one
    why_panel(next(chosen_row.itertuples()), plan)
    exact = int(picks["exact_location"].sum())
    st.caption(f"Months = predicted slip % x planned length. {int(picks['for_minimum'].sum())} of {len(picks)} "
               f"picks are there for the borough minimum. {exact} of {len(picks)} have an exact location: see "
               "them on the Map tab with 'Show oversight picks'.")


# ------------------------------------------------------------- control chart
def control_chart(cc, colors):
    """p-chart of the share of open projects that slipped at each release, with classic
    3-sigma limits (dotted) and Laney p' limits (shaded band)."""
    top = max(cc["p"].max(), cc["ucl_laney"].max()) * 1.1
    cc = cc.assign(label=cc["release"].dt.strftime("%b %Y"))      # one tick per release, nothing in between
    x = alt.X("label:O", sort=list(cc["label"]), title="dashboard release", axis=alt.Axis(labelAngle=0))

    def y(field):   # every layer shares one y-axis with one title
        return alt.Y(f"{field}:Q", title="share of open projects that slipped",
                     scale=alt.Scale(domain=[0, top]), axis=alt.Axis(format="%"))

    band = alt.Chart(cc).mark_area(opacity=0.14, color=colors["muted"]).encode(x=x, y=y("lcl_laney"), y2="ucl_laney")
    classic = [alt.Chart(cc).mark_line(strokeDash=[2, 3], color=colors["muted"]).encode(x=x, y=y(limit))
               for limit in ("ucl", "lcl")]
    center = alt.Chart(cc).mark_line(color=colors["axis"], strokeWidth=1.5).encode(x=x, y=y("center"))
    line = alt.Chart(cc).mark_line(color=colors["series"][0], strokeWidth=2).encode(x=x, y=y("p"))
    dots = alt.Chart(cc).mark_circle(size=90, opacity=1, color=colors["series"][0], stroke=colors["surface"],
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


def control_summary(cc):
    outside_classic = int(((cc["p"] > cc["ucl"]) | (cc["p"] < cc["lcl"])).sum())
    outside_laney = cc[(cc["p"] > cc["ucl_laney"]) | (cc["p"] < cc["lcl_laney"])]
    laney_text = ("no release stands out, so the swings are the system's normal (common-cause) behavior: "
                  "reducing slip means changing the process, such as targeted oversight, not chasing one bad "
                  "release." if outside_laney.empty else
                  "these releases still stand out: " + ", ".join(outside_laney["release"].dt.strftime("%b %Y")) + ".")
    return (f"At each release, on average **{cc['center'].iloc[0]:.1%}** of open projects show a later finish date "
            f"than at their previous report (from {cc['p'].min():.1%} to {cc['p'].max():.1%}, about "
            f"{cc['projects'].mean():,.0f} projects compared per release). **{outside_classic} of {len(cc)}** releases "
            "fall outside the classic p-chart limits (dotted), which are only a few points wide with this many "
            "projects: releases differ by more than chance alone. Laney's p' chart (shaded band) widens the limits "
            f"for that extra variation, and {laney_text}")


def control_section(colors):
    cc = c.load_control_chart()
    st.subheader("Why step in: the slip rate is stable from release to release")
    st.markdown(control_summary(cc))
    st.altair_chart(control_chart(cc, colors), width="stretch", height=360)
    st.caption("Citywide. Each point compares projects that were open at their previous report. Solid gray line = "
               "average; dotted = classic 3-sigma limits; shaded = Laney p' limits.")


# --------------------------------------------------------------------- tab
def render(p, colors):
    plan = current_plan()
    left, right = st.columns([1, 2.3], gap="large")
    with left:
        inputs_panel()
    with right:
        if plan["feasible"]:
            results_panel(plan)
        else:
            st.warning(f"No feasible plan ({plan['status']}): {plan['min_per_borough']} projects in each borough "
                       f"need more than {plan['staff_hours']:,} staff hours. Add hours or lower the minimum.")
    if plan["feasible"]:
        picks_section(p, plan)
    control_section(colors)
