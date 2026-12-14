# Plan: a simpler app built around one question

*Written Saturday, December 12, 2026 (late evening), after a grilling session. Build overnight, review Sunday
morning, finished by about noon on Sunday, December 13. Due Monday, December 14.*

## Goal

Turn the one-page dashboard into a simple app that can be shown to employers and classmates. The model is a
classmate's NFL 4th-down calculator: **one clear question, simple inputs, the answer at the top, then the
evidence.**

**The question:** *How late will a NYC capital project finish?*

Everything that already works stays. It is reorganized into five tabs, and the problems found in review are
fixed:
- dark-map colors
- borough outlines
- smudgy unmeasured projects
- the $100M height cap
- optimizer numbers that read like money
- the e slider that changes nothing
- the hidden model accuracy
- the agency chart

**Success criteria**
- A first-time visitor sees one sentence and the Predict calculator. They get an answer and know how accurate
  it is without scrolling.
- Every number on screen matches its label. A check script recomputes the numbers independently.
- The app still runs from `app_data/` alone, with no MySQL and no `data/` folder.

**Non-goals (cut on purpose)**
- No new data sources.
- No change to the Phase 3 full model or the Phase 4 optimization model (objective, constraints, defaults).
- No stretch goals (COVID, NYT).

## Context from exploring the code

Each fact below was checked by running code in this session.

**Git and deployment**
- Branch `talha` is at `e9290ff`. **Nothing has been pushed since Phase 0**: `origin/talha` is still
  "initial repo setup", so no public link exists yet.

**Already fixed**
- The "Median slip, finished: 0.0%" card became **"Finished late: 45.8%"** on Nov 24 (`e9290ff`). It stays.

**Current app**
- `app.py` is a single 817-line page:
  - a sidebar with 8 filters
  - 5 KPI cards
  - the map with an optimizer column beside it
  - an agency dumbbell chart
  - the regression chart
  - the control chart
  - an About expander

**Held-out accuracy**
- It appears only inside the collapsed About expander, and the "R²" shown there is the *training* R².
- The real held-out figures are in `app_data/regression_summary.json`: test R² 0.468, MAE 18.0 vs 21.8 for
  always guessing the average, on 429 projects the model never saw.

