"""Phase 3, step 1: each project's exposure to outside conditions, plus its traits.

Window (approved Decision 3): the AS-PLANNED window, from the planned start (design
start) to the first reported finish. These conditions existed whether or not the
project later slipped, so a delay cannot inflate its own exposure. Every exposure is
a rate or an average, never a total, so a longer window does not collect more by
default. The ACTUAL window (planned start to latest finish) is computed too, for a
sensitivity check in 08_analyze.py.

Exposures (each over the part of the window that the source covers, if 6+ months):
  bad_weather_share    share of days with rain >= 0.5 in, snow >= 1 in, or a max
                       temperature <= 32 F or >= 95 F (NOAA Central Park). These
                       thresholds are our assumption; 08_analyze.py tests a looser set.
  ppi_yoy              average year-over-year change in construction-materials prices, %
  employment_yoy       average year-over-year change in NYC construction jobs, %
  gscpi_avg            average Global Supply Chain Pressure Index (std. deviations)
  dot_permits_per_yr   DOT street-opening permits within 250 m, per year (Jan 2022 - Jul 2025)
  dob_permits_per_yr   DOB heavy-construction permits within 250 m, per year (2022 onward)
Permit counts need a single-site map location: projects spread over more than 1 km
(multi-site) or without a location get no count.

Traits: log budget, budget growth % (legacy OMB original budget vs its current plan,
the measure the State Comptroller used), non-city funding share, planned length,
project type, DDC-managed flag, borough.

Run:  python code/07_exposures.py
"""
import json

import numpy as np
import pandas as pd
from sqlalchemy import text

import config as cfg
import db

MIN_DAYS = 182                  # an exposure needs at least ~6 months of data inside the window
MAX_SPREAD_M = 1000             # projects spread wider than this are multi-site: no permit counts
RADIUS_M = 250
EARTH_RADIUS_M = 6370986        # the radius MySQL's ST_Distance_Sphere uses
DOT_COVERAGE = (pd.Timestamp("2022-01-01"), pd.Timestamp("2025-07-31"))
DOB_COVERAGE = (pd.Timestamp("2022-01-01"), pd.Timestamp("2026-11-18"))
WEATHER_RULES = {   # bad-weather day: any one of these (inches, deg F)
    "base": {"prcp": 0.5, "snow": 1.0, "cold": 32, "hot": 95},
    "loose": {"prcp": 0.25, "snow": 0.5, "cold": 35, "hot": 90},
}
MIN_GROUP = 20                  # smaller project-type groups are merged into "Other" for the regression

# Permit counts in MySQL: a bounding box (+/- 0.00225 deg latitude and 0.003 deg longitude,
# about 250 m in NYC) uses the lat/lon index to find candidates fast; ST_Distance_Sphere then
# keeps only permits truly within 250 m. A DOT permit counts if its work period overlaps the
# window; a DOB permit counts if it was issued inside the window.
DOT_COUNT_SQL = """
    SELECT w.pid, COUNT(*) AS n
    FROM exposure_windows AS w
    JOIN dot_permits AS d
      ON d.lat BETWEEN w.lat - 0.00225 AND w.lat + 0.00225
     AND d.lon BETWEEN w.lon - 0.003 AND w.lon + 0.003
     AND d.work_start <= w.dot_to AND d.work_end >= w.dot_from
    WHERE ST_Distance_Sphere(POINT(w.lon, w.lat), POINT(d.lon, d.lat)) <= 250
    GROUP BY w.pid"""
DOB_COUNT_SQL = """
    SELECT w.pid, COUNT(*) AS n
    FROM exposure_windows AS w
    JOIN dob_permits AS b
      ON b.lat BETWEEN w.lat - 0.00225 AND w.lat + 0.00225
     AND b.lon BETWEEN w.lon - 0.003 AND w.lon + 0.003
     AND b.issued_date BETWEEN w.dob_from AND w.dob_to
    WHERE ST_Distance_Sphere(POINT(w.lon, w.lat), POINT(b.lon, b.lat)) <= 250
    GROUP BY w.pid"""


