# Progress Report

*Status as of Sunday, December 13, 2026: all six phases are done, and the app has been redesigned around one question.*

**Status.** All six phases are complete, three weeks ahead of the December 14 target.
- **Phase 6, report:**
  - [`README.md`](../README.md) has the question, key findings with numbers at the top, screenshots, how to run and deploy, and a list of limitations.
  - [`reports/status_report.md`](../reports/status_report.md) is the one-page status report for leadership: findings, risks, and four recommendations.
  - Every number in both was re-computed from the data before writing.
  - What remains is deploying the dashboard after the merge to `main`, plus the optional stretch goals.
- **Map clean-up (Nov 24):**
  - Slim, opaque blocks are drawn only where a project's location is exact (1,742 projects).
  - Four slip colors, borough outlines and names on a basemap without place names, and a camera framed on the five boroughs.
  - A new Neighborhoods view shows community districts.
  - The "median slip, finished" card (0.0%) became "finished late" (45.8%). Finished projects split 45.8% late, 46.4% early and 7.7% on time, so the median hid the picture.
- **App redesign (Dec 12–13)**, planned in [`plans/app_redesign_plan.md`](../plans/app_redesign_plan.md): the app now answers one question, "How late will a NYC capital project finish?", in five tabs.
  - **Predict:**
    - A calculator built on our own regression, refit on five inputs. On 429 held-out projects it misses by 17.7 points vs 21.8 for guessing the average.
    - It gives slip so far after about three years of tracking, a rank against tracked projects, a typical range, and the 20 most similar real projects.
  - **Map:** three filters, plus dark-map colors where the latest projects are the brightest. Outlines are thin and smoothed, and nothing is capped at $100M.
  - **Where to step in:**
    - Plain units: 17 projects cover 21.1% of at-risk delay, 446 project-months.
    - A "Why this project?" panel: 9 of the 17 are there for the borough minimum.
    - No effectiveness slider. The control chart sits at the end of this tab.
  - **What's linked to delays:** agency grouped bars and the regression's held-out accuracy.
  - **Checks:** `code/check_app.py` recomputes every number on screen independently: 0 problems. It also passes on a copy with only the tracked files.
- **Phase 5, control:** an interactive Streamlit dashboard (`app.py`).
  - **Map:** 3D project blocks, colored by slip and sized by planned length. Height switches between budget, duration and slip days. Clicking a borough filters the whole page.
  - **Panels:** KPI cards, slip by agency, our regression, and a live PuLP optimizer panel whose picks are outlined on the map.
  - **Data:** it runs from a small tracked `app_data/` folder, so it needs no MySQL and can be hosted free on Streamlit Community Cloud.
  - **Control chart:** at each release, on average 29.2% of open projects show a later finish date. All 9 releases fall outside classic p-chart limits, which are only a few points wide with about 1,500 projects per release. None falls outside Laney p′ limits, which allow for the extra release-to-release variation ([Minitab](https://support.minitab.com/minitab/help-and-how-to/quality-and-process-improvement/control-charts/supporting-topics/understanding-attributes-control-charts/overdispersion-and-underdispersion), [Laney in Quality Digest](https://www.qualitydigest.com/sept07/departments/what_works.shtml)). Slipping is the system's normal behavior, so reducing it takes a process change.
- **Phase 4, improve:** a PuLP 4.2 model chooses which of 648 open, at-risk projects get extra oversight under a staff-hour budget, with borough minimums and agency caps.
  - With the default assumptions (2,000 staff hours, 15% effectiveness), it picks 17 projects that cover 21.1% of the at-risk projects' budget-weighted predicted delay. They are predicted to run 446 project-months late, and about 67 are avoided if oversight trims 15%.
  - On the model's score that is 8.5% better than a sensible rule of thumb. The score is a ranking in dollar units, not money saved.
  - 100 more staff hours would cover 0.7 points more.
  - Details: [`optimization_report.md`](optimization_report.md).
- **Phase 3, analyze:** each project's exposure to weather, prices, supply chain, jobs and nearby permits is measured over its planned window. Spearman correlations and our own normal-equation regression are done.
  - The regression is cross-checked against numpy and statsmodels, matching to about 1e-13.
  - It predicts held-out projects 17.6% better than the average (test R² 0.47).
  - Project type, size and pre-tracking budget growth are associated with slip. Nearby utility street work, nearby building permits, weather, and price/supply-chain pressure are not.
  - Details: [`analysis_report.md`](analysis_report.md).
- **Phase 2, measure:** every project has a status, and none is dropped. Of 2,177 measured projects:
  - 65.5% now finish later than first reported (net slip); 73.3% slipped at least once along the way.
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
| 9 | Phase 5, Control: 3D dashboard, deployed | Dec 11 | ✅ Built and tested (Nov 23); deploy after the merge to main | `app.py`, `app_data/`, `code/10_build_app_data.py` |
| 10 | Phase 6, Report: README, one-page status report | Dec 14 | ✅ Done (Nov 23) | [`README.md`](../README.md), [`reports/status_report.md`](../reports/status_report.md) |
| 11 | App redesign: one question, five tabs, label check | Dec 14 | ✅ Built and checked (Dec 13); your review, then deploy | [`plans/app_redesign_plan.md`](../plans/app_redesign_plan.md), `app_tabs/`, `code/check_app.py` |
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
| 11 | Oversight picks off the map | 9 of the 17 default picks are citywide programs with no single location | The dashboard says how many picks are on the map, and lists all picks in a table (done) |
| 12 | Free hosting | PuLP 4.2 needs Python 3.12 or newer | Community Cloud defaults to Python 3.12 ([Streamlit docs](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)); every pinned package has Linux wheels (checked) |
| 13 | The calculator's answer could be read as a forecast | It estimates slip so far after about three years of tracking for projects like the input (a lower bound), and misses by 17.7 points on average | The app says so next to the number, and shows the typical range, the tested accuracy and 20 similar real projects (done) |
| 14 | Nothing has been pushed yet | Employers can't open the app | Push `talha`, merge, then deploy on Community Cloud (your call after reviewing the app) |

## next steps

The plan follows Six Sigma DMAIC (full plan: [`plans/project_plan.md`](../plans/project_plan.md)). Every phase is done; what remains:
- **Review the redesigned app**, then decide how to deploy it.
- **Deploy the app:**
  - After the `talha` branch is merged to `main`, create the app on Streamlit Community Cloud from `app.py`. The default Python 3.12 works.
  - Then add the live link at the top of the README.
- **Stretch, only if time allows:** the COVID difference-in-differences comparison and NYT news counts.
