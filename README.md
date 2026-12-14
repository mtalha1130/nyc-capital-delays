# Why NYC capital projects finish late

New York City capital projects (bridges, parks, water and sewer systems, public buildings) often finish later than planned. This project measures how far they slip, finds which factors are **associated with** the delays, and chooses where limited oversight staff would prevent the most delay. It is an industrial-engineering (IE 310) semester project, organized with Six Sigma DMAIC (define, measure, analyze, improve, control).

The app answers one question: **how late will a NYC capital project finish?**
- Describe a project (type, agency, borough, budget, planned length) to get an estimate from our own regression.
- The estimate comes with a typical range, the model's tested accuracy, and the most similar real projects.
- Further tabs show the map, where extra oversight should go first, and what is linked to delays.

<!-- Add the live app link here after deploying on Streamlit Community Cloud (see "Run it"). -->

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/screenshots/dashboard_overview_dark.png">
  <img alt="The app's Predict tab: a project described on the left; on the right its estimated slip so far, how it ranks against City projects, a typical range and the model's held-out accuracy" src="reports/screenshots/dashboard_overview_light.png">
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
   - A five-input version (type, agency, borough, budget, planned length) powers the app's calculator. On 429 held-out projects it misses by 17.7 points of planned length on average, against 21.8 for always guessing the average.
4. **Stated reasons point to scope and permits, but 41% of schedule pushes give no reason.**
   - Of the pushes that name a reason: scope or design changes 29.9%, waiting for permits 19.9%, budget 17.5%, unforeseen site conditions 16.6%.
5. **Targeted oversight: 17 projects to watch first.**
   - With 2,000 staff hours, a PuLP model picks 17 of 648 at-risk open projects.
     - They cover **21.1%** of those projects' budget-weighted predicted delay.
     - They are predicted to run **446 project-months** late.
     - If oversight trims 15% of that (an assumption), about 67 project-months of delay are avoided.
   - On the model's score, the picks are 8.5% better than a sensible rule of thumb.
   - 9 of the 17 are there because every borough must get at least 3 projects.
   - 100 more staff hours would cover 0.7 points more. Coverage reaches 58.6% at 10,000 hours, with diminishing returns.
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
| **Analyze** | Each project's exposure over its planned window: bad-weather days, material prices, supply-chain pressure, construction jobs, and street and building permits within 250 m (MySQL `ST_Distance_Sphere`). Spearman correlations. Our own regression, solving (XᵀX) b = Xᵀy with `np.linalg.solve` and cross-checked against numpy and statsmodels to about 1e-13. 80/20 and 5-fold validation. A five-input version of the same regression for the app's calculator, validated on the same split. | `code/07`–`08`, `code/regression.py`, [analysis report](docs/analysis_report.md) |
| **Improve** | PuLP 4.2 binary model: maximize Σ e × predicted slip days × (budget / planned days) × x, a priority score (budget weighted by predicted delay, not money saved), subject to staff hours, a minimum per borough, and a cap per agency. Results in plain units: share of at-risk delay covered and project-months. Sensitivity analysis and the LP shadow price of staff time. | `code/optimizer.py`, `code/09_optimize.py`, [optimization report](docs/optimization_report.md) |
| **Control** | A five-tab Streamlit + pydeck app (calculator, map, live optimizer, analysis), plus a Laney p′ chart of the slip rate at each release. `code/check_app.py` checks that every number on screen matches its label. | `app.py`, `app_tabs/`, `code/10_build_app_data.py`, `code/check_app.py` |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/pareto_delay_reasons_dark.png">
  <img alt="Pareto chart of stated delay reasons: scope and design changes, permits, budget and site conditions make up 84% of stated reasons" src="reports/figures/pareto_delay_reasons_light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/figures/optimizer_sensitivity_dark.png">
  <img alt="Share of at-risk delay covered rises with staff hours, with diminishing returns" src="reports/figures/optimizer_sensitivity_light.png">
</picture>

## The app

One question at the top, then five tabs. Each tab has its own link, for example `?tab=Map`.

