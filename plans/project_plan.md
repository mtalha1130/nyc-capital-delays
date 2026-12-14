# Project plan: NYC Capital Project Delays (IE 310)

*Approved 2026-11-17. The numbers below come from read-only API queries made while planning on 2026-11-17. The authoritative counts from the downloaded files are in [`docs/source_profile.md`](../docs/source_profile.md). Where the two differ slightly, the cause is a dataset update between the query and the download.*

## Question and deliverables
- **Question:** why do NYC capital projects finish late, what factors are associated with the delays, and where should limited oversight go to prevent the most delay?
- **Deliverables:**
  - a correlation and regression analysis built with our own method (normal equations)
  - a PuLP 4.2 optimization model
  - an interactive 3D geographic dashboard (Streamlit + pydeck)
  - a one-page status report written the way a technical program manager reports to leadership
- **Organized with DMAIC:** Define (Phase 1), Measure (Phase 2), Analyze (Phase 3), Improve (Phase 4), Control (Phase 5).

## What the data checks changed
1. **A "project" means a PID, not an FMS ID.**
   - The dashboard's schedule history (`95tx-snak`) has no FMS ID column. Only the budget/schedule table links FMS ID to PID.
   - In the planning queries, 4,016 of 8,171 dashboard FMS IDs (49.1%) had a PID.
   - The link isn't one-to-one: 316 PIDs have 2–17 FMS IDs, and 145 FMS IDs map to more than one PID.
2. **The dashboard history is short:** 10 releases, May 2023 to May 2026.
   - Of 3,661 tracked PIDs, 538 were already finished at their first report and 747 finished during tracking.
   - The legacy OMB data (14 releases, Apr 2019 to Oct 2023) has *original* planned task dates and matches about 74% of dashboard FMS IDs.
3. **Early preview of slips** (Phase 2 recomputes this properly). Among 2,091 PIDs with plausible first and last forecasts:
   - 67.1% moved later, and 60.8% moved by 90+ days.
   - The median net slip was 230 days.
   - 20.1% moved earlier.
4. **Bad dates exist** (1901-01-01, 1775-12-31, 3026-05-01), so there is an explicit cleaning rule and counts are reported.
5. **Schools can't be analyzed.** DOE has 29 of 56,525 dashboard rows, and SCA isn't in the dashboard at all.
6. **Map coverage:** 37.5% of tracked PIDs have a Capital Projects Database (CPDB) point; 55.0% if CPDB polygon centroids are added.
7. **The permit tables are only comparable from 2022 on.**
   - DOT's 2013–2021 table has 10.1M rows, too heavy for campus wifi.
   - DOB NOW volume ramps up through 2021 as filings migrated into the system.
   - DOT points are in NY State Plane feet and must be converted to lat/lon.
8. **Environment workarounds:**
   - FRED times out from this network, so the BLS API (same series) is the fallback.
   - Python's built-in SSL check fails for NYC Open Data, so downloads use `requests`.
   - `python` isn't on PATH, so the venv is created with `py -3.13`.

## Approved decisions
1. **Project = PID.**
   - Budget is the sum of the PID's FMS IDs. An FMS ID shared by several PIDs is split evenly and flagged.
   - FMS IDs without a PID are reported as a coverage gap.
2. **Two slip measures.**
   - Primary: the brief's formula, with the first dashboard forecast as "first reported finish".
   - Secondary: the same formula using legacy original planned dates for matched projects. This shows how much the dashboard understates slip, feeds the COVID stretch goal, and reproduces OSC's "64% delayed" as a check.
   - **Revised in Phase 2 (2026-11-20): the secondary measure was dropped.** Checks showed three problems with the legacy data:
     - its "original" dates are reset between releases (83.5% of tasks);
     - one release lists only part of a project's tasks (a median 339-day span, against 1,740 days in the dashboard);
     - its finish dates don't match the dashboard's for the same project.

     The project keeps one slip measure. The legacy data still serves the State Comptroller check (reproduced), the 2019–2023 delay reasons, and same-task comparisons for the optional COVID analysis. Details: `docs/measure_report.md` §5.
3. **Exposure window = the as-planned window** (planned start to first reported finish), measured as rates and averages.
   - Reason: an actual window grows with the delay itself, so the delay would mechanically inflate its own "causes".
   - The actual window is kept as a sensitivity check.
4. **Regression sample = all tracked PIDs with 2+ forecasts.**
   - Outcome: slip % to date.
   - Controls: reporting-year dummies and an open flag.
   - Robustness check: finished projects only.
   - Slip % is winsorized at the 1st and 99th percentiles, with results shown both ways.
