-- Phase 1 (Define): build the analysis table `projects`, one row per project (PID).
--
-- Why PID? Schedules (and therefore delays) are reported per PID, while money is
-- reported per FMS ID. One PID can use several FMS IDs, and one FMS ID can be
-- shared by several PIDs, so each PID's money is worked out with a clear rule.
--
-- Every step creates a real table, so any step can be checked with
--     SELECT * FROM <table> LIMIT 10;
--
--   1. fms_release_budget    budget per FMS ID per release
--   2. pid_fms_links         which FMS IDs belong to which PID in each release
--   3. pid_latest_release    first and latest release of each PID
--   4. pid_fms_current       the FMS IDs of each PID in its latest release
--   5. pid_money             PID budget and spending
--   6. pid_details           names, phase, dates, borough and type of each PID
--   7. pid_history           what the schedule-history table says about each PID
--   8. pid_budget_history    first and last budget from the budget-history table
--   9. pid_legacy            original budget and delay reason from the legacy OMB data
--  10. pid_funding           city vs non-city money (Capital Projects Database)
--  11. pid_location          map location (Capital Projects Database point or polygon)
--  12. projects              everything above, one row per PID


-- 1. Budget per FMS ID per release.
-- When an FMS ID is linked to several PIDs, the dashboard repeats its row (same
-- budget line, same amount) once per PID, so keep one copy per budget line ...
DROP TABLE IF EXISTS fms_release_budget;
CREATE TABLE fms_release_budget AS
SELECT reporting_period, fms_key,
       SUM(line_budget) AS total_budget,
       SUM(line_spend) AS spend_to_date
FROM (
    SELECT reporting_period, fms_key, budget_line,
           MAX(total_budget) AS line_budget,
           MAX(spend_to_date) AS line_spend
    FROM cpd_budget_schedule
    GROUP BY reporting_period, fms_key, budget_line
) AS one_row_per_budget_line
-- ... and then add the different budget lines together.
GROUP BY reporting_period, fms_key;
ALTER TABLE fms_release_budget ADD PRIMARY KEY (reporting_period, fms_key);


-- 2. PID <-> FMS ID links in each release, and how many PIDs share each FMS ID.
DROP TABLE IF EXISTS pid_fms_links;
CREATE TABLE pid_fms_links AS
SELECT reporting_period, pid, fms_key,
       COUNT(*) OVER (PARTITION BY reporting_period, fms_key) AS n_pids_sharing
FROM (
    SELECT DISTINCT reporting_period, pid, fms_key
    FROM cpd_budget_schedule
    WHERE pid IS NOT NULL
) AS distinct_links;
ALTER TABLE pid_fms_links ADD INDEX idx_links_pid (pid, reporting_period);


-- 3. First and latest release in which each PID appears in the budget table.
DROP TABLE IF EXISTS pid_latest_release;
CREATE TABLE pid_latest_release AS
SELECT pid,
       MIN(reporting_period) AS dash_first_period,
       MAX(reporting_period) AS dash_latest_period,
       COUNT(DISTINCT reporting_period) AS dash_n_releases
FROM pid_fms_links
GROUP BY pid;
ALTER TABLE pid_latest_release ADD PRIMARY KEY (pid);


-- 4. Each PID's FMS IDs in its latest release (the project as it is now),
-- with that release's budget for each FMS ID.
DROP TABLE IF EXISTS pid_fms_current;
CREATE TABLE pid_fms_current AS
SELECT l.pid, l.fms_key, l.n_pids_sharing,
       b.total_budget AS fms_budget,
       b.spend_to_date AS fms_spend
FROM pid_fms_links AS l
JOIN pid_latest_release AS r
  ON r.pid = l.pid AND r.dash_latest_period = l.reporting_period
JOIN fms_release_budget AS b
  ON b.fms_key = l.fms_key AND b.reporting_period = l.reporting_period;
ALTER TABLE pid_fms_current ADD INDEX idx_cur_pid (pid), ADD INDEX idx_cur_fms (fms_key);