# ------------------------------------------------------------ time helpers
def clip_window(start, end, coverage):
    """Part of [start, end] inside a source's coverage; None where it is shorter than MIN_DAYS."""
    lo, hi = start.clip(lower=coverage[0]), end.clip(upper=coverage[1])
    ok = start.notna() & end.notna() & ((hi - lo).dt.days >= MIN_DAYS)
    return lo.where(ok), hi.where(ok)


def daily_share(days, flags, start, end):
    """Share of days in [start, end] where `flags` is true (cumulative counts make it fast)."""
    cum = np.concatenate([[0], np.cumsum(flags.astype(int))])
    ok = start.notna() & end.notna()
    first = np.searchsorted(days, start[ok].to_numpy(dtype="datetime64[D]"), side="left")
    last = np.searchsorted(days, end[ok].to_numpy(dtype="datetime64[D]"), side="right")
    share = pd.Series(np.nan, index=start.index)
    share[ok] = (cum[last] - cum[first]) / np.maximum(last - first, 1)
    return share


def monthly_average(months, values, start, end):
    """Average of a monthly series over the months from start to end (missing months skipped)."""
    has = ~np.isnan(values)
    cum_v = np.concatenate([[0], np.cumsum(np.where(has, values, 0))])
    cum_n = np.concatenate([[0], np.cumsum(has)])
    ok = start.notna() & end.notna()
    first = np.searchsorted(months, start[ok].to_numpy(dtype="datetime64[M]"), side="left")
    last = np.searchsorted(months, end[ok].to_numpy(dtype="datetime64[M]"), side="right")
    n = cum_n[last] - cum_n[first]
    avg = pd.Series(np.nan, index=start.index)
    avg[ok] = np.where(n >= 6, (cum_v[last] - cum_v[first]) / np.maximum(n, 1), np.nan)
    return avg


# ------------------------------------------------------------ exposures
def weather_exposure(engine, start, end):
    w = pd.read_sql(text("SELECT day, prcp_in, snow_in, tmax_f FROM weather_daily ORDER BY day"), engine)
    days = pd.to_datetime(w["day"]).to_numpy(dtype="datetime64[D]")
    lo, hi = clip_window(start, end, (pd.Timestamp(days[0]), pd.Timestamp(days[-1])))
    out = {}
    for name, r in WEATHER_RULES.items():
        bad = ((w["prcp_in"] >= r["prcp"]) | (w["snow_in"] >= r["snow"])
               | (w["tmax_f"] <= r["cold"]) | (w["tmax_f"] >= r["hot"])).to_numpy()
        out[name] = daily_share(days, bad, lo, hi)
    r = WEATHER_RULES["base"]
    overall = ((w["prcp_in"] >= r["prcp"]) | (w["snow_in"] >= r["snow"])
               | (w["tmax_f"] <= r["cold"]) | (w["tmax_f"] >= r["hot"])).mean()
    print(f"  bad-weather days (base rule) across all {len(w):,} days: {overall:.1%}")
    return out, overall


def monthly_exposures(engine, start, end):
    """Average YoY change in PPI and in NYC construction jobs, and the average GSCPI."""
    series = pd.read_sql(text("SELECT series_id, month, value FROM monthly_series ORDER BY series_id, month"), engine)
    out = {}
    for series_id, name in [(cfg.PPI_SERIES, "ppi_yoy"), (cfg.EMPLOYMENT_SERIES, "employment_yoy")]:
        s = series[series["series_id"] == series_id].copy()
        # year-over-year % change: compares each month with the same month a year earlier,
        # which also removes seasonality (the jobs series is not seasonally adjusted)
        s["yoy"] = 100 * (s["value"] / s["value"].shift(12) - 1)
        months = pd.to_datetime(s["month"]).to_numpy(dtype="datetime64[M]")
        out[name] = monthly_average(months, s["yoy"].to_numpy(float), start, end)
    g = pd.read_sql(text("SELECT month, gscpi FROM gscpi_monthly ORDER BY month"), engine)
    out["gscpi_avg"] = monthly_average(pd.to_datetime(g["month"]).to_numpy(dtype="datetime64[M]"),
                                       g["gscpi"].to_numpy(float), start, end)
    return out


