# Data sources

Every source below was checked on **2026-11-17**:
- downloaded by `code/01_download.py` into `data/raw/` (git-ignored)
- profiled by `code/02_profile_sources.py`

Row counts, column names and date ranges come from the generated report [`source_profile.md`](source_profile.md). Facts marked *(live query)* come from read-only API queries made the same day. "Columns used" is what the plan needs; later phases may add more.

## Summary

| # | Source | Publisher | Rows downloaded | Measured range | Used for |
|---|---|---|---|---|---|
| 1 | [CPD: Citywide Budget and Schedule](https://data.cityofnewyork.us/d/fb86-vt7u) | Mayor's Office of Operations | 56,525 | 10 releases, 2023-05 to 2026-05 | project list, agency, phase, budget, dates, FMS ID to PID |
| 2 | [CPD: Schedule History and Variance](https://data.cityofnewyork.us/d/95tx-snak) | Mayor's Office of Operations | 22,464 | 10 releases, 2023-05 to 2026-05 | slip measures, delay reasons |
| 3 | [CPD: Budget Spend History and Variance](https://data.cityofnewyork.us/d/qj5n-h5qp) | Mayor's Office of Operations | 53,495 | 64 months, 2006-09 to 2026-05 | original vs latest budget |
| 4 | CPDB [Points](https://data.cityofnewyork.us/d/h2ic-zdws) / [Polygons](https://data.cityofnewyork.us/d/9jkp-n57r) / [All projects](https://data.cityofnewyork.us/d/fi59-268w) | Dept. of City Planning | 2,776 / 1,784 / 12,929 | FY2026 plan | map locations; city vs non-city funding |
| 5 | [Legacy CPDD: Dollars](https://data.cityofnewyork.us/d/wa2y-rh4b) | Mayor's Office of Management and Budget | 72,437 | 14 releases, 2019-04 to 2023-10 | original budget, delay reasons, borough |
| 6 | [Legacy CPDD: Milestones](https://data.cityofnewyork.us/d/s7yh-frbm) | Mayor's Office of Management and Budget | 497,727 | 14 releases, 2019-04 to 2023-10 | original vs current task dates |
| 7 | [Borough Boundaries](https://data.cityofnewyork.us/d/gthc-hcne) | Dept. of City Planning | 5 shapes | updated 2026-11-02 | clickable borough map layer |
| 7b | [Community Districts](https://data.cityofnewyork.us/d/5crt-au7u) | Dept. of City Planning | 71 shapes (59 districts + 12 joint interest areas) | updated 2026-11-02 | dashboard Neighborhoods view |
| 8 | [NOAA GHCN-Daily, Central Park](https://www.ncei.noaa.gov/cdo-web/datasets/GHCND/stations/GHCND:USW00094728/detail) | NOAA NCEI | 13,466 days | 1990-01-01 to 2026-11-13 | bad-weather days |
| 9 | [PPI Construction Materials](https://fred.stlouisfed.org/series/WPUSI012011) | BLS (via FRED) | 442 months | 1990-01 to 2026-10 | material price change |
| 10 | [NYC construction employment](https://fred.stlouisfed.org/series/SMU36935611500000001) | BLS (via FRED) | 441 months | 1990-01 to 2026-09 | labor market change |
| 11 | [Global Supply Chain Pressure Index](https://www.newyorkfed.org/research/policy/gscpi) | Federal Reserve Bank of New York | 346 months | 1998-01 to 2026-10 | supply chain pressure |
| 12 | [DOT Street Construction Permits (2022–Present)](https://data.cityofnewyork.us/d/tqtj-sjs8) | NYC DOT | 50,000 sample (780,892 match our filter) | work starts 2022-01-01 to 2025-07-31 with a location | nearby utility street work |
| 13 | [DOB NOW: Build – Approved Permits](https://data.cityofnewyork.us/d/rbx6-tga4) | NYC Dept. of Buildings | 50,000 sample (201,788 match our filter) | issued 2022-01-01 to 2026-11-16 | nearby private construction |
| 14 | [NYT Article Search API](https://developer.nytimes.com/docs/articlesearch-product/1/overview) (optional) | New York Times | – | not checked yet | news-volume stretch goal |

---

## Core NYC Open Data (joined on FMS ID, rolled up to PID)

### 1. Capital Projects Dashboard: Citywide Budget and Schedule (`fb86-vt7u`)
- **What it is:** one row per FMS ID per dashboard release. The publisher's note says each row is "uniquely identified by its FMS ID", but the table actually repeats every FMS ID once per release.
  - There are 10 releases (3 a year, following the City's Capital Commitment Plan): 202305 to 202605.
  - The table holds 8,171 FMS IDs and 3,638 PIDs. The PID is the agency's project ID, and it is what links an FMS ID to a schedule.
- **Columns used:**
  - IDs and descriptions: `reporting_period`, `managing_agency`, `sponsor_agency`, `pid`, `fms_id`, `fms_project_name`, `agency_project_name`
  - Money: `total_budget`, `spend_to_date`
  - Phase and dates: `current_phase`, `current_phase_start`, `forecast_completion`, `actual_design_start`, `actual_design_end`, `actual_construction`, `actual_construction_1`, `actual_construction_start`, `actual_construction_end`
  - Location and category: `borough`, `community_board`, `ten_year_plan_category`
- **Misleading column names:** we checked the display names *(live query)*.
  - `actual_construction` is "Actual Construction **Procurement** Start".
  - `actual_construction_1` is "Actual Construction Procurement End".
  - `spend_to_date_1` is "Spend to Date (%)".
- **Measured:**
  - `agency_data_date` runs from 2023-04-26 to 2026-07-10.
  - `pid` is empty in 26,461 of 56,525 rows.
  - Only 4,016 of 8,171 FMS IDs (49.1%) ever have a PID.
  - Dates outside 1990–2045: `forecast_completion` 1 (3026-05-01), `actual_construction_end` 1 (1775-12-31), `current_phase_start` 2 and `actual_design_start` 2 (1901-01-01 placeholders), `actual_design_end` 3.
- **Caveats:**
  - `total_budget` is FMS *commitments*, meaning registered contracts. It is not a full cost estimate, and it grows as each phase gets contracted.
  - "Only projects in the design phase or later have project schedules displayed" (publisher's description), so measured delay is a lower bound.
  - `current_phase` has 60 different labels, including FMS status codes like "(Pending)", "(Completed)" and "(Cancelled)". `ten_year_plan_category` has 144 labels with inconsistent capitalization *(live query)*. Phase 1 maps both to short, readable lists.
  - **Schools are essentially absent:** DOE has 29 of 56,525 rows *(live query)*. The NYC Comptroller reports that SCA dollars are a single annual line item ([research.md §1](research.md)).
  - The dashboard covers only 46.8% of FMS IDs citywide ([research.md §1](research.md)).

### 2. Capital Projects Dashboard: Schedule History and Variance (`95tx-snak`)
- **What it is:** one row per **PID** per release, giving that release's forecast or actual completion date. It has **no FMS ID column**, so it can only be joined through table 1's PID.
- **Columns used:** `reporting_period`, `managing_agency`, `pid`, `agency_project_name`, `current_phase`, `completion_date`, `completion_date_type` (Forecast or Actual), `variance_day`, `reason_for_forecast_completion_change`, `data_date`
- **Measured:**
  - 3,661 PIDs; 99.2% of them also appear in table 1.
  - `completion_date` is filled in 17,159 of 22,464 rows, so **23.6% are empty**. One value is out of range (3026-05-01).
  - 2,455 rows have a reason.
  - Reason codes *(live query)*: 12 standard codes, one of them spelled two ways ("UNFORESEEN HAZARDOUS CONDITION" and "…CONDITIONS").
  - Rows per release: 1,770 in 202305, rising to 2,269 in 202605.
- **Caveats:**
  - "First reported finish" means the first dashboard release (May 2023 for most projects), not the original plan. So measured slip is a lower bound.
  - A reason is only expected when a forecast moves. The NYC Comptroller found only 52.4% of delayed PIDs list one.

### 3. Capital Projects Dashboard: Budget Spend History and Variance (`qj5n-h5qp`)
- **ID confirmed:** `qj5n-h5qp` is "Capital Projects Dashboard – Citywide Budget Spend History and Variance".
- **What it is:** one row per FMS ID per month reported. The publisher says "the earliest snapshot represents the 'original budget' of a project".
- **Columns used:** `fms_id`, `year_month_reported`, `total_budget`, `spend_to_date`, `budget_variance`
- **Measured:**
  - 5,645 FMS IDs.
  - 64 distinct months from 2006-09 to 2026-05.
  - 99.9% of its FMS IDs are in table 1, but it covers only 69.0% of table 1's FMS IDs.
- **Caveat:** it is based on commitments, so "growth" partly reflects later phases being contracted. For budget growth we prefer the legacy original-vs-current plan (table 5), which is the measure the State Comptroller used.

### 4. Capital Projects Database (CPDB): Points (`h2ic-zdws`), Polygons (`9jkp-n57r`), All projects (`fi59-268w`)
- **What it is:** City Planning's project-level view of the FY2026 Capital Commitment Plan (version label `fisa_2026`, *live query*). `projectid` equals the FMS ID, and `maprojid` is the agency code plus `projectid`.
- **Columns used:**
  - `projectid`, `maprojid`, `magencyacro`, `description`, `typecategory`
  - `the_geom` (multipoints or polygons; each project becomes one centroid)
  - Funding split: `plannedcommit_citycost` / `plannedcommit_noncitycost` in the map tables, and `totalcityplannedcommit` / `totalnoncityplannedcommit` in the all-projects table. The column names differ between the tables.
- **Measured:**
  - Distinct project IDs: 2,775 (points), 1,784 (polygons), 12,905 (all projects).
  - Share of dashboard FMS IDs matched: 25.1% (points), 15.0% (polygons), 86.5% (all projects).
  - For the 3,661 PIDs with schedule history: **37.5% have a point, and 55.0% have a point or a polygon.**
- **Caveats:**
  - It's a snapshot of one plan.
  - It maps only projects City Planning could locate.
  - A centroid is approximate for long linear projects such as streets and water mains.

### 5. Legacy Capital Project Detail Data: Dollars (`wa2y-rh4b`)
- **What it is:** OMB's older project report, 3 releases a year. "Starting in January 2024, OMB will no longer update this dataset" (publisher's description). The State Comptroller analyzed its October 2023 release ([research.md §2](research.md)).
- **Columns used:** `pub_date`, `project_id` (= FMS ID), `boro`, `managing_agcy`, `typ_category_name`, `delay_desc`, `orig_bud_amt`, `city_plan_total`, `noncity_plan_total`
- **Measured:**
  - 8,740 project IDs, matching 73.1% of dashboard FMS IDs.
  - 14 releases from 2019-04-25 to 2023-10-26. The October 2023 release has **5,128 rows, the same count OSC analyzed**.
  - One release code is malformed: `2021122` (5,328 rows). The milestones table writes the same release as `20211122`.
- **Caveats:**
  - Dollar values are **in thousands**.
  - A blank `delay_desc` means "not delayed or no explanation".
  - Delay reasons use the same 12 codes as table 2.

### 6. Legacy Capital Project Detail Data: Milestones (`s7yh-frbm`)
- **What it is:** one row per task per project per release, with original and current start/end dates.
- **Columns used:** `pub_date`, `project_id`, `seq_number`, `task_description`, `orig_start_date`, `orig_end_date`, `task_start_date`, `task_end_date`
- **Measured:**
  - 8,970 project IDs, matching 74.2% of dashboard FMS IDs.
  - 25 task names *(live query)*, such as "DESIGN", "CONSTRUCTION", "SUBSTANTIAL COMPLETION".
  - Dates outside 1990–2045: `orig_start_date` 138, `orig_end_date` 261, `task_start_date` 997, `task_end_date` 1,297. Placeholder values include 1899-12-01.
- **Caveat:** task lists differ by agency, so "project start" and "project end" need a documented rule (Phase 2).
- **Found in Phase 2** ([`measure_report.md`](measure_report.md) §5): this table **cannot give a project-level slip %**, for three reasons.
  - Its "original" dates are reset between releases: 83.5% of linked tasks seen in 2+ releases changed their original end date.
  - One release lists only part of a project's tasks: the span is a median 339 days, against 1,740 days of planned length in the dashboard.
  - Its finish dates don't match the dashboard for the same project: at most 4.4% fall within a month.

  It is used only for the State Comptroller check, delay reasons, and same-task comparisons.

### 7. Borough Boundaries (`gthc-hcne`)
- **What it is:** the official City Planning borough outlines, clipped to the shoreline. GeoJSON: <https://data.cityofnewyork.us/resource/gthc-hcne.geojson>
- **Measured:** 5 MultiPolygons (Staten Island, Brooklyn, Queens, Manhattan, Bronx), 3,166,888 bytes; properties `borocode`, `boroname`, `shape_area`, `shape_leng`.
- **Use:** the clickable borough layer in the dashboard. Phase 5 saves a simplified copy to `app_data/` so the deployed app loads quickly.

### 7b. Community Districts (`5crt-au7u`), added Nov 24 for the dashboard's Neighborhoods view
- **Link:** <https://data.cityofnewyork.us/d/5crt-au7u>. GeoJSON: <https://data.cityofnewyork.us/resource/5crt-au7u.geojson>
- **What it is:** NYC Department of City Planning community district boundaries, clipped to the shoreline. DCP's description says the city has "59 community districts. There are also 12 Joint Interest Areas (JIAs). The JIAs are major parks and airports and are not contained within any community district."
  - `boro_cd` is the ID: the first digit is the borough code and the last two are the district or JIA number. The borough codes are 1 Manhattan, 2 Bronx, 3 Brooklyn, 4 Queens and 5 Staten Island.
- **Measured:** 71 MultiPolygons (59 districts + 12 JIAs), 3,791,565 bytes, data updated 2026-11-02; columns `boro_cd`, `shape_leng`, `shape_area`, `the_geom`.
- **Use:** `code/10_build_app_data.py` downloads it, saves a simplified copy to `app_data/` (191 KB), and assigns each project to a district:
  - 1,719 projects by the district shape that contains their exact location.
  - 433 by the single district named in the dashboard's `community_board` field (422 of them have no exact location).
  - 1,516 have no known district. The field mostly names only a borough (1,843 projects) or "Citywide" (536).
- **Caveats:**
  - JIAs are kept as their own shapes. Projects inside a large park or an airport are not forced into a neighboring district.
  - No project is placed at a district center: the projects within 100 m of one are real sites, or whole-park projects whose park is a JIA.

---

## External sources

### 8. NOAA GHCN-Daily: Central Park (`USW00094728`)
- **What it is:** daily weather observations, downloaded from the NCEI Access Data Service (<https://www.ncei.noaa.gov/access/services/data/v1>, dataset `daily-summaries`, `units=standard`).
- **Columns used:** `DATE`, `PRCP` (inches), `SNOW` (inches), `TMAX`, `TMIN` (°F)
- **Measured:** 13,466 days from 1990-01-01 to 2026-11-13; **0 missing days and 0 empty values**.
- **Caveat:** one station stands in for the whole city.

### 9. PPI: Construction Materials (`WPUSI012011`)
- **Links:** FRED <https://fred.stlouisfed.org/series/WPUSI012011>; BLS <https://data.bls.gov/timeseries/WPUSI012011>
- **Download:** FRED timed out from this network, so `code/helpers.py` fell back to the BLS public API. BLS publishes the series; FRED republishes it under the same ID.
- **Measured:** 442 months from 1990-01 to 2026-10, with no gaps. July–October 2026 are flagged preliminary. BLS's footnote says "All indexes are subject to monthly revisions up to four months after original publication" *(live query)*.
- **Caveat:** this is a national index, not specific to NYC.

### 10. All Employees: Mining, Logging and Construction, New York City (`SMU36935611500000001`)
- **Links:** FRED <https://fred.stlouisfed.org/series/SMU36935611500000001>; BLS <https://data.bls.gov/timeseries/SMU36935611500000001>
- **Measured:** 441 months from 1990-01 to 2026-09, with no gaps. September 2026 is preliminary.
- **Caveat:** the values are not seasonally adjusted (the "U" in the series ID), so Phase 3 uses year-over-year changes rather than month-to-month changes.

### 11. Global Supply Chain Pressure Index (GSCPI)
- **Links:** <https://www.newyorkfed.org/research/policy/gscpi>; file <https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/gscpi_data.xlsx>
- **What it is:** the index "integrates a number of commonly used metrics" (shipping rates, airfreight costs and country supply-chain survey measures). It is normalized so that zero is its average, "with positive values representing how many standard deviations the index is above this average value". Source: [Benigno, di Giovanni, Groen & Noble, Liberty Street Economics, Jan 4, 2022](https://libertystreeteconomics.newyorkfed.org/2022/01/a-new-barometer-of-global-supply-chain-pressures/).
- **Measured:**
  - The file is an **old-format .xls** even though the URL ends in .xlsx, so we read it with the `python-calamine` engine.
  - One sheet, "GSCPI Monthly Data", with columns `Date` and `GSCPI`.
  - 346 monthly values from 1998-01-31 to 2026-10-31; minimum −1.56, maximum 4.43, latest 1.262.

### 12. DOT Street Construction Permits (2022 – Present) (`tqtj-sjs8`)
- **What it is:** permits DOT issues for work in streets and sidewalks. The whole table has 4,019,004 rows and grows daily.
- **Our filter:** street-opening permits (excavations), work start on or after 2022-01-01, and a location (the `wkt` field: a street segment or a point). That leaves **780,892 rows**:

  | Year | Permits |
  |---|---|
  | 2022 | 215,111 |
  | 2023 | 218,698 |
  | 2024 | 222,221 |
  | 2025 (through July) | 124,862 |

  Top permittees: Con Edison 224,826, National Grid 101,345, Verizon 42,775. So this is largely utility work.
- **Columns used:** `permitnumber`, `permitseriesshortdesc`, `permittypedesc`, `permitteename`, `issuedworkstartdate`, `issuedworkenddate`, `boroughname`, `wkt`
- **Caveats:**
  - **Locations stop after July 2025.** The last month with any location is 2025-07, and all 303,049 street-opening permits with a later work start have none. They still list street names (`dot_permits_location_check.json`). The DOT factor therefore covers **January 2022 to July 2025**. Geocoding street names is out of scope.
  - **Locations are mostly street segments, in NY State Plane feet** (measured in Phase 1, [`match_rates.md`](match_rates.md)):

    | Shape | Permits | Average length |
    |---|---|---|
    | Line (street segment, one cross street to the next) | 634,634 | 147 m |
    | Point | 113,485 | – |
    | Multipoint | 26,109 | – |
    | Multi-line | 6,664 | 240 m |

    Phase 1 stores one point per permit (the middle of the segment, or the point itself), converted to lat/lon with `pyproj`. 100.0% of those points fall inside the borough outlines.
  - A permit is a *permitted* work window, not proof that work happened every day.
  - The table also holds older work-start dates (back to 1999) for records modified after 2022; the filter drops them.
  - The 2013–2021 table ([`c9sj-fmsg`](https://data.cityofnewyork.us/d/c9sj-fmsg), 10,099,156 rows, *live query*) is too large for this project's network and isn't used.

### 13. DOB NOW: Build – Approved Permits (`rbx6-tga4`)
- **What it is:** approved construction permits filed in DOB NOW, except electrical, elevator and limited-alteration permits. The whole table has 1,031,550 rows.
- **Our filter:** initial permits only (renewals would double count), issued on or after 2022-01-01, with coordinates, for six heavy work types. That leaves **201,788 rows**:

  | Year | Permits |
  |---|---|
  | 2022 | 38,575 |
  | 2023 | 40,142 |
  | 2024 | 41,369 |
  | 2025 | 42,126 |
  | 2026 (to Nov 16) | 39,576 |

  | Work type | Permits |
  |---|---|
  | General Construction | 131,436 |
  | Structural | 36,246 |
  | Foundation | 16,893 |
  | Earth Work | 9,472 |
  | Support of Excavation | 4,286 |
  | Full Demolition | 3,455 |
- **Columns used:** `job_filing_number`, `work_permit`, `work_type`, `filing_reason`, `issued_date`, `expired_date`, `borough`, `latitude`, `longitude`, `estimated_job_costs`
- **Caveats:**
  - **Why only 2022 onward:** permit volume climbs from 2,312 (2017) to 143,193 (2022) as filing moved into the DOB NOW system *(live query, all work types)*, so earlier years aren't comparable.
  - `expired_date` contains 1899-12-30 placeholders *(live query)*.
  - The work-type list is an assumption we can revisit in Phase 3.

### 14. NYT Article Search API (optional stretch goal)
- **Docs:** <https://developer.nytimes.com/docs/articlesearch-product/1/overview>
- **Status:** not checked yet. Add `NYT_API_KEY=...` to `.env` (git-ignored; see `.env.example`). The key will never be hard-coded or committed.

---

## Joins and match rates (from `source_profile.md`)

| Join | Matched | % of left side |
|---|---|---|
| dashboard FMS ID → budget history | 5,637 of 8,171 | 69.0% |
| dashboard FMS ID → CPDB all projects | 7,071 of 8,171 | 86.5% |
| dashboard FMS ID → CPDB points | 2,048 | 25.1% |
| dashboard FMS ID → CPDB polygons | 1,227 | 15.0% |
| dashboard FMS ID → legacy dollars | 5,974 | 73.1% |
| dashboard FMS ID → legacy milestones | 6,064 | 74.2% |
| schedule-history PID → dashboard PID | 3,631 of 3,661 | 99.2% |

We tested two ways of cleaning IDs before matching: (1) trim spaces and upper-case, or (2) keep only letters and digits. They give the same matches everywhere except CPDB all-projects (7,067 vs 7,071). So the ID formats already agree across tables. Phase 1 joins on the trimmed, upper-case ID and reports the letters-and-digits version as a check.

**FMS ID to PID is not one-to-one.**
- 316 PIDs have 2 to 17 FMS IDs.
- 145 FMS IDs link to more than one PID.

So the unit of analysis is the PID. An FMS ID shared by several PIDs has its budget split evenly, and those PIDs are flagged. The NYC Comptroller reports a lower linkage rate, 31.1% of FMS IDs, because it used a different scope: seven releases through May 2025, compared against FMS ([research.md §1](research.md)).

## Known data problems and how we handle them

| Problem | Evidence | Handling |
|---|---|---|
| The dashboard covers only part of the capital program; schools are absent | 46.8% of FMS IDs (NYC Comptroller); DOE has 29 rows | Findings are stated for tracked, non-school projects; coverage reported |
| FMS ID ↔ PID not one-to-one | 316 PIDs with several FMS IDs; 145 shared FMS IDs | Analyze per PID; split shared budgets; flag |
| Delay reasons are sparse | 52.4% of delayed PIDs (Comptroller); reasons on 2,455 of 22,464 rows | Pareto chart includes a "no reason given" bar; our reason rate stated with its definition |
| Measured slip is a lower bound | schedules start at design; history starts May 2023 | Second slip measure from legacy original dates for matched projects |
| Impossible dates | 1–3 per dashboard column; up to 1,297 in legacy task dates | Outside 1990–2045 → missing, with counts reported |
| Missing completion dates | 23.6% of schedule-history rows | First and last *non-missing* forecast; counts reported |
| Malformed release code | `2021122` in legacy dollars | Read as 2021-11-22, matching the milestones table |
| Permit coverage windows | DOT locations Jan 2022 – Jul 2025; DOB comparable from 2022 | Permit factors use only those windows; n reported per factor |
| FMS IDs that moved between PIDs | 27 FMS IDs counted in two projects' latest releases (Phase 1) | Each project's budget is right for its own latest release; portfolio totals summed over projects are 0.7% high ($0.75 bn) |
| Legacy dates are not a fixed baseline and don't match the dashboard | original dates reset for 83.5% of tasks; same-project finish within a month at most 4.4% of the time (Phase 2) | One slip measure (dashboard); legacy dates never mixed with dashboard dates |
| End-of-project forecasts are often stale or padded | at the forecast-to-actual switch, the actual date is earlier 53.8% of the time; 15.4% were already past when last forecast (Phase 2) | Finished and open projects reported separately |
| FRED unreachable from this network | timeouts on 2026-11-17 | BLS fallback, same series IDs |
| Python's built-in SSL check fails here | certificate error for data.cityofnewyork.us | All downloads use `requests` (certifi) through `code/helpers.py` |