5. **Deployment data:** `data/` stays git-ignored. A small tracked `app_data/` folder holds the slim files Streamlit Community Cloud needs.
6. **Map:** includes CPDB polygon centroids. Unmapped projects still count in the KPIs and charts.
7. **Monthly series:** FRED first, BLS fallback.

**Modeling choices made in Phase 3 (2026-11-22, evidence in `docs/analysis_report.md`):**
- **Agency enters the regression as a "managed by DDC" flag next to project type.** Most agencies build almost only one type (for example, 99% of NYPD projects are public-safety projects), so full agency and type dummies would be near-duplicates. A full agency-dummy version is kept as a robustness check.
- **Price growth and supply-chain pressure are combined into one index in the regression.** The two correlate at r = 0.96 with variance inflation factors near 15. The Spearman table still shows each one separately.
- **Missing permit counts, legacy budget growth and funding split use the missing-indicator method:** the training mean plus a 0/1 flag. That way no measured project is dropped.

## Phases

### Phase 0: Research and plan (done Nov 17–18)
- Packages installed in a venv, with versions pinned in `requirements.txt`.
- PuLP 4.2 smoke test: `code/00_check_pulp.py`.
- Downloads: `code/01_download.py` writes every source to `data/raw`.
- Profile: `code/02_profile_sources.py` writes `docs/source_profile.md`.
- Docs: `docs/data_sources.md`, `docs/research.md`, `docs/progress_report.md`.

### Phase 1: Load / Define (Nov 19–23)
- `docker-compose.yml`: MySQL 8.4 on port 3307, with its own container (`nyc_delays_mysql`) and volume. The class container on 3306 is untouched.
- Full filtered permit pulls:
  - DOT street-opening permits with a work start from 2022 and a point, converted to lat/lon with `pyproj`.
  - DOB initial permits for major work types, from 2022.
- Load tables with pandas, SQLAlchemy and PyMySQL. Join on normalized FMS ID, then roll up to PID. The match rate for every join goes to `docs/match_rates.md`.
- Mapping tables (`code/mappings/*.csv`): 144 ten-year-plan categories become ~10 project types; 60 raw phase labels become 7 phases.
- Output: the `projects` table (one row per PID), exported to `data/processed/projects.parquet`.

### Phase 2: Measure (Nov 24–25)
- **Date rule:** any date outside 1990–2045 becomes missing, with counts reported.
- **Per PID:**
  - first reported finish and latest forecast/actual finish
  - planned start
  - slip %
  - number of slips and first-slip size
  - open/finished flag and months tracked
- **Reporting:** finished and open projects are reported separately; nothing is silently dropped.
- **Checks:** reproduce OSC's 64% on the Oct 2023 legacy release, and build a Pareto of delay reasons that includes a "no reason given" bar.

### Phase 3: Analyze (Nov 27–Dec 3)
- **Exposures over the as-planned window:**
  - bad-weather-day share
  - PPI % change per year
  - average GSCPI
  - construction employment % change per year
  - DOT and DOB permits per year within 250 m. These use MySQL `ST_Distance_Sphere` with a bounding-box prefilter, spot-checked in Python.
- **Traits:** log budget, budget growth % (legacy original vs current plan), agency, type, borough, non-city funding share.
- **Spearman correlations** of every factor vs slip %.
- **OLS solved with the normal equations** (`np.linalg.solve`):
  - standardized features and reporting-year dummies
  - standard errors computed by hand
  - cross-checked against `np.linalg.lstsq` and `statsmodels`
- **Validation:** 80/20 split; MAE vs a predict-the-mean baseline. Wording throughout: "associated with".
- **Stretch:** COVID difference-in-differences on the legacy releases.

### Phase 4: Improve (Dec 4–7)
- PuLP 4.2 binary selection of open, at-risk PIDs.
- **Objective:** maximize the sum of e × predicted slip days × (budget / planned days) × x.
  - This equals e × predicted slip % × budget: "dollar-weighted delay avoided".
- **Constraints:**
  - staff hours (named `staff_hours`)
  - at least m projects per borough
  - a cap per agency
- **Analysis:** sensitivity chart of delay avoided vs staff hours. The LP relaxation gives the shadow price on staff hours. With COIN_CMD on a maximize problem the shadow price is `-pi`, as verified in `00_check_pulp.py`.

### Phase 5: Control (Dec 8–11)
- `app.py` at the repo root.
- Map:
  - extruded `PolygonLayer` squares (width = planned duration, height toggle, color = slip %)
  - a clickable borough `GeoJsonLayer` using `on_select="rerun"`
