"""Phase 5 (Control): build app_data/, the small tracked folder the dashboard reads.

Streamlit Community Cloud only sees the files in git, and data/ is git-ignored (it holds
the raw downloads), so this script copies just what app.py needs into app_data/:
  projects.parquet             one row per project, only the columns the app uses, plus
                               exact_location and district (see assign_districts)
  boroughs.geojson             official borough outlines, smoothed for drawing (no piers or
                               marsh specks) and simplified to keep the file small
  community_districts.geojson  DCP community districts (and joint interest areas), smoothed
                               the same way for drawing
  regression_coefficients.csv  Phase 3 coefficients (written by 08_analyze.py)
  regression_summary.json      Phase 3 fit statistics (written by 08_analyze.py)
  calculator_model.json        the Predict tab's five-input regression (written by 08_analyze.py)
  control_chart.csv            p-chart data: share of open projects whose finish date
                               slipped at each dashboard release

Run after 09_optimize.py (MySQL must be running for the control chart):
    python code/10_build_app_data.py
"""
import json
import math
import re
import shutil

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import mapping, shape
from shapely.ops import polylabel
from sqlalchemy import text

import config as cfg
import db
import helpers

APP_DIR = cfg.PROJECT_ROOT / "app_data"
BOROUGHS = ["Bronx", "Brooklyn", "Manhattan", "Queens", "Staten Island"]   # the app relies on this order
# DCP Community Districts, clipped to the shoreline: 59 districts plus 12 "joint interest
# areas" (major parks and airports that belong to no district). BoroCD = borough code x 100
# + district number, with borough codes 1 Manhattan, 2 Bronx, 3 Brooklyn, 4 Queens, 5 Staten Island.
DISTRICTS_URL = f"{cfg.SOCRATA_BASE}/resource/5crt-au7u.geojson"
BORO_BY_CODE = {1: "Manhattan", 2: "Bronx", 3: "Brooklyn", 4: "Queens", 5: "Staten Island"}
CODE_BY_BORO = {name: code for code, name in BORO_BY_CODE.items()}
# A project's map point counts as its exact location only if every one of its mapped sites lies
# within 1 km of it (the same 1 km rule as the Phase 3 multi-site flag). Otherwise the point is
# the center of several separate sites, a large park, or a long corridor, not where work happens.
EXACT_SPREAD_M = 1000
APP_COLUMNS = ["pid", "project_name", "managing_agency", "project_type", "phase", "borough",
               "lat", "lon", "location_source", "location_spread_m", "status", "is_open",
               "total_budget", "planned_start", "first_reported_finish", "latest_finish", "latest_date_type",
               "planned_days", "slip_days", "slip_pct", "slip_band", "n_slips", "first_report_year",
               "predicted_slip_pct", "at_risk", "oversight_selected"]
SIMPLIFY_DEGREES = 0.0002     # about 20 m: invisible at city zoom, and the file shrinks ~20x
MAP_SIZE_PX = (1000, 600)     # roughly the dashboard map, used to pick each borough's zoom
# Borough outlines are only drawn, never measured, so they can be cleaner than the shoreline:
OUTLINE_OPEN_DEGREES = 0.0004 # about 35-45 m: piers and slivers narrower than ~80 m drop out
MIN_ISLAND_KM2 = 0.3          # marsh islands and specks smaller than this are left off the outline
KM2_PER_DEGREE2 = 111.32 * 111.32 * math.cos(math.radians(40.7))   # one square degree at NYC's latitude


def build_projects(district_shapes):
    p = pd.read_parquet(cfg.PROCESSED_DIR / "projects.parquet")[APP_COLUMNS + ["community_board"]]
    p["exact_location"] = p["lat"].notna() & (p["location_spread_m"] <= EXACT_SPREAD_M)
    p["district"], p["district_source"] = assign_districts(p, district_shapes)
    p.to_parquet(APP_DIR / "projects.parquet", index=False)
    return p


def single_district(community_board):
    """BoroCD of the one community district named in the City's community_board field, e.g.
    "Brooklyn 01" -> 301 and "Queens, Queens 07" -> 407. None when the field names only a
    borough, "Citywide", or several districts."""
    if not isinstance(community_board, str):
        return None
    found = {CODE_BY_BORO[b] * 100 + int(n)
             for b, n in re.findall(r"(Manhattan|Bronx|Brooklyn|Queens|Staten Island) (\d{2})\b", community_board)}
    return found.pop() if len(found) == 1 else None


def assign_districts(p, district_shapes):
    """District of each project: the district shape that contains its exact location;
    otherwise (no exact location, or a point just off the shoreline) the single district
    named in the community_board field, if there is one."""
    district = pd.Series(np.nan, index=p.index)
    lon, lat = p["lon"].fillna(0).to_numpy(), p["lat"].fillna(0).to_numpy()
    for code, geom in district_shapes.items():
        district[p["exact_location"].to_numpy() & shapely.contains_xy(geom, lon, lat)] = code
    from_map = district.notna()
    district = district.fillna(p["community_board"].map(single_district).astype(float))
    source = np.where(from_map, "exact location", np.where(district.notna(), "community board field", "unknown"))
    return district.astype("Int64"), source


