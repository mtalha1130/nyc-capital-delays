"""Phase 0, step 2: profile every raw file and write docs/source_profile.md.

For each source this records what is really in the downloaded file: column
names, row counts, min/max of every date column, how many dates fall outside
the plausible range, distinct IDs, and how well IDs match across tables.
docs/data_sources.md quotes its numbers from this generated report.

Run:  python code/02_profile_sources.py
"""
import json
import re
from datetime import date, datetime

import pandas as pd

import config as cfg

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
report = []  # markdown lines for docs/source_profile.md


def out(text=""):
    """Print a line and also keep it for the markdown report."""
    print(text)
    report.append(text)


def read_raw(name):
    """Read a raw CSV with every value as text, so nothing gets silently converted."""
    return pd.read_csv(cfg.RAW_DIR / f"{name}.csv", dtype=str)


def downloaded_on(path):
    return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d")


# --------------------------------------------------------------- building blocks
def date_columns(df):
    """Columns whose values look like ISO dates (Socrata writes 2023-05-11T00:00:00.000)."""
    found = []
    for col in df.columns:
        sample = df[col].dropna().head(500)
        if len(sample) > 0 and sample.str.match(ISO_DATE).all():
            found.append(col)
    return found


def profile_dates(df):
    """Table of min/max per date column, plus how many years fall outside the plausible range."""
    cols = date_columns(df)
    if not cols:
        return
    lo, hi = cfg.PLAUSIBLE_YEARS
    out(f"| date column | non-empty | min | max | outside {lo}-{hi} |")
    out("|---|---|---|---|---|")
    for col in cols:
        vals = df[col].dropna()
        years = pd.to_numeric(vals.str.slice(0, 4), errors="coerce")
        bad = int(((years < lo) | (years > hi)).sum())
        out(f"| `{col}` | {len(vals):,} | {vals.min()[:10]} | {vals.max()[:10]} | {bad:,} |")


def profile_releases(df, col):
    """Snapshot tables have one copy of each project per release; show which releases exist."""
    counts = df[col].value_counts().sort_index()
    text = f"- releases in `{col}`: {len(counts)} distinct, {counts.index.min()} to {counts.index.max()}"
    if len(counts) <= 16:
        text += "; rows per release: " + ", ".join(f"{k}: {v:,}" for k, v in counts.items())
    out(text)


def profile_table(name, id_cols=(), release_col=None):
    path = cfg.RAW_DIR / f"{name}.csv"
    df = read_raw(name)
    out(f"### {name} (`{cfg.NYC_DATASETS.get(name, '')}`), downloaded {downloaded_on(path)}")
    out(f"- rows: **{len(df):,}**; columns ({df.shape[1]}): " + ", ".join(f"`{c}`" for c in df.columns))
    for col in id_cols:
        out(f"- distinct `{col}`: {df[col].nunique():,} (empty: {df[col].isna().sum():,})")
    if release_col:
        profile_releases(df, release_col)
    out()
    profile_dates(df)
    out()
    return df


# --------------------------------------------------------------------- ID matching
def ids_trimmed(series):
    """IDs with spaces trimmed and letters upper-cased."""
    return set(series.dropna().str.strip().str.upper())


def ids_alnum(series):
    """Stricter normalization: keep only letters and digits (drops hyphens, spaces, dots)."""
    return set(series.dropna().str.upper().str.replace(r"[^A-Z0-9]", "", regex=True))


def match_rows(label, left, right):
    for how, normalize in [("trimmed + upper-case", ids_trimmed), ("letters/digits only", ids_alnum)]:
        a, b = normalize(left), normalize(right)
        both = len(a & b)
        out(f"| {label} | {how} | {len(a):,} | {len(b):,} | {both:,} | {both / len(a):.1%} | {both / len(b):.1%} |")


def profile_matches(t):
    out("## ID match rates between tables")
    out("Left = the table we start from; right = the table we join to. "
        "Match % is the share of distinct IDs found on the other side.")
    out()
    out("| join | normalization | left IDs | right IDs | matched | % of left | % of right |")
    out("|---|---|---|---|---|---|---|")
    dash = t["cpd_budget_schedule"]["fms_id"]
    match_rows("dashboard FMS ID -> budget history FMS ID", dash, t["cpd_budget_history"]["fms_id"])
    match_rows("dashboard FMS ID -> CPDB points projectid", dash, t["cpdb_points"]["projectid"])
    match_rows("dashboard FMS ID -> CPDB polygons projectid", dash, t["cpdb_polygons"]["projectid"])
    match_rows("dashboard FMS ID -> CPDB all-projects projectid", dash, t["cpdb_projects"]["projectid"])
    match_rows("dashboard FMS ID -> legacy dollars project_id", dash, t["legacy_dollars"]["project_id"])
    match_rows("dashboard FMS ID -> legacy milestones project_id", dash, t["legacy_milestones"]["project_id"])
    match_rows("schedule history PID -> dashboard PID", t["cpd_schedule_history"]["pid"],
               t["cpd_budget_schedule"]["pid"])
    out()


