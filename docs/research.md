# Research: published causes of NYC capital project delays

This note summarizes what official and academic sources say about why New York City capital projects finish late. It also shows how each cause maps to a factor this project can measure.

**How it was built:**
- The report PDFs were downloaded by `code/01_download.py` into `data/raw/reports/`, which is git-ignored because the reports belong to their publishers.
- Their text was extracted by `code/extract_report_text.py`.
- "p." means the page number in the PDF file, counting from 1. That number can differ from the number printed on the page.
- Every fact below has a link.

**Wording rule for this project:** our own results say a factor is *associated with* delay, never that it *causes* delay. The sources below sometimes say "cause"; when quoting them we keep their words.

---

## 1. NYC Comptroller: "Flying Blind on Billions" (Fiscal Note 8-2025, December 2025)
Report page: <https://comptroller.nyc.gov/reports/flying-blind-on-billions-how-weak-capital-data-undermines-new-york-citys-infrastructure-investments>
PDF: <https://comptroller.nyc.gov/wp-content/uploads/documents/Capital-Data-Fiscal-Note-12.5.25.pdf> (author: Bailey Schweitzer, p. 20)

**Causes named (in general terms).** "Haphazard planning, weak project management, ballooning costs, poor coordination between agencies, and a lack of transparency has meant that most projects take too long, cost too much, and deliver too little" (p. 3). Since 2022, capital commitments have grown 13.9% a year and liquidations (money actually paid out) 16.6% a year, reflecting escalating construction costs (p. 3).

**The dashboard is incomplete.** This is the main finding, and it directly shapes our data.
- **Coverage:** only 46.8% of FMS IDs and 58.1% of planned commitments are in the Capital Projects Dashboard (pp. 4, 8).
- **Coverage by sponsor agency** (p. 11–12; first number = share of planned commitments, second = share of FMS IDs):

  | Agency | Commitments | FMS IDs |
  |---|---|---|
  | Education | 0.0% | 0.0% |
  | Office of Technology and Innovation | 0.0% | 0.0% |
  | MTA | 0.0% | 0.0% |
  | HPD | 0.3% | 1.4% |
  | Environmental Protection (DEP) | 89.4% | 65.1% |
  | Parks | 96.8% | 62.9% |
  | Transportation (DOT) | 97.8% | 71.6% |
- **Schools:** nearly all School Construction Authority (SCA) capital dollars are tracked as a single annual line item (e.g., "SCA24"), so school projects cannot be followed in the dashboard (p. 12).
- **Inconsistent FMS IDs:** some are holding codes, some cover a whole agency plan, and some embed fiscal years such as ANCP20 and ANCP21 (pp. 4, 9).
- **FMS ID to project ID (PID) links** (p. 15):
  - 31.1% of dashboard FMS IDs have a PID.
  - Of the linked ones, 70.8% are one-to-one and 25.0% roll up to a PID shared with other FMS IDs.
  - 2.6% map to more than one PID, and 1.6% fall into both groups.
- **Delay reasons:** "just 52.4 percent of PIDs that are delayed have a listed reason for the delay" (p. 15). By managing agency the rate runs from 33.3% (Health) to 93.0% (Police). Examples: Parks 39.1%, DDC 42.5%, DEP 51.0%, DOT 61.7% (pp. 15–16).
- **The Comptroller's method:** dashboard data merged with FMS data on FMS ID, compared within the 4–5-year plan window. About 8% of FMS IDs with more than one sponsor agency were left out (pp. 10–11). The dashboard launched on November 1, 2023 (p. 8). As of November 2025 Open Data held seven dashboard updates (p. 9).

**Recommendations** (pp. 17–19):
- Link every FMS ID to a PID.
- Require a standardized reason for every delay or overrun.
- Publish phase-by-phase planned and actual dates.
- Add SCA, HPD and OTI to the dashboard.
- Standardize FMS ID rules.
- Use the dashboard for quarterly agency performance reviews.

**How this project uses it:**
- Coverage and reason-rate caveats in `docs/data_sources.md`.
- The decision to analyze at the PID level.
- Our own versions of the 46.8% / 31.1% / 52.4% figures are computed on our download in `docs/source_profile.md`. Those scopes differ: we use 10 releases through May 2026 and all FMS IDs.

