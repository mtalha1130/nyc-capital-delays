"""Tab 1, Predict: how late is a project like this likely to run?

A visitor describes a project with five inputs. The estimate comes from our own normal-equation
regression (code/regression.py), refit on just those inputs by code/08_analyze.py and saved in
app_data/calculator_model.json. The model also knows how long each project has been tracked and
whether it is still open; the calculator holds those at one scenario (still open, first reported
in 2023), so the answer is slip so far after about three years of tracking: a lower bound.
"""
import numpy as np
import pandas as pd
import streamlit as st

from app_tabs import common as c

SIMILAR_K = 20                  # how many similar past projects to list
THIN_DATA = 10                  # warn when fewer past projects share the chosen type and agency
BOROUGH_CHOICES = ["Manhattan", "Bronx", "Brooklyn", "Queens", "Staten Island", "Citywide"]
# Similar projects: closeness in budget and planned length (in standard deviations), and a
# different agency or borough counts as this much farther away.
AGENCY_PENALTY, BOROUGH_PENALTY = 1.0, 0.5
SCENARIO = "still underway after about three years of tracking"


# -------------------------------------------------------------------- model
def model_groups(p, calc):
    """Each project's groups as the model sees them: rarer types and agencies count as "Other"."""
    levels = calc["spec"]["levels"]
    return pd.DataFrame({
        "type_group": p["project_type"].where(p["project_type"].isin(levels["type_group"]), "Other"),
        "agency_group": p["managing_agency"].where(p["managing_agency"].isin(levels["agency_group"]), "Other"),
        "borough_group": p["borough"]}, index=p.index)


def defaults(p, calc):
    """Starting inputs: the most common type, agency and borough among measured projects, with
    their median budget and planned length."""
    m = p[p["slip_pct"].notna() & (p["total_budget"] > 0) & (p["planned_days"] > 0)]
    g = model_groups(m, calc)
    return {"c_type": g["type_group"].mode()[0], "c_agency": g["agency_group"].mode()[0],
            "c_borough": m.loc[m["borough"].isin(BOROUGH_CHOICES), "borough"].mode()[0],
            "c_budget": round(m["total_budget"].median() / 1e6, 1),
            "c_years": round(m["planned_days"].median() / 365.25 * 2) / 2}


def estimate(calc, inputs):
    """The calculator's estimate (slip so far, % of planned length) and each term's share of
    it. One row of X is built with the same code as the fit (regression.build_X)."""
    row = pd.DataFrame([{"type_group": inputs["type_group"], "agency_group": inputs["agency_group"],
                         "borough_group": inputs["borough"], "log_budget": np.log10(inputs["budget"]),
                         "log_planned_years": np.log10(inputs["years"]), **calc["scenario"]}])
    X = c.reg.build_X(row, calc["spec"], {})[calc["columns"]]
    terms = pd.Series(X.iloc[0].to_numpy() * np.array(calc["coefficients"]), index=calc["columns"])
    return float(terms.sum()), terms


def rank(calc, value):
    """Share of the tracked projects whose own estimate (same scenario) is lower than this one."""
    return float((np.array(calc["scenario_estimates"]) < value).mean())


# ------------------------------------------------------------------ wording
def late_text(months):
    m = round(months)
    if m == 0:
        return "On time"
    return f"{abs(m)} month{'s' if abs(m) != 1 else ''} {'late' if m > 0 else 'early'}"


def months_range(low, high):
    low, high = round(low), round(high)
    if low >= 0:
        return f"{low} to {high} months late"
    if high <= 0:
        return f"{-high} to {-low} months early"
    return f"{-low} months early to {high} months late"


def to_months(pct, years):
    return pct / 100 * years * 12