def profile_pid_links(t):
    """FMS ID <-> PID is not one-to-one; schedules (and so slips) exist only per PID."""
    pairs = t["cpd_budget_schedule"][["fms_id", "pid"]].dropna().drop_duplicates()
    fms_total = t["cpd_budget_schedule"]["fms_id"].nunique()
    pids_per_fms = pairs.groupby("fms_id")["pid"].nunique()
    fms_per_pid = pairs.groupby("pid")["fms_id"].nunique()
    out("## FMS ID to PID links (dashboard, all releases)")
    out(f"- FMS IDs with at least one PID: {len(pids_per_fms):,} of {fms_total:,} ({len(pids_per_fms) / fms_total:.1%})")
    out(f"- distinct PIDs: {len(fms_per_pid):,}; PIDs with more than one FMS ID: {(fms_per_pid > 1).sum():,} "
        f"(max {fms_per_pid.max()}); FMS IDs linked to more than one PID: {(pids_per_fms > 1).sum():,}")

    hist_pids = set(t["cpd_schedule_history"]["pid"].dropna())
    points = ids_trimmed(t["cpdb_points"]["projectid"])
    polygons = ids_trimmed(t["cpdb_polygons"]["projectid"])
    pairs = pairs.assign(fms_norm=pairs["fms_id"].str.strip().str.upper())
    mapped_pt = set(pairs.loc[pairs["fms_norm"].isin(points), "pid"])
    mapped_any = set(pairs.loc[pairs["fms_norm"].isin(points | polygons), "pid"])
    n = len(hist_pids)
    out(f"- PIDs with schedule history: {n:,}; with a CPDB point: {len(hist_pids & mapped_pt):,} "
        f"({len(hist_pids & mapped_pt) / n:.1%}); with a point or polygon: {len(hist_pids & mapped_any):,} "
        f"({len(hist_pids & mapped_any) / n:.1%})")
    out()


# ---------------------------------------------------------------- other sources
def profile_boroughs():
    path = cfg.RAW_DIR / "borough_boundaries.geojson"
    gj = json.loads(path.read_text(encoding="utf-8"))
    names = [(f["properties"].get("boroname"), f["geometry"]["type"]) for f in gj["features"]]
    out(f"### borough_boundaries.geojson (`{cfg.BOROUGH_BOUNDARIES_ID}`), downloaded {downloaded_on(path)}")
    out(f"- {len(names)} features, {path.stat().st_size:,} bytes: " + ", ".join(f"{n} ({g})" for n, g in names))
    out(f"- properties: {', '.join(gj['features'][0]['properties'].keys())}")
    out()


def profile_noaa():
    path = cfg.RAW_DIR / "noaa_central_park_daily.csv"
    df = pd.read_csv(path, dtype=str)
    days = pd.to_datetime(df["DATE"])
    expected = (days.max() - days.min()).days + 1
    out(f"### noaa_central_park_daily.csv (station {cfg.NOAA_STATION}), downloaded {downloaded_on(path)}")
    out(f"- rows: **{len(df):,}**; columns: {', '.join(df.columns)}")
    out(f"- dates {days.min().date()} to {days.max().date()}; calendar days in that span: {expected:,}; "
        f"missing days: {expected - df['DATE'].nunique():,}")
    out("- empty values: " + ", ".join(f"{c}: {df[c].isna().sum():,}" for c in ["PRCP", "SNOW", "TMAX", "TMIN"]))
    out()


def profile_series(series_id):
    path = cfg.RAW_DIR / f"series_{series_id}.csv"
    df = pd.read_csv(path)
    months = pd.to_datetime(df["date"]).dt.to_period("M")
    gaps = int((months.diff().dropna().apply(lambda d: d.n) != 1).sum())
    prelim = df.loc[df["preliminary"].astype(str) == "True", "date"].tolist()
    out(f"### series_{series_id}.csv (source: {df['source'].iloc[0]}), downloaded {downloaded_on(path)}")
    out(f"- rows: **{len(df):,}** months, {df['date'].min()} to {df['date'].max()}; "
        f"missing values: {df['value'].isna().sum()}; gaps between months: {gaps}")
    out(f"- first value {df['value'].iloc[0]}, last value {df['value'].iloc[-1]}; preliminary months: {prelim}")
    out()