- **Predict:**
  - Enter a project's type, managing agency, borough, budget and planned length.
  - The answer is the estimated slip so far, in months and as a % of planned length. It is for a project still underway after about three years of tracking, so it is a lower bound.
  - Around it:
    - how the estimate ranks against the 2,142 tracked projects
    - a typical range (the middle half of the model's held-out errors)
    - the tested accuracy
    - the 20 most similar real projects
    - a term-by-term breakdown of the estimate
- **Map:** borough, agency and type filters, KPI cards, and a 3D map. The map has two views.
  - *Projects view:* each project with an exact location and a measured slip is a slim block.
    - Footprint = planned length (60–200 m across). Height = budget (or planned duration, or slip days).
    - Color = slip in four groups. On the dark map the worst projects are the brightest.
    - Click a borough to fly there and filter.
    - Switches show the oversight picks in cyan, and projects with no measured slip as small dots.
  - *Neighborhoods view:* one shape per [community district](https://data.cityofnewyork.us/d/5crt-au7u), colored by median slip.
- **Where to step in:**
  - Set the staff hours, and PuLP re-solves on its own.
  - Results are in plain units: projects to watch, share of at-risk delay covered, and project-months of predicted delay.
  - A "Why this project?" panel explains each pick: on value per review hour, or to meet a borough's minimum.
  - The tab ends with the control chart, which is the reason to step in at all.
- **What's linked to delays:**
  - Which agencies' projects run latest: grouped bars for finished vs still-open projects, with values at the bar ends.
  - The regression's held-out accuracy.
  - What's linked to more delay: coefficients with 95% intervals.
- **About the data:** definitions, methods, accuracy and limitations.

![Map tab, dark: filters, KPI cards and the 3D map, where the latest projects are the brightest blocks](reports/screenshots/dashboard_map.png)

![Brooklyn close-up: slim blocks sized by planned length and budget, colored by slip, inside the outlined borough](reports/screenshots/dashboard_brooklyn.png)

![Neighborhoods view: community districts colored by median slip and raised by total budget](reports/screenshots/dashboard_neighborhoods.png)

![Where to step in: 17 projects to watch first, share of at-risk delay covered, the picks table and the Why this project panel](reports/screenshots/dashboard_oversight.png)

![Control chart: share of open projects slipping at each release, with classic and Laney limits](reports/screenshots/dashboard_control.png)

![What's linked to delays: median slip by agency for finished and still-open projects, the model's held-out accuracy, and regression coefficients with 95% intervals](reports/screenshots/dashboard_analysis.png)

## Run it

### The app only

The app reads only the small `app_data/` folder in this repo, so it needs no database and no downloads.

```powershell
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --timeout 120 --retries 10 -r requirements.txt
streamlit run app.py
python code/check_app.py     # optional: checks that every number on screen matches its label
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
python code/08_analyze.py           # Analyze: Spearman, our regression, the calculator model, docs/analysis_report.md
python code/09_optimize.py          # Improve: PuLP model, docs/optimization_report.md
python code/10_build_app_data.py    # Control: builds app_data/ for the app
```

Optional:
- `code/extract_report_text.py` extracts the report PDFs' text for [`docs/research.md`](docs/research.md).
- `code/take_screenshots.py` regenerates the screenshots above. It needs `pip install playwright`.

## Repository layout

```
app.py                  the Streamlit + pydeck app: header and tabs
app_tabs/               one module per tab (predict, map_tab, oversight, analysis, about) plus common.py
app_data/               small data files the app reads (tracked in git)
code/                   numbered pipeline scripts and shared modules (config, helpers, charts, regression, optimizer)
code/check_app.py       checks every number the app shows against an independent recomputation
code/sql/               MySQL table definitions and the joins that build the project table
docs/                   generated reports, data sources, research summary, progress report
plans/                  the approved plan (project_plan.md) and the app redesign plan (app_redesign_plan.md)
reports/                status report, figures (light and dark), app screenshots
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
   - The objective is a ranking score in dollar units, not money saved. The app and reports therefore show plain units.
9. **The calculator is an estimate for projects like yours, not a forecast for one project:**
   - Its answer is slip so far after about three years of tracking, a lower bound.
   - On held-out projects it misses by 17.7 points of planned length on average.
   - A simpler "20 most similar projects" rule was more accurate (15.0 points) but ignores agency and borough. Those similar projects appear under the estimate as evidence ([analysis report](docs/analysis_report.md), section 8).
10. **The control chart is citywide**, with 9 release-to-release points.

The one-page summary for leadership is in [`reports/status_report.md`](reports/status_report.md).
