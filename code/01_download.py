"""Phase 0, step 1: download every data source into data/raw/.

Run from the project root with the venv active:
    python code/01_download.py

Safe to re-run: files that already exist are skipped, and big tables resume
from the last saved page. Delete a file in data/raw/ to force a fresh copy.
"""
import json
from datetime import date

import config as cfg
import helpers as h


def download_nyc_core_tables():
    """The eight NYC capital-project tables, downloaded in full (all columns, as text)."""
    for name, dataset_id in cfg.NYC_DATASETS.items():
        print(f"[NYC Open Data] {name} ({dataset_id})")
        h.download_socrata_csv(cfg.SOCRATA_BASE, dataset_id, cfg.RAW_DIR / f"{name}.csv")


def download_borough_boundaries():
    print("[NYC Open Data] borough boundaries (GeoJSON)")
    url = f"{cfg.SOCRATA_BASE}/resource/{cfg.BOROUGH_BOUNDARIES_ID}.geojson"
    h.download_file(url, cfg.RAW_DIR / "borough_boundaries.geojson")


def download_weather():
    """Daily precipitation, snowfall and max/min temperature for Central Park (inches, deg F)."""
    print(f"[NOAA] GHCN-Daily station {cfg.NOAA_STATION}")
    params = {"dataset": "daily-summaries", "stations": cfg.NOAA_STATION,
              "dataTypes": "PRCP,SNOW,TMAX,TMIN", "units": "standard", "format": "csv",
              "startDate": cfg.NOAA_START.isoformat(), "endDate": date.today().isoformat(),
              "includeStationName": "true"}
    h.download_file("https://www.ncei.noaa.gov/access/services/data/v1",
                    cfg.RAW_DIR / "noaa_central_park_daily.csv", params=params, timeout=600)


def download_monthly_series():
    """Construction-materials PPI and NYC construction employment.

    The brief names FRED, so we try FRED first. FRED republishes these BLS series
    under the same IDs, so BLS is an identical fallback when FRED can't be reached.
    """
    for series_id in [cfg.PPI_SERIES, cfg.EMPLOYMENT_SERIES]:
        out = cfg.RAW_DIR / f"series_{series_id}.csv"
        print(f"[monthly series] {series_id}")
        if out.exists():
            print(f"    already have {out.name}, skipping")
            continue
        df, source = h.fetch_fred_csv(series_id), "FRED"
        if df is None:
            df, source = h.fetch_bls_monthly([series_id], cfg.SERIES_START_YEAR, date.today().year), "BLS"
        df["source"] = source
        df.to_csv(out, index=False)
        print(f"    saved {out.name}: {len(df):,} months from {source}")


def download_gscpi():
    # The NY Fed file is an old-format Excel workbook (.xls) even though its URL ends in
    # .xlsx, so we save it under the extension that matches what it really is.
    print("[NY Fed] Global Supply Chain Pressure Index")
    h.download_file(cfg.GSCPI_URL, cfg.RAW_DIR / "gscpi_data.xls")


def save_permit_stats(name, dataset_id, where, date_col, extra_group=None):
    """Counts computed by the Socrata server, so we can verify the permit tables
    without downloading millions of rows in Phase 0."""
    out = cfg.RAW_DIR / f"{name}_stats.json"
    if out.exists():
        print(f"    already have {out.name}, skipping")
        return
    stats = {"dataset_id": dataset_id, "filter": where,
             "total_rows": int(h.socrata_json(cfg.SOCRATA_BASE, dataset_id, select="count(*) AS n")[0]["n"])}
    agg = h.socrata_json(cfg.SOCRATA_BASE, dataset_id, where=where,
                         select=f"count(*) AS n, min({date_col}) AS first, max({date_col}) AS last")[0]
    stats.update({"filtered_rows": int(agg["n"]), f"min_{date_col}": agg.get("first"),
                  f"max_{date_col}": agg.get("last")})
    by_year = h.socrata_json(cfg.SOCRATA_BASE, dataset_id, where=where,
                             select=f"date_extract_y({date_col}) AS yr, count(*) AS n",
                             group="yr", order="yr")
    stats["filtered_rows_by_year"] = {r.get("yr"): int(r["n"]) for r in by_year}
    if extra_group:
        groups = h.socrata_json(cfg.SOCRATA_BASE, dataset_id, where=where,
                                select=f"{extra_group}, count(*) AS n",
                                group=extra_group, order="count(*) DESC", limit="25")
        stats[f"filtered_rows_by_{extra_group}"] = {r.get(extra_group): int(r["n"]) for r in groups}
    out = cfg.RAW_DIR / f"{name}_stats.json"
    out.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(f"    saved {out.name}: {stats['filtered_rows']:,} of {stats['total_rows']:,} rows match our filter")


