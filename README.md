# How late will a NYC capital project finish?

**Live app:** https://nyc-capital-delays.streamlit.app/

## YouTube Presentation
**Watch the walkthrough, about 8 minutes:** https://youtu.be/246h5hH-f9E

## What This Project Is All About
A lot of New York City's capital projects, like libraries, jails, sewers and parks, finish late. The city's dashboard shows where each project stands, but not which ones are likely to slip next. This app uses the city's own data on 3,668 projects from May 2023 to May 2026 to:
* Estimate how many months late projects like yours have run
* Show the 20 most similar real projects behind each estimate
* Map the projects and compare which agencies and project types run latest
* Pick which projects an oversight team should review first when staff hours are limited

The app's tabs follow the Six Sigma DMAIC steps.

## System Architecture
```mermaid
flowchart TD
    A[NYC Open Data, NOAA, BLS, NY Fed] ==> B[Download scripts]
    B ==> C[MySQL in Docker]
    C ==> D[One row per project]
    D ==> E[Slip measures and outside factors]
    E ==> F[Regression and calculator]
    F ==> G[PuLP oversight model]
    G ==> H[Streamlit app]
```

## Tech Stack & Tools
* **Frontend & Deployment:** Streamlit, pydeck for the 3D map and Altair for the charts, deployed on Streamlit Community Cloud
* **Database:** MySQL in Docker, used to join every dataset into one row per project
* **Data & Analysis:** Python, pandas, numpy, scipy and a linear regression solved with the normal equations
* **Optimization Engine:** PuLP with the CBC solver
* **Version Control:** Git and GitHub

## How I Used AI Tools

### What Tools I Used
* **Claude Code:** Built most of the code, including the data pipeline, the analysis, the optimizer and the app.
* **Claude in the Chat App:** Helped me research data sources, plan the project, debug errors, review screenshots and draft my proposal and this README.
* **My Professor's grillme Skill:** Interviewed me about each decision before the final redesign. The plan it made is in [plans/app_redesign_plan.md][plan].

### How I Used Them
* **Project Brief:** I worked out my goals, data sources and rules with Claude and saved them in a `CLAUDE.md` file that Claude Code reads.
* **Small Steps:** I ran the app, took screenshots, asked Claude what looked wrong and turned that into the next prompt.
* **Simpler Redesign:** grillme pushed me to build the whole app around one question: how late will a project like this be?

### Shortcomings, Challenges & What AI Couldn't Do
* **No Access to the Data:** Claude in the chat couldn't download the city's data, so it couldn't check Claude Code's numbers and all the data work ran on my laptop.
* **Jumbled 3D Map:** The first map was a jumble of overlapping blocks, and you couldn't even make out the boroughs. It took several rounds of screenshots to fix.
* **Wrong Colors:** The first colors were made for a light background, so on the dark map the barely late projects were the brightest and the worst ones were the hardest to see.
* **Misleading Dollar Figures:** The optimizer first showed "$224.9M of delay avoided," which was really a ranking score. I had to catch that and switch to months of delay.
* **Checking Everything:** The tools built things fast, but I still had to check every number and label myself.

## Data Sources
* **NYC Capital Projects:** The city's Capital Projects Dashboard [budget and schedule][budget], [schedule history][history] and [spend history][spend] datasets, plus [Capital Projects Database][cpdb] map points and the older [Capital Project Detail Data][cpdd].
* **Weather:** [NOAA daily weather for Central Park][noaa].
* **Economy:** [Construction materials prices][ppi], [NYC construction jobs][jobs] and the [NY Fed supply chain index][gscpi].
* **Nearby Construction:** [DOT street permits][dot] and [DOB building permits][dob].

## Analysis

### Descriptive Analytics
* **How Late Projects Run:** Slip is how much later a project now finishes than its first reported finish date, as a share of its planned length. 65.5% of the 2,177 measured projects have slipped. Tracking only goes back to May 2023, so these numbers are a minimum.
* **Agencies:** The median open Department of Correction project has slipped 138.7% of its planned length, NYPD 82.7% and FDNY 61.4%, while Parks is at 7.3%.
* **Why Projects Say They're Late:** Four reasons cover 83.9% of the stated delays: scope or design changes, permits, budget and site conditions.
* **Outside Factors:** Weather, material prices and nearby construction don't line up with more slip once they're measured over each project's planned schedule. Construction job growth is the one outside factor that held up in the regression. These are correlations, and none of them proves a cause.
* **Predict Calculator:** Tested on 429 projects it never saw, the calculator missed by 17.7 points on average, compared with 21.8 for always guessing the average.
* **Control Chart:** About 3 in 10 open projects slip again at every release. A Laney p' chart shows that's the system's normal behavior, so fixing it means changing the process.

### Prescriptive Analytics
* **Oversight Optimizer:** A PuLP model picks which projects an oversight team should review first:
  * **Decision Variables:** 1 if a project gets a review, 0 if not.
  * **Objective Function:** Cover as much predicted delay as possible, weighted by budget.
  * **Constraints:**
    1. Review hours can't go over the staff hours available, 2,000 by default.
    2. Each borough gets at least 3 reviews.
    3. No agency gets more than 35% of the hours.
* **Result:** With 2,000 hours, the model picks 17 of the 648 projects at risk and covers 21.1% of their predicted delay, 8.5% better than a simple rule of thumb.

## Screenshots of the Tool in Action

**Predict a Project's Delay**

![Predict tab][predict]

**Map**

![Map tab][map]

**Where to Step In**

![Where to step in tab][oversight]

**What's Linked to Delays**

![What's linked to delays tab][analysis]

## Setup Instructions

### Option 1: Try the Live App
Open https://nyc-capital-delays.streamlit.app/ in your browser.

### Option 2: Run Locally
You need Python 3.12 or newer.

**1. Clone the repository**
```
git clone https://github.com/mtalha1130/nyc-capital-delays
cd nyc-capital-delays
```

**2. Create and activate a virtual environment**
```
# Windows PowerShell:
py -m venv venv
.\venv\Scripts\Activate.ps1

# Mac:
python3 -m venv venv
source venv/bin/activate
```

**3. Install dependencies**
```
pip install -r requirements.txt
```

**4. Run the Streamlit app**
```
streamlit run app.py
```
The app opens at http://localhost:8501 and doesn't need a database or any downloads.

[predict]: reports/screenshots/dashboard_overview_dark.png
[map]: reports/screenshots/dashboard_map.png
[oversight]: reports/screenshots/dashboard_oversight.png
[analysis]: reports/screenshots/dashboard_analysis.png
[plan]: plans/app_redesign_plan.md
[budget]: https://data.cityofnewyork.us/d/fb86-vt7u
[history]: https://data.cityofnewyork.us/d/95tx-snak
[spend]: https://data.cityofnewyork.us/d/qj5n-h5qp
[cpdb]: https://data.cityofnewyork.us/d/h2ic-zdws
[cpdd]: https://data.cityofnewyork.us/d/wa2y-rh4b
[noaa]: https://www.ncei.noaa.gov/cdo-web/datasets/GHCND/stations/GHCND:USW00094728/detail
[ppi]: https://fred.stlouisfed.org/series/WPUSI012011
[jobs]: https://fred.stlouisfed.org/series/SMU36935611500000001
[gscpi]: https://www.newyorkfed.org/research/policy/gscpi
[dot]: https://data.cityofnewyork.us/d/tqtj-sjs8
[dob]: https://data.cityofnewyork.us/d/rbx6-tga4