## 2. NY State Comptroller: "A Review of NYC Capital Project Delivery" (Report 1-2025, April 2024)
Press release (April 5, 2024): <https://www.osc.ny.gov/press/releases/2024/04/dinapoli-better-reporting-and-monitoring-nyc-capital-projects-needed>
PDF: <https://www.osc.ny.gov/files/reports/pdf/report-1-2025.pdf>

**Data.** The Office of the State Comptroller (OSC) analyzed the October 2023 Capital Project Detail Data (CPDD). That is the legacy OMB data this project downloads as `legacy_dollars` and `legacy_milestones`: 5,128 projects with $95.6 billion of planned spending (p. 3). For comparison, the Capital Commitment Plan held more than 8,700 project codes and more than $156 billion of planned commitments for FY2024–2033 (p. 3).

**Coverage.** The CPDD excludes about $73.9 billion, or 47.2% of planned commitments (pp. 1, 4). The largest excluded groups are HPD ($19.6 billion) and Education ($18.4 billion) (Figure 1, p. 3).

**How late?** (Figure 3, p. 4)
- About 64% of projects were delayed, meaning "at least three months past their planned completion date" (pp. 1, 4).
- 2,560 projects (49.9%) were 36 or more months late. The highlights box on p. 1 says 48.4%; the figure and text on p. 4 say 49.9%.
- 28.0% were on time and 7.0% ahead of schedule.

**Over budget?** (Figure 2, p. 4)
- 2,852 projects (50.4%) were over their initial budget, totaling $54.5 billion more than first planned.
- 39.6% were at least 20% over.
- 26.9% were on budget and 20.9% under.

**Delay and cost go together.** Projects 36+ months late went from $41.9 billion originally budgeted to $72.3 billion currently planned, an increase of 72.5% (p. 4).

**Reasons given in the CPDD** (Figure 4, p. 6), counted as projects:

| Reason | Projects | Share |
|---|---|---|
| Budgetary constraints | 2,008 | 39.2% |
| Changes in scope/design | 1,200 | 23.4% |
| Unforeseen site/field condition | 462 | 9.0% |

Legal issues, permits, non-city grants, utility work, product unavailability, hazardous conditions, new technology, state requirement contracts and contractor default together explain less than 2% (p. 5). "Budgetary constraints are not clearly defined"; they may reflect a lack of capital funding at points in the project or changes to commitment-plan funding (p. 5).

**Types and agencies.**
- Courts, waterway bridges, water supply, traffic, highways, public buildings, libraries and economic development projects were likely to *start* more than two years late. H+H, Police and Cultural Affairs projects showed similar start delays (p. 6).
- Correction, Parks, CUNY and H+H completion delays exceeded their start delays by more than 12 months on average (p. 7).
- More than half of Sanitation, Water Pollution, Water Mains, Highway Bridges, Courts and Cultural Affairs projects were at least 20% over budget, and projects spanning multiple types were over budget more than 60% of the time (p. 7).
- **DDC** manages about 16% of projects. Its costs run 50.8% above initial projections, close to the 49.8% portfolio average. Phase starts slipped 19 months on average and completions 57.5 months. "DDC has noted that scope changes were a major cause of project delays" (pp. 7–8).

**Other points.**
- Factors outside the City's direct control include "inflation, statutory procurement rules and regulations, and community and legal opposition". The analysis period includes the COVID-19 pandemic (p. 4).
- The Mayor's Management Report shows much higher on-time rates (81% of design and 76% of construction projects in FY2023) than the CPDD does (p. 8).

**Method (Appendix C, p. 15).** We reuse this method as a validation check in Phase 2:
- *Over budget:* the current plan (city plus non-city) is greater than the original budget.
- *Over time:* any task's current start or end date is later than its original date.
- *Project delay:* the average, across a project's tasks, of the months between original and current dates.

**Recommendations** (pp. 10–11):
- Move all project information to the dashboard.
- Add delay categories that separate changed priorities, cancellations and deferrals, and insufficient resources.
- Report regularly on whether reforms reduce cost and delay.

## 3. Fordham Gabelli / NYC DDC Town+Gown (Spring 2024): "Analyzing the Root Causes of Construction Delays: A Text Analytics Approach"
PDF: <https://www.nyc.gov/assets/ddc/downloads/town-and-gown/AnalyzingRootCausesofConstructionDelayATextAnalyticsApproachFordhamGabelli.pdf>
Authors: Ge Jin, Jingbo Zhang, Muyue Jin, Ruth Kissel, Tu Ho (p. 1). This is the study the project brief calls "Analyzing Root Causes of Construction Delay".

