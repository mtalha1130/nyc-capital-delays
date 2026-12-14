"""Phase 1, step 2: load the raw files into this project's MySQL (port 3307).

For each source we keep only the columns we use (see docs/data_sources.md),
turn text into real types (dates, numbers), add `fms_key` (the FMS ID trimmed
and upper-cased, used by every join), and append the rows to the tables created
by code/sql/01_create_tables.sql. code/mappings.py adds a clean phase and
project type and saves its full lookup tables to code/mappings/.

Nothing is thrown away: impossible dates such as 1901-01-01 are loaded exactly
as published. Phase 2 decides how to treat them.

Run (start MySQL first with: docker compose up -d):
    python code/04_load_mysql.py
"""
import json
import time
from datetime import date, datetime

import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from shapely.geometry import shape
from sqlalchemy import text

import config as cfg
import db
import mappings

# NYC agencies publish map coordinates in NY State Plane, Long Island zone (EPSG:2263, US feet).
# Geometry math (centroids, distances) is done in feet; results are stored as lon/lat.
LONLAT_TO_FEET = Transformer.from_crs("EPSG:4326", "EPSG:2263", always_xy=True)
FEET_TO_LONLAT = Transformer.from_crs("EPSG:2263", "EPSG:4326", always_xy=True)
METERS_PER_FOOT = 0.3048


# ------------------------------------------------------------------ helpers
def read_raw(name, **kwargs):
    return pd.read_csv(cfg.RAW_DIR / f"{name}.csv", dtype=str, **kwargs)


def to_date(col):
    """'2023-05-11T00:00:00.000' -> date(2023, 5, 11). Parsed by hand so unusual years
    (1775, 3026) are kept exactly as published instead of turning into errors."""
    return col.map(lambda s: date.fromisoformat(s[:10]) if isinstance(s, str) else None)


def to_datetime(col):
    return col.map(lambda s: datetime.fromisoformat(s[:19]) if isinstance(s, str) else None)


def to_number(col):
    return pd.to_numeric(col, errors="coerce")


def to_int(col):
    return pd.to_numeric(col, errors="coerce").astype("Int64")


def fms_key(col):
    """Join key for FMS IDs: spaces trimmed, letters upper-cased (Phase 0 showed this is enough)."""
    return col.str.strip().str.upper()


def append(engine, table, df):
    """Insert a DataFrame into an existing MySQL table (missing values become NULL).

    method=None lets the PyMySQL driver batch rows into large multi-row INSERTs itself,
    which is much faster than pandas' method="multi" for tables with 100,000+ rows.
    """
    start = time.time()
    df = df.astype(object).where(df.notna(), None)
    df.to_sql(table, engine, if_exists="append", index=False, chunksize=20_000, method=None)
    print(f"  loaded {table}: {len(df):,} rows ({time.time() - start:.0f} s)")


def nyc_outline():
    """All five boroughs as one shape, used to check that converted points land in NYC."""
    geojson = json.loads((cfg.RAW_DIR / "borough_boundaries.geojson").read_text(encoding="utf-8"))
    outline = shapely.union_all([shape(f["geometry"]) for f in geojson["features"]])
    shapely.prepare(outline)       # makes the many point-in-polygon tests fast
    return outline


