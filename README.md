# Why NYC capital projects finish late

New York City capital projects (bridges, parks, water and sewer systems, public buildings) often finish later than planned. This project measures how far they slip, finds which factors are **associated with** the delays, and chooses where limited oversight staff would prevent the most delay. It is an industrial-engineering (IE 310) semester project, organized with Six Sigma DMAIC (define, measure, analyze, improve, control).

<!-- Add the live dashboard link here after deploying on Streamlit Community Cloud (see "Run it"). -->

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/screenshots/dashboard_overview_dark.png">
  <img alt="Dashboard: KPI cards, a 3D map of NYC capital projects colored by schedule slip, and the oversight optimizer panel" src="reports/screenshots/dashboard_overview_light.png">
</picture>

## Key findings

The data covers 3,668 City capital projects that have a schedule in the [NYC Capital Projects Dashboard](https://data.cityofnewyork.us/d/fb86-vt7u) (10 releases, May 2023 to May 2026). In MySQL they are joined with budgets, map locations, older OMB data, weather, prices, and permits.

1. **Two in three projects finish later than first reported, and that is a floor.**
   - Of 2,177 projects with a measured slip, 65.5% now finish later than their first reported date, and 73.3% slipped at least once.
   - Open projects have already slipped a median **16.5% of their planned length (364 days)**.
   - Tracking only starts in May 2023, so the real slip is larger.
2. **Finished projects split almost evenly between early and late, so their median slip is a misleading 0%.**
   - 45.8% finished after their first reported date, 46.4% before it, and 7.7% on it.
   - 43% were first reported less than a year before their planned finish, which left little time to slip.
   - When a project finishes, its actual date is earlier than its last forecast 53.8% of the time.
   - 15.4% of those last forecasts were already in the past when they were published.
3. **Project type is the strongest signal.** These figures hold other factors fixed, against a similar parks project:
   - Public safety & justice projects slip **40.3 percentage points** more.
   - Libraries & culture slip 31.3 points more, and social services & housing 27.0.
   - Projects managed by the Department of Design and Construction (DDC) slip **15.3 points less**.
   - Weather, nearby utility street work, nearby building permits, and material-price or supply-chain pressure show **no significant association**.
   - Our own normal-equation regression explains 47% of the variation (R² 0.47). It predicts held-out projects 17.6% better than always guessing the average.
4. **Stated reasons point to scope and permits, but 41% of schedule pushes give no reason.**
   - Of the pushes that name a reason: scope or design changes 29.9%, waiting for permits 19.9%, budget 17.5%, unforeseen site conditions 16.6%.
5. **Targeted oversight: 17 projects, $224.9M of budget-weighted delay avoided.**
   - Assumptions: 2,000 staff hours and 15% effectiveness.
   - A PuLP model picks 17 of 648 at-risk open projects. That is 8.5% better than a sensible rule of thumb.
   - One more staff hour is worth about **$106,000** at the margin (the LP shadow price), falling to about $29,000 at 10,000 hours.
6. **Slipping is systemic.**
   - At each release, 29.2% of open projects on average show a later finish date (range 17.8% to 37.5%).
   - A Laney p′ control chart finds no unusual release. Slip is the system's normal behavior, so reducing it takes a process change, not firefighting.

**Check against published work:**
- Our data handling reproduces the NY State Comptroller's delay-reason table exactly.
- It reproduces the Comptroller's 64.6% "delayed" share within 1.9 to 3.3 points under two of three readings of its method ([report](https://www.osc.ny.gov/files/reports/pdf/report-1-2025.pdf); details in [`docs/measure_report.md`](docs/measure_report.md)).

## Approach (DMAIC)

| Phase | What was done | Code and results |
|---|---|---|
| **Define** | Downloaded and checked 13 data sources. Loaded them into MySQL 8.4 (Docker, port 3307). Joined them on the City's budget ID (FMS ID) into one row per project ID (PID). | `code/01`–`05`, `code/sql/`, [match rates](docs/match_rates.md) |
| **Measure** | Slip % = (latest forecast or actual finish − first reported finish) / (first reported finish − planned start). Open and finished projects are reported separately; none are dropped. Also: a delay-reason Pareto and a check against the State Comptroller. | `code/06_measure.py`, [measure report](docs/measure_report.md) |
| **Analyze** | Each project's exposure over its planned window: bad-weather days, material prices, supply-chain pressure, construction jobs, and street and building permits within 250 m (MySQL `ST_Distance_Sphere`). Spearman correlations. Our own regression, solving (XᵀX) b = Xᵀy with `np.linalg.solve` and cross-checked against numpy and statsmodels to about 1e-13. 80/20 and 5-fold validation. | `code/07`–`08`, `code/regression.py`, [analysis report](docs/analysis_report.md) |
| **Improve** | PuLP 4.2 binary model: maximize Σ e × predicted slip days × (budget / planned days) × x, subject to staff hours, a minimum per borough, and a cap per agency. Sensitivity analysis and the LP shadow price of staff time. | `code/optimizer.py`, `code/09_optimize.py`, [optimization report](docs/optimization_report.md) |
| **Control** | Streamlit + pydeck dashboard with the live optimizer, plus a Laney p′ chart of the slip rate at each release. | `app.py`, `code/10_build_app_data.py` |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/pareto_delay_reasons_dark.png">
  <img alt="Pareto chart of stated delay reasons: scope and design changes, permits, budget and site conditions make up 84% of stated reasons" src="reports/figures/pareto_delay_reasons_light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/optimizer_sensitivity_dark.png">
  <img alt="Budget-weighted delay avoided rises with staff hours, with diminishing returns" src="reports/figures/optimizer_sensitivity_light.png">
</picture>

## The dashboard

- **3D map, Projects view:** each project with an exact location is a slim block.
  - The footprint shows planned duration, from 60 m to 200 m across.
  - Height switches between budget, planned duration, and slip days. It is capped, so a few huge projects can't hide the rest.
  - Color shows slip in four groups: grey (on time or early), light orange (under 25% late), orange (25–100% late), and red (more than double the planned length). Projects without a measured slip lie flat.
  - Borough outlines and names sit on a basemap without place names.
  - Hover for details. Pick a borough in the sidebar, or click it on the map, to fly there and filter the whole page.
- **3D map, Neighborhoods view:**
  - One shape per [community district](https://data.cityofnewyork.us/d/5crt-au7u), colored by the median slip of its projects and raised a little by their total budget.
  - Projects without an exact location count here when the City's data names their district.
- **Filters:** borough, agency, project type, phase, budget, completion date, and slip %. Projects without a measured slip stay in view unless you choose to hide them.
- **KPI cards, slip by agency, and the regression:** the agency chart shows open and finished projects separately, and the regression chart shows 95% intervals.
- **Optimizer panel:**
  - Set staff hours and effectiveness, then press Run, and PuLP re-solves.
  - To see the chosen projects on the map, turn on "Fade projects not chosen for oversight". The picks turn cyan and everything else fades.
- **Control chart:** the share of open projects slipping at each release, with classic and Laney p′ limits.

![Brooklyn close-up: slim blocks sized by planned duration and budget, colored grey to red by slip, inside the outlined borough](reports/screenshots/dashboard_brooklyn.png)

![Neighborhoods view: community districts colored by median slip and raised by total budget](reports/screenshots/dashboard_neighborhoods.png)

![Analyze section: median slip by managing agency, and regression coefficients with 95% intervals](reports/screenshots/dashboard_analysis.png)

![Control section: p-chart of the share of open projects slipping at each release, with classic and Laney limits](reports/screenshots/dashboard_control.png)

## Run it

### The dashboard only

The dashboard reads only the small `app_data/` folder in this repo, so it needs no database and no downloads.

```powershell
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --timeout 120 --retries 10 -r requirements.txt
streamlit run app.py
```

### Deploy it free on Streamlit Community Cloud

1. Push the repo to GitHub.
2. At [share.streamlit.io](https://share.streamlit.io), create an app from this repo: branch `main`, main file `app.py`.
3. Leave the Python version at the default, 3.12. PuLP 4.2 needs 3.12 or newer; the version is chosen under "Advanced settings" ([Streamlit docs](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)).

### The full pipeline (rebuilds everything from the public sources)

1. Copy `.env.example` to `.env` and set the MySQL passwords. `.env` is git-ignored.
2. `docker compose up -d` starts MySQL 8.4 on `127.0.0.1:3307`.
3. Run the scripts in order from the project root:

```powershell
python code/00_check_pulp.py        # PuLP 4.2 + CBC smoke test
python code/01_download.py          # NYC Open Data, NOAA, BLS, NY Fed, report PDFs
python code/02_profile_sources.py   # docs/source_profile.md
python code/03_download_permits.py  # full DOT and DOB permit pulls (large; resumes if interrupted)
python code/04_load_mysql.py        # loads every table (about 2 minutes)
python code/05_build_projects.py    # SQL joins -> one row per project, docs/match_rates.md
python code/06_measure.py           # Measure: slip %, statuses, Pareto, docs/measure_report.md
python code/07_exposures.py         # Analyze: exposures over each project's planned window
python code/08_analyze.py           # Analyze: Spearman, our regression, docs/analysis_report.md
python code/09_optimize.py          # Improve: PuLP model, docs/optimization_report.md
python code/10_build_app_data.py    # Control: builds app_data/ for the dashboard
```

Optional:
- `code/extract_report_text.py` extracts the report PDFs' text for [`docs/research.md`](docs/research.md).
- `code/take_screenshots.py` regenerates the screenshots above. It needs `pip install playwright`.

## Repository layout

```
app.py                  Streamlit + pydeck dashboard
app_data/               small data files the dashboard reads (tracked in git)
code/                   numbered pipeline scripts and shared modules (config, helpers, charts, regression, optimizer)
code/sql/               MySQL table definitions and the joins that build the project table
docs/                   generated reports, data sources, research summary, progress report
plans/project_plan.md   the approved plan and the decisions behind it
reports/                status report, figures (light and dark), dashboard screenshots
docker-compose.yml      MySQL 8.4 on port 3307
```

`data/` (raw and processed files), `venv/` and `.env` are git-ignored.

## Data sources

- **NYC Open Data:**
  - Capital Projects Dashboard: [budget and schedule](https://data.cityofnewyork.us/d/fb86-vt7u), [schedule history](https://data.cityofnewyork.us/d/95tx-snak), [budget history](https://data.cityofnewyork.us/d/qj5n-h5qp)
  - Capital Projects Database: [points](https://data.cityofnewyork.us/d/h2ic-zdws), [polygons](https://data.cityofnewyork.us/d/9jkp-n57r), [all projects](https://data.cityofnewyork.us/d/fi59-268w)
  - Legacy OMB data: [dollars](https://data.cityofnewyork.us/d/wa2y-rh4b), [milestones](https://data.cityofnewyork.us/d/s7yh-frbm)
  - [Borough boundaries](https://data.cityofnewyork.us/d/gthc-hcne) and [community districts](https://data.cityofnewyork.us/d/5crt-au7u)
  - [DOT street construction permits](https://data.cityofnewyork.us/d/tqtj-sjs8)
  - [DOB NOW approved permits](https://data.cityofnewyork.us/d/rbx6-tga4)
- **Weather:** [NOAA GHCN-Daily, Central Park](https://www.ncei.noaa.gov/cdo-web/datasets/GHCND/stations/GHCND:USW00094728/detail).
- **Prices and jobs:** BLS [construction materials prices (WPUSI012011)](https://data.bls.gov/timeseries/WPUSI012011) and [NYC construction employment (SMU36935611500000001)](https://data.bls.gov/timeseries/SMU36935611500000001).
- **Supply chains:** the NY Fed [Global Supply Chain Pressure Index](https://www.newyorkfed.org/research/policy/gscpi).

Columns used, measured date ranges and caveats: [`docs/data_sources.md`](docs/data_sources.md). Published causes of delay, with links: [`docs/research.md`](docs/research.md).

## Limitations

1. **Coverage:**
   - Only projects in the Capital Projects Dashboard are covered. The dashboard holds about 47% of the City's capital budget IDs ([NYC Comptroller, Dec 2025](https://comptroller.nyc.gov/reports/flying-blind-on-billions-how-weak-capital-data-undermines-new-york-citys-infrastructure-investments)).
   - Schools (SCA) are not in it.
   - Findings describe tracked, non-school projects.
2. **Measured slip is a lower bound:** tracking starts in May 2023, and schedules appear only once design begins.
3. **Finished projects' slip is understated** by stale or padded final forecasts (finding 2).
4. **Associations, not causes:**
   - Weather, prices and jobs are citywide series that differ between projects only through timing.
   - The regression leaves 53% of the variation unexplained.
5. **Locations:**
   - 1,742 projects (47%) have an exact location and are drawn on the map.
   - 267 more are mapped only to the middle of sites more than 1 km apart, or of a whole large park. 1,659 have no location.
   - Those 1,926 aren't drawn as blocks. The Neighborhoods view counts the 422 whose district the City's data names.
   - The permit factors start in 2022. The street-work factor ends in July 2025, when NYC DOT stopped publishing permit locations.
6. **Shared budget IDs:** 226 projects share one, and its budget is split evenly between them.
7. **Delay reasons are sparse:** 41% of schedule pushes give no reason.
8. **Optimizer inputs are assumptions:**
   - Staff hours, effectiveness, review hours, borough minimums and the agency cap are all assumed, not measured.
   - Weighting delay by budget favors large projects; weighting by days alone picks almost entirely different projects ([optimization report](docs/optimization_report.md)).
9. **The control chart is citywide**, with 9 release-to-release points.

The one-page summary for leadership is in [`reports/status_report.md`](reports/status_report.md).
