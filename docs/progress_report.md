# Progress Report

*Status as of Tuesday, November 17, 2026, at the end of Phase 0 (Research and plan).*

**Status.** Phase 0 is complete, a day ahead of the Nov 18 data deadline.
- All 13 planned data sources were downloaded and profiled. The optional NYT news API is waiting for an API key.
  - Details: [`data_sources.md`](data_sources.md), generated numbers in [`source_profile.md`](source_profile.md).
- The research summary covers the NYC and NY State Comptroller reports, two Fordham/DDC Town+Gown studies, and the City's Capital Process Reform Task Force ([`research.md`](research.md)).
- The PuLP 4.2 optimizer is installed and tested on this laptop.

**Roadblocks / concerns.**
- FRED (St. Louis Fed) doesn't respond from this network. The same two series come from BLS, which is FRED's original source.
- NYC DOT stopped publishing locations for street permits after July 2025. The "nearby utility street work" factor therefore covers January 2022 to July 2025.
- Docker Desktop must be running before Phase 1 (MySQL).

**Changes in scope.**
1. **Schools are out of scope.** They are not in the City's Capital Projects Dashboard: the Department of Education has 29 of 56,525 rows, and the School Construction Authority is tracked as one lump sum.
2. **A "project" means the agency's project ID (PID), not the FMS budget ID**, because schedules exist only per PID.
3. **Permit-based factors use 2022 onward only**, because earlier permit data is incomplete or too large to download.
4. **Measured delay is a lower bound.** The dashboard history starts in May 2023. A second delay measure comes from the older OMB data (2019–2023), which keeps the original planned dates.

## tasks

| # | Task | Due | Status | Evidence |
|---|---|---|---|---|
| 1 | Create overall plan | Nov 17 | ✅ Done | [`plans/project_plan.md`](../plans/project_plan.md) |
| 2 | Download and inspect data | Nov 18 | ✅ Done (Nov 17) | [`source_profile.md`](source_profile.md), [`data_sources.md`](data_sources.md) |
| 3 | Research summary: published causes of delay | Nov 18 | ✅ Done | [`research.md`](research.md) |
| 4 | Environment: venv, packages, PuLP 4.2 test | Nov 18 | ✅ Done | `requirements.txt`, `code/00_check_pulp.py` |
| 5 | Phase 1, Load: MySQL on port 3307, joins, one row per project | Nov 23 | Not started | |
| 6 | Phase 2, Measure: slip %, open vs finished, delay-reason Pareto | Nov 25 | Not started | |
| 7 | Phase 3, Analyze: exposures, Spearman, own regression, validation | Dec 3 | Not started | |
| 8 | Phase 4, Improve: PuLP oversight model, sensitivity analysis | Dec 7 | Not started | |
| 9 | Phase 5, Control: 3D dashboard, deployed | Dec 11 | Not started | |
| 10 | Phase 6, Report: README, one-page status report | Dec 14 | Not started | |
| – | Stretch: COVID difference-in-differences; NYT news counts | only if ahead | Not started | |

## red flags

| # | At-risk item | Why it's at risk | Suggested resolution |
|---|---|---|---|
| 1 | Coverage of the City's data | The dashboard holds only 46.8% of capital FMS IDs (NYC Comptroller), and only 49.1% of dashboard FMS IDs have a schedule (a PID) | State findings for tracked, non-school projects only; report coverage and the match rate of every join |
| 2 | Delay measured too low | The history starts in May 2023, and schedules begin only at the design phase | Add a second slip measure from the 2019–2023 OMB data with original planned dates; check that it reproduces the State Comptroller's "64% delayed" |
| 3 | Few delay reasons | Reasons appear on 2,455 of 22,464 history rows; the Comptroller found only 52.4% of delayed projects list one | Show "no reason given" in the Pareto chart, and don't rely on reason codes in the regression |
| 4 | Data-entry errors | Placeholder and typo dates (1901, 1775, 3026); 23.6% of history rows have no completion date | Fixed rule: dates outside 1990–2045 become missing, with counts reported; use the first and last non-missing forecast |
| 5 | Location-based factors | Only 55.0% of tracked projects can be mapped, and DOT locations stop in July 2025 | Report the sample size for each factor; treat spatial results as supporting evidence |
| 6 | Time-related factors move together | Prices, supply chain pressure and employment all trend with calendar time | Measure them over each project's *planned* window, add reporting-year dummies, check the condition number, and report Spearman correlations first |
| 7 | Network and environment | FRED blocked, wifi dropped twice, Python SSL error | Done: BLS fallback, resumable cached downloads, and the `requests` library for SSL |
| 8 | Phase 1 needs Docker | Docker Desktop isn't running | Start Docker Desktop before Nov 19. MySQL will run on port 3307, separate from the class container on 3306 |
| 9 | Schedule | Thanksgiving week, and each phase waits for review | If behind, cut in this order: NYT news counts, COVID analysis, DOB permit factor, extra charts |

## next steps

The plan follows Six Sigma DMAIC (full plan: [`plans/project_plan.md`](../plans/project_plan.md)):
- **Define (Phase 1, Nov 19–23):** start a separate MySQL 8.4 container on port 3307, load the tables, join on FMS ID, roll up to one row per project (PID), and export `projects.parquet`.
- **Measure (Phase 2, Nov 24–25):** schedule slip as a % of planned length, the number and size of slips, and open vs finished projects. Build a delay-reason Pareto chart and check our numbers against the State Comptroller's 64%.
- **Analyze (Phase 3, Nov 27–Dec 3):**
  - Measure each project's exposure to bad weather, material prices, supply chain pressure, construction employment, and nearby DOT and DOB permits.
  - Compute Spearman correlations.
  - Build our own regression with the normal equations, cross-check it against library results, and validate it on a 20% hold-out.
- **Improve (Phase 4, Dec 4–7):** a PuLP model that chooses which open, at-risk projects get extra oversight under a staff-hour budget, with a sensitivity chart and the shadow price of staff time.
- **Control (Phase 5, Dec 8–11):** an interactive 3D Streamlit dashboard, deployed free on Streamlit Community Cloud.
- **Report (Phase 6, Dec 12–14):** a README with key findings, and a one-page status report written for leadership.
