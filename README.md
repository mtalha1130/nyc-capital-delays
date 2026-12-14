# How late will a NYC capital project finish?

Live app: https://nyc-capital-delays.streamlit.app/
YouTube video (about 5 minutes): [PASTE YOUTUBE LINK]

The video starts with the finished app, then goes through what I built and how I built it.

## What this project is about

New York City spends billions on capital projects like libraries, jails, sewers, bridges and parks, and a lot of them finish late. The city's Capital Projects Dashboard shows where each project stands right now. It doesn't say which projects are likely to slip next or where the city should step in.

My app is built around one question: how late will a project like this be? You pick a project type, agency, borough, budget and planned length, and it estimates how many months late similar projects have run. It gives a typical range and lists the 20 most similar real projects underneath, so you can see the evidence. The app also maps the projects, shows which agencies and project types go along with more delay, and uses a PuLP model to pick which projects an oversight team should watch first when staff hours are limited.

The data covers 3,668 city capital projects across 10 dashboard releases, from May 2023 to May 2026.

![Predict tab](reports/screenshots/dashboard_overview_dark.png)

I grew up in this city and have watched projects in my own neighborhood drag on for years, so I wanted to know why. I also want to work as a technical program manager, and this is the kind of problem TPMs deal with every day: figuring out which projects are going off track and where to spend limited attention.

## Background research

Before building anything I read what the city and outside researchers had already found.