# -------------------------------------------------------------------- panels
def input_panel(p, calc):
    levels = calc["spec"]["levels"]
    other_types = sorted(set(p["project_type"]) - set(levels["type_group"]))
    other_agencies = sorted(set(p["managing_agency"]) - set(levels["agency_group"]))
    types = sorted(t for t in levels["type_group"] if t != "Other") + ["Other"]
    agencies = sorted((a for a in levels["agency_group"] if a != "Other"), key=c.agency_label) + ["Other"]
    st.markdown("**Describe a project**")
    project_type = st.selectbox(
        "Project type", types, key="c_type",
        format_func=lambda t: f"Other ({', '.join(x.replace('Other / ', '') for x in other_types)})"
        if t == "Other" else t)
    agency = st.selectbox("Managing agency", agencies, key="c_agency",
                          format_func=lambda a: f"Other ({', '.join(other_agencies)})" if a == "Other"
                          else c.agency_label(a))
    borough = st.selectbox("Borough", BOROUGH_CHOICES, key="c_borough")
    budget = st.number_input("Budget ($ millions)", min_value=0.1, max_value=1000.0, step=1.0, format="%.1f",
                             key="c_budget")
    years = st.slider("Planned length (years)", 0.5, 15.0, step=0.5, format="%.1f", key="c_years")
    return {"type_group": project_type, "agency_group": agency, "borough": borough, "budget": budget * 1e6,
            "years": years}


def answer_panel(calc, inputs, value):
    h = calc["holdout"]
    share_lower = rank(calc, value)
    months = to_months(value, inputs["years"])
    low, high = value + h["error_q25"], value + h["error_q75"]
    color = "red" if share_lower >= 0.75 else "orange" if share_lower >= 0.5 else "gray"
    st.badge(f"More delay-prone than {share_lower:.0%} of tracked City projects", color=color,
             icon=":material/speed:")
    st.metric("Estimated slip so far", late_text(months),
              help=f"Our regression's estimate for a project {SCENARIO}: {value:+.1f}% of the planned length "
                   f"({inputs['years']:g} years). The ranking compares it with the {len(calc['scenario_estimates']):,} "
                   f"projects the model learned from, each run through this calculator the same way: "
                   f"{share_lower:.0%} of them get a lower estimate.")
    st.markdown(f"**{value:+.0f}%** of its planned length: the model's average for projects like this that are "
                f"{SCENARIO}. They are not finished yet, so the final delay is likely larger.")
    st.markdown(f"**Typical range:** {months_range(to_months(low, inputs['years']), to_months(high, inputs['years']))} "
                f"({low:+.0f}% to {high:+.0f}%). For half of the projects the model never saw, the real slip landed "
                f"within this band around its estimate ({h['error_q25']:+.1f} to {h['error_q75']:+.1f} points).")
    st.caption(f"How good is this? Tested on {h['n']} past projects it never saw, the model was off by "
               f"{h['mae']:.1f} points of planned length on average; always guessing the average was off by "
               f"{h['baseline_mae']:.1f}. Estimates describe projects like this one (associations in past data), "
               "not what will happen to a particular project.")


def input_notes(p, calc, inputs):
    """Say when the estimate stands on thin data or when an input is outside the model's range."""
    g = model_groups(p[p["slip_pct"].notna()], calc)
    n = int(((g["type_group"] == inputs["type_group"]) & (g["agency_group"] == inputs["agency_group"])).sum())
    if n < THIN_DATA:
        few = "No past project combines" if n == 0 else f"Only {n} past project{'s' if n > 1 else ''} combine"
        st.warning(f"{few} this type and managing agency, so the estimate leans on what the model learned from "
                   "other projects.", icon=":material/info:")
    limits = calc["spec"]["limits"]
    budget_low, budget_high = (10 ** v for v in limits["log_budget"])
    years_low, years_high = (10 ** v for v in limits["log_planned_years"])
    notes = []
    if not budget_low <= inputs["budget"] <= budget_high:
        notes.append(f"budgets count only between {c.money(budget_low)} and {c.money(budget_high)}")
    if not years_low <= inputs["years"] <= years_high:
        notes.append(f"planned lengths count only between {years_low:.1f} and {years_high:.1f} years")
    if notes:
        st.caption(("The model caps the most extreme 1% of projects, so " + " and ".join(notes) + ".")
                   .replace("$", "\\$"))