# ----------------------------------------------------- capital project tables
def load_budget_schedule(engine):
    df = read_raw("cpd_budget_schedule")
    types, _ = mappings.assign_project_types(df)
    phase = df["current_phase"].map(mappings.phase_of)
    out = pd.DataFrame({
        "reporting_period": to_int(df["reporting_period"]),
        "managing_agency": df["managing_agency"],
        "sponsor_agency": df["sponsor_agency"],
        "pid": to_int(df["pid"]),
        "fms_id": df["fms_id"],
        "fms_key": fms_key(df["fms_id"]),
        "budget_line": df["budget_line"],
        "total_budget": to_number(df["total_budget"]),
        "spend_to_date": to_number(df["spend_to_date"]),
        "fms_project_name": df["fms_project_name"],
        "agency_project_name": df["agency_project_name"],
        "current_phase": df["current_phase"],
        "phase": phase,
        "stage": phase.map(mappings.stage_of),
        "current_phase_start": to_date(df["current_phase_start"]),
        "forecast_current_phase_end": to_date(df["forecast_current_phase_end"]),
        "forecast_completion": to_date(df["forecast_completion"]),
        "actual_design_start": to_date(df["actual_design_start"]),
        "actual_design_end": to_date(df["actual_design_end"]),
        # these two source names hide what they are; their display names are
        # "Actual Construction Procurement Start/End", so we rename them here
        "actual_procurement_start": to_date(df["actual_construction"]),
        "actual_procurement_end": to_date(df["actual_construction_1"]),
        "actual_construction_start": to_date(df["actual_construction_start"]),
        "actual_construction_end": to_date(df["actual_construction_end"]),
        "borough": df["borough"],
        "community_board": df["community_board"],
        "ten_year_plan_category": df["ten_year_plan_category"],
        "project_type": types["project_type"],
        "type_rule": types["type_rule"],
        "agency_data_date": to_date(df["agency_data_date"]),
        "fms_data_date": to_date(df["fms_data_date"]),
    })
    append(engine, "cpd_budget_schedule", out)
    return df


def load_schedule_history(engine):
    df = read_raw("cpd_schedule_history")
    phase = df["current_phase"].map(mappings.phase_of)
    out = pd.DataFrame({
        "reporting_period": to_int(df["reporting_period"]),
        "managing_agency": df["managing_agency"],
        "pid": to_int(df["pid"]),
        "agency_project_name": df["agency_project_name"],
        "current_phase": df["current_phase"],
        "phase": phase,
        "stage": phase.map(mappings.stage_of),
        "completion_date": to_date(df["completion_date"]),
        "completion_date_type": df["completion_date_type"],
        "variance_day": to_int(df["variance_day"]),
        "reason": df["reason_for_forecast_completion_change"],
        "data_date": to_date(df["data_date"]),
    })
    append(engine, "cpd_schedule_history", out)
    return df


def load_budget_history(engine):
    df = read_raw("cpd_budget_history")
    out = pd.DataFrame({
        "managing_agency": df["managing_agency"],
        "fms_id": df["fms_id"],
        "fms_key": fms_key(df["fms_id"]),
        "year_month_reported": to_int(df["year_month_reported"]),
        "total_budget": to_number(df["total_budget"]),
        "spend_to_date": to_number(df["spend_to_date"]),
        "budget_variance": to_number(df["budget_variance"]),
    })
    append(engine, "cpd_budget_history", out)


def load_cpdb_projects(engine):
    df = read_raw("cpdb_projects")
    out = pd.DataFrame({
        "projectid": df["projectid"],
        "fms_key": fms_key(df["projectid"]),
        "maprojid": df["maprojid"],
        "magencyacro": df["magencyacro"],
        "description": df["description"],
        "typecategory": df["typecategory"],
        "city_planned": to_number(df["totalcityplannedcommit"]),
        "noncity_planned": to_number(df["totalnoncityplannedcommit"]),
        "city_committed": to_number(df["commit_citycost"]),
        "noncity_committed": to_number(df["commit_noncitycost"]),
        "spent_total": to_number(df["spent_total"]),
    })
    append(engine, "cpdb_projects", out)


def centroids(name, source, outline):
    """One location per CPDB project: the centroid of its points or polygons.

    Done in State Plane feet so the centroid and the spread are real distances.
    spread_m (farthest point or corner from the centroid) flags multi-site projects,
    whose single centroid would be misleading in the 250 m permit join (Phase 3).
    """
    df = read_raw(name, usecols=["projectid", "maprojid", "the_geom"])
    geoms = shapely.from_wkt(df["the_geom"].to_numpy())
    in_feet = shapely.transform(geoms, lambda xy: np.column_stack(LONLAT_TO_FEET.transform(xy[:, 0], xy[:, 1])))
    center = shapely.centroid(in_feet)
    lon, lat = FEET_TO_LONLAT.transform(shapely.get_x(center), shapely.get_y(center))
    return pd.DataFrame({
        "projectid": df["projectid"], "fms_key": fms_key(df["projectid"]), "maprojid": df["maprojid"],
        "source": source, "lon": lon, "lat": lat,
        "n_parts": shapely.get_num_geometries(geoms),
        "spread_m": shapely.hausdorff_distance(in_feet, center) * METERS_PER_FOOT,
        "in_nyc": shapely.contains_xy(outline, lon, lat).astype(int),
    })


