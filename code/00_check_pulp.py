"""Phase 0 check: is PuLP 4.2 installed, and can it solve a model on this laptop?

PuLP 4 changed its API (https://www.coin-or.org/pulp/guides/how_to_migrate_to_v4.html):
  - variables come from prob.add_variable(...); calling pulp.LpVariable(...) directly fails
  - prob.solve() returns an LpSolveStats object (stats.status_str, stats.objective)
  - the bundled PULP_CBC_CMD solver is gone; CBC comes from `pip install "pulp[cbc]"`
    and is called through COIN_CMD

Run:  python code/00_check_pulp.py
Expected: both models print status Optimal; the LP prints objective 26 and
pi = -2 on staff_hours, i.e. a shadow price of 2 (worked out by hand below; the
re-solve with 11 hours confirms the sign convention).
"""
import pulp
from pulp import COIN_CMD, LpBinary, LpMaximize, LpMinimize, LpProblem, listSolvers, value

print("PuLP version:", pulp.__version__)
print("Solvers PuLP can find:", listSolvers(onlyAvailable=True))

# 1) The tiny example from the PuLP 4 README: 0 <= x <= 3, y is binary.
#    Minimize -4x + y subject to x + y <= 2  ->  best is x = 2, y = 0, objective -8.
prob = LpProblem("readme_example", LpMinimize)
x = prob.add_variable("x", 0, 3)
y = prob.add_variable("y", cat=LpBinary)
prob += x + y <= 2, "cap"
prob += -4 * x + y                      # adding an expression without <= or >= sets the objective
stats = prob.solve(COIN_CMD(msg=False))
print(f"MIP: status={stats.status_str}, objective={stats.objective}, x={value(x)}, y={value(y)}")

# 2) A small LP with continuous variables, so the solver reports a dual value (shadow price).
#    This mimics Phase 4: 10 staff hours split between two projects that avoid 3 and 2 units
#    of delay per hour, with at most 6 and 8 useful hours. Best plan: 6 h to a, 4 h to b,
#    objective 3*6 + 2*4 = 26. One extra staff hour would go to b, worth 2 -> shadow price 2.
def solve_lp(hours):
    lp = LpProblem("shadow_price_check", LpMaximize)
    a = lp.add_variable("a", 0, 6)
    b = lp.add_variable("b", 0, 8)
    lp += 3 * a + 2 * b
    lp += a + b <= hours, "staff_hours"
    stats = lp.solve(COIN_CMD(msg=False))
    return lp, stats, a, b


lp, stats, a, b = solve_lp(10)
staff_hours = lp.get_constraint_by_name("staff_hours")
print(f"LP: status={stats.status_str}, objective={stats.objective}, a={value(a)}, b={value(b)}, "
      f"staff_hours pi={staff_hours.pi}, slack={staff_hours.slack}")

# 3) Check the sign of pi by brute force: re-solve with one more staff hour.
#    CBC solves every model as a minimization, so for a MAXIMIZE problem the dual it reports
#    has the opposite sign. The true shadow price (objective gained per extra hour) is -pi.
_, stats_plus, _, _ = solve_lp(11)
gain = stats_plus.objective - stats.objective
print(f"Re-solved with 11 hours: objective={stats_plus.objective}; one extra hour adds {gain} "
      f"(matches -pi = {-staff_hours.pi})")