def permit_rates(engine, m, start, end, label):
    """DOT and DOB permits within 250 m per year of window, counted in MySQL."""
    located = m["lat"].notna() & (m["location_spread_m"].fillna(0) <= MAX_SPREAD_M)
    dot_from, dot_to = clip_window(start, end, DOT_COVERAGE)
    dob_from, dob_to = clip_window(start, end, DOB_COVERAGE)
    w = pd.DataFrame({"pid": m["pid"], "lat": m["lat"], "lon": m["lon"],
                      "dot_from": dot_from, "dot_to": dot_to, "dob_from": dob_from, "dob_to": dob_to})[located]
    w.to_sql("exposure_windows", engine, if_exists="replace", index=False)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE exposure_windows ADD PRIMARY KEY (pid)"))
    rates = pd.DataFrame(index=m["pid"])
    for name, sql, lo, hi in [("dot_permits_per_yr", DOT_COUNT_SQL, dot_from, dot_to),
                              ("dob_permits_per_yr", DOB_COUNT_SQL, dob_from, dob_to)]:
        counts = pd.read_sql(text(sql), engine).set_index("pid")["n"]
        years = pd.Series(((hi - lo).dt.days / 365.25).to_numpy(), index=m["pid"])
        eligible = pd.Series((located & lo.notna()).to_numpy(), index=m["pid"])
        n = counts.reindex(m["pid"]).fillna(0)          # eligible projects with no permits nearby -> 0
        rates[name] = (n / years).where(eligible)
        print(f"  {label}: {name}: {int(eligible.sum()):,} eligible projects, {int((n[eligible] > 0).sum()):,} "
              f"with at least one permit; median {rates[name].median():.1f} per year")
    return rates, w


def spot_check(engine, windows, sample_size=25, seed=310):
    """Re-count DOT permits for a random sample of projects in Python (haversine distance)
    and compare with the MySQL counts."""
    sample = windows.dropna(subset=["dot_from"]).sample(min(sample_size, len(windows)), random_state=seed)
    mysql = pd.read_sql(text(DOT_COUNT_SQL), engine).set_index("pid")["n"]
    agree = 0
    for _, row in sample.iterrows():
        cand = pd.read_sql(text("""
            SELECT lat, lon FROM dot_permits
            WHERE lat BETWEEN :lat - 0.003 AND :lat + 0.003 AND lon BETWEEN :lon - 0.004 AND :lon + 0.004
              AND work_start <= :hi AND work_end >= :lo"""), engine,
            params={"lat": row["lat"], "lon": row["lon"], "lo": row["dot_from"], "hi": row["dot_to"]})
        dlat = np.radians(cand["lat"] - row["lat"])
        dlon = np.radians(cand["lon"] - row["lon"])
        a = np.sin(dlat / 2) ** 2 + np.cos(np.radians(row["lat"])) * np.cos(np.radians(cand["lat"])) * np.sin(dlon / 2) ** 2
        python_n = int((2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a)) <= RADIUS_M).sum())
        agree += python_n == int(mysql.get(row["pid"], 0))
    print(f"  spot check: Python haversine count equals the MySQL count for {agree} of {len(sample)} projects")
    return agree, len(sample)


