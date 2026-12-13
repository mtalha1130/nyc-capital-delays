"""Tab 5, About the data: definitions, methods, limitations and links. Every number here is
read from app_data/, so it always matches the other tabs."""
import streamlit as st

from app_tabs import common as c


def render(p, calc):
    _, fit = c.load_regression()
    h = calc["holdout"]
    exact, mapped = int(p["exact_location"].sum()), int(p["lat"].notna().sum())
    measured = int(p["slip_pct"].notna().sum())
    st.markdown(f"""
#### What this app is
An IE 310 project on why New York City capital projects finish late, organized with Six Sigma's DMAIC steps:

| Tab | DMAIC step | What it shows |
|---|---|---|
| Predict | Analyze (applied) | How late projects like yours have run, from our own regression |
| Map | Measure | Where the {len(p):,} projects are and how late each one runs |
| Where to step in | Improve and Control | Which projects extra oversight should go to first (PuLP), and the control chart |
| What's linked to delays | Analyze | Agencies, and what our regression associates with more delay |
| About the data | Define | The question, the data, the methods and their limits |

#### The data
- **Projects:** {len(p):,} City capital projects (agency project IDs) with a schedule in the NYC Capital Projects
  Dashboard, 10 releases from May 2023 to May 2026, joined in MySQL with budgets, locations and the older OMB data.
  The dashboard covers about 47% of capital budget IDs
  ([NYC Comptroller, Dec 2025](https://comptroller.nyc.gov/reports/flying-blind-on-billions-how-weak-capital-data-undermines-new-york-citys-infrastructure-investments));
  schools (SCA) are not in it.
- **Slip %** = (latest forecast or actual finish - first reported finish) / (first reported finish - planned
  start): how much later than planned a project finishes, as a share of its planned length. {measured:,} projects
  have a measured slip. It is a **lower bound**: tracking starts in May 2023, and schedules appear only once design
  begins. Open and finished projects are shown separately; none are dropped.
- **Map:** {exact:,} projects have an exact location in the City's Capital Projects Database. {mapped - exact:,}
  more are mapped only to the middle of sites more than 1 km apart (or of a whole large park), and
  {len(p) - mapped:,} have no location. Those are not drawn; the Neighborhoods view counts them when the City's
  data names a single community district
  ([district shapes: NYC Department of City Planning](https://data.cityofnewyork.us/d/5crt-au7u)).

#### The Predict calculator
- Our own normal-equation regression, refit on the five inputs only (type, managing agency, borough, budget,
  planned length) on {calc['n']:,} measured projects. Agencies and project types with fewer than 20 measured
  projects count as "Other".
- The model also knows each project's first-report year and whether it is still open, so time spent being tracked
  is accounted for. The calculator holds those at one scenario: **still open, first reported in 2023**. Its answer
  is slip so far after about three years of tracking, a lower bound of the final slip.
- **Accuracy:** tested on {h['n']} projects it never saw (an 80/20 split), it is off by {h['mae']:.1f} points of
  planned length on average, against {h['baseline_mae']:.1f} for always guessing the average (R² {h['r2']:.2f}).
  On the {h['scenario_n']} of those that match the scenario it is off by {h['scenario_mae']:.1f}. The typical
  range is the middle half of those held-out errors ({h['error_q25']:+.1f} to {h['error_q75']:+.1f} points).
- The ranking ("more delay-prone than N%") compares the estimate with all {len(calc['scenario_estimates']):,}
  projects the model learned from, each run through the calculator the same way.
- We also tested a simpler rule, the median slip of the {h['similar_k']} most similar past projects. It was more
  accurate on held-out projects ({h['similar_mae']:.1f} points; {h['similar_open_mae']:.1f} vs {h['open_mae']:.1f}
  on open projects) but ignores agency and borough. The calculator uses the regression so every input counts, and
  lists the most similar projects under the estimate as evidence.

#### The regression (What's linked to delays)
- The full Phase 3 model on {fit['n']:,} measured projects, with weather, prices, jobs, nearby permits, budget
  growth and funding mix as well. On {h['n']} held-out projects: R² {fit['test_r2']:.2f}, average miss
  {fit['test_mae']:.1f} points against {fit['baseline_mae']:.1f} for guessing the average. It shows what slip is
  **associated with**, not what causes it. Its predictions feed the oversight model and the map tooltips.

#### The oversight model (Where to step in)
- PuLP picks open projects predicted to slip at least 25% of their planned length, to cover as much
  budget-weighted predicted delay as the staff hours allow, with a minimum per borough and a cap per agency.
- Staff hours, review hours, the borough minimum, the agency cap and the 15% effectiveness are assumptions, not
  measurements. Weighting delay by budget favors large projects.

#### Limitations
- Findings cover tracked, non-school City projects only, and measured slip is a lower bound.
- The models describe associations in past data; they cannot say what will happen to a particular project.
- Full method and sources: [analysis]({c.REPO}/docs/analysis_report.md),
  [optimization]({c.REPO}/docs/optimization_report.md), [data sources]({c.REPO}/docs/data_sources.md),
  [code]({c.REPO.removesuffix('/blob/main')}).
""")
