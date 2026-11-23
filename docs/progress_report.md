# Progress Report

*Status as of Sunday, November 22, 2026, at the end of Phase 4 (Improve).*

**Status.** Phases 0 to 4 are complete, ahead of schedule.
- **Phase 4, improve:** a PuLP 4.2 model chooses which of 648 open, at-risk projects get extra oversight under a staff-hour budget, with borough minimums and agency caps.
  - With the default assumptions (2,000 staff hours, 15% effectiveness), it picks 17 projects and avoids $224.9M of budget-weighted delay.
  - That is 8.5% more than a sensible rule of thumb.
  - One extra staff hour is worth about $106,000 at the margin.
  - Details: [`optimization_report.md`](optimization_report.md).
- **Phase 3, analyze:** each project's exposure to weather, prices, supply chain, jobs and nearby permits is measured over its planned window. Spearman correlations and our own normal-equation regression are done.
  - The regression is cross-checked against numpy and statsmodels, matching to about 1e-13.
  - It predicts held-out projects 17.6% better than the average (test R² 0.47).
  - Project type, size and pre-tracking budget growth are associated with slip. Nearby utility street work, nearby building permits, weather, and price/supply-chain pressure are not.
  - Details: [`analysis_report.md`](analysis_report.md).
- **Phase 2, measure:** every project has a status, and none is dropped. Of 2,177 measured projects:
  - 65.5% slipped at least once.
  - Open projects have slipped a median 16.5% of their planned length so far.
  - Our date handling reproduces the State Comptroller's "64% delayed" within 2–3 points (two of three readings of its method), and its delay-reason table exactly.
  - Details: [`measure_report.md`](measure_report.md).
- **Phase 0, research and data:** all 13 planned data sources are downloaded and profiled.
  - Details: [`data_sources.md`](data_sources.md); research summary: [`research.md`](research.md).
- **Phase 1, load and define:**
  - Every table is loaded into a MySQL 8.4 container on port 3307, separate from the class container on 3306.
  - SQL joins on FMS ID build the analysis table: **3,668 projects, one row per project ID (PID)**, exported to `data/processed/projects.parquet`.
  - Every join's match rate is in [`match_rates.md`](match_rates.md).

**Roadblocks / concerns.**
- FRED doesn't respond from this network. The same two series come from BLS, FRED's original source.
- NYC DOT stopped publishing permit locations after July 2025, so the "nearby utility street work" factor covers January 2022 to July 2025.
- Most DOT permit locations are street segments rather than points. Each permit is stored as the midpoint of its segment, and 100% of those points land inside NYC.

**Changes in scope.**
1. **Schools are out of scope:** they are not in the City's Capital Projects Dashboard.
2. **A "project" is the agency's project ID (PID), not the FMS budget ID**, because schedules exist only per PID.
3. **Permit-based factors use 2022 onward only.**
4. **Measured delay is a lower bound** (the dashboard history starts in May 2023).
   - The planned second measure from the older OMB data was **dropped in Phase 2**. Its "original" dates are reset between releases, and each release lists only part of a project's tasks.
   - The older data is still used for the State Comptroller check, the delay reasons, and the optional COVID analysis.

## tasks

| # | Task | Due | Status | Evidence |
|---|---|---|---|---|
| 1 | Create overall plan | Nov 17 | ✅ Done | [`plans/project_plan.md`](../plans/project_plan.md) |
| 2 | Download and inspect data | Nov 18 | ✅ Done (Nov 17) | [`source_profile.md`](source_profile.md), [`data_sources.md`](data_sources.md) |
| 3 | Research summary: published causes of delay | Nov 18 | ✅ Done | [`research.md`](research.md) |
| 4 | Environment: venv, packages, PuLP 4.2 test | Nov 18 | ✅ Done | `requirements.txt`, `code/00_check_pulp.py` |
| 5 | Phase 1, Load: MySQL on port 3307, joins, one row per project | Nov 23 | ✅ Done (Nov 20) | `docker-compose.yml`, `code/sql/`, [`match_rates.md`](match_rates.md) |
| 6 | Phase 2, Measure: slip %, open vs finished, delay-reason Pareto | Nov 25 | ✅ Done (Nov 20) | [`measure_report.md`](measure_report.md), `reports/figures/` |
| 7 | Phase 3, Analyze: exposures, Spearman, own regression, validation | Dec 3 | ✅ Done (Nov 22) | [`analysis_report.md`](analysis_report.md), `code/regression.py` |
| 8 | Phase 4, Improve: PuLP oversight model, sensitivity analysis | Dec 7 | ✅ Done (Nov 22) | [`optimization_report.md`](optimization_report.md), `code/optimizer.py` |
| 9 | Phase 5, Control: 3D dashboard, deployed | Dec 11 | Not started | |
| 10 | Phase 6, Report: README, one-page status report | Dec 14 | Not started | |
| – | Stretch: COVID difference-in-differences; NYT news counts | only if ahead | Not started | |