def build_districts():
    """Simplified district shapes for the Neighborhoods view, in BoroCD order."""
    raw_path = cfg.RAW_DIR / "community_districts.geojson"
    helpers.download_file(DISTRICTS_URL, raw_path, params={"$limit": 500})
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    shapes, features = {}, []
    for f in sorted(raw["features"], key=lambda f: int(float(f["properties"]["boro_cd"]))):
        code = int(float(f["properties"]["boro_cd"]))
        borough, number = BORO_BY_CODE[code // 100], code % 100
        is_jia = number > 18           # districts are numbered 1-18 in each borough; JIAs start at 26
        name = (f"{borough} joint interest area {number} (major park or airport)" if is_jia
                else f"{borough} Community District {number}")
        shapes[code] = shape(f["geometry"])     # exact shape: used to place projects in districts
        small = smooth_outline(shapes[code])     # smoothed copy: only for drawing
        features.append({"type": "Feature", "geometry": mapping(small),
                         "properties": {"district": code, "borough": borough, "name": name, "is_jia": is_jia}})
    out = APP_DIR / "community_districts.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    return shapes, out


def placement_check(p, district_shapes, borough_shapes):
    """Are any projects placed at a borough or district center? (Placeholder locations
    would pile up there.) Counts projects within 100 m of each kind of center."""
    xy = p.loc[p["lat"].notna(), ["lon", "lat"]].to_numpy()
    near = {}
    for kind, shapes in [("borough", borough_shapes), ("district", district_shapes)]:
        count = 0
        for geom in shapes.values():
            for center in (geom.centroid, geom.representative_point()):
                meters = np.hypot((xy[:, 0] - center.x) * 84_400, (xy[:, 1] - center.y) * 111_000)
                count += int((meters < 100).sum())
        near[kind] = count
    return near


def zoom_to_fit(bounds):
    """Web-map zoom level at which a lon/lat box fills the map (256-px tiles), minus a margin."""
    min_lon, min_lat, max_lon, max_lat = bounds
    lat_mid = math.radians((min_lat + max_lat) / 2)
    zoom_x = math.log2(MAP_SIZE_PX[0] * 360 / (256 * (max_lon - min_lon)))
    zoom_y = math.log2(MAP_SIZE_PX[1] * 360 * math.cos(lat_mid) / (256 * (max_lat - min_lat)))
    return round(min(zoom_x, zoom_y) - 0.4, 2)


def smooth_outline(geom):
    """A cleaner borough outline for drawing. An "opening" (shrink the shape, then grow it back
    by the same amount) removes piers and slivers narrower than about 80 m; islands smaller
    than MIN_ISLAND_KM2 are dropped; then the line is simplified. The detailed shoreline drew
    as a jagged, saw-toothed line on the map."""
    opened = geom.buffer(-OUTLINE_OPEN_DEGREES).buffer(OUTLINE_OPEN_DEGREES)
    parts = [] if opened.is_empty else list(getattr(opened, "geoms", [opened]))
    big = [part for part in parts if part.area * KM2_PER_DEGREE2 >= MIN_ISLAND_KM2]
    # a shape made only of slivers or small islands (some marshy parkland) is kept as it was
    kept = shapely.MultiPolygon(big) if big else geom
    return shapely.set_precision(kept.simplify(SIMPLIFY_DEGREES, preserve_topology=True), 1e-5)


def build_boroughs():
    raw = json.loads((cfg.RAW_DIR / "borough_boundaries.geojson").read_text(encoding="utf-8"))
    by_name = {f["properties"]["boroname"]: shape(f["geometry"]) for f in raw["features"]}
    features = []
    for name in BOROUGHS:
        geom = by_name[name]
        small = smooth_outline(geom)
        min_lon, min_lat, max_lon, max_lat = geom.bounds        # the camera frames the whole borough
        largest = max(geom.geoms, key=lambda part: part.area)   # the label goes on the main landmass,
        label = polylabel(largest, tolerance=0.0005)            # at the point farthest from its edges
        features.append({"type": "Feature", "geometry": mapping(small),
                         "properties": {"borough": name, "center_lat": round((min_lat + max_lat) / 2, 5),
                                        "center_lon": round((min_lon + max_lon) / 2, 5),
                                        "zoom": zoom_to_fit(geom.bounds),
                                        "label_lat": round(label.y, 5), "label_lon": round(label.x, 5)}})
    out = APP_DIR / "boroughs.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    points_before = sum(shapely.get_num_coordinates(g) for g in by_name.values())
    points_after = sum(shapely.get_num_coordinates(shape(f["geometry"])) for f in features)
    return out, points_before, points_after, by_name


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
    out, before, after, borough_shapes = build_boroughs()
    print(f"boroughs.geojson: {before:,} -> {after:,} boundary points, {out.stat().st_size / 1e3:,.0f} KB")
    district_shapes, out = build_districts()
    jias = sum(code % 100 > 18 for code in district_shapes)
    print(f"community_districts.geojson: {len(district_shapes) - jias} districts + {jias} joint interest areas, "
          f"{out.stat().st_size / 1e3:,.0f} KB")

    p = build_projects(district_shapes)
    mapped, exact = p["lat"].notna(), p["exact_location"]
    print(f"projects.parquet: {len(p):,} projects; {mapped.sum():,} with a map point, of which {exact.sum():,} are "
          f"exact and {(mapped & ~exact).sum():,} are the center of sites more than {EXACT_SPREAD_M:,} m apart; "
          f"{(~mapped).sum():,} have no map point -> {(~exact).sum():,} without an exact location")
    print("  district from:", pd.Series(p["district_source"]).value_counts().to_dict())
    no_exact = p[~exact]
    print(f"  of the {len(no_exact):,} without an exact location, {no_exact['district'].notna().sum():,} have a "
          "district from the community_board field")
    print("  projects within 100 m of a borough / district center or representative point:",
          placement_check(p, district_shapes, borough_shapes))

    for name in ["regression_coefficients.csv", "regression_summary.json", "calculator_model.json"]:
        shutil.copy(cfg.PROCESSED_DIR / name, APP_DIR / name)
    print("copied the Phase 3 regression results and the calculator model")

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