-- 5. PID money = the sum of its FMS budgets. An FMS ID shared by n PIDs gives
-- each of them 1/n of its budget, so no dollar is counted twice.
DROP TABLE IF EXISTS pid_money;
CREATE TABLE pid_money AS
SELECT pid,
       COUNT(*) AS n_fms_ids,
       GROUP_CONCAT(fms_key ORDER BY fms_key SEPARATOR ', ') AS fms_ids,
       MAX(n_pids_sharing) > 1 AS has_shared_fms,
       SUM(fms_budget / n_pids_sharing) AS total_budget,
       SUM(fms_spend / n_pids_sharing) AS spend_to_date
FROM pid_fms_current
GROUP BY pid;
ALTER TABLE pid_money ADD PRIMARY KEY (pid);


-- 6. Descriptive fields from the PID's latest release. Names, phase and dates are
-- reported per PID, so its FMS rows normally agree; in the rare disagreements
-- (about 0.1% of PID-releases) keep the row of its largest budget line. That row
-- also gives the borough, the Ten-Year Plan category and the project type.
DROP TABLE IF EXISTS pid_details;
CREATE TABLE pid_details AS
SELECT pid, managing_agency, sponsor_agency, agency_project_name, fms_project_name,
       current_phase, phase, stage,
       current_phase_start, forecast_current_phase_end, forecast_completion,
       actual_design_start, actual_design_end, actual_procurement_start, actual_procurement_end,
       actual_construction_start, actual_construction_end,
       borough, community_board, ten_year_plan_category, project_type, type_rule
FROM (
    SELECT s.*,
           ROW_NUMBER() OVER (PARTITION BY s.pid ORDER BY s.total_budget DESC, s.fms_key) AS rn
    FROM cpd_budget_schedule AS s
    JOIN pid_latest_release AS r
      ON r.pid = s.pid AND r.dash_latest_period = s.reporting_period
) AS ranked
WHERE rn = 1;
ALTER TABLE pid_details ADD PRIMARY KEY (pid);


-- 7. Schedule-history summary per PID: first and last release, number of rows,
-- and the latest row's agency, name and phase (used for PIDs missing from the
-- budget table). The completion dates themselves are measured in Phase 2.
DROP TABLE IF EXISTS pid_history;
CREATE TABLE pid_history AS
SELECT pid, hist_first_period, hist_last_period, hist_n_rows,
       managing_agency, agency_project_name, current_phase, phase, stage
FROM (
    SELECT pid, managing_agency, agency_project_name, current_phase, phase, stage,
           MIN(reporting_period) OVER (PARTITION BY pid) AS hist_first_period,
           MAX(reporting_period) OVER (PARTITION BY pid) AS hist_last_period,
           COUNT(*) OVER (PARTITION BY pid) AS hist_n_rows,
           ROW_NUMBER() OVER (PARTITION BY pid ORDER BY reporting_period DESC) AS rn
    FROM cpd_schedule_history
) AS ranked
WHERE rn = 1;
ALTER TABLE pid_history ADD PRIMARY KEY (pid);


-- 8. First and last budget per FMS ID from the budget-history table, rolled up to PID.
-- Some FMS-months appear twice and this table has no budget-line column to tell
-- copies from parts, so take the larger of the two amounts (MAX) instead of adding.
DROP TABLE IF EXISTS fms_budget_history_ends;
CREATE TABLE fms_budget_history_ends AS
SELECT ends.fms_key, ends.first_month, ends.last_month,
       MAX(CASE WHEN h.year_month_reported = ends.first_month THEN h.total_budget END) AS first_budget,
       MAX(CASE WHEN h.year_month_reported = ends.last_month THEN h.total_budget END) AS last_budget
FROM (
    SELECT fms_key, MIN(year_month_reported) AS first_month, MAX(year_month_reported) AS last_month
    FROM cpd_budget_history
    GROUP BY fms_key
) AS ends
JOIN cpd_budget_history AS h ON h.fms_key = ends.fms_key
GROUP BY ends.fms_key, ends.first_month, ends.last_month;
ALTER TABLE fms_budget_history_ends ADD PRIMARY KEY (fms_key);