def load_cpdb_locations(engine, outline):
    out = pd.concat([centroids("cpdb_points", "point", outline),
                     centroids("cpdb_polygons", "polygon", outline)], ignore_index=True)
    append(engine, "cpdb_locations", out)


def load_legacy_dollars(engine):
    df = read_raw("legacy_dollars")
    # One release code lost a digit ("2021122"); the milestones table writes the same
    # release as 20211122, so we restore it.
    pub = df["pub_date"].replace({"2021122": "20211122"})
    out = pd.DataFrame({
        "pub_date": pd.to_datetime(pub, format="%Y%m%d").dt.date,
        "project_id": df["project_id"],
        "fms_key": fms_key(df["project_id"]),
        "boro": df["boro"],
        "managing_agcy": df["managing_agcy"],
        "project_descr": df["project_descr"],
        "typ_category_name": df["typ_category_name"],
        "budget_line": df["budget_line"],
        "delay_desc": df["delay_desc"],
        "orig_bud_amt_k": to_number(df["orig_bud_amt"]),
        "city_plan_total_k": to_number(df["city_plan_total"]),
        "noncity_plan_total_k": to_number(df["noncity_plan_total"]),
    })
    append(engine, "legacy_dollars", out)


def load_legacy_milestones(engine):
    df = read_raw("legacy_milestones")
    out = pd.DataFrame({
        "pub_date": pd.to_datetime(df["pub_date"], format="%Y%m%d").dt.date,
        "project_id": df["project_id"],
        "fms_key": fms_key(df["project_id"]),
        "seq_number": to_int(df["seq_number"]),
        "task_description": df["task_description"],
        "orig_start_date": to_date(df["orig_start_date"]),
        "orig_end_date": to_date(df["orig_end_date"]),
        "task_start_date": to_date(df["task_start_date"]),
        "task_end_date": to_date(df["task_end_date"]),
    })
    append(engine, "legacy_milestones", out)


# ------------------------------------------------------------ permit tables
def load_dot_permits(engine, outline):
    path = cfg.RAW_DIR / "dot_permits.csv"
    if not path.exists():
        print("  dot_permits.csv not downloaded yet - run code/03_download_permits.py; skipping")
        return
    df = pd.read_csv(path, dtype=str)
    # Most permits are a street segment (a LINESTRING from one cross street to the next);
    # the rest are single points. Keep one point per permit - the middle of the segment,
    # or the point itself - plus the segment length, which Phase 3 can use.
    geoms = shapely.from_wkt(df["wkt"].to_numpy())
    type_id = shapely.get_type_id(geoms)
    is_line = np.isin(type_id, [1, 5])                       # 1 = LineString, 5 = MultiLineString
    middle = shapely.centroid(geoms)                         # a point's centroid is the point itself
    middle[is_line] = shapely.line_interpolate_point(geoms[is_line], 0.5, normalized=True)
    x_ft, y_ft = shapely.get_x(middle), shapely.get_y(middle)
    lon, lat = FEET_TO_LONLAT.transform(x_ft, y_ft)
    geom_type = pd.Series(type_id).map({0: "point", 1: "line", 4: "multipoint", 5: "multiline"})
    print("  DOT shapes:", geom_type.fillna("other").value_counts().to_dict())
    out = pd.DataFrame({
        "permitnumber": df["permitnumber"],
        "permit_type": df["permittypedesc"],
        "permittee": df["permitteename"],
        "work_start": to_datetime(df["issuedworkstartdate"]),
        "work_end": to_datetime(df["issuedworkenddate"]),
        "borough": df["boroughname"],
        "geom_type": geom_type.fillna("other"),
        "length_m": shapely.length(geoms) * METERS_PER_FOOT,
        "x_ft": x_ft, "y_ft": y_ft, "lon": lon, "lat": lat,
        "in_nyc": shapely.contains_xy(outline, lon, lat).astype(int),
    })
    append(engine, "dot_permits", out)


