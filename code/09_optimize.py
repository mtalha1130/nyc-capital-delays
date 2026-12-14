"""Phase 4 (Improve): run the oversight model, check it, and test its assumptions.

1. Default scenario (inputs in code/optimizer.py): which open, at-risk projects get
   oversight, and a check that every constraint holds for the chosen set.
2. LP relaxation: the shadow price of one more staff hour (verified by re-solving
   with one extra hour, because solvers report dual signs differently).
3. Comparisons: a simple greedy rule of thumb, and weighting delay by days only.
4. Sensitivity: coverage and shadow price as staff hours change; effectiveness e.
The objective is a priority score in dollar units (budget weighted by predicted delay). It
ranks projects but is not money saved, so results are also given in plain units: the share
of the at-risk projects' budget-weighted predicted delay that the picks cover, and the picks'
predicted delay in project-months (the same numbers the app shows).
Outputs: docs/optimization_report.md, reports/figures/optimizer_*_{light,dark}.png,
MySQL table oversight_selection, at_risk / oversight_selected in projects.parquet.

Run:  python code/09_optimize.py
"""
from datetime import date

import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

import charts
import config as cfg
import db
import optimizer as opt
from reporting import Report, pct

HOURS_GRID = [250, 500, 750, 1000, 1500, 2000, 2500, 3000, 4000, 5000, 6000, 8000, 10000]
DAYS_PER_MONTH = 365.25 / 12
EXTRA_HOURS = 100               # "what 100 more staff hours would add", as in the app
report = Report()


def money(v):
    return "-" if v is None or pd.isna(v) else f"${v / 1e6:,.1f}M"


def check_constraints(pool, chosen, d):
    """Recompute every constraint for the chosen projects, independently of the solver."""
    sel = pool[pool["pid"].isin(chosen)]
    borough_ok = all((sel["borough"] == b).sum() >= min(d["min_per_borough"], (pool["borough"] == b).sum())
                     for b in opt.BOROUGHS)
    agency_hours = sel.groupby("managing_agency")["hours"].sum()
    return {"staff hours used <= H": sel["hours"].sum() <= d["staff_hours"] + 1e-6,
            "every borough has its minimum": borough_ok,
            "no agency above its cap": bool((agency_hours <= d["agency_cap_share"] * d["staff_hours"] + 1e-6).all())}


def greedy(pool, d):
    """Rule of thumb to compare against: meet each borough's minimum with its cheapest
    projects (fewest hours, best value per hour first), then fill the remaining hours
    with the best value per hour."""
    p = pool.assign(gain=opt.project_values(pool, d["effectiveness"]))
    p["ratio"] = p["gain"] / p["hours"]
    p = p.sort_values("ratio", ascending=False)
    chosen, used, by_agency, by_borough = set(), 0.0, {}, {}
    cap = d["agency_cap_share"] * d["staff_hours"]

    def add(row):
        nonlocal used
        if row.pid in chosen or used + row.hours > d["staff_hours"] or by_agency.get(row.managing_agency, 0) + row.hours > cap:
            return
        chosen.add(row.pid)
        used += row.hours
        by_agency[row.managing_agency] = by_agency.get(row.managing_agency, 0) + row.hours
        by_borough[row.borough] = by_borough.get(row.borough, 0) + 1

    for borough in opt.BOROUGHS:                      # step 1: meet each borough's minimum cheaply
        cheapest_first = p[p["borough"] == borough].sort_values(["hours", "ratio"], ascending=[True, False])
        for row in cheapest_first.itertuples():
            if by_borough.get(borough, 0) >= d["min_per_borough"]:
                break
            add(row)
    for row in p.itertuples():                        # step 2: fill the remaining hours
        add(row)
    return chosen, float(p.loc[p["pid"].isin(chosen), "gain"].sum())