**Data and method.**
- Data: DDC's internal Delay Data, which grew out of DDC's 2019 Strategic Blueprint. Each row is one delay incident, with its category and subcategory, the affected phase (design, bid or build), a free-text description, and the schedule impact in calendar days (pp. 2–4).
- Taxonomy: 9 categories, from Scope Management to Construction Conditions (pp. 4–6).
- Methods: bag-of-words text features (3- and 4-word phrases), principal component analysis, and k-means clustering (pp. 9 onward).

**Findings.**
- The most frequent delay subcategories overall are **"9.02 Private Utilities"** and **"8.02 Public Health Emergency"** (COVID-19). "2.01 Delay by Vendor" is also significant, "pointing out the central role of supply chain management" (p. 6).
- Public building projects lean toward Public Health Emergency, Delay by Vendor, Procurement Management and Scope Changes. Infrastructure projects lean toward Private Utilities, Subsurface Field Conditions, Scope Changes and Public Health Emergency (p. 7).
- For infrastructure by phase:
  - design: scope changes dominate
  - bid: delays by external stakeholders and procurement management
  - build: "Private utilities are the major delay subcategory" (pp. 57–59)

**Limitations stated by the authors.** Results depend on how completely DDC recorded delays, and only 25–50% of the data's variation was kept after principal component analysis (p. 60).

**Why it matters here.** DDC's internal data shows utility conflicts as a leading cause for street and sewer work. The public dashboard's 12 reason codes rarely say "utility". That gap is why we measure nearby utility street work (DOT street-opening permits) directly, instead of relying on reason codes.

## 4. Fordham Gabelli / Town+Gown (Fall 2024): "Preliminary Analysis of Citywide Project Delay Categories"
PDF: <https://www.nyc.gov/assets/ddc/downloads/town-and-gown/2024FallFinalReport.pdf>
Authors: Jingbo Zhang, Muyue Jin, Ziyi Shi (p. 1).

**Data.**
- Source: the Capital Projects Dashboard, using the same schedule-history and budget/schedule tables we use, matched on agency project name and reporting period.
- Scope: 342 delayed projects from 2023–2024 out of about 8,600 citywide projects (pp. 2–3; p. 3 says 343).
- The study matched on project names; this project matches on PID, which the dashboard defines as the project identifier.

**Most frequent reasons:** changes in scope/design, then budgetary constraints, then pending permit approvals (p. 5).

**Average forecast push by reason** (p. 6):

| Reason | Average push (days) |
|---|---|
| Budgetary constraints | 388 |
| Legal issues | 343 |
| New technology | 287 |
| Unforeseen site/field conditions | 273 |
| Scope/design changes | 247 |
| Contractor default | 246 |
| Permits | 245 |
| Utility scheduling | 242 |
| Product unavailability | 199 |
| Hazardous conditions | 155 |
| Non-city grant approval | 85 |

**By borough.** Manhattan had the most delayed projects but the shortest average delay; the Bronx had the longest average delay (pp. 10–11, 14).

**By agency** (p. 13):
- DOT: scope/design (33), permits (13), site conditions (7), utility work (6).
- NYPD: site conditions (20), product unavailability (12).
- FDNY: budget (8), utility work (7).

## 5. NYC Capital Process Reform Task Force (2022–2024)
- Initial recommendations (2022): <https://www.nyc.gov/assets/home/downloads/pdf/press-releases/2022/CP-Reform-Task-Force.pdf>
- Full report (January 2023): <https://www.nyc.gov/assets/home/downloads/pdf/press-releases/2023/CP_ReformTaskForce.pdf>
- 2024 progress report: <https://www.nyc.gov/assets/home/downloads/pdf/press-releases/2024/Capital%20Process%20Reform%20Report.pdf>

The Mayor convened the Task Force in April 2022 "to undertake a comprehensive review of the city's capital process" with the goal of "reducing project completion time" (2022, p. 3). Its members included contractors, unions, designers, a Con Edison executive and the NYC Comptroller (2022, pp. 3–4).

