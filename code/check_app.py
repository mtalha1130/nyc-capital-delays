"""Check that every number the app shows matches its label.

Opens each tab with Streamlit's AppTest (no browser, no MySQL), then recomputes the numbers
independently from app_data/ with plain pandas and compares them with the text on screen.
The optimizer itself is not re-derived (PuLP is the model); the numbers built from its picks
are. Run from the repo root (exits with an error if anything doesn't match):

    python code/check_app.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
APP_DATA = ROOT / "app_data"
sys.path.insert(0, str(ROOT / "code"))
import optimizer as opt  # noqa: E402

OPEN, FINISHED = "open: still in progress", "finished during tracking"
REMOVED_LABELS = ["Budget-weighted delay avoided", "Value of one more staff hour", "Effectiveness (e)",
                  "Median slip, finished", "Run optimizer"]
problems = []


def check(name, shown, expected):
    ok = shown == expected
    print(f"{'ok ' if ok else 'BAD'}  {name}: shown {shown!r}" + ("" if ok else f", expected {expected!r}"))
    if not ok:
        problems.append(name)


def contains(name, text, expected_piece):
    ok = expected_piece in text
    print(f"{'ok ' if ok else 'BAD'}  {name}: {expected_piece!r} {'is' if ok else 'is NOT'} on screen")
    if not ok:
        problems.append(name)


def money(v):
    return f"${v / 1e9:,.2f}B" if abs(v) >= 1e9 else f"${v / 1e6:,.1f}M" if abs(v) >= 1e6 else f"${v / 1e3:,.0f}K"


def open_tab(tab):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300)
    at.query_params["tab"] = tab
    at.run()
    if at.exception:
        problems.append(f"{tab}: the tab raised an error")
        print(f"BAD  {tab}: {at.exception[0].value}")
    return at


def all_text(at):
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption]
    parts += [f"{m.label} {m.value}" for m in at.metric] + [s.label for s in at.slider]
    return "\n".join(parts)


def metric(at, label):
    return next(m.value for m in at.metric if m.label == label)


# ------------------------------------------------------------------ the data
p = pd.read_parquet(APP_DATA / "projects.parquet")
calc = json.loads((APP_DATA / "calculator_model.json").read_text(encoding="utf-8"))
fit = json.loads((APP_DATA / "regression_summary.json").read_text(encoding="utf-8"))
measured = p[p["slip_pct"].notna()]


def check_map():
    print("\n--- Map (no filters)")
    at = open_tab("Map")
    open_slip = measured.loc[measured["status"] == OPEN, "slip_pct"]
    finished = measured[measured["status"] == FINISHED]
    check("Projects in view", metric(at, "Projects in view"), f"{len(p):,}")
    check("Finishing late", metric(at, "Finishing late"), f"{100 * (measured['slip_days'] > 0).mean():.1f}%")
    check("Median slip so far, open", metric(at, "Median slip so far, open"), f"{open_slip.median():.1f}%")
    check("Finished late", metric(at, "Finished late"), f"{100 * (finished['slip_days'] > 0).mean():.1f}%")
    check("Budget in view", metric(at, "Budget in view"), money(p["total_budget"].sum()))
    text = all_text(at)
    exact = p["exact_location"]
    contains("blocks drawn", text, f"{int((exact & p['slip_pct'].notna()).sum()):,} of the {len(p):,} projects in view")
    contains("exact but unmeasured", text, f"{int((exact & p['slip_pct'].isna()).sum()):,} more have an exact location")
    contains("approximate", text, f"{int((p['lat'].notna() & ~exact).sum()):,} are mapped only to the middle")
    contains("no location", text, f"{int(p['lat'].isna().sum()):,} have no location")
    contains("largest budget in the legend", "".join(m.value for m in at.markdown),
             money(p.loc[exact, "total_budget"].max()))
    return text


def predict_expected():
    """The default inputs and the calculator's answer, recomputed by hand from the JSON
    (intercept + one coefficient per input + z-score terms for budget and length)."""
    spec, coef = calc["spec"], dict(zip(calc["columns"], calc["coefficients"]))
    levels = spec["levels"]
    m = measured[(measured["total_budget"] > 0) & (measured["planned_days"] > 0)]
    type_group = m["project_type"].where(m["project_type"].isin(levels["type_group"]), "Other").mode()[0]
    agency = m["managing_agency"].where(m["managing_agency"].isin(levels["agency_group"]), "Other").mode()[0]
    boroughs = ["Manhattan", "Bronx", "Brooklyn", "Queens", "Staten Island", "Citywide"]
    borough = m.loc[m["borough"].isin(boroughs), "borough"].mode()[0]
    budget = round(m["total_budget"].median() / 1e6, 1) * 1e6
    years = round(m["planned_days"].median() / 365.25 * 2) / 2

    def z(name, value):
        low, high = spec["limits"][name]
        return (min(max(value, low), high) - spec["means"][name]) / spec["sds"][name]

    value = (coef["intercept"] + coef["is_open = True"] + coef.get(f"type_group = {type_group}", 0)
             + coef.get(f"agency_group = {agency}", 0) + coef.get(f"borough_group = {borough}", 0)
             + coef["log_budget"] * z("log_budget", np.log10(budget))
             + coef["log_planned_years"] * z("log_planned_years", np.log10(years)))
    return value, years


def check_predict():
    print("\n--- Predict (default inputs)")
    at = open_tab("Predict")
    value, years = predict_expected()
    h = calc["holdout"]
    months = round(value / 100 * years * 12)
    share_lower = (np.array(calc["scenario_estimates"]) < value).mean()
    text = all_text(at)
    check("Estimated slip so far", metric(at, "Estimated slip so far"), f"{abs(months)} months late")
    contains("percent of planned length", text, f"**{value:+.0f}%** of its planned length")
    contains("rank", text, f"More delay-prone than {share_lower:.0%} of tracked City projects")
    low, high = value + h["error_q25"], value + h["error_q75"]
    contains("typical range (%)", text, f"({low:+.0f}% to {high:+.0f}%)")
    contains("accuracy line", text, f"Tested on {h['n']} past projects it never saw, the model was off by "
                                    f"{h['mae']:.1f} points of planned length on average; always guessing the "
                                    f"average was off by {h['baseline_mae']:.1f}")
    return text


def check_oversight():
    print("\n--- Where to step in (default assumptions)")
    at = open_tab("Where to step in")
    pool = opt.candidate_pool(p.assign(phase=p["phase"].fillna("Unknown")))
    best = opt.solve(pool)
    more = opt.solve(pool, staff_hours=opt.DEFAULTS["staff_hours"] + 100)
    free = opt.solve(pool, min_per_borough=0)
    weight = pool["predicted_slip_pct"] / 100 * pool["total_budget"]
    covered = lambda pids: weight[pool["pid"].isin(pids)].sum() / weight.sum()  # noqa: E731
    picks = pool[pool["pid"].isin(best["chosen"])]
    months = (picks["predicted_slip_pct"] / 100 * picks["planned_days"] / (365.25 / 12)).sum()
    text = all_text(at)
    contains("headline", text, f"### {len(picks)} projects to watch first")
    contains("pool size", text, f"from the {len(pool):,} open projects predicted to slip at least 25%")
    check("Share of at-risk delay covered", metric(at, "Share of at-risk delay covered"),
          f"{covered(best['chosen']):.1%}")
    check("Predicted delay", metric(at, "Their predicted delay, project-months"), f"{months:,.0f}")
    check("100 more hours", metric(at, "With 100 more staff hours"),
          f"+{100 * (covered(more['chosen']) - covered(best['chosen'])):.1f} points")
    contains("months avoided", text, f"about {opt.DEFAULTS['effectiveness'] * months:,.0f} project-months")
    for_minimum = len(set(best["chosen"]) - set(free["chosen"]))
    contains("borough-minimum picks", text, f"{for_minimum} of {len(picks)} picks are there for the borough minimum")
    contains("picks with an exact location", text,
             f"{int(picks['exact_location'].sum())} of {len(picks)} have an exact location")
    return text


def check_analysis():
    print("\n--- What's linked to delays")
    at = open_tab("What's linked to delays")
    check("Held-out R2", metric(at, "Held-out R²"), f"{fit['test_r2']:.2f}")
    check("Average miss", metric(at, "Average miss"), f"{fit['test_mae']:.1f} points")
    check("Guessing the average", metric(at, "Always guessing the average"), f"{fit['baseline_mae']:.1f} points")
    # the agency bars: the app's table vs. an independent groupby
    sys.path.insert(0, str(ROOT))
    from app_tabs import analysis
    shown, _ = analysis.agency_medians(p)
    d = measured[measured["status"].isin([OPEN, FINISHED])]
    g = d.groupby(["managing_agency", "status"])["slip_pct"].agg(["median", "size"])
    g = g[g["size"] >= analysis.MIN_PROJECTS]
    mine = {(a, s): f"{v:.1f}%" for (a, s), v in g["median"].items()}
    theirs = dict(zip(zip(shown["managing_agency"], shown["status"]), shown["label"]))
    check("agency bar values", theirs, mine)
    return all_text(at)


def check_about():
    print("\n--- About the data")
    at = open_tab("About the data")
    text = all_text(at)
    exact, mapped = int(p["exact_location"].sum()), int(p["lat"].notna().sum())
    for piece in [f"{len(p):,} City capital projects", f"{len(measured):,} projects", f"{exact:,} projects have an exact",
                  f"{mapped - exact:,}", f"{len(p) - mapped:,} have no location",
                  f"R² {fit['test_r2']:.2f}", f"{calc['holdout']['mae']:.1f} points"]:
        contains(f"About: {piece}", text, piece)
    return text


if __name__ == "__main__":
    texts = [check_map(), check_predict(), check_oversight(), check_analysis(), check_about()]
    print("\n--- Removed labels")
    for label in REMOVED_LABELS:
        found = any(label in t for t in texts)
        print(f"{'BAD' if found else 'ok '}  {label!r} {'still appears' if found else 'is gone'}")
        if found:
            problems.append(f"removed label still shown: {label}")
    print(f"\n{len(problems)} problem(s)" + (": " + "; ".join(problems) if problems else ""))
    sys.exit(1 if problems else 0)
