"""Phase 1, step 3: build the one-row-per-project table, check it, and export it.

1. Runs code/sql/02_build_projects.sql in MySQL (joins on FMS ID, rolled up to PID).
2. Measures the match rate of every join and writes docs/match_rates.md.
3. Exports the table to data/processed/projects.parquet, so later phases and the
   dashboard can run without MySQL.

Run:  python code/05_build_projects.py
"""
from datetime import date

import pandas as pd
from sqlalchemy import text

import config as cfg
import db

report = []  # markdown lines for docs/match_rates.md

# Joins made on FMS ID: (label, table, extra condition on that table)
FMS_JOINS = [
    ("budget history (qj5n-h5qp)", "cpd_budget_history", ""),
    ("CPDB all projects: funding (fi59-268w)", "cpdb_projects", ""),
    ("CPDB point (h2ic-zdws)", "cpdb_locations", "AND t.source = 'point'"),
    ("CPDB polygon (9jkp-n57r)", "cpdb_locations", "AND t.source = 'polygon'"),
    ("legacy OMB dollars (wa2y-rh4b)", "legacy_dollars", ""),
    ("legacy OMB milestones (s7yh-frbm)", "legacy_milestones", ""),
]

# What each project row has: (label, SQL condition on the projects table)
PROJECT_COVERAGE = [
    ("in the dashboard budget table (fb86-vt7u)", "in_budget_table = 1"),
    ("in the schedule-history table (95tx-snak)", "in_schedule_history = 1"),
    ("in both dashboard tables", "in_budget_table = 1 AND in_schedule_history = 1"),
    ("current budget", "total_budget IS NOT NULL"),
    ("first and last budget from budget history", "dash_first_budget IS NOT NULL"),
    ("legacy OMB original budget", "legacy_original_budget IS NOT NULL"),
    ("legacy OMB milestones (original task dates)", "n_fms_in_legacy_milestones IS NOT NULL"),
    ("city vs non-city funding split", "noncity_share IS NOT NULL"),
    ("map location (point or polygon)", "lat IS NOT NULL"),
    ("... from a CPDB point", "location_source = 'point'"),
    ("... from a CPDB polygon centroid", "location_source = 'polygon'"),
    ("... spread over more than 1 km (multi-site)", "location_spread_m > 1000"),
    ("project type found (not 'Other / unclassified')", "project_type <> 'Other / unclassified'"),
    ("uses an FMS ID shared with another PID", "has_shared_fms = 1"),
]


def out(line=""):
    print(line)
    report.append(line)


def scalar(conn, sql):
    return conn.execute(text(sql)).scalar()


def fms_join_rates(conn):
    total = scalar(conn, "SELECT COUNT(DISTINCT fms_key) FROM cpd_budget_schedule")
    out("## 1. Joins on FMS ID")
    out("Left side: every distinct FMS ID in the dashboard budget table. "
        "FMS IDs are trimmed and upper-cased (`fms_key`) before joining.")
    out()
    out("| joined to | dashboard FMS IDs | matched | match rate |")
    out("|---|---|---|---|")
    for label, table, condition in FMS_JOINS:
        matched = scalar(conn, f"""
            SELECT COUNT(*) FROM (SELECT DISTINCT fms_key FROM cpd_budget_schedule) AS d
            WHERE EXISTS (SELECT 1 FROM {table} AS t WHERE t.fms_key = d.fms_key {condition})""")
        out(f"| {label} | {total:,} | {matched:,} | {matched / total:.1%} |")
    linked = scalar(conn, "SELECT COUNT(DISTINCT fms_key) FROM cpd_budget_schedule WHERE pid IS NOT NULL")
    out(f"| a PID, in any release | {total:,} | {linked:,} | {linked / total:.1%} |")
    out()


def pid_join_rates(conn):
    hist = scalar(conn, "SELECT COUNT(DISTINCT pid) FROM cpd_schedule_history")
    matched = scalar(conn, """SELECT COUNT(*) FROM (SELECT DISTINCT pid FROM cpd_schedule_history) AS h
                              WHERE EXISTS (SELECT 1 FROM pid_latest_release AS r WHERE r.pid = h.pid)""")
    shared = scalar(conn, "SELECT COUNT(DISTINCT fms_key) FROM pid_fms_current WHERE n_pids_sharing > 1")
    out("## 2. Join on PID (schedule history to budget table)")
    out(f"- Schedule-history PIDs found in the budget table: {matched:,} of {hist:,} ({matched / hist:.1%}).")
    out(f"- FMS IDs shared by more than one PID in the PID's latest release: {shared:,} "
        "(their budget is split evenly between those PIDs).")
    out()