def profile_gscpi():
    path = cfg.RAW_DIR / "gscpi_data.xls"
    # The "calamine" engine (python-calamine package) reads this old-format .xls file.
    sheets = pd.read_excel(path, sheet_name=None, header=None, engine="calamine")
    out(f"### gscpi_data.xls (NY Fed), downloaded {downloaded_on(path)}")
    out(f"- sheets: {list(sheets)}")
    for name, raw in sheets.items():
        out(f"- sheet `{name}`: {raw.shape[0]} rows x {raw.shape[1]} columns; header row: {raw.iloc[0].tolist()}")
        dates = pd.to_datetime(raw.iloc[:, 0], format="%d-%b-%Y", errors="coerce")  # e.g. 31-Oct-2026
        values = pd.to_numeric(raw.iloc[:, 1], errors="coerce")
        rows = dates.notna() & values.notna()
        out(f"  - monthly rows (a date plus a number): {rows.sum():,}, "
            f"{dates[rows].min().date()} to {dates[rows].max().date()}; "
            f"min {values[rows].min():.2f}, max {values[rows].max():.2f}, last {values[rows].iloc[-1]:.3f}")
    out()


def profile_dot_location_check():
    """Street-opening permits with and without a location (wkt: street segment or point), by work-start month."""
    check = json.loads((cfg.RAW_DIR / "dot_permits_location_check.json").read_text(encoding="utf-8"))
    months = sorted(set(check["with_point"]) | set(check["without_point"]))
    last = max(m for m in months if check["with_point"].get(m, 0) > 0)
    after = sum(check["without_point"].get(m, 0) for m in months if m > last)
    out(f"- locations over time (street-opening permits, work start from 2024-07): the last month with any "
        f"location is **{last}**; all {after:,} permits with a later work start have none")
    out("  - with a location by month: " + ", ".join(f"{m}: {check['with_point'].get(m, 0):,}" for m in months))
    out("  - without a location by month: " + ", ".join(f"{m}: {check['without_point'].get(m, 0):,}" for m in months))


def profile_permits(name, dataset_id):
    sample = pd.read_csv(cfg.RAW_DIR / f"{name}_sample.csv", dtype=str)
    stats = json.loads((cfg.RAW_DIR / f"{name}_stats.json").read_text(encoding="utf-8"))
    out(f"### {name} (`{dataset_id}`): server-side counts + 50,000-row sample")
    out(f"- whole dataset: **{stats['total_rows']:,}** rows; rows matching our filter: **{stats['filtered_rows']:,}**")
    out(f"- filter: `{stats['filter']}`")
    date_keys = [k for k in stats if k.startswith(("min_", "max_"))]
    out("- filtered date range: " + ", ".join(f"{k} = {str(stats[k])[:10]}" for k in date_keys))
    out("- filtered rows by year: " + ", ".join(f"{y}: {n:,}" for y, n in stats["filtered_rows_by_year"].items()))
    group_key = next(k for k in stats if k.startswith("filtered_rows_by_") and k != "filtered_rows_by_year")
    top = list(stats[group_key].items())[:8]
    out(f"- top values ({group_key.replace('filtered_rows_by_', '')}): " + ", ".join(f"{k}: {n:,}" for k, n in top))
    out(f"- sample: {len(sample):,} rows; columns: " + ", ".join(f"`{c}`" for c in sample.columns))
    out()
    profile_dates(sample)
    out()


# --------------------------------------------------------------------------- main
def main():
    out("# Source profile (generated)")
    out()
    out(f"Generated by `code/02_profile_sources.py` on {date.today()} from the files in `data/raw/`. "
        "Do not edit by hand; re-run the script instead.")
    out()
    out("## NYC capital-project tables")
    tables = {
        "cpd_budget_schedule": profile_table("cpd_budget_schedule", ["fms_id", "pid"], "reporting_period"),
        "cpd_schedule_history": profile_table("cpd_schedule_history", ["pid"], "reporting_period"),
        "cpd_budget_history": profile_table("cpd_budget_history", ["fms_id"], "year_month_reported"),
        "cpdb_points": profile_table("cpdb_points", ["projectid", "maprojid"]),
        "cpdb_polygons": profile_table("cpdb_polygons", ["projectid", "maprojid"]),
        "cpdb_projects": profile_table("cpdb_projects", ["projectid", "maprojid"]),
        "legacy_dollars": profile_table("legacy_dollars", ["project_id"], "pub_date"),
        "legacy_milestones": profile_table("legacy_milestones", ["project_id"], "pub_date"),
    }
    profile_matches(tables)
    profile_pid_links(tables)
    out("## Other sources")
    profile_boroughs()
    profile_noaa()
    for series_id in [cfg.PPI_SERIES, cfg.EMPLOYMENT_SERIES]:
        profile_series(series_id)
    profile_gscpi()
    profile_permits("dot_permits", cfg.DOT_PERMITS_ID)
    profile_dot_location_check()
    out()
    profile_permits("dob_permits", cfg.DOB_PERMITS_ID)

    target = cfg.DOCS_DIR / "source_profile.md"
    target.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"\nWrote {target}")


if __name__ == "__main__":
    main()