def similar_projects(p, calc, inputs, k=SIMILAR_K):
    """The k past projects most like the inputs, from the estimate's own scenario (still open,
    first reported in 2023), so their slip so far is comparable with the estimate: projects
    first reported later have had less time to slip. Same type when there are enough, then
    closest in budget and planned length, with the same agency and borough counting as closer.
    Returns them plus whether the type had to be widened."""
    year = calc["scenario"]["first_report_year"]
    pool = p[(p["status"] == c.OPEN) & p["slip_pct"].notna() & (p["first_report_year"] == year)
             & (p["total_budget"] > 0) & (p["planned_days"] > 0)]
    g = model_groups(pool, calc)
    same_type = g["type_group"] == inputs["type_group"]
    widened = same_type.sum() < k
    if not widened:
        pool, g = pool[same_type], g[same_type]
    sds = calc["spec"]["sds"]
    distance = (((np.log10(pool["total_budget"]) - np.log10(inputs["budget"])) / sds["log_budget"]) ** 2
                + ((np.log10(pool["planned_days"] / 365.25) - np.log10(inputs["years"]))
                   / sds["log_planned_years"]) ** 2
                + AGENCY_PENALTY * (g["agency_group"] != inputs["agency_group"])
                + BOROUGH_PENALTY * (g["borough_group"] != inputs["borough"]))
    return pool.assign(distance=distance).nsmallest(k, "distance"), widened


def similar_section(p, calc, inputs):
    near, widened = similar_projects(p, calc, inputs)
    year = calc["scenario"]["first_report_year"]
    st.subheader(f"The {len(near)} most similar past projects")
    kind = "projects" if widened else "projects of the same type"
    st.caption(f"Real {kind} that, like the estimate, are still open after being tracked since {year}, closest "
               "in budget and planned length (the same agency and borough count as closer)."
               + (f" Fewer than {SIMILAR_K} such projects share this type, so other types are included."
                  if widened else ""))
    months = near["slip_days"] / c.DAYS_PER_MONTH
    table = pd.DataFrame({
        "Project": near["project_name"], "Agency": near["managing_agency"], "Borough": near["borough"],
        "Type": near["project_type"], "Phase": near["phase"], "Budget": near["total_budget"].map(c.money),
        "Planned length": (near["planned_days"] / 365.25).map(lambda v: f"{v:.1f} yrs"),
        "Slip so far": near["slip_pct"].map(lambda v: f"{v:+.0f}%"),
        "Months late so far": months.map(lambda v: f"{v:+.0f}")})
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption(f"These {len(near)} projects have slipped {near['slip_pct'].mean():+.0f}% of their planned length "
               f"on average so far (median {near['slip_pct'].median():+.0f}%), or {months.mean():+.0f} months on "
               f"average (median {months.median():+.0f}).")


def breakdown(calc, inputs, terms, value):
    """Each input's part of the estimate: the reference project, then one term per input."""
    spec = calc["spec"]
    ref = spec["references"]
    typical_budget = 10 ** spec["means"]["log_budget"]
    typical_years = 10 ** spec["means"]["log_planned_years"]
    rows = [
        (f"Starting point: a {ref['type_group']} project managed by {c.agency_label(ref['agency_group'])} in "
         f"{ref['borough_group']}, with a typical budget ({c.money(typical_budget)}) and planned length "
         f"({typical_years:.1f} years), {SCENARIO}", terms["intercept"] + terms.get("is_open = True", 0.0)),
        (f"Project type: {inputs['type_group']}", terms.get(f"type_group = {inputs['type_group']}", 0.0)),
        (f"Managing agency: {c.agency_label(inputs['agency_group'])}",
         terms.get(f"agency_group = {inputs['agency_group']}", 0.0)),
        (f"Borough: {inputs['borough']}", terms.get(f"borough_group = {inputs['borough']}", 0.0)),
        (f"Budget: {c.money(inputs['budget'])}", terms["log_budget"]),
        (f"Planned length: {inputs['years']:g} years", terms["log_planned_years"]),
        ("Estimate", value)]
    with st.expander("How this estimate is built"):
        st.caption("The regression adds one term per input to a starting point, in percentage points of planned "
                   "length. A term of 0 means the input is the starting point's own value.")
        st.dataframe(pd.DataFrame(rows, columns=["Part of the estimate", "Points"]).style.format({"Points": "{:+.1f}"}),
                     hide_index=True, width="stretch")


# --------------------------------------------------------------------- tab
def render(p, calc):
    left, right = st.columns([1, 1.6], gap="large")
    with left:
        inputs = input_panel(p, calc)
    value, terms = estimate(calc, inputs)
    with right:
        answer_panel(calc, inputs, value)
        input_notes(p, calc, inputs)
    similar_section(p, calc, inputs)
    breakdown(calc, inputs, terms, value)
