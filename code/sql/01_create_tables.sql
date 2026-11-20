-- Phase 1: one MySQL table per source, holding only the columns we use
-- (see docs/data_sources.md). code/04_load_mysql.py fills them.
--
-- Values are loaded as published, including impossible dates like 1901-01-01;
-- Phase 2 decides how to treat them.
-- fms_key = the FMS ID with spaces trimmed and letters upper-cased. Every FMS join uses it.
-- Free text uses TEXT; short codes use VARCHAR.

-- Capital Projects Dashboard: one row per FMS ID per release (fb86-vt7u) ------------------
DROP TABLE IF EXISTS cpd_budget_schedule;
CREATE TABLE cpd_budget_schedule (
    reporting_period INT NOT NULL,          -- release, YYYYMM
    managing_agency VARCHAR(20),
    sponsor_agency VARCHAR(100),
    pid INT,                                -- agency project ID (empty for about half the rows)
    fms_id VARCHAR(40) NOT NULL,
    fms_key VARCHAR(40) NOT NULL,
    budget_line VARCHAR(300),               -- can list several lines, e.g. "HW-0001 , HW-0001K, ..."
    total_budget DECIMAL(18,2),             -- FMS commitments in dollars, for this budget line
    spend_to_date DECIMAL(18,2),
    fms_project_name TEXT,
    agency_project_name TEXT,
    current_phase VARCHAR(60),
    phase VARCHAR(40),                      -- current_phase mapped by code/mappings.py
    stage VARCHAR(20),                      -- active / closing / finished / on hold / cancelled / other
    current_phase_start DATE,
    forecast_current_phase_end DATE,
    forecast_completion DATE,
    actual_design_start DATE,
    actual_design_end DATE,
    actual_procurement_start DATE,          -- source column "actual_construction" = Actual Construction Procurement Start
    actual_procurement_end DATE,            -- source column "actual_construction_1" = Actual Construction Procurement End
    actual_construction_start DATE,
    actual_construction_end DATE,
    borough VARCHAR(20),
    community_board TEXT,
    ten_year_plan_category VARCHAR(120),
    project_type VARCHAR(60),               -- mapped by code/mappings.py
    type_rule VARCHAR(60),
    agency_data_date DATE,
    fms_data_date DATE,
    INDEX idx_bs_fms (fms_key, reporting_period),
    INDEX idx_bs_pid (pid, reporting_period)
);

-- Capital Projects Dashboard: completion-date history, one row per PID per release (95tx-snak)
DROP TABLE IF EXISTS cpd_schedule_history;
CREATE TABLE cpd_schedule_history (
    reporting_period INT NOT NULL,
    managing_agency VARCHAR(20),
    pid INT NOT NULL,
    agency_project_name TEXT,
    current_phase VARCHAR(60),
    phase VARCHAR(40),
    stage VARCHAR(20),
    completion_date DATE,
    completion_date_type VARCHAR(20),       -- Forecast or Actual
    variance_day INT,                       -- days moved since the previous release
    reason VARCHAR(120),                    -- source column "reason_for_forecast_completion_change"
    data_date DATE,
    INDEX idx_sh_pid (pid, reporting_period)
);

-- Capital Projects Dashboard: budget history, one row per FMS ID per month reported (qj5n-h5qp)
DROP TABLE IF EXISTS cpd_budget_history;
CREATE TABLE cpd_budget_history (
    managing_agency VARCHAR(20),
    fms_id VARCHAR(40) NOT NULL,
    fms_key VARCHAR(40) NOT NULL,
    year_month_reported INT NOT NULL,       -- YYYYMM
    total_budget DECIMAL(18,2),
    spend_to_date DECIMAL(18,2),
    budget_variance DECIMAL(18,2),
    INDEX idx_bh_fms (fms_key, year_month_reported)
);

-- Capital Projects Database: all projects, with city vs non-city money (fi59-268w) ---------
DROP TABLE IF EXISTS cpdb_projects;
CREATE TABLE cpdb_projects (
    projectid VARCHAR(40) NOT NULL,         -- equals the FMS ID
    fms_key VARCHAR(40) NOT NULL,
    maprojid VARCHAR(50),
    magencyacro VARCHAR(20),
    description TEXT,
    typecategory VARCHAR(60),
    city_planned DECIMAL(18,2),             -- source column "totalcityplannedcommit"
    noncity_planned DECIMAL(18,2),          -- source column "totalnoncityplannedcommit"
    city_committed DECIMAL(18,2),           -- source column "commit_citycost"
    noncity_committed DECIMAL(18,2),        -- source column "commit_noncitycost"
    spent_total DECIMAL(18,2),
    INDEX idx_cp_fms (fms_key)
);