Process frictions the City itself identifies:
- **Change orders** "can take anywhere between six to 12 months to process" (2022, p. 5).
- **Certificate to Proceed from OMB** (the approval every project needs before it starts) is a "two- to three-month process" (2022, p. 6).
- **Utilities:** "Delays related to utilities can cost the City $100,000 - $200,000 per month and can add between 6 and eighteen months to projects" (2022, p. 9).
- **Materials prices:** sharp increases from "inflationary pressures, supply chain disruptions, or geopolitical factors, can strain capital project budgets." The Task Force recommends price-adjustment clauses for fuel, steel and asphalt (2022, p. 8).
- **Unforeseen field conditions** force "a lengthy change order approval process." An expanded work allowance saved "three to nine months off the typical change order payment time" in a DDC pilot (2022, pp. 7–8).

Totals and status:
- The January 2023 report added 22 recommendations to the initial 17 (2023, p. 10). Nine needed State legislation and 30 were internal reforms (2023, p. 11).
- The 2024 report states that 24 recommendations had been carried out, with "meaningful progress with the other 15" (2024, p. 4). This is the City's own assessment.

## 6. COVID-19 construction pause (for the optional difference-in-differences)
- **March 27, 2020: pause begins.** New York State narrowed "essential" construction to "roads, bridges, transit facilities, utilities, hospitals or health care facilities, affordable housing, and homeless shelters". All other construction had to "immediately cease" except emergency work. Source: Torys LLP, March 30, 2020, <https://www.torys.com/insights/publications/2020/03/covid-19-new-york-state-clarifies-construction-activities-deemed-essential>.
  - The current Empire State Development guidance page shows a later version (updated October 23, 2020) that also lists "public or private schools": <https://esd.ny.gov/guidance-executive-order-2026>.
  - Schools are almost absent from our data, so this difference doesn't affect the design.
- **June 8, 2020: restart.** New York City's Phase One reopening let "non-essential construction and manufacturing … resume". Source: Al Jazeera, May 29, 2020, <https://www.aljazeera.com/economy/2020/5/29/new-york-city-slated-for-partial-reopening-on-june-8>.
- **Design implication.**
  - Treated group (paused): parks, libraries, cultural facilities, public buildings and similar project types.
  - Comparison group (kept working): roads and highways, bridges, water and sewer (utilities), hospitals and shelters.
  - The legacy releases fall before the pause (2020-01-16), during it (2020-04-16) and after it (2020-11-23), with earlier 2019 releases available for a pre-trend check.

---

## Synthesis: what the sources say, and what we can measure

| Cause named in the sources | Evidence | What this project measures |
|---|---|---|
| Budget / funding constraints | 39.2% of CPDD projects (OSC, p. 6); longest average push, 388 days (Fordham Fall, p. 6) | Reason codes (Pareto); budget growth %; non-city funding share |
| Scope / design changes | 23.4% of projects (OSC, p. 6); most frequent dashboard reason (Fordham Fall, p. 5); DDC's own view (OSC, p. 8) | Reason codes; budget growth %; project type |
| Unforeseen site, subsurface and field conditions | 9.0% (OSC, p. 6); infrastructure construction (Fordham Spring, p. 7); slow change orders (Task Force 2022, pp. 5, 7) | Reason codes; project type |
| Private utility conflicts | Top DDC subcategory (Fordham Spring, pp. 6, 59); 6–18 months and $100k–$200k a month (Task Force 2022, p. 9) | **DOT street-opening permits within 250 m** (mostly Con Edison, National Grid, Verizon) |
| Permits and approvals | Third most frequent (Fordham Fall, p. 5); approval steps of 2–3 months (Task Force 2022, p. 6) | Reason codes; nearby DOB permit activity |
| Vendors, supply chain, product availability | "Delay by Vendor" (Fordham Spring, p. 6); 199-day average push (Fordham Fall, p. 6) | **NY Fed GSCPI** during the project window |
| Materials prices / inflation | OSC p. 4; Task Force 2022, p. 8 | **PPI construction materials**; NYC construction employment |
| Weather and natural hazards | DDC subcategories 8.03 and 9.01 (Fordham Spring, pp. 5–6) | **Share of bad-weather days** (NOAA Central Park) |
| Public health emergency (COVID) | Top DDC subcategory (Fordham Spring, p. 6); in the OSC period (p. 4) | Reporting-year dummies; optional COVID difference-in-differences |
| Missing or weak data | Comptroller pp. 4, 15; OSC pp. 1–3 | Coverage and match-rate reporting; the limitations list |

**Gaps this project fills.** The published studies count reason codes or classify DDC's internal notes. None of them links projects to *external* conditions, meaning weather, prices, supply chain pressure and nearby street work, during each project's own planned window. None of them turns the results into a staffing decision either.