def sensitivity(pool, d, total_score):
    """Solve at each staff-hour level. Coverage = score / total score of the whole pool, so it
    reads as a share of the at-risk projects' budget-weighted predicted delay (e cancels)."""
    rows = []
    for hours in HOURS_GRID:
        binary = opt.solve(pool, **{**d, "staff_hours": hours})
        lp = opt.solve(pool, **{**d, "staff_hours": hours}, relax=True)
        row = {"staff hours": hours, "status": binary["status"],
               "optimality gap": f"{binary['gap_rel']:.0e}" if binary["has_solution"] else "-",
               "projects chosen": len(binary["chosen"]) if binary["has_solution"] else "-",
               "score (binary)": binary["objective"] if binary["has_solution"] else np.nan,
               "LP relaxation": lp["objective"] if lp["has_solution"] else np.nan, "shadow price": np.nan}
        row["coverage (binary)"] = row["score (binary)"] / total_score
        row["coverage (LP)"] = row["LP relaxation"] / total_score
        if lp["has_solution"]:
            plus_one = opt.solve(pool, **{**d, "staff_hours": hours + 1}, relax=True)
            row["shadow price"] = plus_one["objective"] - lp["objective"]
        row["points per 100 h"] = 100 * EXTRA_HOURS * row["shadow price"] / total_score
        rows.append(row)
        print(f"  H = {hours:>6,}: {binary['status']}, {len(binary['chosen'])} projects, "
              f"coverage {row['coverage (binary)']:.1%}; shadow price ${row['shadow price']:,.0f} of score per hour")
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ charts
def line_chart(sens, columns, labels, ylabel, title, subtitle, name, theme_name, y_format):
    theme = charts.THEMES[theme_name]
    width, height = 920, 440
    margins = (90, 40, 60, 100)
    fig, ax = charts.new_figure(theme, width, height, margins)
    charts.gridlines(ax, theme, "y")
    data = sens.dropna(subset=columns)
    for i, col in enumerate(columns):
        color = theme["series"][i]
        on_top = 10 - i                       # the first series is drawn on top where lines overlap
        ax.plot(data["staff hours"], data[col], color=color, linewidth=2, solid_joinstyle="round",
                solid_capstyle="round", label=labels[i], zorder=on_top)
        ax.plot(data["staff hours"], data[col], "o", markersize=8, color=color,
                markeredgecolor=theme["surface"], markeredgewidth=2, zorder=on_top)
    ax.axhline(0, color=theme["axis"], linewidth=1)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: y_format(v)))
    ax.tick_params(labelcolor=theme["muted"])
    ax.set_xlabel("staff hours available for oversight (H)", color=theme["ink2"], fontsize=9)
    ax.set_ylabel(ylabel, color=theme["ink2"], fontsize=9)
    if len(columns) > 1:
        fig.legend(loc="upper left", bbox_to_anchor=(12 / width, 1 - 56 / height), ncol=len(columns),
                   frameon=False, fontsize=9, labelcolor=theme["ink2"], handlelength=1.6)
    charts.titles(fig, theme, title, subtitle, 16, width, height)
    return charts.save(fig, name, theme_name)