def save_dot_location_check():
    """DOT stopped attaching locations (the wkt field: a street segment or a point) to
    street-opening permits in mid-2025 (found on 2026-11-17). Count permits with and
    without a location per work-start month so the cutoff is documented by code.
    (The JSON keys say "point" for short; they mean "has a wkt location".)"""
    out = cfg.RAW_DIR / "dot_permits_location_check.json"
    if out.exists():
        print(f"    already have {out.name}, skipping")
        return
    series = "permitseriesshortdesc = 'STREET OPENING PERMIT' AND issuedworkstartdate >= '2024-07-01'"
    check = {}
    for label, condition in [("with_point", "wkt IS NOT NULL"), ("without_point", "wkt IS NULL")]:
        rows = h.socrata_json(cfg.SOCRATA_BASE, cfg.DOT_PERMITS_ID, where=f"{series} AND {condition}",
                              select="date_trunc_ym(issuedworkstartdate) AS month, count(*) AS n",
                              group="month", order="month")
        check[label] = {r["month"][:7]: int(r["n"]) for r in rows}
    out.write_text(json.dumps(check, indent=2), encoding="utf-8")
    print(f"    saved {out.name}")


def download_permit_samples():
    """DOT and DOB permits are millions of rows. Phase 0 only verifies them: a 50,000-row
    sample of exactly the rows and columns we plan to use, plus server-side counts.
    The full filtered download happens in Phase 1."""
    print(f"[NYC Open Data] DOT street construction permits ({cfg.DOT_PERMITS_ID}) - sample + stats")
    h.download_socrata_csv(cfg.SOCRATA_BASE, cfg.DOT_PERMITS_ID, cfg.RAW_DIR / "dot_permits_sample.csv",
                           max_rows=50_000, select=cfg.DOT_COLUMNS, where=cfg.DOT_FILTER)
    save_permit_stats("dot_permits", cfg.DOT_PERMITS_ID, cfg.DOT_FILTER, "issuedworkstartdate",
                      extra_group="permitteename")
    save_dot_location_check()

    print(f"[NYC Open Data] DOB NOW Build approved permits ({cfg.DOB_PERMITS_ID}) - sample + stats")
    h.download_socrata_csv(cfg.SOCRATA_BASE, cfg.DOB_PERMITS_ID, cfg.RAW_DIR / "dob_permits_sample.csv",
                           max_rows=50_000, select=cfg.DOB_COLUMNS, where=cfg.DOB_FILTER)
    save_permit_stats("dob_permits", cfg.DOB_PERMITS_ID, cfg.DOB_FILTER, "issued_date",
                      extra_group="work_type")


def download_reports():
    """Published reports summarized (with page numbers) in docs/research.md."""
    print("[reports] published PDFs")
    for filename, url in cfg.REPORT_PDFS.items():
        try:
            h.download_file(url, cfg.REPORTS_DIR / filename)
        except Exception as err:            # one missing report shouldn't stop the data downloads
            print(f"    could not download {filename}: {err}")


def main():
    cfg.RAW_DIR.mkdir(parents=True, exist_ok=True)
    download_nyc_core_tables()
    download_borough_boundaries()
    download_weather()
    download_monthly_series()
    download_gscpi()
    download_permit_samples()
    download_reports()
    print("\nDone. Next step: python code/02_profile_sources.py")


if __name__ == "__main__":
    main()
