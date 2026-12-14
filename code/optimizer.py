"""Phase 4 (Improve): choose which open, at-risk projects get extra oversight.

Decision:   x_p = 1 if project p gets an oversight review, 0 if not      (binary)

Maximize    sum over p of  e * predicted_slip_days_p * (budget_p / planned_days_p) * x_p

            budget_p / planned_days_p is the project's spending rate ($ per day), so
            slip days times that rate is the value of the budget held up by the delay,
            and e is the share of that delay that oversight prevents. Multiplying out,
            each term is simply e * (predicted slip % / 100) * budget_p.

Subject to  sum over p of h_p * x_p  <=  H              (staff hours available)
            projects chosen in each borough >= m        (no borough left out)
            hours given to any one agency <= c * H      (no agency takes everything)

e, h_p, H, m and c are assumptions, so they are inputs (DEFAULTS, HOURS_BY_BUDGET).
Written for the PuLP 4.2 API: variables come from prob.add_variable(...), and
prob.solve(...) returns a stats object (stats.status_str, stats.objective).
"""
import re

from pulp import COIN_CMD, LpBinary, LpMaximize, LpProblem, listSolvers, lpSum, value

BOROUGHS = ["Bronx", "Brooklyn", "Manhattan", "Queens", "Staten Island"]
ACTIVE_PHASES = ["Pre-Design", "Design", "Construction Procurement", "Construction", "Design-Build"]
OPEN_STATUSES = ["open: still in progress", "open: only one forecast so far"]

DEFAULTS = {
    "staff_hours": 2000,          # H: about 1.25 full-time analysts for one year
    "effectiveness": 0.15,        # e: share of a project's predicted delay that oversight prevents
    "min_per_borough": 3,         # m: at least this many reviews in each of the five boroughs
    "agency_cap_share": 0.35,     # c: no managing agency gets more than 35% of the hours
    "at_risk_min_slip_pct": 25,   # "at risk" = predicted to slip at least 25% of its planned length
}
# h_p: oversight hours a project needs, by budget - bigger projects take longer to review
HOURS_BY_BUDGET = [(5e6, 40), (25e6, 80), (100e6, 120), (float("inf"), 200)]


def oversight_hours(budget):
    for limit, hours in HOURS_BY_BUDGET:
        if budget < limit:
            return hours


def candidate_pool(projects, at_risk_min_slip_pct=DEFAULTS["at_risk_min_slip_pct"]):
    """Open projects in an active phase, predicted to slip at least the threshold."""
    p = projects
    pool = p[p["status"].isin(OPEN_STATUSES) & p["phase"].isin(ACTIVE_PHASES)
             & (p["predicted_slip_pct"] >= at_risk_min_slip_pct)
             & (p["total_budget"] > 0) & (p["planned_days"] > 0)].copy()
    pool["predicted_slip_days"] = pool["predicted_slip_pct"] / 100 * pool["planned_days"]
    pool["spend_per_day"] = pool["total_budget"] / pool["planned_days"]
    pool["hours"] = pool["total_budget"].map(oversight_hours)
    return pool.reset_index(drop=True)


def pick_solver():
    """CBC (installed with pulp[cbc]) if PuLP can find it, otherwise HiGHS.
    gapRel=0 asks for a proven optimum: by default the solver may stop once it is within a
    small gap of the best possible value, and a quick rule of thumb could then look better."""
    if "COIN_CMD" in listSolvers(onlyAvailable=True):
        return COIN_CMD(msg=False, gapRel=0, timeLimit=120)
    from pulp import HiGHS
    return HiGHS(msg=False, gapRel=0, timeLimit=120)


def project_values(pool, effectiveness, weighting="budget"):
    """Objective coefficient of each project.
    weighting="budget": the brief's formula (delay days x spending rate).
    weighting="days":   delay days only, for comparison (every project's day counts the same)."""
    days = effectiveness * pool["predicted_slip_days"]
    return days * pool["spend_per_day"] if weighting == "budget" else days


def solve(pool, staff_hours=DEFAULTS["staff_hours"], effectiveness=DEFAULTS["effectiveness"],
          min_per_borough=DEFAULTS["min_per_borough"], agency_cap_share=DEFAULTS["agency_cap_share"],
          relax=False, weighting="budget"):
    """Build and solve the model. relax=True lets x_p take any value from 0 to 1 (the LP
    relaxation), which is what makes a shadow price on staff hours meaningful."""
    prob = LpProblem("oversight_selection", LpMaximize)
    pids = list(pool["pid"])
    x = {pid: prob.add_variable(f"x_{pid}", 0, 1) if relax else prob.add_variable(f"x_{pid}", cat=LpBinary)
         for pid in pids}
    gain = dict(zip(pids, project_values(pool, effectiveness, weighting)))
    hours = dict(zip(pids, pool["hours"]))

    prob += lpSum(gain[p] * x[p] for p in pids)                              # objective
    prob += lpSum(hours[p] * x[p] for p in pids) <= staff_hours, "staff_hours"
    for borough in BOROUGHS:
        members = list(pool.loc[pool["borough"] == borough, "pid"])
        need = min(min_per_borough, len(members))       # can't require more projects than exist
        prob += lpSum(x[p] for p in members) >= need, f"min_{borough.replace(' ', '_')}"
    for agency, members in pool.groupby("managing_agency")["pid"]:
        prob += (lpSum(hours[p] * x[p] for p in members) <= agency_cap_share * staff_hours,
                 f"cap_{re.sub(r'[^A-Za-z0-9]', '_', agency)}")

    stats = prob.solve(pick_solver())
    if not stats.has_solution:                           # e.g. infeasible: borough minimums need more hours
        return {"status": stats.status_str, "objective": None, "has_solution": False, "problem": prob,
                "x": {}, "chosen": []}
    x_value = {p: value(x[p]) or 0.0 for p in pids}
    # gap_rel = how far the solution could still be from the best possible value (0 = proven optimal).
    # CBC labels some runs "GapLimit" when it stops on a zero gap; the gap shows they are optimal.
    return {"status": stats.status_str, "objective": stats.objective, "has_solution": True, "problem": prob,
            "gap_rel": stats.gap_rel, "x": x_value, "chosen": [p for p in pids if x_value[p] > 0.5]}


def staff_hours_dual(result):
    """Dual value (pi) that the solver reports for the staff-hours constraint."""
    return result["problem"].get_constraint_by_name("staff_hours").pi