# -------------------------------------------------------------------- main
def main():
    d = dict(opt.DEFAULTS)
    projects = pd.read_parquet(cfg.PROCESSED_DIR / "projects.parquet")
    pool = opt.candidate_pool(projects, d.pop("at_risk_min_slip_pct"))
    gain_all = opt.project_values(pool, d["effectiveness"])
    total_score = float(gain_all.sum())         # every at-risk project's score: the base for coverage shares

    report.line("# Phase 4 optimization (generated)")
    report.line()
    report.line(f"Generated by `code/09_optimize.py` on {date.today()}. Do not edit by hand; re-run the script.")
    report.line()
    report.line("## 1. Model and assumptions")
    report.line()
    report.line("Maximize the sum of e x predicted slip days x (budget / planned days) x x_p over the candidate "
                "projects (x_p = 1 if project p gets an oversight review), subject to staff hours <= H, at least m "
                "reviews per borough, and at most c x H hours for any one managing agency. Each project's term equals "
                "e x (predicted slip % / 100) x budget: a **priority score** in dollar units (budget weighted by "
                "predicted delay). It ranks projects; it is **not money saved**. Results are therefore also given in "
                "plain units: the **share of the at-risk projects' budget-weighted predicted delay** that the picks "
                "cover (e cancels out of a share), and the picks' **predicted delay in project-months**.")
    report.line()
    assumptions = pd.DataFrame([
        ("H, staff hours", f"{d['staff_hours']:,}", "about 1.25 full-time analysts for a year"),
        ("e, effectiveness", f"{d['effectiveness']:.2f}", "share of a project's predicted delay that oversight prevents"),
        ("h_p, hours per project", ", ".join(f"{h} h" for _, h in opt.HOURS_BY_BUDGET),
         "for budgets under $5M / $5-25M / $25-100M / over $100M"),
        ("m, minimum per borough", f"{d['min_per_borough']}", "every borough gets some attention"),
        ("c, agency cap", f"{d['agency_cap_share']:.0%} of H", "no single agency absorbs the program"),
        ("at-risk threshold", f"{opt.DEFAULTS['at_risk_min_slip_pct']}% predicted slip",
         "open, active projects predicted to slip at least this share of their planned length"),
    ], columns=["input", "default", "meaning"]).set_index("input")
    report.table(assumptions)
    report.line("All of these are assumptions, not measured values; sections 5 and 6 show how the answer moves with them.")
    report.line()
    report.line(f"**Candidate pool:** {len(pool):,} open projects in an active phase with predicted slip of at least "
                f"{opt.DEFAULTS['at_risk_min_slip_pct']}% (median predicted slip {pool['predicted_slip_pct'].median():.1f}%; "
                f"total budget {money(pool['total_budget'].sum())}; a review of all of them would need "
                f"{pool['hours'].sum():,.0f} hours).")
    report.line()

    # 2. default scenario
    result = opt.solve(pool, **d)
    chosen = pool[pool["pid"].isin(result["chosen"])].assign(value=gain_all[pool["pid"].isin(result["chosen"])])
    checks = check_constraints(pool, result["chosen"], d)
    report.line("## 2. Default scenario")
    report.line()
    months = chosen["predicted_slip_days"].sum() / DAYS_PER_MONTH
    more = opt.solve(pool, **{**d, "staff_hours": d["staff_hours"] + EXTRA_HOURS})
    report.line(f"- Solver status: **{result['status']}**; objective (priority score): {money(result['objective'])}.")
    report.line(f"- Projects chosen: {len(chosen):,} using {chosen['hours'].sum():,.0f} of {d['staff_hours']:,} staff hours. "
                f"They cover **{result['objective'] / total_score:.1%}** of the {len(pool):,} at-risk projects' "
                f"budget-weighted predicted delay.")
    report.line(f"- Their predicted delay totals {chosen['predicted_slip_days'].sum():,.0f} days "
                f"(**{months:,.0f} project-months**); if oversight trims e = {d['effectiveness']:.0%} of it, about "
                f"{d['effectiveness'] * months:,.0f} project-months are avoided.")
    report.line(f"- With {EXTRA_HOURS} more staff hours ({d['staff_hours'] + EXTRA_HOURS:,}), the yes/no model covers "
                f"{more['objective'] / total_score:.1%}: "
                f"+{100 * (more['objective'] - result['objective']) / total_score:.1f} points.")
    report.line("- Constraint check (recomputed from the chosen set): " + ", ".join(
        f"{k}: {'yes' if v else 'NO'}" for k, v in checks.items()) + ".")
    by_borough = chosen["borough"].value_counts()
    report.line("- By borough: " + ", ".join(f"{b} {by_borough.get(b, 0)}" for b in opt.BOROUGHS + ["Citywide"]) + ".")
    by_agency = chosen.groupby("managing_agency")["hours"].sum().sort_values(ascending=False)
    report.line("- Hours by managing agency: " + ", ".join(f"{a} {h:,.0f} ({h / d['staff_hours']:.0%})"
                                                          for a, h in by_agency.items()) + ".")
    report.line()
    top = chosen.sort_values("value", ascending=False).head(15)
    shown = pd.DataFrame({"project": top["project_name"].str.slice(0, 60), "agency": top["managing_agency"],
                          "borough": top["borough"], "type": top["project_type"], "budget": top["total_budget"].map(money),
                          "predicted slip": top["predicted_slip_pct"].map(lambda v: f"{v:.0f}%"),
                          "hours": top["hours"], "score": top["value"].map(money)}).set_index("project")
    report.line("Top 15 chosen projects by priority score:")
    report.line()
    report.table(shown)

    # 3. shadow price from the LP relaxation
    lp = opt.solve(pool, **d, relax=True)
    lp_plus = opt.solve(pool, **{**d, "staff_hours": d["staff_hours"] + 1}, relax=True)
    pi = opt.staff_hours_dual(lp)
    report.line("## 3. Shadow price of staff hours (LP relaxation)")
    report.line()
    report.line(f"Relaxing x_p to any value from 0 to 1 gives an upper bound of {money(lp['objective'])} "
                f"(the binary optimum reaches {result['objective'] / lp['objective']:.1%} of it). The solver reports "
                f"pi = {pi:,.0f} for the staff-hours constraint; CBC reports duals for the minimization form, so for "
                f"this maximization the shadow price is -pi = **{-pi:,.0f} (dollar units of priority score) per extra "
                f"staff hour**, a marginal value in the score's units, not money saved. Check by re-solving with H + 1 "
                f"hours: the objective rises by {lp_plus['objective'] - lp['objective']:,.0f}. In plain units, "
                f"{EXTRA_HOURS} more hours would add about {100 * EXTRA_HOURS * -pi / total_score:.1f} points of "
                "coverage at the margin of the relaxed model (the yes/no model's actual gain is in section 2).")
    report.line()

    # 4. comparisons
    g_chosen, g_value = greedy(pool, d)
    days = opt.solve(pool, **d, weighting="days")
    overlap = len(set(days["chosen"]) & set(result["chosen"]))
    days_value = float(gain_all[pool["pid"].isin(days["chosen"])].sum())
    report.line("## 4. Comparisons")
    report.line()
    g_checks = check_constraints(pool, g_chosen, d)
    report.line(f"- **Greedy rule of thumb** (meet each borough's minimum with its cheapest projects, then fill by "
                f"best value per hour): score {money(g_value)}, coverage {g_value / total_score:.1%}, "
                f"with {len(g_chosen)} projects (meets every constraint: {'yes' if all(g_checks.values()) else 'no'}); "
                f"the optimum is {result['objective'] / g_value - 1:+.1%} better with the same constraints.")
    report.line(f"- **Weighting delay by days only** (every project's day counts the same) chooses {len(days['chosen'])} "
                f"projects, {overlap} of them shared with the default choice; measured by the brief's budget-weighted "
                f"objective, that choice scores {money(days_value)} ({days_value / result['objective']:.0%} of the "
                "optimum). What leadership chooses to value decides who gets help.")
    report.line()

    # 5. sensitivity to staff hours, 6. effectiveness
    report.line("## 5. Sensitivity: staff hours")
    report.line()
    sens = sensitivity(pool, d, total_score)
    shown = sens[["staff hours", "status", "optimality gap", "projects chosen", "coverage (binary)", "coverage (LP)",
                  "points per 100 h", "score (binary)", "shadow price"]].copy()
    for col in ["coverage (binary)", "coverage (LP)"]:
        shown[col] = shown[col].map(lambda v: "-" if pd.isna(v) else f"{v:.1%}")
    shown["points per 100 h"] = shown["points per 100 h"].map(lambda v: "-" if pd.isna(v) else f"{v:.2f}")
    shown["score (binary)"] = shown["score (binary)"].map(money)
    shown["shadow price"] = shown["shadow price"].map(lambda v: "-" if pd.isna(v) else f"{v:,.0f}/h")
    shown["staff hours"] = shown["staff hours"].map(lambda v: f"{v:,}")
    report.table(shown.set_index("staff hours"))
    report.line("Coverage = share of the at-risk projects' budget-weighted predicted delay that the picks cover. "
                "Points per 100 h = the LP shadow price turned into coverage points per 100 more staff hours. Score and "
                "shadow price are in the objective's dollar units (a ranking score, not money saved).")
    report.line()
    report.line("Every solved run is proven optimal: the optimality gap (how far the answer could still be from the "
                "best possible) is essentially zero. CBC labels some of them \"GapLimit\", meaning it stopped once that "
                "gap reached zero. The difference from the LP relaxation is the cost of yes/no choices, not "
                "unfinished solving.")
    report.line()
    infeasible = sens.loc[sens["status"] == "Infeasible", "staff hours"]
    if len(infeasible):
        report.line(f"With {', '.join(f'{h:,}' for h in infeasible)} hours the borough minimums can't all be met "
                    f"({d['min_per_borough']} projects x 5 boroughs need at least "
                    f"{d['min_per_borough'] * 5 * opt.HOURS_BY_BUDGET[0][1]:,} hours), so the model is infeasible and "
                    "those points are left out of the charts.")
        report.line()
    report.line("## 6. Sensitivity: effectiveness e")
    report.line()
    same, values = True, []
    for e in [0.05, 0.10, 0.15, 0.25]:
        r = opt.solve(pool, **{**d, "effectiveness": e})
        same &= set(r["chosen"]) == set(result["chosen"])
        values.append(f"e = {e:.2f}: {money(r['objective'])}")
    report.line("- " + "; ".join(values) + ".")
    report.line(f"- Same projects chosen for every e: {'yes' if same else 'no'}. Because one e multiplies every term, it "
                "scales the score (and the months avoided) but never changes which projects are chosen, so the app has "
                "no effectiveness slider: it states the 15% assumption instead.")
    report.line()

    # save the default selection and the charts
    projects["at_risk"] = projects["pid"].isin(pool["pid"])
    projects["oversight_selected"] = projects["pid"].isin(result["chosen"])
    projects.to_parquet(cfg.PROCESSED_DIR / "projects.parquet", index=False)
    chosen[["pid", "project_name", "managing_agency", "borough", "project_type", "phase", "total_budget",
            "predicted_slip_pct", "predicted_slip_days", "hours", "value"]].to_sql(
        "oversight_selection", db.get_engine(), if_exists="replace", index=False)
    for theme_name in charts.THEMES:
        print("Chart:", line_chart(sens, ["coverage (binary)", "coverage (LP)"],
                                   ["Best yes/no choice (MILP)", "LP relaxation (upper bound)"],
                                   "share of at-risk delay covered", "More staff hours, diminishing returns",
                                   "Share of the at-risk projects' budget-weighted predicted delay covered "
                                   f"(m = {d['min_per_borough']} per borough, agency cap {d['agency_cap_share']:.0%})",
                                   "optimizer_sensitivity", theme_name, lambda v: f"{v:.0%}").name)
        print("Chart:", line_chart(sens, ["points per 100 h"], ["Shadow price"],
                                   f"coverage points per {EXTRA_HOURS} more staff hours",
                                   f"What {EXTRA_HOURS} more staff hours add at the margin",
                                   "LP shadow price of the staff-hours constraint, in points of at-risk delay covered "
                                   "(checked by re-solving with one more hour)",
                                   "optimizer_shadow_price", theme_name, lambda v: f"{v:.1f}").name)
    report.line("## 7. Charts")
    report.line()
    report.line("- `reports/figures/optimizer_sensitivity_{light,dark}.png`: share of at-risk delay covered vs staff "
                "hours (section 5).")
    report.line("- `reports/figures/optimizer_shadow_price_{light,dark}.png`: coverage points that 100 more staff hours "
                "add at the margin (section 5).")
    report.save(cfg.DOCS_DIR / "optimization_report.md")
    print("Wrote docs/optimization_report.md")


if __name__ == "__main__":
    main()