-- Capital Projects Database: one map location per project and geometry source -------------
-- (centroids computed in code/04_load_mysql.py from the points and polygons tables)
DROP TABLE IF EXISTS cpdb_locations;
CREATE TABLE cpdb_locations (
    projectid VARCHAR(40) NOT NULL,
    fms_key VARCHAR(40) NOT NULL,
    maprojid VARCHAR(50),
    source VARCHAR(10) NOT NULL,            -- point or polygon
    lon DOUBLE,
    lat DOUBLE,
    n_parts INT,                            -- how many points or polygons the project has
    spread_m DOUBLE,                        -- farthest part from the centroid, in meters
    in_nyc TINYINT,                         -- 1 if the centroid falls inside the borough outlines
    INDEX idx_cl_fms (fms_key)
);

-- Legacy OMB Capital Project Detail Data: Dollars (wa2y-rh4b). Amounts are in THOUSANDS. --
DROP TABLE IF EXISTS legacy_dollars;
CREATE TABLE legacy_dollars (
    pub_date DATE NOT NULL,                 -- release date
    project_id VARCHAR(40) NOT NULL,        -- equals the FMS ID
    fms_key VARCHAR(40) NOT NULL,
    boro VARCHAR(20),
    managing_agcy VARCHAR(120),
    project_descr TEXT,
    typ_category_name VARCHAR(120),
    budget_line VARCHAR(300),
    delay_desc VARCHAR(120),
    orig_bud_amt_k DECIMAL(18,2),           -- original budget, $ thousands
    city_plan_total_k DECIMAL(18,2),        -- current plan, city money, $ thousands
    noncity_plan_total_k DECIMAL(18,2),     -- current plan, non-city money, $ thousands
    INDEX idx_ld_fms (fms_key, pub_date)
);

-- Legacy OMB Capital Project Detail Data: Milestones (s7yh-frbm) ---------------------------
DROP TABLE IF EXISTS legacy_milestones;
CREATE TABLE legacy_milestones (
    pub_date DATE NOT NULL,
    project_id VARCHAR(40) NOT NULL,
    fms_key VARCHAR(40) NOT NULL,
    seq_number INT,
    task_description VARCHAR(80),
    orig_start_date DATE,
    orig_end_date DATE,
    task_start_date DATE,
    task_end_date DATE,
    INDEX idx_lm_fms (fms_key, pub_date)
);

-- DOT street-opening permits, 2022 onward, with a location point (tqtj-sjs8) ---------------
DROP TABLE IF EXISTS dot_permits;
CREATE TABLE dot_permits (
    permitnumber VARCHAR(40),
    permit_type TEXT,                       -- source column "permittypedesc"
    permittee TEXT,                         -- source column "permitteename"
    work_start DATETIME,                    -- source column "issuedworkstartdate"
    work_end DATETIME,                      -- source column "issuedworkenddate"
    borough VARCHAR(20),
    geom_type VARCHAR(20),                  -- line (a street segment between cross streets) or point
    length_m DOUBLE,                        -- segment length in meters (0 for points)
    x_ft DOUBLE,                            -- middle of the segment (or the point), NY State Plane feet
    y_ft DOUBLE,
    lon DOUBLE,                             -- the same point converted to lon/lat with pyproj
    lat DOUBLE,
    in_nyc TINYINT,                         -- 1 if the point falls inside the borough outlines
    INDEX idx_dot_lat (lat, lon),
    INDEX idx_dot_dates (work_start, work_end)
);

-- DOB NOW: Build initial permits for heavy work types, 2022 onward (rbx6-tga4) -------------
DROP TABLE IF EXISTS dob_permits;
CREATE TABLE dob_permits (
    job_filing_number VARCHAR(40),
    work_permit VARCHAR(60),
    work_type VARCHAR(60),
    issued_date DATE,
    expired_date DATE,
    borough VARCHAR(20),
    lat DOUBLE,
    lon DOUBLE,
    estimated_job_costs DECIMAL(18,2),
    in_nyc TINYINT,
    INDEX idx_dob_lat (lat, lon),
    INDEX idx_dob_date (issued_date)
);

-- NOAA daily weather, Central Park (USW00094728) --------------------------------------------
DROP TABLE IF EXISTS weather_daily;
CREATE TABLE weather_daily (
    day DATE PRIMARY KEY,
    prcp_in DOUBLE,                         -- precipitation, inches
    snow_in DOUBLE,                         -- snowfall, inches
    tmax_f DOUBLE,                          -- max temperature, deg F
    tmin_f DOUBLE
);

-- Monthly economic series: PPI construction materials, NYC construction employment ---------
DROP TABLE IF EXISTS monthly_series;
CREATE TABLE monthly_series (
    series_id VARCHAR(30) NOT NULL,
    month DATE NOT NULL,                    -- first day of the month
    value DOUBLE,
    preliminary TINYINT,
    source VARCHAR(10),
    PRIMARY KEY (series_id, month)
);

-- NY Fed Global Supply Chain Pressure Index (monthly) ---------------------------------------
DROP TABLE IF EXISTS gscpi_monthly;
CREATE TABLE gscpi_monthly (
    month DATE PRIMARY KEY,                 -- first day of the month
    gscpi DOUBLE                            -- standard deviations from the index's average
);