def project_coverage(conn):
    total = scalar(conn, "SELECT COUNT(*) FROM projects")
    distinct = scalar(conn, "SELECT COUNT(DISTINCT pid) FROM projects")
    out("## 3. The `projects` table: what each row has")
    out(f"Rows: **{total:,}**, distinct PIDs: {distinct:,} (one row per project).")
    out()
    out("| projects with ... | count | share |")
    out("|---|---|---|")
    for label, condition in PROJECT_COVERAGE:
        n = scalar(conn, f"SELECT COUNT(*) FROM projects WHERE {condition}")
        out(f"| {label} | {n:,} | {n / total:.1%} |")
    out()
    return total


def breakdown(conn, column, title, total, limit=20):
    rows = conn.execute(text(f"""
        SELECT COALESCE({column}, '(missing)') AS value, COUNT(*) AS n,
               SUM(total_budget) / 1e9 AS budget_bn
        FROM projects GROUP BY value ORDER BY n DESC LIMIT {limit}""")).fetchall()
    out(f"**{title}**")
    out()
    out(f"| {column} | projects | share | current budget ($ bn) |")
    out("|---|---|---|---|")
    for value, n, budget in rows:
        out(f"| {value} | {n:,} | {n / total:.1%} | {0 if budget is None else float(budget):,.1f} |")
    out()


def location_checks(conn):
    out("## 5. Location checks: do converted points land inside NYC?")
    for source, n, inside in conn.execute(text(
            "SELECT source, COUNT(*), SUM(in_nyc) FROM cpdb_locations GROUP BY source")).fetchall():
        out(f"- CPDB {source} centroids: {n:,}; inside the borough outlines: {inside:,} ({inside / n:.1%}).")
    shapes = conn.execute(text(
        "SELECT geom_type, COUNT(*), AVG(length_m) FROM dot_permits GROUP BY geom_type ORDER BY COUNT(*) DESC")).fetchall()
    if shapes:
        out("- DOT permit shapes: " + "; ".join(
            f"{g}: {n:,} (average length {float(avg):.0f} m)" for g, n, avg in shapes)
            + ". Each permit is stored as one point: the middle of its segment, or the point itself.")
    for table, date_col in [("dot_permits", "work_start"), ("dob_permits", "issued_date")]:
        n = scalar(conn, f"SELECT COUNT(*) FROM {table}")
        if n == 0:
            out(f"- `{table}`: not loaded yet.")
            continue
        inside = scalar(conn, f"SELECT SUM(in_nyc) FROM {table}")
        first = scalar(conn, f"SELECT MIN({date_col}) FROM {table}")
        last = scalar(conn, f"SELECT MAX({date_col}) FROM {table}")
        out(f"- `{table}`: {n:,} rows, {date_col} from {str(first)[:10]} to {str(last)[:10]}; "
            f"points inside the NYC borough outlines: {inside:,} ({inside / n:.1%}).")
    out()


def export_parquet(engine):
    """Save the projects table for later phases and the dashboard (no MySQL needed)."""
    df = pd.read_sql("SELECT * FROM projects ORDER BY pid", engine)   # DECIMAL values become floats
    for flag in ["in_budget_table", "in_schedule_history"]:
        df[flag] = df[flag].astype(bool)
    df["has_shared_fms"] = df["has_shared_fms"].astype("boolean")    # missing when a PID has no money rows
    cfg.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    path = cfg.PROCESSED_DIR / "projects.parquet"
    df.to_parquet(path, index=False)
    check = pd.read_parquet(path)
    assert check["pid"].is_unique and len(check) == len(df), "export check failed"
    print(f"\nExported {path.relative_to(cfg.PROJECT_ROOT)}: {len(check):,} rows x {check.shape[1]} columns "
          f"({path.stat().st_size / 1e6:.1f} MB); PIDs unique: {check['pid'].is_unique}")


def main():
    engine = db.get_engine()
    print("Building the projects table (code/sql/02_build_projects.sql)")
    db.run_sql_file(engine, "02_build_projects.sql")

    out("# Phase 1 match rates and table checks (generated)")
    out()
    out(f"Generated by `code/05_build_projects.py` on {date.today()} from the MySQL tables loaded by "
        "`code/04_load_mysql.py`. Do not edit by hand; re-run the script instead.")
    out()
    with engine.connect() as conn:
        fms_join_rates(conn)
        pid_join_rates(conn)
        total = project_coverage(conn)
        out("## 4. Projects at a glance")
        out()
        breakdown(conn, "project_type", "By project type", total)
        breakdown(conn, "phase", "By current phase", total)
        breakdown(conn, "borough", "By borough", total)
        breakdown(conn, "managing_agency", "By managing agency (top 20)", total)
        location_checks(conn)
    (cfg.DOCS_DIR / "match_rates.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("Wrote docs/match_rates.md")
    export_parquet(engine)


if __name__ == "__main__":
    main()