**Dark map** (seen in `reports/screenshots/dashboard_overview_dark.png`)
- "Under 25% late" (light orange, #fdd49e) is the brightest color and red is the darkest. On the dark basemap,
  the worst projects blend in.
- The outlines are jagged because the full-detail shoreline (piers, Jamaica Bay islands) is drawn as is.
- Unmeasured projects are flat, 25%-opaque squares.

**Heights**
- 85 of the 1,742 drawn projects cost more than $100M, and they all get the same height.
- Budgets of drawn projects: 95th percentile $96.5M, 99th percentile $285.2M, largest $764.7M.

**Effectiveness (e)**
- `optimizer.solve` uses one e for every project, so e only multiplies the objective and never changes the picks.
- The app's caption already admits this.

**Optimizer default plan** (2,000 staff hours, 3 per borough, 35% agency cap)
- Solves in 0.4 s and picks 17 of 648 at-risk open projects. Reviewing all 648 would take 51,880 hours.
- The 17 picks hold **21.1%** of the pool's budget-weighted predicted delay and 19.1% of its budget.
- Their predicted delay totals **446 project-months**. 15% of that is 67 months; the whole pool has 14,703.
- **9 of the 17 picks drop out when the borough minimum is set to 0.** They are there to give each borough
  its 3 projects.

**Streamlit 1.67 tabs**
- `st.tabs` takes `key`, `on_change="rerun"` and `bind="query-params"`.
- Each tab has `.open`, so only the open tab needs to be drawn, and the selected tab lives in the URL (a link
  per tab).

**The model's groups** (`code/07_exposures.py`, `code/08_analyze.py`)
- `type_group`: project types with 20+ measured projects keep their name: 12 types, with Parks & recreation as
  the reference. The rest become "Other" (higher education, equipment & IT, schools, unclassified).
- `agency_group`: 10 agencies (DPR, DDC, DEP, DCAS, EDC, DOT, FDNY, NYPD, DSNY, DHS); CUNY, DOC and DOHMH
  become "Other".
- `borough_group`: the 5 boroughs, Citywide and Unknown.

**Calculator options tested** on the same 80/20 split as Phase 3 (seed 310; 1,713 train, 429 test). MAE is
in points of planned length; always guessing the average gives 21.8.

| Option | Test R² | Test MAE |
|---|---|---|
| Full 35-term model (Phase 3) | 0.468 | 18.0 |
| **Regression on type + agency + borough + budget + planned length** (plus first-report year and open flag) | **0.458** | **17.7** (19.1% better than guessing) |
| Same without agency | 0.426 | 18.3 |
| Same with "DDC yes/no" instead of agency | 0.444 | 18.2 |
| Median of the 20 most similar past projects (same type and status, closest budget and length) | 0.524 | 15.0 (17.1 vs 18.0 on open projects only) |

**Calculator details**
- Held-out errors of the chosen regression (actual − estimate), percentiles 10/25/50/75/90:
  −31.2 / −14.7 / 0.2 / 12.0 / 24.0.
- On the 193 held-out projects that match the calculator's scenario (still open, first reported in 2023), its
  MAE is 19.1.
- **Scenario check:** scoring all 2,142 projects in the model sample as "open, first reported in 2023":
  - the median estimate is 28.9% and 62.5% come out at 25% or more
  - in months: 10.3 / 16.3 / 31.2 at the 10th / 50th / 90th percentile
  - open projects' actual median slip so far is 16.2%
- So a fixed "high risk at 25%" verdict would fire for most inputs.

## Agreed decisions

| # | Decision | Chosen | Rejected and why |
|---|---|---|---|
| 1 | The app's one question | **How late will a project finish?** The app opens on Predict. The header has one sentence plus one line pointing to the oversight picks. | Optimizer first; both answers on the first screen (two answers compete) |
| 2 | Calculator engine | **Our normal-equation regression refit on the five inputs** (test MAE 17.7, R² 0.46). Every input moves the answer. The 20 most similar past projects are listed below as evidence. | 20-nearest median (more accurate, 15.0, but agency and borough don't change it); full model with typical values (untested in this use) |
| 3 | What the headline number means | **Slip so far for a project still underway after about 3 years of tracking** (open, first reported in 2023, the longest anyone was watched), shown in months and as % of planned length | Average over all tracking lengths (understates); percent only |
| 4 | Verdict | **Relative rank:** "More delay-prone than N% of City projects", ranked against the 2,142 model-sample projects scored under the same scenario | Fixed 25% label (62.5% would get it); no verdict |
| 5 | Optimizer numbers | **Plain units:** "17 projects to watch first"; share of at-risk delay covered (budget-weighted); predicted project-months among the picks (and months avoided at 15%); coverage gained from 100 more staff hours. The score is named only in the explanation. | Renaming the dollar score; switching the objective to months (changes Phase 4) |
| 6 | Effectiveness slider | **Removed.** 15% is stated once as an assumption; it only scales "months avoided". | Varying e by phase (invented numbers); keeping it relabeled |
| 7 | "Why this project?" | **Facts plus one plain reason** (details under Tab 3) | Top-3 regression factors (an extra hour); a reason column only |
| 8 | Map filters | **Borough, agency, type** in one row above the map. No sidebar. The KPI cards follow these filters. | Borough and type only; keep all 8 |
| 9 | Agency chart (changed after the grilling) | **Horizontal grouped bars**: median slip of finished vs. still-open projects for each agency, sorted from most to least slip (by the still-open bar), with the value written at the end of each bar. A bar needs 5+ projects, as now. Title: "Which agencies' projects run latest", with a one-line plain note on what slip means. | Box plot (chosen in the grilling, then replaced by you); a switch |
| 9b | Regression chart (changed after the grilling) | **Dots with lines stay.** Retitled "What's linked to more delay", with one line: a dot further right means more delay; the line shows how sure we are (95% interval). | – |
| 10 | Control chart | **End of "Where to step in"**, as the evidence that cutting delay takes a process change | End of the analysis tab; About |
| 11 | Schedule | **Build everything tonight**, committing each step on `talha`. Review Sunday morning; fixes; done around noon. | Predict only tonight; start in the morning |
| 12 | Deployment | **Open: you decide after checking the app** (see Open questions) | – |

Technical choices I made without asking, from the code (change any of these at review):
- **Tabs:** `st.tabs(..., key="tab", on_change="rerun", bind="query-params")`, drawing only the tab whose
  `.open` is true. The map is then never drawn in a hidden tab, and each tab has its own link.
- **Optimizer runs on slider release.** The Run button is gone because a solve takes 0.4 s. Results are
  cached as now.
- **Block height selector stays** (budget, planned duration, slip days). Only its caps change.
- **The Neighborhoods view and the cyan "show oversight picks" highlight stay.**
- **Unmeasured projects** are hidden by default and counted in the caption. A switch shows them as small grey
  dots instead of flat squares. They are never dropped silently.
- **Code is split into small modules,** one per tab, so each part can be explained on its own.

## Proposed design

### Header (every tab)
- **Title:** "How late will a NYC capital project finish?"
- **One sentence:** "Estimates how late a City capital project is likely to run, from 3,668 projects tracked
  May 2023 – May 2026, and suggests where extra oversight would help most."
- **One line from the current optimizer run:** "With 2,000 staff hours, the oversight model would watch 17
  projects first. See *Where to step in*."
- **Tabs:** Predict · Map · Where to step in · What's linked to delays · About the data.

### Tab 1: Predict (the landing tab)

**Inputs** (left column)

| Input | Widget | Values |
|---|---|---|
| Project type | selectbox | the model's 12 named types plus "Other" |
| Managing agency | selectbox | 10 agencies, shown with full names, e.g. "DDC (Design and Construction)", plus "Other" |
| Borough | selectbox | 5 boroughs plus Citywide |
| Budget | number input, $ millions | 0.1 to 1,000 |
| Planned length | slider, years | 0.5 to 15, step 0.5 |

Default inputs: the most common type, agency and borough, with the median budget and median planned length of
measured projects.

**Answer** (right column, in this order)
1. **Verdict:** "More delay-prone than N% of City projects". This is the percentile of the estimate among the
   2,142 sample projects, all scored under the same scenario.
2. **Headline:** "About X months late so far". Under it: "Y% of its planned length, for a project still
   underway after about 3 years of tracking."
3. **Typical range:** estimate + 25th to 75th percentile of held-out errors (−14.7 to +12.0 points), shown in
   months and %. Label: "Half of the model's held-out estimates landed within this band." Negative values read
   "early".
4. **Accuracy line:** "Tested on 429 past projects it never saw: off by 17.7 points of planned length on average;
   always guessing the average was off by 21.8."
5. **Warning when data is thin:** if fewer than 10 past projects share the chosen type and agency, say so; the
   estimate is then an extrapolation.

**Evidence** (below)
- **The 20 most similar past projects:**
  - Drawn from open, measured projects with the same type.
  - Ranked by closeness in log budget and log planned length (in standard-deviation units), plus a small
    penalty for a different agency (1.0) or borough (0.5).
  - Columns: project, agency, borough, budget, planned length, slip so far (% and months), tracked since.
  - A caption gives their median slip so far.
- **Expander, "How this estimate is built":** the starting point (reference project) plus each input's term,
  in points.
- **Wording:** "estimate" and "associated with", never "will" or "causes".

**Data**
- `app_data/calculator_model.json`, written by the pipeline. It holds:
  - column names, coefficients, the numeric means and SDs, category levels and references
  - the winsor caps and the scenario
  - held-out accuracy: n, MAE, baseline MAE, R², error quartiles, plus the scenario-subset n and MAE
  - the 2,142 scenario estimates, used for the percentile rank
- The app rebuilds one row of X with plain pandas and multiplies by the coefficients (the same math as
  `regression.build_X`).

### Tab 2: Map
- **Filter row above the map:** Borough, Managing agency and Project type multiselects (empty = all).
  - Clicking a borough or district still sets the borough and flies there.
  - `apply_map_click` runs before the filter row is drawn.
- **KPI cards:** the current 5, following the filters, with tooltips audited.
- **Control row:**
  - Projects / Neighborhoods
  - Block height: Budget / Planned duration / Slip days
  - "Show oversight picks" (the existing cyan highlight, renamed)
  - "Show projects with no measured slip" (new, off)
- **Colors:** the same 4 groups; the light map keeps today's colors.
  - The dark map gets its own steps, where lightness and chroma *rise* with delay: dim grey, dim amber, orange,
    then bright red as the most luminous.
  - The district ramp follows the same rule.
  - Final hex values are chosen with the dataviz palette validator against the dark surface.
- **Outlines:**
  - `10_build_app_data.py` writes a smoothed outline geometry: a stronger simplification, plus a small
    buffer-out/buffer-in that closes piers, dropping specks such as the marsh islands.
  - The click shapes stay as they are.
  - Lines are about 1 px (`line_width_max_pixels`), with rounded joints and softer alpha on dark. The selected
    borough is 2 px.
- **Heights** (square-root scale):
  - budget up to the largest drawn budget ($764.7M, so nothing is capped)
  - planned duration capped at 15 years (about the 99th percentile)
  - slip days capped at the 99th percentile
  - The legend text comes from the same constants.
- **Captions:** counts of exact, approximate and no-location projects, as now, plus the number of hidden
  unmeasured projects.

### Tab 3: Where to step in
- **Inputs:**
  - Staff hours slider (500–10,000, default 2,000).
  - "More assumptions" expander: minimum per borough (0–5, default 3), agency cap (20–100%, default 35%), and
    the review-hours rule.
  - The effectiveness slider is removed. The text reads: "We assume oversight trims 15% of a project's
    predicted delay (an assumption, not a measurement)."
- **Headline:** "17 projects to watch first", using H of H staff hours.
- **Three metrics, each with a help tooltip saying exactly how it is computed:**
  1. *Share of at-risk delay covered:* Σ(predicted slip % × budget) over the picks ÷ the same over all 648.
     Budget-weighted, so it matches the model's objective; e cancels out.
  2. *Predicted delay among the picks:* Σ(predicted slip % × planned length) in project-months. Sub-line: "about
     M avoided if oversight trims 15%."
  3. *100 more staff hours:* change in coverage share, from re-solving the integer model at H + 100 (not the LP
     shadow price).
- **Picks table:** project, agency, borough, type, phase, budget, predicted slip (% and months), review hours,
  why picked. Selecting a row opens the panel. With no row selected, it shows the top pick.
- **"Why this project?" panel:**
  - Predicted slip (% and months, from the Phase 3 model, which is the optimizer's input), budget and review
    hours.
  - Rank by budget-weighted delay per staff hour among the 648.
  - One reason:
    - *"Added to give {borough} its minimum of {m} projects"* if the pick is not in the plan solved with the
      borough minimum set to 0 (same H and cap)
    - otherwise *"Among the best delay covered per staff hour (rank N of 648)"*
- **Map pointer:** "8 of 17 picks have an exact location: see them on the Map tab with 'Show oversight picks'."
- **Control chart and its summary** at the end, titled "Why step in: the slip rate is stable from release to
  release."

### Tab 4: What's linked to delays
- **Accuracy card for the full model:** test R² 0.47; off by 18.0 points vs 21.8 for guessing (17.6% better);
  429 held-out projects.
- **"Which agencies' projects run latest":**
  - Note under the title: "Slip = how much later than planned a project finishes (or is now expected to),
    as a % of its planned length."
  - Horizontal grouped bars: median slip of finished-during-tracking and still-open projects for each agency,
    in the two series colors.
  - Sorted from most to least slip by the still-open bar.
  - The value (e.g. "16.5%") is written at the end of each bar, on the left for negative bars.
  - A bar needs 5+ projects. The tooltip gives n.
  - Citywide, not filtered.
- **"What's linked to more delay":** the existing dots-and-lines regression chart with its three term groups.
  - One line under the title: "A dot further right means more delay; the line shows how sure we are (95%
    interval)."
  - Caption: "associations, not causes".

### Tab 5: About the data
- Today's About text, corrected (test R², not training R²).
- **Calculator method:**
  - the scenario
  - accuracy overall (17.7) and on the scenario subset (19.1)
  - the similar-projects comparison (15.0), and why the regression is used: every input counts, and it is the
    same method as the analysis tab
- Which tab is which DMAIC phase.
- Links to the reports and data sources.

## Implementation steps (tonight, each ending in a commit on `talha`)

1. **Pipeline (about 1.5 h)**
   - `code/08_analyze.py`: a "calculator model" section:
     - fit on train, score on test (overall and the scenario subset), refit on all 2,142, and write
       `data/processed/calculator_model.json`
     - add a short section to `docs/analysis_report.md`
     - existing numbers must not change
   - `code/10_build_app_data.py`: copy the JSON into `app_data/` and write the smoothed outline geometry.
2. **App skeleton (about 1 h)**
   - `app.py` (page config, header, tabs) plus modules in `app_tabs/` (`common.py`, `predict.py`,
     `map_tab.py`, `oversight.py`, `analysis.py`, `about.py`).
   - Existing content moves into tabs first, with no behavior change, and an AppTest smoke test.
3. **Predict tab (about 1.5 h).**
4. **Map tab (about 1.5 h):** filter row, colors (validator in light and dark), outlines, the unmeasured
   switch, height caps. Screenshots checked.
5. **Where to step in (about 1.5 h):** auto-run, plain-unit metrics, the picks table with row selection, the
   Why panel, the control chart.
6. **What's linked and About (about 45 min).**
7. **Checks and docs (about 1 h):**
   - `code/check_app.py` (see Testing)
   - `code/take_screenshots.py` updated for tabs
   - the README dashboard section and screenshots; README, status report and progress report reworded to
     plain-unit optimizer numbers
   - `CLAUDE.md` notes and an "as built" note in `plans/project_plan.md`
   - `code/09_optimize.py` adds coverage share and project-months to `docs/optimization_report.md`; the score
     stays, labeled as a score

Sunday morning: you review, I fix what you flag, and it's done around noon.

**If behind, cut in this order:**
1. the "How this estimate is built" expander
2. the `09_optimize.py` report wording (README wording is still fixed by hand)
3. extra screenshots beyond the README hero images
4. dark-mode tweaks to the Neighborhoods ramp

**Never cut:** the accuracy line, plain-unit optimizer labels, the label check, the dark-map color fix.

## Testing and verification
- **Pipeline:**
  - Re-running `08_analyze.py` reproduces test R² 0.468 and MAE 18.0 / 21.8, and the calculator's 0.458 /
    17.7 with error quartiles −14.7 / +12.0.
  - Every other report section is byte-identical.
  - `09_optimize.py` still picks the same 17 projects.
- **`code/check_app.py`** (committed; plain asserts with Streamlit's `AppTest`; no MySQL):
  - Opens every tab through the `tab` query parameter, with no exceptions.
  - For each metric and number caption, it recomputes the value **independently** with pandas from
    `app_data/` and asserts the text matches. This covers the KPI cards, the calculator answer for fixed
    inputs, the percentile rank, the range, the optimizer metrics (17 picks, 21.1%, 446) and the agency bar
    values.
  - It also asserts that removed labels ("Budget-weighted delay avoided", "Value of one more staff hour",
    "Effectiveness") no longer appear.
- **Fresh copy:** only tracked files are copied to an empty folder, where the check runs, proving the app
  deploys without `data/`.
- **Real browser:** `take_screenshots.py` in light and dark. I look at each image:
  - worst projects most visible on the dark map
  - thin, smooth outlines; no smudges
  - legend on one line
  - tab links work
  - a borough click still filters and flies
- **Map colors:** the palette validator passes for the light and dark map steps.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| The calculator's 3-year scenario gives higher numbers (median 28.9%) than open projects' median slip so far (16.2%), which could alarm visitors | The label always says "still underway after about 3 years of tracking"; the range and accuracy sit next to it; About explains it |
| Rare type and agency combinations make the estimate extrapolate | Warn when fewer than 10 past projects share the type and agency |
| The calculator (5 inputs) and the map/optimizer (full model) give different estimates for the same project | Labeled separately ("calculator estimate" vs "model prediction"); About explains why |
| The new `st.tabs` state API misbehaves | Fallback: draw all tabs (slower, still correct) |
| 9 of 17 picks come from the borough-minimum rule, so the optimizer can look arbitrary | The Why panel says so plainly; the default stays at 3 (a policy choice from Phase 4), and the slider lets you test 0 |
| A permission prompt overnight pauses the build | Steps are committed one by one, so work resumes where it stopped |
| Hosting is untested (never pushed) | `requirements.txt` is pinned and Linux wheels were checked in Phase 5; the fresh-copy check runs without `data/` |

## Open questions
1. **Deployment** (you decide after checking the app):
   - Deploy early: today's version Sunday morning, the redesign after the merge.
   - Deploy once Sunday afternoon.
   - Local demo only.

   Pushing, merging and deploying are yours; I never push. If you deploy, I add the link to the README.
2. **Borough minimum of 3:** it decides 9 of the 17 picks. It stays at 3 unless you want to revisit it (that
   would change the Phase 4 numbers).

## As built (December 13, 2026)

Built overnight as planned, in commits on `talha`. Where the build differs from the plan above, and why:

- **Similar projects come from the estimate's own cohort.** They are still open and were first reported in
  2023.
  - The first version mixed cohorts. Projects first reported in 2025 have barely had time to slip (median
    0%), so for a typical Parks project the evidence read "+1%" under an estimate of "14 months late".
  - With the same cohort, the 20 similar projects average +24%, against an estimate of +23%.
  - The "First reported" column was dropped, since every row is now 2023; "Phase" replaced it.
- **The headline is worded as an average:** "the model's average for projects like this". A regression
  estimates a mean, and slip is skewed: the mean runs above the median.
- **"With 100 more staff hours" is +0.7 points**, from re-solving the yes/no model. The grilling's "about 1
  point" came from the LP shadow price.
- **District shapes are smoothed for drawing too.** The Neighborhoods view showed the same saw-toothed piers.
  Project-to-district assignment still uses the exact shapes, and its counts are unchanged (1,719 / 433 /
  1,516).
- **`code/09_optimize.py` was updated** (it was the second cut): the report and both charts now use plain
  units (coverage share, project-months, coverage points per 100 hours). The picks and the score are
  unchanged.
- **Checks:**
  - `code/check_app.py` reports 0 problems across all five tabs, and also passes on a copy with only the
    tracked files.
  - Screenshots in light and dark mode were reviewed after each round of fixes:
    - the "446 project-months" card was cut off
    - the "Why picked" column was off-screen
    - the agency axis ticks were too dense
    - the typical-range wording was unclear
  - All four were fixed.
- **Nothing was cut** from the plan.