- Sidebar filters, KPIs, charts, and the optimizer panel. Runs from parquet only.
- Optional: a p-chart of the share of projects slipping in each release.
- **As built (Nov 23):**
  - `code/10_build_app_data.py` writes the tracked `app_data/` folder (about 460 KB): a slim `projects.parquet`, simplified borough outlines, the Phase 3 regression results, and the control-chart data. The app reads nothing else.
  - A borough click copies the borough into the sidebar's borough filter, so one filter drives the whole page. The map then gets a new key to clear Streamlit's own selection, because Streamlit draws a selected shape fully opaque.
  - The optimizer panel reuses `code/optimizer.py` and always plans citywide, whatever the filters. The shadow price is measured by re-solving the LP relaxation with one more staff hour.
  - The p-chart was included. With about 1,500 projects per release, the classic limits flag all 9 releases, so the chart also shows Laney p′ limits, which correct for overdispersion. No release falls outside them.

### Phase 6: Report (Dec 12–14)
- README, `reports/status_report.md` (one page), pinned `requirements.txt`, limitations.
- **As built (Nov 23):**
  - The README replaces the two-line placeholder from the GitHub repo. It has six key findings with numbers, a DMAIC table, screenshots (light and dark), run and deploy steps, and nine limitations.
  - The status report is a one-page leadership summary (schedule status Red), with risks, recommendations and decisions needed.
  - Screenshots come from `code/take_screenshots.py` (Playwright with the installed Edge; dev only).
  - `requirements.txt` now also pins `altair`, which `app.py` imports.

### After Phase 6: app redesign (Dec 12–13)
- The dashboard became a five-tab app around one question, "How late will a NYC capital project finish?".
  - It adds a Predict calculator: our regression refit on five inputs, tested on the same held-out projects.
  - It reports the optimizer in plain units, and `code/check_app.py` checks every label against its number.
- Plan, decisions and an "as built" section: [`app_redesign_plan.md`](app_redesign_plan.md).

## Timeline

| Week | Dates | Work | Exit check |
|---|---|---|---|
| 1 | Tue Nov 17 | Phase 0 plan | approved (class: plan due Nov 17) |
| 1 | Wed Nov 18 | Phase 0 execution | sources downloaded and profiled (class: data due Nov 18) |
| 1 | Thu Nov 19 – Mon Nov 23 | Phase 1 Load | `projects.parquet` plus match rates |
| 2 | Tue Nov 24 – Wed Nov 25 | Phase 2 Measure | slip table, OSC check, Pareto |
| 2 | Thu Nov 26 | Thanksgiving (buffer) | – |
| 2 | Fri Nov 27 – Mon Nov 30 | Phase 3a: exposures | exposure table; spatial join validated |
| 3 | Tue Dec 1 – Thu Dec 3 | Phase 3b: correlations and regression | coefficients match lstsq/statsmodels; MAE vs baseline reported |
| 3 | Fri Dec 4 – Mon Dec 7 | Phase 4 PuLP | model solves; sensitivity chart; shadow price |
| 4 | Tue Dec 8 – Fri Dec 11 | Phase 5 dashboard | runs from parquet with MySQL stopped; deployed |
| 4 | Sat Dec 12 – Mon Dec 14 | Phase 6 report | README and status report |
| – | Tue Dec 15 | buffer / final review | |

The timeline assumes about one day per review and a due date around Dec 15. Stretch goals happen only if a phase finishes early.

**If behind, cut in this order:** NYT API, then COVID DiD, then the DOB permit factor, then the optional p-chart. Never cut: validation, match-rate reporting, open-project reporting.

## Risks
- **Coverage bias.** The dashboard holds 46.8% of FMS IDs (NYC Comptroller), half the FMS IDs have no schedule, and schools are absent. Findings apply to tracked, non-school projects.
- **Measured slip is a lower bound.** History starts in May 2023 and schedules start at design. The legacy original dates show how big the gap is.
- **Sparse delay reasons.** The Pareto covers reported reasons only, with our reason rate stated under our own definition.
- **Spatial factors have a smaller n:** they need a mapped project and a 2022-onward window. n is reported per factor.
- **Macro factors move with time:** they overlap the reporting-year dummies, so check the condition number and interpret cautiously.
- **Network and environment:** resumable downloads, the BLS fallback, and cached raw files.

## Verification
- Every number in `docs/` and the reports comes from a script in `code/`, with generated outputs committed.
- **Phase 3:** the regression matches lstsq and statsmodels.
- **Phase 4:** status Optimal, constraints checked on the chosen set, shadow price confirmed by a re-solve.
- **Phase 5:** the app runs with MySQL stopped.
- Each phase ends with a commit and a plain-English summary with real numbers, then waits for approval.