- The NY State Comptroller reviewed 5,128 city projects in 2024 and found about 64% were delayed. The most common reasons the city gave were budgetary constraints (39.2% of projects), changes in scope or design (23.4%) and unforeseen site conditions (9.0%). ([report](https://www.osc.ny.gov/files/reports/pdf/report-1-2025.pdf))
- A 2026 NYC Comptroller audit of the Department of Design and Construction found that 80% of its projects finishing after FY2018 were behind their original date, by 3.5 years on average. ([audit](https://comptroller.nyc.gov/reports/audit-report-of-the-department-of-design-and-constructions-mitigation-of-delays-and-cost-overruns-on-capital-construction-projects))
- A Town+Gown student study of 342 delayed dashboard projects found budget-related delays lasted the longest, about 388 days on average. ([study](https://www.nyc.gov/assets/ddc/downloads/town-and-gown/2024FallFinalReport.pdf))
- The NYC Comptroller found the dashboard covers only about 47% of the city's capital budget IDs, and school construction isn't in it at all. ([report](https://comptroller.nyc.gov/reports/flying-blind-on-billions-how-weak-capital-data-undermines-new-york-citys-infrastructure-investments))

Weather and material shortages barely show up in the city's own delay codes, so I treated them as second-tier suspects and tested budget, project type and agency first. My longer notes are in [docs/research.md](docs/research.md).

## How the project follows Six Sigma (DMAIC)

I organized the work around the DMAIC steps from my Six Sigma Green Belt training, and the app's tabs follow the same steps.

| App tab | DMAIC step | What it shows |
|---|---|---|
| About the data | Define | The question, the data, the methods and their limits |
| Map | Measure | Where the projects are and how late each one runs |
| What's linked to delays | Analyze | Which agencies and project types go along with more delay |
| Predict | Analyze (applied) | How late projects like yours have run |
| Where to step in | Improve and Control | Which projects extra oversight should go to first, plus a control chart |

## Tech stack and tools

- Python (3.12 or newer), with pandas and numpy for cleaning and analysis
- MySQL 8.4 in Docker to load every dataset and join them into one row per project (SQLAlchemy and PyMySQL to talk to it)
- scipy for the Spearman correlations
- My own linear regression, solved with the normal equations in numpy, with statsmodels as a cross-check
- PuLP 4.2 with the CBC solver for the optimization model
- pyproj and shapely to put DOT permits and borough shapes on the same map
- Streamlit for the web app, pydeck for the 3D map, Altair for the dashboard charts, and matplotlib for the report figures
- Streamlit Community Cloud for hosting
- Git and GitHub for version control, PowerShell on Windows

### How it fits together

```mermaid
flowchart TD
    A[NYC Open Data, NOAA, BLS, NY Fed] --> B[Download scripts]
    B --> C[MySQL in Docker]
    C --> D[SQL joins: one row per project]
    D --> E[Slip measures and delay-reason Pareto]
    E --> F[Outside factors over each project's planned window]
    F --> G[Spearman, my regression, calculator]
    G --> H[PuLP oversight model]
    H --> I[Streamlit app]
```

## How I used AI tools

### What tools
- Claude Code on my laptop, to build the data pipeline, the analysis, the optimizer and the Streamlit app
- Claude (chat), to research data sources and outside studies, plan the project, draft my proposal, debug errors and review screenshots of the dashboard
- My professor's grillme skill, to plan the final redesign. It interviewed me about each decision before any code changed, and the plan it produced is in [plans/app_redesign_plan.md](plans/app_redesign_plan.md).

### How I used them
I started by writing out my goals, data sources and rules as a project brief that Claude Code reads (a `CLAUDE.md` file, which I keep on my laptop), and used plan mode so Claude Code laid out a plan before writing code. After that I worked in small steps. I'd run the app, take screenshots, ask Claude what looked wrong, and turn that feedback into the next prompt. Near the end I used grillme to make the app simpler, and it pushed me to pick one main question for the app to answer.

### Shortcomings and what the AI couldn't do
- Claude in the chat couldn't download the city's data, because its workspace blocks most websites. That meant it couldn't double-check Claude Code's numbers, and all the data work had to run on my laptop.
- The first 3D map was a jumble of overlapping blocks, and you couldn't even make out the boroughs. It took several rounds of screenshots and feedback before the blocks were readable.
- The first color scheme was made for a light background. On the dark map, the projects that were barely late were the brightest thing on screen and the worst ones were the hardest to see.
- The optimizer first showed "$224.9M of delay avoided" and "$106,437 per staff hour." Those were a ranking score, and I had to catch that and switch to plain units like months of delay.
- While I was learning PuLP for this class, Claude suggested syntax from an older version that PuLP 4.2 no longer accepts, so I learned to check suggestions against the version I had installed.
- A lot of instructions assumed a Mac (`nano`, `touch`, `source`), so I had to translate them for PowerShell.

The tools were fast at building things, but I still had to check every number and label. Most of my time went into reviewing what they made and deciding what to change next.

### What I did myself
Claude Code wrote most of the code. My job was closer to a technical program manager's. I picked the problem and the data sources, worked out the project brief and requirements with Claude's help, and made the design calls: building the app around one question ("how late will it be?"), using a five-input model for the calculator, reporting plain units instead of a dollar score, and switching the agency chart to bars so anyone can read it. I reviewed every version of the app and caught problems the AI missed, like the jumbled map, colors that made the least-late projects stand out, dollar figures that weren't real money, and README claims about data the code never used. I wrote this README and recorded the video myself.

## Data sources

| Source | What it gives me | Gaps |
|---|---|---|
| [Capital Projects Dashboard: Budget and Schedule](https://data.cityofnewyork.us/d/fb86-vt7u) | Project list, agency, phase, budget and dates across 10 releases | Covers about 47% of capital budget IDs; no schools |
| [Capital Projects Dashboard: Schedule History](https://data.cityofnewyork.us/d/95tx-snak) | Every forecast finish date the city reported, plus delay reasons | History starts in May 2023 |
| [Capital Projects Dashboard: Budget Spend History](https://data.cityofnewyork.us/d/qj5n-h5qp) | Original vs. latest budget | Some projects have no budget history |
| [Capital Projects Database (CPDB) points](https://data.cityofnewyork.us/d/h2ic-zdws) | Map locations, joined by FMS ID | 1,659 projects have no location |
| [Legacy Capital Project Detail Data](https://data.cityofnewyork.us/d/wa2y-rh4b) | Older city data with delay reasons, 2019 to 2023 | Stopped in October 2023 |
| [NOAA daily weather, Central Park](https://www.ncei.noaa.gov/cdo-web/datasets/GHCND/stations/GHCND:USW00094728/detail) | Daily rain, snow and temperature since 1990 | One station for the whole city |
| [Construction materials prices (WPUSI012011)](https://fred.stlouisfed.org/series/WPUSI012011) | Monthly price index, downloaded from BLS | National, not NYC-specific |
| [NYC construction jobs (SMU36935611500000001)](https://fred.stlouisfed.org/series/SMU36935611500000001) | Monthly construction employment in NYC | Not seasonally adjusted |
| [NY Fed Global Supply Chain Pressure Index](https://www.newyorkfed.org/research/policy/gscpi) | Monthly supply chain stress | Global, not construction-specific |
| [DOT Street Construction Permits](https://data.cityofnewyork.us/d/tqtj-sjs8) | Utility street work near each project | Locations stop after July 2025 |
| [DOB NOW approved building permits](https://data.cityofnewyork.us/d/rbx6-tga4) | Private construction near each project | Only counted for projects with a map location |

Row counts, columns and every caveat are in [docs/data_sources.md](docs/data_sources.md).

## Setup

### Option 1: try the live app
Open https://nyc-capital-delays.streamlit.app/. Nothing to install.

### Option 2: run the app on your computer
The app only reads the small `app_data/` folder in this repo, so it doesn't need the database or any downloads. You need Python 3.12 or newer.

1. Clone the repo.
```
git clone https://github.com/mtalha1130/nyc-capital-delays
cd nyc-capital-delays
```

2. Make a virtual environment and turn it on.
```
# Windows (PowerShell):
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1

# Mac:
python3 -m venv venv
source venv/bin/activate
```

3. Install the packages.
```
python -m pip install --timeout 120 --retries 10 -r requirements.txt
```

4. Start the app. It opens at http://localhost:8501.
```
streamlit run app.py
```

### Option 3: rebuild everything from the public data
1. Copy `.env.example` to `.env` and set the MySQL passwords.
2. Start MySQL with `docker compose up -d`.
3. Run the scripts in order from the project folder:
```
python code/00_check_pulp.py        # checks that PuLP 4.2 and its solver work
python code/01_download.py          # downloads NYC Open Data, NOAA, BLS and NY Fed data
python code/02_profile_sources.py   # writes docs/source_profile.md
python code/03_download_permits.py  # downloads DOT and DOB permits (large; resumes if interrupted)
python code/04_load_mysql.py        # loads every table into MySQL
python code/05_build_projects.py    # joins everything into one row per project
python code/06_measure.py           # slip measures and the delay-reason Pareto
python code/07_exposures.py         # outside factors over each project's planned window
python code/08_analyze.py           # Spearman, my regression and the calculator model
python code/09_optimize.py          # the PuLP oversight model
python code/10_build_app_data.py    # builds app_data/ for the app
```

## Screenshots

| Predict a project's delay | Map |
|---|---|
| ![Predict](reports/screenshots/dashboard_overview_dark.png) | ![Map](reports/screenshots/dashboard_map.png) |
| Where to step in | What's linked to delays |
| ![Optimizer](reports/screenshots/dashboard_oversight.png) | ![Analysis](reports/screenshots/dashboard_analysis.png) |

## Analysis

### Descriptive: what happened
Slip is how much later a project's finish date got, as a share of its planned length:

slip % = (latest forecast or actual finish − first reported finish) / (first reported finish − planned start)

2,177 of the 3,668 projects have a measured slip, and 65.5% of them are finishing late. Of the projects that finished during tracking, 45.8% finished late. Open projects have slipped a median of 16.5% of their planned length so far.

Late projects aren't spread evenly across agencies. The median open project at the Department of Correction has slipped 138.7% of its planned length, followed by NYPD at 82.7% and FDNY at 61.4%. Parks (7.3%) and Sanitation (9.1%) sit at the bottom.

The map draws 1,742 projects with an exact location. Another 267 are only placed at the middle of a large site, and 1,659 have no location at all, so the map shows about half the projects.

### Why projects say they're late: delay-reason Pareto
Between May 2023 and May 2026 the city pushed project finish dates back 4,164 times, and 58.9% of those pushes came with a reason. Four reasons cover 83.9% of the stated delays: scope or design changes (29.9%), waiting for permits (19.9%), budgetary constraints (17.5%) and unforeseen site conditions (16.6%). Most of those are things the city controls, at least partly, which is the case for targeted oversight.

![Delay-reason Pareto](reports/figures/pareto_delay_reasons_dark.png)

As a check on my data, I rebuilt the State Comptroller's 2024 delay-reason counts from the city's older data and got the same numbers: 2,008 projects with budgetary constraints, 1,200 with scope or design changes and 462 with site conditions. Details are in [docs/measure_report.md](docs/measure_report.md).

### Outside factors: what else lines up with slip?
I measured each outside factor over the project's planned window (design start to first reported finish), so a delay couldn't inflate its own exposure. Then I checked Spearman correlations with slip and added the factors to my regression. With 12 factors tested, I used a Bonferroni cutoff of p < 0.0042.

| Factor | Spearman ρ | p | What it means |
|---|---|---|---|
| Budget size | +0.127 | <0.001 | Bigger projects slip more |
| Bad-weather days | −0.046 | 0.033 | No real link after correcting for 12 tests |
| Materials price growth | −0.179 | <0.001 | Linked to slightly less slip, the opposite of what I expected |
| Supply chain pressure | −0.142 | <0.001 | Same direction as prices |
| NYC construction job growth | +0.012 | 0.585 | No link on its own |
| Utility street permits within 250 m | +0.014 | 0.658 | No link |
| Building permits within 250 m | +0.058 | 0.055 | No clear link |
| Budget growth before tracking | +0.037 | 0.108 | No clear link |

I don't read the negative price result as prices helping. In the full regression, with type, agency, size and the other factors held fixed, the price effect isn't significant, so the raw correlation is probably picking up when projects were planned.

Construction jobs behaved differently in the regression. Holding project type, agency, size and the other factors fixed, projects planned while NYC construction employment grew faster slipped about 4.8 percentage points more per standard deviation, and that held in 7 of the 8 model versions I tried. It fits the idea that a tight labor market slows projects down.

When I measured weather and prices over the actual (delayed) window instead of the planned one, both looked significant. That's reverse causation: a project that runs late sits through more winters and more price changes.

![Spearman correlations](reports/figures/spearman_dark.png)

Full tables are in [docs/analysis_report.md](docs/analysis_report.md). These are correlations, and none of them proves a cause.

### Predictive: how late will it be?
I wrote my own linear regression with the normal equations. The full model uses project type, managing agency, borough, budget, planned length and the outside factors above. I trained it on 80% of the 2,142 measured projects and tested it on the other 429, which it never saw.

- The full model has a held-out R² of 0.47 and misses by 18.0 points on average, compared with 21.8 for always guessing the average.
- The Predict calculator uses a five-input version (type, agency, borough, budget, planned length) and misses by 17.7 points. Its typical range is the middle half of those held-out errors, from −14.7 to +12.0 points.
- I also tested a simpler rule, the median slip of the 20 most similar past projects. It was more accurate (15.0 points) but ignores agency and borough, so the calculator uses the regression and shows those 20 projects underneath as evidence.

In the regression, public safety and justice projects (jails, police, fire) slip about 40 percentage points more than a similar parks project, and projects managed by DDC slip about 15 points less than similar projects managed by other agencies.

### Prescriptive: where should the city step in?
A PuLP model picks which at-risk projects an oversight team should review first.

- Decision variable: x = 1 if a project gets an oversight review, 0 if not
- Objective: cover as much budget-weighted predicted delay as possible
- Constraints: review hours can't exceed the staff hours available (default 2,000, about 1.25 full-time analysts for a year), each borough gets at least 3 reviews, and no agency gets more than 35% of the hours
- Review hours per project: 40, 80, 120 or 200, depending on budget

The candidate pool is the 648 open projects predicted to slip at least 25% of their planned length. Reviewing all of them would take 51,880 hours. With 2,000 hours, the model picks 17 projects that cover 21.1% of the at-risk delay and are predicted to run about 446 project-months late. If oversight cut their delay by 15%, that would avoid about 67 project-months. Another 100 staff hours would cover 0.7 more points.

The optimizer does 8.5% better than a simple rule of thumb (meet each borough's minimum with its cheapest projects, then pick by best value per hour) under the same constraints. The borough rule matters a lot: 9 of the 17 picks are only there because of it. Spreading oversight across boroughs means giving up some of the delay the model could otherwise cover.

Details and the staff-hours sensitivity analysis are in [docs/optimization_report.md](docs/optimization_report.md).

### Control: is slipping a system problem?
At each dashboard release I checked what share of open projects had a later finish date than at their previous report. On average it was 29.2%, ranging from 17.8% to 37.5%, with about 1,586 projects compared each time. All 9 releases fall outside a classic p-chart's limits, but with this many projects those limits are only a few points wide. On a Laney p' chart, which allows for that extra variation, no single release stands out. The slipping is the system's normal, common-cause behavior, so reducing it means changing the process, for example with targeted oversight, instead of chasing one bad release.

![Control chart](reports/screenshots/dashboard_control.png)

### Main findings
- About 3 in 10 open projects slip again at every release, and that rate holds steady from release to release.
- Scope or design changes, permits, budget and site conditions explain 83.9% of the stated delays.
- Public safety and justice projects slip about 40 points more than similar parks projects, and the Department of Correction's open projects have slipped 138.7% of their planned length.
- Projects managed by DDC, the city's construction agency, slip about 15 points less than similar projects.
- Weather, material prices and nearby construction aren't linked to more slip once you measure them fairly. Construction job growth is the one outside factor that held up.

### Limitations
- Slip is only tracked since May 2023, so it's a minimum. Delays before then aren't counted.
- The dashboard leaves out about half of the city's capital budget IDs, including all school projects.
- About half the projects don't have an exact location, so they aren't on the map and have no permit counts.
- Staff hours, review hours, the borough minimum, the agency cap and the 15% oversight effectiveness are my assumptions, not measurements.
- 41.1% of the city's forecast pushes give no reason at all.
- The regression shows what goes along with delay. It can't show what causes it.

### Next steps
- Find a way to measure delay from the original plan before 2023. The city's older milestone data couldn't do it at the project level (see [docs/data_sources.md](docs/data_sources.md)).
- Geocode the 1,659 projects without a location so they can go on the map.
- Test news coverage and the stock market as outside factors.
- Turn the optimizer's picks into a real pilot with a comparison group, to measure how much oversight actually helps.

More detail: [status report](reports/status_report.md), [measure report](docs/measure_report.md), [analysis report](docs/analysis_report.md), [optimization report](docs/optimization_report.md).