DROP TABLE IF EXISTS pid_budget_history;
CREATE TABLE pid_budget_history AS
SELECT c.pid,
       COUNT(*) AS n_fms_with_budget_history,
       MIN(e.first_month) AS budget_history_first_month,
       SUM(e.first_budget / c.n_pids_sharing) AS dash_first_budget,
       SUM(e.last_budget / c.n_pids_sharing) AS dash_last_budget
FROM pid_fms_current AS c
JOIN fms_budget_history_ends AS e ON e.fms_key = c.fms_key
GROUP BY c.pid;
ALTER TABLE pid_budget_history ADD PRIMARY KEY (pid);


-- 9. Legacy OMB data: each FMS ID's latest legacy release (amounts are in
-- thousands, so multiply by 1000), rolled up to PID. The delay reason comes from
-- the PID's FMS ID with the largest current plan.
DROP TABLE IF EXISTS fms_legacy;
CREATE TABLE fms_legacy AS
SELECT d.fms_key,
       d.pub_date AS legacy_last_release,
       SUM(d.orig_bud_amt_k) * 1000 AS legacy_original_budget,
       SUM(COALESCE(d.city_plan_total_k, 0) + COALESCE(d.noncity_plan_total_k, 0)) * 1000 AS legacy_current_plan,
       MAX(d.delay_desc) AS legacy_delay_desc
FROM legacy_dollars AS d
JOIN (
    SELECT fms_key, MAX(pub_date) AS last_release
    FROM legacy_dollars
    GROUP BY fms_key
) AS latest ON latest.fms_key = d.fms_key AND latest.last_release = d.pub_date
GROUP BY d.fms_key, d.pub_date;
ALTER TABLE fms_legacy ADD PRIMARY KEY (fms_key);

DROP TABLE IF EXISTS pid_legacy;
CREATE TABLE pid_legacy AS
SELECT pid, n_fms_in_legacy, legacy_last_release, legacy_original_budget,
       legacy_current_plan, legacy_delay_desc
FROM (
    SELECT c.pid,
           COUNT(*) OVER (PARTITION BY c.pid) AS n_fms_in_legacy,
           MAX(g.legacy_last_release) OVER (PARTITION BY c.pid) AS legacy_last_release,
           SUM(g.legacy_original_budget / c.n_pids_sharing) OVER (PARTITION BY c.pid) AS legacy_original_budget,
           SUM(g.legacy_current_plan / c.n_pids_sharing) OVER (PARTITION BY c.pid) AS legacy_current_plan,
           g.legacy_delay_desc,
           ROW_NUMBER() OVER (PARTITION BY c.pid ORDER BY g.legacy_current_plan DESC, c.fms_key) AS rn
    FROM pid_fms_current AS c
    JOIN fms_legacy AS g ON g.fms_key = c.fms_key
) AS ranked
WHERE rn = 1;
ALTER TABLE pid_legacy ADD PRIMARY KEY (pid);

-- How many of each PID's FMS IDs also appear in the legacy milestones table
-- (needed for the second slip measure in Phase 2).
DROP TABLE IF EXISTS pid_milestones;
CREATE TABLE pid_milestones AS
SELECT c.pid, COUNT(*) AS n_fms_in_legacy_milestones
FROM pid_fms_current AS c
JOIN (SELECT DISTINCT fms_key FROM legacy_milestones) AS m ON m.fms_key = c.fms_key
GROUP BY c.pid;
ALTER TABLE pid_milestones ADD PRIMARY KEY (pid);


-- 10. City vs non-city money from the Capital Projects Database: money already
-- committed plus money still planned, per FMS ID, rolled up to PID.
DROP TABLE IF EXISTS fms_funding;
CREATE TABLE fms_funding AS
SELECT fms_key,
       SUM(COALESCE(city_committed, 0) + COALESCE(city_planned, 0)) AS city_money,
       SUM(COALESCE(noncity_committed, 0) + COALESCE(noncity_planned, 0)) AS noncity_money
FROM cpdb_projects
GROUP BY fms_key;
ALTER TABLE fms_funding ADD PRIMARY KEY (fms_key);

DROP TABLE IF EXISTS pid_funding;
CREATE TABLE pid_funding AS
SELECT c.pid,
       COUNT(*) AS n_fms_in_cpdb,
       SUM(f.city_money / c.n_pids_sharing) AS city_money,
       SUM(f.noncity_money / c.n_pids_sharing) AS noncity_money