## red flags

| # | At-risk item | Why it's at risk | Suggested resolution |
|---|---|---|---|
| 1 | Coverage of the City's data | The dashboard holds only 46.8% of capital FMS IDs (NYC Comptroller), and only 49.1% of dashboard FMS IDs have a schedule (a PID) | State findings for tracked, non-school projects only; report coverage and the match rate of every join (done in [`match_rates.md`](match_rates.md)) |
| 2 | Delay measured too low | The history starts in May 2023, and schedules begin only at the design phase; the older OMB data turned out unusable for a second measure | State clearly that measured slip is a lower bound. The date handling was validated against the State Comptroller's published figures (done) |
| 2b | Finished projects look better than open ones | When a project finishes, its actual date is earlier than the last forecast 53.8% of the time; 15.4% of those last forecasts were already stale | Report finished and open projects separately (done); in Phase 3, check whether results hold for each group |
| 3 | Few delay reasons | Reasons appear on 2,455 of 22,464 history rows; the Comptroller found only 52.4% of delayed projects list one | Show "no reason given" in the Pareto chart, and don't rely on reason codes in the regression |
| 4 | Data-entry errors | Placeholder and typo dates (1901, 1775, 3026); 23.6% of history rows have no completion date | Fixed rule in Phase 2: dates outside 1990–2045 become missing, with counts reported; use the first and last non-missing forecast |
| 5 | Location-based factors | Only 54.8% of projects can be mapped (36.9% points, 17.8% polygon centroids), and 7.3% are multi-site (spread over 1 km) | Report the sample size per factor; leave multi-site projects out of the 250 m permit counts |
| 6 | Budgets of projects that share an FMS ID | 226 projects (6.2%) share an FMS ID; its budget is split evenly, which is an approximation | Flag these projects (`has_shared_fms`) and check that results hold without them |
| 7 | Time-related factors move together | Price growth and supply-chain pressure correlate at r = 0.96, and all citywide factors differ between projects only through timing | Done: combined the two into one index (all variance inflation factors now ≤ 2.3), measured over planned windows, and stated the timing caveat in the report |
| 8 | Network and environment | FRED blocked; dropped connections | Done: BLS fallback, resumable downloads that retry dropped connections, cached raw files |
| 9 | Schedule | Thanksgiving week, and each phase waits for review | If behind, cut in this order: NYT news counts, COVID analysis, DOB permit factor, extra charts |
| 10 | Optimizer assumptions | Effectiveness, hours per project, staff hours and caps are assumptions, not measurements; budget weighting favors large projects | Every assumption is an input with a stated default. The sensitivity analysis shows how results move, and a days-only weighting is shown for comparison (done) |

## next steps

The plan follows Six Sigma DMAIC (full plan: [`plans/project_plan.md`](../plans/project_plan.md)):
- **Measure (Phase 2, Nov 24–25):**
  - Schedule slip as a % of planned length; the number and size of slips; open vs finished projects reported separately.
  - A delay-reason Pareto chart.
  - A check against the State Comptroller's 64%.
- **Analyze (Phase 3, Nov 27–Dec 3):**
  - Each project's exposure to bad weather, material prices, supply chain pressure, construction employment, and nearby DOT and DOB permits.
  - Spearman correlations.
  - Our own normal-equation regression, cross-checked against library results and validated on a 20% hold-out.
- **Improve (Phase 4, Dec 4–7):** a PuLP model that chooses which open, at-risk projects get extra oversight under a staff-hour budget, with a sensitivity chart and the shadow price of staff time.
- **Control (Phase 5, Dec 8–11):** an interactive 3D Streamlit dashboard, deployed free.
- **Report (Phase 6, Dec 12–14):** a README with key findings, and a one-page status report for leadership.