def load_dob_permits(engine, outline):
    path = cfg.RAW_DIR / "dob_permits.csv"
    if not path.exists():
        print("  dob_permits.csv not downloaded yet - run code/03_download_permits.py; skipping")
        return
    df = pd.read_csv(path, dtype=str)
    lat, lon = to_number(df["latitude"]), to_number(df["longitude"])
    out = pd.DataFrame({
        "job_filing_number": df["job_filing_number"],
        "work_permit": df["work_permit"],
        "work_type": df["work_type"],
        "issued_date": to_date(df["issued_date"]),
        "expired_date": to_date(df["expired_date"]),
        "borough": df["borough"],
        "lat": lat, "lon": lon,
        "estimated_job_costs": to_number(df["estimated_job_costs"]),
        "in_nyc": shapely.contains_xy(outline, lon.to_numpy(), lat.to_numpy()).astype(int),
    })
    append(engine, "dob_permits", out)


# ------------------------------------------------- weather and economic series
def load_weather(engine):
    df = pd.read_csv(cfg.RAW_DIR / "noaa_central_park_daily.csv", dtype=str)
    out = pd.DataFrame({"day": to_date(df["DATE"]), "prcp_in": to_number(df["PRCP"]),
                        "snow_in": to_number(df["SNOW"]), "tmax_f": to_number(df["TMAX"]),
                        "tmin_f": to_number(df["TMIN"])})
    append(engine, "weather_daily", out)


def load_monthly_series(engine):
    frames = [pd.read_csv(cfg.RAW_DIR / f"series_{sid}.csv") for sid in [cfg.PPI_SERIES, cfg.EMPLOYMENT_SERIES]]
    df = pd.concat(frames, ignore_index=True)
    out = pd.DataFrame({"series_id": df["series_id"], "month": to_date(df["date"]), "value": df["value"],
                        "preliminary": df["preliminary"].astype(str).eq("True").astype(int),
                        "source": df["source"]})
    append(engine, "monthly_series", out)


def load_gscpi(engine):
    raw = pd.read_excel(cfg.RAW_DIR / "gscpi_data.xls", header=None, engine="calamine")
    month_end = pd.to_datetime(raw[0], format="%d-%b-%Y", errors="coerce")   # e.g. 31-Oct-2026
    value = pd.to_numeric(raw[1], errors="coerce")
    keep = month_end.notna() & value.notna()
    # store the first day of the month, like the other monthly series
    out = pd.DataFrame({"month": month_end[keep].dt.to_period("M").dt.start_time.dt.date,
                        "gscpi": value[keep]})
    append(engine, "gscpi_monthly", out)


# ---------------------------------------------------------------------- main
def main():
    engine = db.get_engine()
    print("Creating tables (code/sql/01_create_tables.sql)")
    db.run_sql_file(engine, "01_create_tables.sql")

    outline = nyc_outline()
    print("Loading capital project tables")
    budget_schedule = load_budget_schedule(engine)
    schedule_history = load_schedule_history(engine)
    load_budget_history(engine)
    load_cpdb_projects(engine)
    load_cpdb_locations(engine, outline)
    load_legacy_dollars(engine)
    load_legacy_milestones(engine)

    print("Saving the phase and project-type lookups to code/mappings/")
    phases, types = mappings.write_mapping_tables(budget_schedule, schedule_history)
    print(f"  {len(phases)} raw phase labels -> {phases['phase'].nunique()} phases; "
          f"{len(types)} category/agency pairs -> {types['project_type'].nunique()} project types")

    print("Loading permits, weather and economic series")
    load_dot_permits(engine, outline)
    load_dob_permits(engine, outline)
    load_weather(engine)
    load_monthly_series(engine)
    load_gscpi(engine)

    print("\nRow counts now in MySQL:")
    with engine.connect() as conn:
        for table in ["cpd_budget_schedule", "cpd_schedule_history", "cpd_budget_history", "cpdb_projects",
                      "cpdb_locations", "legacy_dollars", "legacy_milestones", "dot_permits", "dob_permits",
                      "weather_daily", "monthly_series", "gscpi_monthly"]:
            n = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            print(f"  {table:22s} {n:>9,}")
    print("\nNext step: python code/05_build_projects.py")


if __name__ == "__main__":
    main()