FROM pid_fms_current AS c
JOIN fms_funding AS f ON f.fms_key = c.fms_key
GROUP BY c.pid;
ALTER TABLE pid_funding ADD PRIMARY KEY (pid);


-- 11. Map location: a CPDB point if any of the PID's FMS IDs has one, otherwise a
-- polygon centroid; ties go to the FMS ID with the most money.
DROP TABLE IF EXISTS pid_location;
CREATE TABLE pid_location AS
SELECT pid, lon, lat, location_source, location_parts, location_spread_m, location_fms_key
FROM (
    SELECT c.pid, k.lon, k.lat,
           k.source AS location_source,
           k.n_parts AS location_parts,
           k.spread_m AS location_spread_m,
           k.fms_key AS location_fms_key,
           ROW_NUMBER() OVER (PARTITION BY c.pid
                              ORDER BY k.source = 'point' DESC, c.fms_budget DESC, c.fms_key) AS rn
    FROM pid_fms_current AS c
    JOIN cpdb_locations AS k ON k.fms_key = c.fms_key
) AS ranked
WHERE rn = 1;
ALTER TABLE pid_location ADD PRIMARY KEY (pid);


-- 12. The analysis table: one row for every PID found in either dashboard table.
DROP TABLE IF EXISTS projects;
CREATE TABLE projects AS
SELECT ids.pid,
       COALESCE(d.managing_agency, h.managing_agency) AS managing_agency,
       d.sponsor_agency,
       COALESCE(d.agency_project_name, h.agency_project_name) AS project_name,
       d.fms_project_name,
       COALESCE(d.project_type, 'Other / unclassified') AS project_type,
       d.type_rule,
       d.ten_year_plan_category,
       COALESCE(d.current_phase, h.current_phase) AS current_phase_raw,
       COALESCE(d.phase, h.phase) AS phase,
       COALESCE(d.stage, h.stage) AS stage,
       d.borough,
       d.community_board,
       loc.lat, loc.lon, loc.location_source, loc.location_parts, loc.location_spread_m,
       m.n_fms_ids, m.fms_ids, m.has_shared_fms,
       m.total_budget, m.spend_to_date,
       bh.n_fms_with_budget_history, bh.budget_history_first_month,
       bh.dash_first_budget, bh.dash_last_budget,
       lg.n_fms_in_legacy, lg.legacy_last_release, lg.legacy_original_budget,
       lg.legacy_current_plan, lg.legacy_delay_desc,
       ms.n_fms_in_legacy_milestones,
       fu.n_fms_in_cpdb, fu.city_money, fu.noncity_money,
       fu.noncity_money / NULLIF(fu.city_money + fu.noncity_money, 0) AS noncity_share,
       d.current_phase_start, d.forecast_current_phase_end, d.forecast_completion,
       d.actual_design_start, d.actual_design_end,
       d.actual_procurement_start, d.actual_procurement_end,
       d.actual_construction_start, d.actual_construction_end,
       r.dash_first_period, r.dash_latest_period, r.dash_n_releases,
       h.hist_first_period, h.hist_last_period, h.hist_n_rows,
       r.pid IS NOT NULL AS in_budget_table,
       h.pid IS NOT NULL AS in_schedule_history
FROM (SELECT pid FROM pid_latest_release UNION SELECT pid FROM pid_history) AS ids
LEFT JOIN pid_details AS d ON d.pid = ids.pid
LEFT JOIN pid_history AS h ON h.pid = ids.pid
LEFT JOIN pid_latest_release AS r ON r.pid = ids.pid
LEFT JOIN pid_money AS m ON m.pid = ids.pid
LEFT JOIN pid_budget_history AS bh ON bh.pid = ids.pid
LEFT JOIN pid_legacy AS lg ON lg.pid = ids.pid
LEFT JOIN pid_milestones AS ms ON ms.pid = ids.pid
LEFT JOIN pid_funding AS fu ON fu.pid = ids.pid
LEFT JOIN pid_location AS loc ON loc.pid = ids.pid;
ALTER TABLE projects ADD PRIMARY KEY (pid);