# ------------------------------------------------------------ traits
def traits(m):
    t = pd.DataFrame({"pid": m["pid"]})
    t["log_budget"] = np.log10(m["total_budget"].where(m["total_budget"] > 0))
    orig = m["legacy_original_budget"].where(m["legacy_original_budget"] > 0)
    t["budget_growth_pct"] = 100 * (m["legacy_current_plan"] - orig) / orig
    t["noncity_share"] = m["noncity_share"].clip(0, 1)
    t["log_planned_years"] = np.log10((m["planned_days"] / 365.25).where(m["planned_days"] > 0))
    t["ddc_managed"] = (m["managing_agency"] == "DDC").astype(int)
    counts = m.loc[m["slip_pct"].notna(), "project_type"].value_counts()
    keep = set(counts[counts >= MIN_GROUP].index)
    t["type_group"] = m["project_type"].where(m["project_type"].isin(keep), "Other")
    t["borough_group"] = m["borough"].fillna("Unknown")
    return t


# -------------------------------------------------------------------- main
def main():
    engine = db.get_engine()
    m = pd.read_parquet(cfg.PROCESSED_DIR / "projects.parquet")
    for col in ["planned_start", "first_reported_finish", "latest_finish"]:
        m[col] = pd.to_datetime(m[col])
    start, planned_end, actual_end = m["planned_start"], m["first_reported_finish"], m["latest_finish"]

    print("As-planned window (planned start -> first reported finish)")
    weather, bad_share = weather_exposure(engine, start, planned_end)
    monthly = monthly_exposures(engine, start, planned_end)
    rates, windows = permit_rates(engine, m, start, planned_end, "as planned")
    check = spot_check(engine, windows)

    print("Actual window (planned start -> latest finish), for the sensitivity check")
    weather_a, _ = weather_exposure(engine, start, actual_end)
    monthly_a = monthly_exposures(engine, start, actual_end)
    rates_a, _ = permit_rates(engine, m, start, actual_end, "actual")

    e = traits(m)
    e["bad_weather_share"] = weather["base"].to_numpy()
    e["bad_weather_share_loose"] = weather["loose"].to_numpy()
    for name, values in monthly.items():
        e[name] = values.to_numpy()
    e["dot_permits_per_yr"] = rates["dot_permits_per_yr"].to_numpy()
    e["dob_permits_per_yr"] = rates["dob_permits_per_yr"].to_numpy()
    e["bad_weather_share_actual"] = weather_a["base"].to_numpy()
    for name, values in monthly_a.items():
        e[f"{name}_actual"] = values.to_numpy()
    e["dot_permits_per_yr_actual"] = rates_a["dot_permits_per_yr"].to_numpy()
    e["dob_permits_per_yr_actual"] = rates_a["dob_permits_per_yr"].to_numpy()

    e.to_sql("project_exposures", engine, if_exists="replace", index=False, chunksize=5000)
    checks = {"spot_check_agree": check[0], "spot_check_n": check[1], "bad_weather_days_overall": bad_share}
    (cfg.PROCESSED_DIR / "exposure_checks.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    enriched = m.drop(columns=[c for c in e.columns if c != "pid" and c in m.columns]).merge(e, on="pid", how="left")
    enriched.to_parquet(cfg.PROCESSED_DIR / "projects.parquet", index=False)

    measured = enriched["slip_pct"].notna()
    print(f"\nCoverage among the {int(measured.sum()):,} projects with slip %:")
    for col in ["bad_weather_share", "ppi_yoy", "employment_yoy", "gscpi_avg", "dot_permits_per_yr",
                "dob_permits_per_yr", "log_budget", "budget_growth_pct", "noncity_share", "log_planned_years"]:
        v = enriched.loc[measured, col]
        print(f"  {col:22s} {v.notna().mean():6.1%}   median {v.median():9.3f}")
    print(f"\nSaved project_exposures to MySQL and updated data/processed/projects.parquet "
          f"({enriched.shape[1]} columns). Next: python code/08_analyze.py")


if __name__ == "__main__":
    main()
