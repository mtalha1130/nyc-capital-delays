"""Phase 5 (Control): build app_data/, the small tracked folder the dashboard reads.

Streamlit Community Cloud only sees the files in git, and data/ is git-ignored (it holds
the raw downloads), so this script copies just what app.py needs into app_data/:
  projects.parquet             one row per project, only the columns the app uses
  boroughs.geojson             official borough outlines, simplified to keep the file small
  regression_coefficients.csv  Phase 3 coefficients (written by 08_analyze.py)
  regression_summary.json      Phase 3 fit statistics (written by 08_analyze.py)
  control_chart.csv            p-chart data: share of open projects whose finish date
                               slipped at each dashboard release

Run after 09_optimize.py (MySQL must be running for the control chart):
    python code/10_build_app_data.py
"""
import json
import math
import shutil

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import mapping, shape
from sqlalchemy import text

import config as cfg
import db

APP_DIR = cfg.PROJECT_ROOT / "app_data"
BOROUGHS = ["Bronx", "Brooklyn", "Manhattan", "Queens", "Staten Island"]   # the app relies on this order
APP_COLUMNS = ["pid", "project_name", "managing_agency", "project_type", "phase", "borough",
               "lat", "lon", "location_source", "location_spread_m", "status", "is_open",
               "total_budget", "planned_start", "first_reported_finish", "latest_finish", "latest_date_type",
               "planned_days", "slip_days", "slip_pct", "slip_band", "n_slips",
               "predicted_slip_pct", "at_risk", "oversight_selected"]
SIMPLIFY_DEGREES = 0.0002     # about 20 m: invisible at city zoom, and the file shrinks ~20x
MAP_SIZE_PX = (1000, 560)     # roughly the dashboard map, used to pick each borough's zoom


def build_projects():
    p = pd.read_parquet(cfg.PROCESSED_DIR / "projects.parquet")[APP_COLUMNS]
    p.to_parquet(APP_DIR / "projects.parquet", index=False)
    return p


def zoom_to_fit(bounds):
    """Web-map zoom level at which a lon/lat box fills the map (256-px tiles), minus a margin."""
    min_lon, min_lat, max_lon, max_lat = bounds
    lat_mid = math.radians((min_lat + max_lat) / 2)
    zoom_x = math.log2(MAP_SIZE_PX[0] * 360 / (256 * (max_lon - min_lon)))
    zoom_y = math.log2(MAP_SIZE_PX[1] * 360 * math.cos(lat_mid) / (256 * (max_lat - min_lat)))
    return round(min(zoom_x, zoom_y) - 0.4, 2)


def build_boroughs():
    raw = json.loads((cfg.RAW_DIR / "borough_boundaries.geojson").read_text(encoding="utf-8"))
    by_name = {f["properties"]["boroname"]: shape(f["geometry"]) for f in raw["features"]}
    features = []
    for name in BOROUGHS:
        geom = by_name[name]
        small = shapely.set_precision(geom.simplify(SIMPLIFY_DEGREES, preserve_topology=True), 1e-5)
        center = geom.representative_point()        # always inside the borough, unlike a centroid
        features.append({"type": "Feature", "geometry": mapping(small),
                         "properties": {"borough": name, "center_lat": round(center.y, 5),
                                        "center_lon": round(center.x, 5), "zoom": zoom_to_fit(geom.bounds)}})
    out = APP_DIR / "boroughs.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    points_before = sum(shapely.get_num_coordinates(g) for g in by_name.values())
    points_after = sum(shapely.get_num_coordinates(shape(f["geometry"])) for f in features)
    return out, points_before, points_after


def build_control_chart(engine):
    """p-chart: at each release, of the projects that were still open at their previous
    report (their date then was a forecast), what share now show a later finish date?
    p-bar = all slips / all comparisons; limits = p-bar +/- 3 sqrt(p-bar (1 - p-bar) / n)."""
    hist = pd.read_sql(text("""
        SELECT pid, reporting_period, completion_date, completion_date_type
        FROM cpd_schedule_history ORDER BY pid, reporting_period"""), engine)
    # same date rule as Phase 2: a year outside 1990-2045 is a data-entry error
    first_year, last_year = cfg.PLAUSIBLE_YEARS
    years = hist["completion_date"].map(lambda d: d.year if pd.notna(d) else np.nan)
    plausible = (years >= first_year) & (years <= last_year)
    hist["completion_date"] = pd.to_datetime(hist["completion_date"].where(plausible))

    valid = hist[hist["completion_date"].notna()].copy()
    valid["prev_date"] = valid.groupby("pid")["completion_date"].shift()
    valid["prev_type"] = valid.groupby("pid")["completion_date_type"].shift()
    compared = valid[valid["prev_type"] == "Forecast"].copy()
    compared["slipped"] = compared["completion_date"] > compared["prev_date"]

    c = (compared.groupby("reporting_period")
         .agg(projects=("slipped", "size"), slipped=("slipped", "sum")).reset_index())
    p_bar = c["slipped"].sum() / c["projects"].sum()
    sigma = np.sqrt(p_bar * (1 - p_bar) / c["projects"])
    c["release"] = pd.to_datetime(c["reporting_period"].astype(str) + "01", format="%Y%m%d").dt.date
    c["p"] = c["slipped"] / c["projects"]
    c["center"] = p_bar
    c["ucl"] = p_bar + 3 * sigma
    c["lcl"] = (p_bar - 3 * sigma).clip(lower=0)
    # Laney p' chart: with ~1,500 projects per release the classic limits are very narrow,
    # and real release-to-release swings are bigger than chance alone (overdispersion).
    # Laney widens the limits by sigma_z, the typical release-to-release change in z-scores:
    # sigma_z = average moving range of z / 1.128 (the d2 constant for ranges of 2 points).
    z = (c["p"] - p_bar) / sigma
    c["sigma_z"] = z.diff().abs().mean() / 1.128
    c["ucl_laney"] = p_bar + 3 * sigma * c["sigma_z"]
    c["lcl_laney"] = (p_bar - 3 * sigma * c["sigma_z"]).clip(lower=0)
    c.to_csv(APP_DIR / "control_chart.csv", index=False)
    return c


def main():
    APP_DIR.mkdir(exist_ok=True)
    p = build_projects()
    print(f"projects.parquet: {len(p):,} projects, {p['lat'].notna().sum():,} with a map location")

    out, before, after = build_boroughs()
    print(f"boroughs.geojson: {before:,} -> {after:,} boundary points, {out.stat().st_size / 1e3:,.0f} KB")

    for name in ["regression_coefficients.csv", "regression_summary.json"]:
        shutil.copy(cfg.PROCESSED_DIR / name, APP_DIR / name)
    print("copied the Phase 3 regression results")

    c = build_control_chart(db.get_engine())
    outside = c[(c["p"] > c["ucl"]) | (c["p"] < c["lcl"])]
    outside_laney = c[(c["p"] > c["ucl_laney"]) | (c["p"] < c["lcl_laney"])]
    print(f"control_chart.csv: {len(c)} releases, p-bar = {c['center'].iloc[0]:.1%}; outside the limits: "
          f"{len(outside)} (classic p-chart), {len(outside_laney)} (Laney p', sigma_z = {c['sigma_z'].iloc[0]:.2f})")
    print(c[["reporting_period", "projects", "slipped", "p", "lcl", "ucl", "lcl_laney", "ucl_laney"]]
          .round(3).to_string(index=False))

    for f in sorted(APP_DIR.iterdir()):
        print(f"  app_data/{f.name}: {f.stat().st_size / 1e3:,.0f} KB")


if __name__ == "__main__":
    main()
