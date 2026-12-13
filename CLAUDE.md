> **Note for future sessions (added 2026-11-17):** The setup line in the first paragraph below (save this brief as CLAUDE.md, start Phase 0 in plan mode) was carried out on 2026-11-17. To see where the project stands, run `git log --oneline` (each phase ends with a commit) and continue from the first phase that has no commit.

You are helping me build my IE 310 (industrial engineering) semester project. First, save this entire brief as CLAUDE.md in this folder so you remember it in future sessions. Then start Phase 0 in plan mode.

## Project
Question: why do New York City capital projects (schools, bridges, parks, water systems) finish late, what factors are associated with the delays, and where should limited oversight go to prevent the most delay? Deliverables:
1. a correlation and regression analysis built with my own method
2. a PuLP optimization model like we used in class
3. an interactive 3D geographic dashboard
4. a one-page status report written the way a technical program manager reports to leadership
This is also a portfolio project for technical program manager jobs, so the README and dashboard must look professional. I have a six sigma green belt, so organize the work with DMAIC (define, measure, analyze, improve, control).

## My setup (Windows)
- Windows, PowerShell, Python 3.13, Docker Desktop, Git.
- Project folder: C:\Users\mtalh\Projects\nyc-capital-delays. Make it its own git repo (I'll push it to my own GitHub).
- Create a venv here: python -m venv venv, then .\venv\Scripts\Activate.ps1. Campus wifi is slow, so use pip install --timeout 120 --retries 10.
- My class already runs a MySQL container on port 3306 from C:\Users\mtalh\Projects\ie310\mySQL. Do not touch it. Create a separate docker-compose.yml in this folder with MySQL 8.4 on port 3307.
- PuLP: my class uses PuLP 4.2, where variables are created with prob.add_variable("x", 0, 3) and prob.add_variable("y", cat="Binary") instead of pulp.LpVariable(...), and old solver names like PULP_CBC_CMD don't exist. Check the installed version and use the API it actually supports. Test that the model solves.
- Keep code readable for a student: plain pandas, short functions, comments that explain why. I have to explain every step to my professor.

## Data sources
Verify every one before writing analysis code: download it, print the real column names, row counts, and min/max dates. Never assume a column exists.

Core (NYC Open Data, joined on FMS ID):
- Capital Projects Dashboard - Citywide Budget and Schedule: https://data.cityofnewyork.us/d/fb86-vt7u
- Capital Projects Dashboard - Citywide Schedule History and Variance: https://data.cityofnewyork.us/d/95tx-snak
- Capital Projects Dashboard - Budget Spend History and Variance: https://data.cityofnewyork.us/d/qj5n-h5qp (confirm this ID)
- Capital Projects Database (CPDB) Projects (Points), for locations: https://data.cityofnewyork.us/d/h2ic-zdws (only about 40% of projects are mapped)
- Legacy Capital Project Detail Data - Dollars (has DELAY_DESC and BORO; frozen in early 2024): https://data.cityofnewyork.us/d/wa2y-rh4b
- Legacy Capital Project Detail Data - Milestones: https://data.cityofnewyork.us/d/s7yh-frbm
- NYC borough boundaries GeoJSON (find the official NYC Open Data source)

External:
- NOAA GHCN-Daily, Central Park station USW00094728 (snowfall, precipitation, max/min temperature)
- FRED PPI Construction Materials, series WPUSI012011 (monthly)
- FRED NYC Mining, Logging, and Construction employment, series SMU36935611500000001 (monthly)
- New York Fed Global Supply Chain Pressure Index (monthly)
- NYC DOT Street Construction Permits (2022 to present): https://data.cityofnewyork.us/d/tqtj-sjs8 (utility street work, with locations)
- NYC DOB NOW: Build - Approved Permits: https://data.cityofnewyork.us/d/rbx6-tga4 (date range not documented, so check it)
- Optional stretch: NYT Article Search API, monthly counts of keywords like "construction strike", "supply chain", "Con Edison". I'll put my key in a .env file. Never hard-code or commit keys.

Known data problems to handle and report:
- The NYC Comptroller (Dec 2025) found the dashboard covers about 47% of FMS IDs, and only about 52% of delayed projects list a delay reason.
- FMS ID formats may differ between datasets, and IDs are not always one-to-one with projects. Normalize them and report the match rate for every join.
- Schedules only appear once a project reaches the design phase, so measured delays are a lower bound.
Store raw files in data/raw and processed files in data/processed (both git-ignored).

## Phases
Stop after each phase, summarize the results in plain English with real numbers, and wait for my OK.

Phase 0 - Research and plan:
- Verify all sources above. Write docs/data_sources.md: link, what it is, columns used, date range you measured, caveats.
- Write docs/research.md summarizing published causes of NYC capital project delays, with links. Start with the NYC Comptroller's "Flying Blind on Billions" (Dec 2025), the NY State Comptroller's reports on NYC capital projects, and the 2024 Fordham / NYC DDC Town+Gown study "Analyzing Root Causes of Construction Delay".
- Propose a detailed plan and a timeline of about 4 weeks.

Phase 1 - Load (Define):
- docker-compose MySQL, load the tables, SQL joins on FMS ID, and one analysis table with one row per project.
- Export it to data/processed/projects.parquet so the dashboard runs without MySQL.

Phase 2 - Measure:
- slip % = (latest forecast or actual finish - first reported finish) / (first reported finish - planned start)
- Also: number of slips, size of the first slip, and an open/finished flag.
- Measure delay as a % of planned length, not raw days. Never silently drop unfinished projects; report them separately with how far they've already slipped.

Phase 3 - Analyze (my own method):
- For each project, compute its exposure during its own active window: share of bad-weather days, % change in material prices, average supply chain pressure, change in construction employment, number of DOT street permits within 250 m during the window (a spatial and time join; use MySQL ST_Distance_Sphere if practical), and nearby DOB permits.
- Add project traits: log budget, budget growth %, agency, type, borough, city vs non-city funding.
- Spearman correlations of each factor vs slip %.
- A multiple linear regression I build myself: solve the normal equations (X^T X) b = X^T y with np.linalg.solve, like we did in class. Use standardized features and reporting-year dummies to control for citywide trends. Cross-check against np.linalg.lstsq or statsmodels.
- Validate: 80/20 train/test split, MAE vs a predict-the-mean baseline.
- Use the words "associated with", never "causes".
- Stretch: COVID natural experiment using the legacy data. Non-essential construction paused from 2020-03-27 to 2020-06-08, while roads, bridges, transit, utilities, and hospitals kept working. Compare slips with a difference-in-differences.

Phase 4 - Improve (PuLP):
- Choose which open, at-risk projects get extra oversight. x_p is binary.
- Maximize: sum over p of e * predicted_slip_days_p * (budget_p / planned_days_p) * x_p
- Subject to: sum of h_p * x_p <= H (staff hours); at least m projects per borough; a cap per agency.
- e, h_p, and H are assumptions: make them inputs, explain them, and run a sensitivity analysis with a chart of delay avoided vs staff hours. Report the LP relaxation's shadow price on staff hours if the API exposes it.

Phase 5 - Control (dashboard): Streamlit + pydeck app.py
- Each project is a 3D square block made with PolygonLayer(extruded=True). ColumnLayer can't vary width per object.
- Height = budget, with a toggle for budget / planned duration / slip days. Width = planned duration. Color = slip %, green to red. Tooltip with project details.
- A borough layer that's clickable with st.pydeck_chart(on_select="rerun") (every layer needs an id) and filters the whole page.
- Sidebar filters: borough, agency, type, phase, budget range slider, completion date range, slip % range.
- KPI cards, a slip-by-agency chart, a regression results chart, and an optimizer panel: sliders for staff hours and effectiveness, a Run button, and chosen projects highlighted on the map.
- Must run from the parquet export so I can deploy it free on Streamlit Community Cloud.

Phase 6 - Report:
- README: the question, screenshots, key findings with numbers at the top, how to run it.
- reports/status_report.md: one page of findings, risks, and recommendations.
- requirements.txt and a short list of limitations.

## Rules
- Plan before editing. Ask me before big decisions or anything that deletes files.
- Verify every number you report by running code. Never invent data, columns, or results.
- Cite links for every external fact in docs/.
- Commit to git at the end of each phase with a clear message. .gitignore must include data/, venv/, and .env.
- If something doesn't fit the timeline, tell me what to cut instead of doing a rushed version.

## Project notes (added by Claude, verified 2026-11-17)
- Approved plan and decisions: `plans/project_plan.md`. Key ones:
  - project = PID
  - slip baseline = first dashboard forecast; the planned legacy secondary measure was dropped in Phase 2 (see the legacy note below)
  - exposures over the as-planned window, as rates
  - regression on all tracked PIDs with 2+ forecasts, plus reporting-year dummies
  - deployment files in a tracked `app_data/` folder
  - permit factors use data from 2022 on
- Python: `python` isn't on PATH in PowerShell. The venv was made with `py -3.13 -m venv venv`; run scripts with `.\venv\Scripts\python.exe code\<script>.py` from the project root.
- SSL: Python's built-in SSL check fails for data.cityofnewyork.us on this laptop. Download with `requests` (certifi) through `code/helpers.py`; never `pd.read_csv(url)`.
- FRED timed out from this network. `code/helpers.py` falls back to the BLS API, which publishes the same series IDs.
- PuLP 4.2 with COIN_CMD (from `pulp[cbc]`): for a maximize problem the true shadow price is `-constraint.pi` (verified by re-solving in `code/00_check_pulp.py`).
- Never add an `__init__.py` to `code/`, because `code` is also a standard-library module name. Scripts are numbered in run order; shared code lives in `code/config.py` and `code/helpers.py`.
- Git: work on branch `talha`; the user merges to `main` through GitHub PRs. Commit at the end of each phase and never push.
- MySQL: `docker compose up -d` starts container `nyc_delays_mysql` on 127.0.0.1:3307. Credentials are in the git-ignored `.env` (random passwords). Never touch the class container `ie310-mysql` on 3306.
- Phase 1 run order: `03_download_permits.py`, then `04_load_mysql.py` (about 2 min; it drops and reloads every table), then `05_build_projects.py`, which writes `projects.parquet` and `docs/match_rates.md`. Loading uses `to_sql(method=None)`; `method="multi"` was too slow.
- DOT permit `wkt` is mostly LINESTRING street segments in EPSG:2263 feet. Each permit is stored as its segment midpoint plus `length_m`.
- Legacy OMB milestones: "original" dates are reset between releases, and one release lists only part of a project's tasks. Never compute a project-level slip from them, and never mix legacy dates with dashboard dates. Phase 2 has the evidence in `docs/measure_report.md` §5.
- Git commit messages that contain double quotes break in Windows PowerShell 5.1. Write the message to a file in the scratchpad and run `git commit -F <file>`.
- Phase 3 run order: `07_exposures.py` (a few minutes; the permit counts run in MySQL), then `08_analyze.py`. The regression lives in `code/regression.py` (normal equations). Model choices are recorded in `plans/project_plan.md`.
- Phase 4: `code/optimizer.py` holds the model and the default inputs; the dashboard imports it. `09_optimize.py` runs the scenarios. Solve with `gapRel=0`. CBC reports "GapLimit" for some runs, but those still have a zero gap and are optimal. The shadow price is `-pi`, verified by re-solving with H + 1.
- Phase 5 (dashboard):
  - Run `10_build_app_data.py` after `09_optimize.py`; it needs MySQL for the control chart. It writes the tracked `app_data/` folder, the only data `app.py` reads.
  - Start the dashboard with `.\venv\Scripts\streamlit.exe run app.py`.
  - Streamlit 1.67 + pydeck quirks, all verified in headless Edge:
    - a GeoJsonLayer with `line_width_units="pixels"` floods the canvas, so use meters plus `line_width_min_pixels`
    - a selected object is drawn fully opaque and the rest of its layer is dimmed, so the map key changes after each borough click
    - tooltip values are HTML-escaped, so formatting goes in the template, with `white-space: pre-line` for line breaks
    - `st.altair_chart` ignores a chart's own height, so pass `height=`
  - Screenshots and click tests: Playwright, installed in the venv as a dev-only tool and not in `requirements.txt`, with `channel="msedge"` (the installed Edge).
  - Map design, per the user's Nov 24 request:
    - Blocks are drawn only for projects with an exact location (`exact_location`: every mapped site within 1 km of the point; 1,742 projects). Never draw approximate locations as blocks.
    - Footprints run 60–200 m (square root of planned duration), opacity 0.9. Since Dec 13, budget heights scale up to the largest drawn budget (no $100M cap).
    - Four slip colors, light map: grey `#8a8f98` (on time or early), `#fdd49e` (under 25% late), `#fc8d59` (25–100%), `#d7301f` (more than double). No green. The dark map has its own steps (Dec 13): `#464b53`, `#7f5a33`, `#c76a2a`, `#ff7d7d`. Their lightness rises with delay, so the worst is the brightest.
    - CARTO no-label basemap matched to the theme. Borough lines are white on the dark map and dark grey on the light one, with TextLayer labels.
    - Picks turn cyan only when the "Show oversight picks" switch is on (off by default).
    - The Neighborhoods view uses DCP community districts (`5crt-au7u`, in `app_data/`).
  - pydeck turns plain strings into JavaScript expressions (`"@@=..."`). Wrap literal string props such as `font_family` or a text anchor in `pydeck.types.String(...)`.
- Phase 6 (report):
  - To refresh the README screenshots, start the app with `--client.toolbarMode minimal`, then run `code/take_screenshots.py <url>`.
  - The README and `reports/status_report.md` quote numbers from the generated reports and `app_data/`. Re-check them if the pipeline is re-run.
- Charts: use `code/charts.py`, which saves each figure in light and dark versions to `reports/figures/`. Series colors come in fixed order: blue `#2a78d6`, then orange `#eb6834` (dark: `#3987e5`, `#d95926`). Never a second y-axis; text in neutral ink. Node isn't installed, so the dataviz palette validator can't run here; palettes were checked with scratch Python OKLab and color-vision-deficiency code instead.
- App redesign (Dec 12–13; plan in `plans/app_redesign_plan.md`, agreed with the user in a /grillme session):
  - The app answers one question, "How late will a NYC capital project finish?". `app.py` holds the header and five tabs; each tab is a module in `app_tabs/`.
  - Tabs:
    - `st.tabs(..., key="tab", on_change="rerun", bind="query-params")` plus `if tab.open:`, so only the open tab runs.
    - `?tab=<label>` opens a tab directly (used by AppTest and the screenshot script).
    - Streamlit forgets a widget's value when the widget isn't drawn, so `common.keep_widget_state` writes every input back into session state at the top of each run. Widgets are created with a key and no default.
  - Calculator:
    - `08_analyze.py` (CALC_*) refits our regression on type, agency, borough, budget and planned length, plus first-report year and the open flag. It writes `calculator_model.json`.
    - The app holds the scenario at "open, first reported 2023". Held-out MAE is 17.7 vs 21.8; the middle half of errors runs from −14.7 to +12.0.
    - The similar-projects evidence must come from the same cohort (open, first reported 2023). Mixing cohorts made the evidence contradict the estimate.
  - Optimizer:
    - The objective is a ranking score in dollar units, never "money saved". Show plain units: share of at-risk delay covered, project-months, and coverage gained per 100 more hours.
    - There is no effectiveness slider, because e never changes the picks.
  - Outlines: `smooth_outline` in `10_build_app_data.py` (an opening of about 40 m, with islands under 0.3 km² dropped) is for drawing only. District assignment still uses the exact shapes.
  - Checks: after any app change, run `python code/check_app.py`. It opens every tab with AppTest and recomputes each number on screen independently; it must report 0 problems.
  - A running Streamlit server does not reliably reload changed `app_tabs/` modules, so restart it before taking screenshots.
