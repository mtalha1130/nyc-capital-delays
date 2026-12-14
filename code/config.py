"""Project settings in one place: folders, dataset IDs, and fixed rules.

Every script imports from here, so a dataset ID or a folder name only has to
be changed in one spot. All dataset IDs below were checked live on 2026-11-17
(see docs/data_sources.md).
"""
from datetime import date
from pathlib import Path

# ------------------------------------------------------------------ folders
# This file lives in code/, so the project root is one level up.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"              # untouched downloads (git-ignored)
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"  # cleaned outputs (git-ignored)
REPORTS_DIR = RAW_DIR / "reports"                    # published PDFs summarized in docs/research.md
DOCS_DIR = PROJECT_ROOT / "docs"

# ---------------------------------------------------- NYC Open Data (Socrata)
SOCRATA_BASE = "https://data.cityofnewyork.us"

# Short name (used for file names) -> dataset ID.
NYC_DATASETS = {
    # Capital Projects Dashboard (Mayor's Office of Operations), 3 releases a year since May 2023
    "cpd_budget_schedule": "fb86-vt7u",   # one row per FMS ID per release: budget, phase, dates, PID
    "cpd_schedule_history": "95tx-snak",  # one row per PID per release: forecast/actual completion + reason
    "cpd_budget_history": "qj5n-h5qp",    # one row per FMS ID per month reported: budget and spending
    # Capital Projects Database (Department of City Planning), FY2026 plan
    "cpdb_points": "h2ic-zdws",           # projects mapped as points
    "cpdb_polygons": "9jkp-n57r",         # projects mapped as polygons
    "cpdb_projects": "fi59-268w",         # all projects, no map; splits city vs non-city money
    # Legacy OMB "Capital Project Detail Data", 3 releases a year, frozen after Oct 2023
    "legacy_dollars": "wa2y-rh4b",        # budgets, borough, delay reason (delay_desc)
    "legacy_milestones": "s7yh-frbm",     # original vs current start/end date of each task
}
BOROUGH_BOUNDARIES_ID = "gthc-hcne"       # DCP Borough Boundaries (clipped to the shoreline)
DOT_PERMITS_ID = "tqtj-sjs8"              # DOT Street Construction Permits (2022 - Present)
DOB_PERMITS_ID = "rbx6-tga4"              # DOB NOW: Build - Approved Permits

# Permit rows we plan to use (verified as samples in Phase 0, downloaded in full in Phase 1).
# DOT: street-opening permits are excavations in the roadway/sidewalk (mostly utility work:
# Con Edison, National Grid, Verizon). Only rows with a location point can be used in the 250 m join.
DOT_FILTER = ("permitseriesshortdesc = 'STREET OPENING PERMIT' "
              "AND issuedworkstartdate >= '2022-01-01' AND wkt IS NOT NULL")
DOT_COLUMNS = ("permitnumber, permitseriesshortdesc, permittypedesc, permitteename, "
               "issuedworkstartdate, issuedworkenddate, boroughname, wkt")
# DOB: first-time permits (renewals would double count) for heavy work types that occupy a site
# for months. This list is an assumption we can revisit in Phase 3.
DOB_MAJOR_WORK_TYPES = ["General Construction", "Structural", "Foundation", "Earth Work",
                        "Support of Excavation", "Full Demolition"]
DOB_FILTER = ("filing_reason = 'Initial Permit' AND issued_date >= '2022-01-01' "
              "AND latitude IS NOT NULL AND work_type IN ("
              + ", ".join(f"'{w}'" for w in DOB_MAJOR_WORK_TYPES) + ")")
DOB_COLUMNS = ("job_filing_number, work_permit, work_type, filing_reason, issued_date, "
               "expired_date, borough, latitude, longitude, estimated_job_costs")

# --------------------------------------------------------- external sources
NOAA_STATION = "USW00094728"               # Central Park, NY (GHCN-Daily)
NOAA_START = date(1990, 1, 1)              # earliest project start we treat as plausible
PPI_SERIES = "WPUSI012011"                 # PPI: construction materials (BLS series, also on FRED)
EMPLOYMENT_SERIES = "SMU36935611500000001" # NYC mining, logging & construction jobs (BLS, also on FRED)
SERIES_START_YEAR = 1990
GSCPI_URL = ("https://www.newyorkfed.org/medialibrary/research/interactives/"
             "gscpi/downloads/gscpi_data.xlsx")

# Published reports used in docs/research.md (saved as PDFs, text extracted for quoting).
REPORT_PDFS = {
    "nyc_comptroller_flying_blind_on_billions_2025-12.pdf":
        "https://comptroller.nyc.gov/wp-content/uploads/documents/Capital-Data-Fiscal-Note-12.5.25.pdf",
    "nys_comptroller_review_nyc_capital_project_delivery_2024-04.pdf":
        "https://www.osc.ny.gov/files/reports/pdf/report-1-2025.pdf",
    "fordham_ddc_root_causes_text_analytics_2024-spring.pdf":
        "https://www.nyc.gov/assets/ddc/downloads/town-and-gown/"
        "AnalyzingRootCausesofConstructionDelayATextAnalyticsApproachFordhamGabelli.pdf",
    "fordham_ddc_citywide_delay_categories_2024-fall.pdf":
        "https://www.nyc.gov/assets/ddc/downloads/town-and-gown/2024FallFinalReport.pdf",
    "nyc_capital_process_reform_task_force_2022.pdf":
        "https://www.nyc.gov/assets/home/downloads/pdf/press-releases/2022/CP-Reform-Task-Force.pdf",
    "nyc_capital_process_reform_task_force_2023-01.pdf":
        "https://www.nyc.gov/assets/home/downloads/pdf/press-releases/2023/CP_ReformTaskForce.pdf",
    "nyc_capital_process_reform_report_2024.pdf":
        "https://www.nyc.gov/assets/home/downloads/pdf/press-releases/2024/Capital%20Process%20Reform%20Report.pdf",
}

# --------------------------------------------------------------- data rules
# Dates outside this range are treated as data-entry errors (e.g. 1901-01-01 placeholders,
# a 3026 typo for 2026). They are counted and reported, never silently "fixed".
PLAUSIBLE_YEARS = (1990, 2045)
