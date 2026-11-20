"""Phase 2 (Measure): how late is each project, as a share of its planned length?

The main measure (from the project brief):

    slip % = (latest forecast or actual finish - first reported finish)
             / (first reported finish - planned start)

measured on the dashboard's schedule history (10 releases, May 2023 to May 2026).
For every project (PID) we also count its slips, measure its first slip, and mark
it finished or open. Open projects are never dropped: they are reported
separately with how far they have slipped so far.

Context and checks:
  - three checks showing why the legacy OMB data (2019-2023) cannot give a second,
    longer slip measure, so the project keeps one measure
  - a re-run of the NY State Comptroller's "64% delayed" analysis on the same
    October 2023 OMB data, to test our date handling
  - Pareto tables and a chart of the reasons agencies gave for pushing dates

Outputs: MySQL table project_measures; data/processed/projects.parquet (with the
new columns); docs/measure_report.md; charts in reports/figures/.

Run:  python code/06_measure.py
"""
from datetime import date

import numpy as np
import pandas as pd
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter
from sqlalchemy import text

import charts
import config as cfg
import db
import mappings

FIRST_YEAR, LAST_YEAR = cfg.PLAUSIBLE_YEARS
MIN_PLANNED_DAYS = 30          # a shorter planned length makes slip % meaningless
DAYS_PER_MONTH = 30.4375
OSC_RELEASE = "2023-10-26"     # the legacy OMB release the State Comptroller analyzed
# Close-out tasks come after construction ends; they are left out of the legacy "finish".
CLOSEOUT_TASKS = {"PUNCHLIST COMPLETE, JOB CLOSED", "POST-CONSTRUCTION CLOSE-OUT"}
PROJECT_DATE_COLUMNS = ["current_phase_start", "forecast_current_phase_end", "forecast_completion",
                        "actual_design_start", "actual_design_end", "actual_procurement_start",
                        "actual_procurement_end", "actual_construction_start", "actual_construction_end"]
MEASURED = ["finished during tracking", "open: still in progress"]
STATUS_ORDER = MEASURED + ["open: only one forecast so far", "finished before tracking began",
                           "no usable completion date", "not in the schedule history"]
SLIP_BANDS = ["Finished earlier", "No change", "Under 10%", "10-25%", "25-50%", "50-100%", "100% or more"]
# The State Comptroller's delay groups (Figure 3 of its report), in months
OSC_GROUPS = ["36 months or more", "12 to 36 months", "3 to 12 months", "0 to 3 months",
              "on time", "accelerated"]
OSC_PUBLISHED = {"36 months or more": 0.499, "12 to 36 months": 0.134, "3 to 12 months": 0.013,
                 "0 to 3 months": 0.004, "on time": 0.280, "accelerated": 0.070}

report = []  # markdown lines for docs/measure_report.md


def out(line=""):
    print(line)
    report.append(line)


def out_table(df):
    """Write a small DataFrame (index included) as a markdown table."""
    cols = [df.index.name or ""] + list(df.columns)
    out("| " + " | ".join(str(c) for c in cols) + " |")
    out("|" + "---|" * len(cols))
    for idx, row in df.iterrows():
        out("| " + " | ".join([str(idx)] + [str(v) for v in row]) + " |")
    out()


def pct(x, digits=1):
    return "-" if pd.isna(x) else f"{100 * x:.{digits}f}%"


# ------------------------------------------------------------------ loading
def load_inputs(engine):
    hist = pd.read_sql(text("""
        SELECT pid, reporting_period, completion_date, completion_date_type, variance_day, reason
        FROM cpd_schedule_history ORDER BY pid, reporting_period"""), engine)
    projects = pd.read_sql(text("SELECT * FROM projects ORDER BY pid"), engine)
    legacy = pd.read_sql(text("""
        SELECT c.pid, m.fms_key, m.pub_date, m.seq_number, m.task_description,
               m.orig_start_date, m.orig_end_date, m.task_start_date, m.task_end_date
        FROM pid_fms_current AS c JOIN legacy_milestones AS m ON m.fms_key = c.fms_key"""), engine)
    # the Comptroller's universe: projects in the October 2023 dollars table
    osc_tasks = pd.read_sql(text(f"""
        SELECT project_id, task_description, orig_start_date, orig_end_date, task_start_date, task_end_date
        FROM legacy_milestones
        WHERE pub_date = '{OSC_RELEASE}'
          AND project_id IN (SELECT project_id FROM legacy_dollars WHERE pub_date = '{OSC_RELEASE}')"""), engine)
    osc_reasons = pd.read_sql(text(f"""
        SELECT project_id, delay_desc FROM legacy_dollars WHERE pub_date = '{OSC_RELEASE}'"""), engine)
    return hist, projects, legacy, osc_tasks, osc_reasons


def clean_dates(df, columns, table, counts):
    """The date rule: a year outside 1990-2045 is a data-entry error and becomes missing.
    Every removal is counted in `counts` so the report can show it."""
    for col in columns:
        years = df[col].map(lambda d: d.year if isinstance(d, date) else np.nan)
        bad = (years < FIRST_YEAR) | (years > LAST_YEAR)
        counts.append({"table": table, "column": col, "dates": f"{int(df[col].notna().sum()):,}",
                       "set to missing": int(bad.sum())})
        df[col] = pd.to_datetime(df[col].where(~bad))
    return df


# ------------------------------------------------------- dashboard measures
def summarize_history(hist):
    """One row per PID: first and latest usable completion dates, how many times the
    date moved later (slips) or earlier, and the size of the first slip."""
    valid = hist[hist["completion_date"].notna()].copy()
    # days the completion date moved since the PID's previous usable release
    valid["change_days"] = valid.groupby("pid")["completion_date"].diff().dt.days
    first = valid.drop_duplicates("pid", keep="first").set_index("pid")
    last = valid.drop_duplicates("pid", keep="last").set_index("pid")
    pushes = valid[valid["change_days"] > 0]                 # a slip = the date moved later
    first_push = pushes.drop_duplicates("pid", keep="first").set_index("pid")

    s = pd.DataFrame(index=pd.Index(sorted(hist["pid"].unique()), name="pid"))
    s["history_rows"] = hist.groupby("pid").size()
    s["usable_dates"] = valid.groupby("pid").size()
    s["first_release"] = first["reporting_period"]
    s["first_reported_finish"] = first["completion_date"]
    s["first_date_type"] = first["completion_date_type"]
    s["latest_release"] = last["reporting_period"]
    s["latest_finish"] = last["completion_date"]
    s["latest_date_type"] = last["completion_date_type"]
    s["n_slips"] = pushes.groupby("pid").size()
    s["n_pull_ins"] = valid[valid["change_days"] < 0].groupby("pid").size()
    s["first_slip_days"] = first_push["change_days"]
    s["slips_with_reason"] = pushes[pushes["reason"].notna()].groupby("pid").size()
    for col in ["usable_dates", "n_slips", "n_pull_ins", "slips_with_reason"]:
        s[col] = s[col].fillna(0).astype(int)
    return s, valid, pushes


def status_of(row):
    if pd.isna(row["history_rows"]):
        return "not in the schedule history"
    if row["usable_dates"] == 0:
        return "no usable completion date"
    if row["first_date_type"] == "Actual":
        return "finished before tracking began"        # complete at its first report: no slip to see
    if row["usable_dates"] == 1:
        return "open: only one forecast so far"
    if row["latest_date_type"] == "Actual":
        return "finished during tracking"
    return "open: still in progress"


def months_between(first_period, last_period):
    """Months between two YYYYMM release codes."""
    return (last_period // 100 * 12 + last_period % 100) - (first_period // 100 * 12 + first_period % 100)


def band_of(p):
    if pd.isna(p):
        return None
    if p < 0:
        return "Finished earlier"
    if p == 0:
        return "No change"
    for upper, name in [(10, "Under 10%"), (25, "10-25%"), (50, "25-50%"), (100, "50-100%")]:
        if p < upper:
            return name
    return "100% or more"


def build_measures(projects, history_summary):
    """One row per project with every Phase 2 measure."""
    m = projects[["pid", "actual_design_start"]].set_index("pid")
    m = m.join(history_summary)
    m["status"] = m.apply(status_of, axis=1)
    m["is_open"] = m["status"].str.startswith("open")
    m["first_report_year"] = m["first_release"] // 100
    m["months_tracked"] = months_between(m["first_release"], m["latest_release"])

    # planned start = the dashboard's design start (when the project became active).
    # No fallback to legacy dates: section 5 shows the two systems can't be mixed.
    m["planned_start"] = m["actual_design_start"]
    m["planned_days"] = (m["first_reported_finish"] - m["planned_start"]).dt.days

    measured = m["status"].isin(MEASURED)
    usable_plan = m["planned_days"] >= MIN_PLANNED_DAYS
    m["slip_days"] = ((m["latest_finish"] - m["first_reported_finish"]).dt.days).where(measured)
    m["slip_pct"] = (100 * m["slip_days"] / m["planned_days"]).where(measured & usable_plan)
    m["first_slip_pct"] = (100 * m["first_slip_days"] / m["planned_days"]).where(measured & usable_plan)
    m["slip_band"] = m["slip_pct"].map(band_of)
    return m.drop(columns=["actual_design_start"]).reset_index()


def completion_transitions(valid):
    """When a project finishes, how does its actual date compare with the forecast in
    the release just before? Also: was that forecast already stale (the actual date
    falls before the start of the month of that earlier release)?"""
    v = valid.copy()
    v["prev_type"] = v.groupby("pid")["completion_date_type"].shift()
    v["prev_release"] = v.groupby("pid")["reporting_period"].shift()
    t = v[(v["completion_date_type"] == "Actual") & (v["prev_type"] == "Forecast")]
    prev_month = pd.to_datetime(t["prev_release"].astype(int).astype(str) + "01", format="%Y%m%d")
    return {"n": len(t), "median": t["change_days"].median(), "q25": t["change_days"].quantile(0.25),
            "q75": t["change_days"].quantile(0.75), "earlier": (t["change_days"] < 0).mean(),
            "later": (t["change_days"] > 0).mean(), "stale": (t["completion_date"] < prev_month).mean()}


def definition_checks(hist, legacy):
    """Checks that decide whether the legacy data can give a second slip measure (section 5).

    1. Same PID, late 2023: does the dashboard's completion date (Sep 2023 or Jan 2024
       release) match the legacy finish in the Oct 2023 release?
    2. Are the legacy "original" end dates fixed, or reset between releases?
    3. How long is the span (first task start to last task end) listed in one release?
    """
    dash = (hist[hist["reporting_period"].isin([202309, 202401]) & hist["completion_date"].notna()]
            .sort_values("reporting_period").drop_duplicates("pid").set_index("pid")["completion_date"])
    oct23 = legacy[legacy["pub_date"] == pd.Timestamp(OSC_RELEASE)]
    finishes = {
        "latest task end, all tasks": oct23.groupby("pid")["task_end_date"].max(),
        "latest task end, close-out excluded": oct23[~oct23["task_description"].isin(CLOSEOUT_TASKS)]
        .groupby("pid")["task_end_date"].max(),
    }
    rows = []
    for name, legacy_finish in finishes.items():
        both = pd.concat([dash.rename("dash"), legacy_finish.rename("legacy")], axis=1, join="inner").dropna()
        diff = (both["dash"] - both["legacy"]).dt.days
        rows.append({"legacy finish definition": name, "projects": f"{len(both):,}",
                     "median difference (days)": f"{diff.median():.0f}",
                     "within 31 days": pct((diff.abs() <= 31).mean()),
                     "within 180 days": pct((diff.abs() <= 180).mean())})
    key = ["fms_key", "seq_number", "task_description"]
    releases = legacy.groupby(key)["pub_date"].nunique()
    originals = legacy.groupby(key)["orig_end_date"].nunique()
    repeated = releases[releases > 1].index
    reset_share = (originals.loc[repeated] > 1).mean()
    work = legacy[~legacy["task_description"].isin(CLOSEOUT_TASKS)]
    span = work.groupby(["pid", "pub_date"]).agg(start=("task_start_date", "min"), end=("task_end_date", "max"))
    span_days = (span["end"] - span["start"]).dt.days.median()
    return pd.DataFrame(rows).set_index("legacy finish definition"), len(repeated), reset_share, span_days


# ------------------------------------------------- State Comptroller re-run
def osc_group(months):
    if pd.isna(months):
        return None
    if months >= 36:
        return "36 months or more"
    if months >= 12:
        return "12 to 36 months"
    if months >= 3:
        return "3 to 12 months"
    if months > 0:
        return "0 to 3 months"
    return "on time" if months == 0 else "accelerated"


def osc_replication(tasks):
    """Re-run the State Comptroller's delay measure on the October 2023 OMB milestones.
    Its Appendix C says a project's delay is the average, over its tasks, of the months
    between original and current dates; it does not say whether start dates count too,
    so we compute three readings and compare each with the published figures."""
    t = tasks.copy()
    t["end_m"] = (t["task_end_date"] - t["orig_end_date"]).dt.days / DAYS_PER_MONTH
    t["start_m"] = (t["task_start_date"] - t["orig_start_date"]).dt.days / DAYS_PER_MONTH
    starts_and_ends = pd.concat([t[["project_id", "start_m"]].rename(columns={"start_m": "m"}),
                                 t[["project_id", "end_m"]].rename(columns={"end_m": "m"})])
    readings = {
        "A. average task end-date change": t.groupby("project_id")["end_m"].mean(),
        "B. average task start- and end-date change": starts_and_ends.groupby("project_id")["m"].mean(),
        "C. largest task end-date change": t.groupby("project_id")["end_m"].max(),
    }
    table = pd.DataFrame({"published (OSC)": pd.Series(OSC_PUBLISHED)})
    for name, months in readings.items():
        groups = months.map(osc_group).dropna()
        table[name] = groups.value_counts(normalize=True).reindex(OSC_GROUPS).fillna(0)
    table.loc["delayed 3+ months"] = table.loc[["36 months or more", "12 to 36 months", "3 to 12 months"]].sum()
    projects_used = {name.split(".")[0]: int(months.notna().sum()) for name, months in readings.items()}
    return table, projects_used


# ----------------------------------------------------------- delay reasons
def reason_pareto(pushes):
    """Forecast pushes by stated reason, largest first, with cumulative shares over the
    pushes that gave a reason. Pushes without a reason are kept as their own row."""
    labels = pushes["reason"].map(mappings.reason_label)
    table = pd.DataFrame({"forecast pushes": labels.value_counts(),
                          "projects": pushes.groupby(labels)["pid"].nunique(),
                          "days pushed": pushes.groupby(labels)["change_days"].sum().astype(int)})
    no_reason = table.loc[[mappings.NO_REASON]] if mappings.NO_REASON in table.index else table.iloc[0:0]
    reasons = table.drop(index=mappings.NO_REASON, errors="ignore").sort_values("forecast pushes", ascending=False)
    reasons["share of stated reasons"] = reasons["forecast pushes"] / reasons["forecast pushes"].sum()
    reasons["cumulative share"] = reasons["share of stated reasons"].cumsum()
    return reasons, no_reason


def osc_reason_table(osc_reasons):
    """Delay reasons per project in the October 2023 OMB data (the State Comptroller's Figure 4)."""
    per_project = osc_reasons.groupby("project_id")["delay_desc"].first()   # first reason given, if any
    counts = per_project.map(mappings.reason_label).value_counts()
    table = pd.DataFrame({"projects": counts.map(lambda n: f"{n:,}"),
                          "share of projects": (counts / len(per_project)).map(pct)})
    return table.rename_axis("reason")


# ------------------------------------------------------------- summaries
def distribution(m, group_mask, name):
    d = m[group_mask & m["slip_pct"].notna()]
    q = d["slip_pct"].quantile([0.25, 0.5, 0.75, 0.9])
    return {"group": name, "projects": f"{len(d):,}",
            "share slipped": pct((d["slip_days"] > 0).mean()),
            "slipped 25%+ of plan": pct((d["slip_pct"] >= 25).mean()),
            "median slip %": f"{q[0.5]:.1f}%", "75th pct": f"{q[0.75]:.1f}%", "90th pct": f"{q[0.9]:.1f}%",
            "median slip days": f"{d['slip_days'].median():.0f}",
            "median slips": f"{d['n_slips'].median():.0f}"}


def group_table(m, column, min_projects=20):
    d = m[m["slip_pct"].notna()]
    g = d.groupby(column).agg(projects=("pid", "size"), open=("is_open", "sum"),
                              median_slip_pct=("slip_pct", "median"),
                              share_slipped=("slip_days", lambda s: (s > 0).mean()),
                              median_slip_days=("slip_days", "median"))
    g = g[g["projects"] >= min_projects].sort_values("median_slip_pct", ascending=False)
    g["median_slip_pct"] = g["median_slip_pct"].map(lambda v: f"{v:.1f}%")
    g["share_slipped"] = g["share_slipped"].map(pct)
    g["median_slip_days"] = g["median_slip_days"].map(lambda v: f"{v:.0f}")
    g.columns = ["projects", "of which open", "median slip %", "share slipped", "median slip days"]
    return g


def share_label(x):
    return "<1%" if 0 < x < 0.005 else f"{x:.0%}"


# ------------------------------------------------------------------ charts
def pareto_chart(reasons, no_reason, total_pushes, theme_name):
    """Ranked bars: forecast pushes by stated reason; 'No reason given' in gray below."""
    theme = charts.THEMES[theme_name]
    k = len(reasons)
    width, height = 920, 110 + 30 * (k + 2)
    margins = (200, 210, 34, 74)
    fig, ax = charts.new_figure(theme, width, height, margins)
    n_none = int(no_reason["forecast pushes"].iloc[0]) if len(no_reason) else 0
    ax.set_xlim(0, max(reasons["forecast pushes"].max(), n_none))
    ax.set_ylim(k + 1.1, -0.7)                       # top-to-bottom, with a gap before "No reason"
    charts.gridlines(ax, theme, "x")
    scale = charts.pixel_scale(ax)
    for i, (label, row) in enumerate(reasons.iterrows()):
        n = int(row["forecast pushes"])
        charts.hbar(ax, i, n, theme["series"][0], scale)
        ax.text(n + 8 * scale[0], i, f"{n:,}  ·  {share_label(row['share of stated reasons'])}  "
                f"·  cumulative {share_label(row['cumulative share'])}", va="center", fontsize=9,
                color=theme["ink2"])
    y_none = k + 0.5
    charts.hbar(ax, y_none, n_none, theme["muted"], scale)
    ax.text(n_none + 8 * scale[0], y_none, f"{n_none:,}  ·  {n_none / total_pushes:.0%} of all pushes",
            va="center", fontsize=9, color=theme["ink2"])
    ax.set_yticks(list(range(k)) + [y_none], labels=list(reasons.index) + [mappings.NO_REASON])
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.tick_params(axis="x", labelcolor=theme["muted"])
    charts.titles(fig, theme, "Why completion dates moved later",
                  f"{total_pushes:,} forecast pushes in the Capital Projects Dashboard, May 2023 - May 2026, "
                  "by the reason the agency gave", 16, width, height)
    return charts.save(fig, "pareto_delay_reasons", theme_name)


def slip_band_chart(m, theme_name):
    """Share of projects in each slip band: finished during tracking vs still open."""
    theme = charts.THEMES[theme_name]
    groups = [("Finished during tracking", m["status"] == MEASURED[0]),
              ("Still open (slip so far)", m["status"] == MEASURED[1])]
    shares = []
    for _, mask in groups:
        bands = m.loc[mask & m["slip_pct"].notna(), "slip_band"]
        shares.append(bands.value_counts(normalize=True).reindex(SLIP_BANDS).fillna(0))
    width, height = 920, 450
    margins = (64, 30, 64, 104)
    fig, ax = charts.new_figure(theme, width, height, margins)
    ax.set_xlim(-0.6, len(SLIP_BANDS) - 0.4)
    ax.set_ylim(0, max(s.max() for s in shares) * 1.18)
    charts.gridlines(ax, theme, "y")
    scale = charts.pixel_scale(ax)
    offset = 10 * scale[0]                          # 18 px bars with a 2 px gap between the pair
    for g, share in enumerate(shares):
        for b, value in enumerate(share):
            x = b - offset if g == 0 else b + offset
            charts.vbar(ax, x, value, theme["series"][g], scale)
            if value >= 0.20:                        # label only the tallest bars (labels must not collide)
                ax.text(x, value + 6 * scale[1], f"{value:.0%}", ha="center", va="bottom",
                        fontsize=8.5, color=theme["ink2"])
    ax.set_xticks(range(len(SLIP_BANDS)), labels=SLIP_BANDS)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0%}"))
    ax.tick_params(axis="y", labelcolor=theme["muted"])
    n = [int((mask & m["slip_pct"].notna()).sum()) for _, mask in groups]
    legend = [Patch(facecolor=theme["series"][g], label=f"{name} (n = {n[g]:,})")
              for g, (name, _) in enumerate(groups)]
    # legend in its own row under the subtitle, so it can never cover a bar
    fig.legend(handles=legend, loc="upper left", bbox_to_anchor=(12 / width, 1 - 56 / height), ncol=2,
               frameon=False, fontsize=9, labelcolor=theme["ink2"], handlelength=1.2, columnspacing=1.6)
    charts.titles(fig, theme, "How far projects slipped, as a share of their planned length",
                  "Slip % = (latest finish - first reported finish) / (first reported finish - planned start); "
                  "dashboard releases May 2023 - May 2026", 16, width, height)
    return charts.save(fig, "slip_bands", theme_name)


# ------------------------------------------------------------ report parts
def section_status(m, valid):
    out("## 2. Every project, by status (none dropped)")
    out()
    status = m["status"].value_counts().reindex(STATUS_ORDER).fillna(0).astype(int)
    out_table(pd.DataFrame({"projects": status.map(lambda n: f"{n:,}"),
                            "share": (status / len(m)).map(pct)}).rename_axis("status"))
    measured = m["status"].isin(MEASURED)
    with_pct = measured & m["slip_pct"].notna()
    out(f"- Measured projects (first two rows): {int(measured.sum()):,}. Slip % is available for "
        f"{int(with_pct.sum()):,}; the other {int((measured & ~with_pct).sum()):,} have no usable design start "
        f"(or a planned length under {MIN_PLANNED_DAYS} days), so only their slip in days is measured.")
    both = valid.dropna(subset=["change_days", "variance_day"])
    out(f"- Cross-check: our release-to-release change equals the published `variance_day` in "
        f"{pct((both['change_days'] == both['variance_day']).mean())} of {len(both):,} comparable rows.")
    out()


def section_slips(m, valid):
    measured = m["status"].isin(MEASURED)
    finished, still_open = m["status"] == MEASURED[0], m["status"] == MEASURED[1]
    out("## 3. How far projects slipped (finished and open reported separately)")
    out()
    out_table(pd.DataFrame([distribution(m, finished, "finished during tracking"),
                            distribution(m, still_open, "open: slip so far (a lower bound)"),
                            distribution(m, measured, "all measured")]).set_index("group"))
    with_pct = m[measured & m["slip_pct"].notna()]
    slips = with_pct["n_slips"].astype(int).clip(upper=5).value_counts().sort_index()
    out("- Number of slips per project: " + ", ".join(
        f"{'5 or more' if k == 5 else k}: {v:,}" for k, v in slips.items()) + ".")
    first = with_pct[with_pct["n_slips"] > 0]
    share_of_total = (first["first_slip_days"] / first["slip_days"].where(first["slip_days"] > 0)).median()
    out(f"- First slip (projects that slipped at least once, n = {len(first):,}): median "
        f"{first['first_slip_days'].median():.0f} days = {first['first_slip_pct'].median():.1f}% of planned length; "
        f"it is a median {share_of_total:.0%} of the project's whole slip so far.")
    t = completion_transitions(valid)
    out(f"- **Why many finished projects look early:** at the release where a project's date turns from Forecast to "
        f"Actual (n = {t['n']:,}), the actual date is earlier than the last forecast {pct(t['earlier'])} of the time "
        f"and later {pct(t['later'])} (median {t['median']:.0f} days; middle half {t['q25']:.0f} to {t['q75']:.0f} days). "
        f"In {pct(t['stale'])} of cases the actual date was already in the past when that last forecast was "
        "published, so end-of-project forecasts are often stale or padded. Slip for open projects (still on "
        "forecasts) and for finished projects (on actual dates) is therefore reported separately.")
    out()
    bands = (with_pct.groupby("status")["slip_band"].value_counts(normalize=True).unstack(0)
             .reindex(SLIP_BANDS)[MEASURED].map(pct))
    out_table(bands.rename_axis("slip band"))


def section_legacy(m, hist, legacy):
    out("## 5. Can the legacy OMB data (2019-2023) give a second, longer slip measure? No.")
    out()
    checks, n_tasks, reset_share, span_days = definition_checks(hist, legacy)
    out("The plan was to measure slip over a longer window with the legacy data. Three checks rule that out:")
    out()
    out(f"1. **Its \"original\" dates are not a fixed baseline.** Of {n_tasks:,} tasks seen in two or more "
        f"releases, {pct(reset_share)} had their original end date changed between releases.")
    out(f"2. **One release lists only part of a project's tasks.** The span from the first task start to the last "
        f"task end in a release is a median {span_days:,.0f} days, while the dashboard's planned lengths are a median "
        f"{m['planned_days'].median():,.0f} days; so start-to-finish within a release is not the project's span, "
        "and its finish date jumps as tasks are added or dropped.")
    out("3. **It describes completion differently from the dashboard.** For the same project in late 2023, the "
        "dashboard's completion date rarely matches the legacy finish:")
    out()
    out_table(checks)
    out("So the project keeps **one slip measure** (the dashboard's), legacy dates are never mixed with dashboard "
        "dates, and the legacy data is used only where it is consistent: the State Comptroller checks (section 6), "
        "the 2019-2023 delay reasons (section 7), budgets, and - task by task, comparing the same task across "
        "releases - the optional COVID comparison in Phase 3.")
    out()


def section_osc(osc_tasks, osc_reasons):
    out(f"## 6. Check: re-running the State Comptroller's delay measure ({OSC_RELEASE} OMB release)")
    out()
    table, used = osc_replication(osc_tasks)
    shown = table.copy()
    for col in shown.columns:
        shown[col] = shown[col].map(pct)
    out_table(shown.rename_axis("delay group"))
    out(f"- Projects: the {osc_reasons['project_id'].nunique():,} projects in the October 2023 dollars table "
        f"(the Comptroller reports 5,128 rows); {used['A']:,} have usable task dates.")
    gaps = (table.loc["delayed 3+ months"].drop("published (OSC)") - table.loc["delayed 3+ months", "published (OSC)"])
    out("- Share delayed 3+ months vs the published " + pct(table.loc["delayed 3+ months", "published (OSC)"]) + ": "
        + ", ".join(f"reading {name.split('.')[0]} {gap * 100:+.1f} points" for name, gap in gaps.items())
        + ". The split between the longer delay groups depends on an averaging detail the report does not state.")
    out()


def section_reasons(m, pushes, osc_reasons):
    out("## 7. Delay reasons")
    out()
    reasons, no_reason = reason_pareto(pushes)
    total_pushes = len(pushes)
    with_reason = int(reasons["forecast pushes"].sum())
    slipped = m[m["n_slips"] > 0]
    out(f"**Dashboard, May 2023 - May 2026:** {total_pushes:,} forecast pushes; {with_reason:,} "
        f"({pct(with_reason / total_pushes)}) name a reason. Of {len(slipped):,} projects that slipped at least once, "
        f"{pct((slipped['slips_with_reason'] > 0).mean())} named a reason at least once (the NYC Comptroller's 52.4% "
        "used a different definition and period).")
    out()
    shown = reasons.copy()
    for col in ["forecast pushes", "projects", "days pushed"]:
        shown[col] = shown[col].map(lambda n: f"{int(n):,}")
    shown["share of stated reasons"] = shown["share of stated reasons"].map(pct)
    shown["cumulative share"] = shown["cumulative share"].map(pct)
    if len(no_reason):
        nr = no_reason.iloc[0]
        shown.loc[mappings.NO_REASON] = [f"{int(nr['forecast pushes']):,}", f"{int(nr['projects']):,}",
                                         f"{int(nr['days pushed']):,}",
                                         f"({pct(nr['forecast pushes'] / total_pushes)} of all pushes)", ""]
    out_table(shown.rename_axis("reason"))
    out(f"**Legacy OMB data, {OSC_RELEASE} release - compare the State Comptroller's Figure 4 "
        "(budgetary 2,008 / 39.2%, scope/design 1,200 / 23.4%, site 462 / 9.0%):**")
    out()
    out_table(osc_reason_table(osc_reasons))
    return reasons, no_reason, total_pushes


# -------------------------------------------------------------------- main
def main():
    engine = db.get_engine()
    hist, projects, legacy, osc_tasks, osc_reasons = load_inputs(engine)

    counts = []
    clean_dates(hist, ["completion_date"], "cpd_schedule_history", counts)
    clean_dates(projects, PROJECT_DATE_COLUMNS, "projects", counts)
    clean_dates(legacy, ["orig_start_date", "orig_end_date", "task_start_date", "task_end_date"],
                "legacy_milestones (linked to projects)", counts)
    clean_dates(osc_tasks, ["orig_start_date", "orig_end_date", "task_start_date", "task_end_date"],
                f"legacy_milestones ({OSC_RELEASE}, Comptroller's projects)", counts)
    legacy["pub_date"] = pd.to_datetime(legacy["pub_date"])

    history_summary, valid, pushes = summarize_history(hist)
    m = build_measures(projects, history_summary)

    out("# Phase 2 measures (generated)")
    out()
    out(f"Generated by `code/06_measure.py` on {date.today()} from the MySQL tables built in Phase 1. "
        "Do not edit by hand; re-run the script instead.")
    out()
    out("**Slip %** = (latest forecast or actual finish - first reported finish) / (first reported finish - planned "
        "start), on the dashboard's 10 releases (May 2023 - May 2026). Planned start = the dashboard's design start. "
        f"Slip % needs a planned length of at least {MIN_PLANNED_DAYS} days. A **slip** is a release where the "
        "completion date moved later.")
    out()
    out("## 1. Date rule: years outside 1990-2045 set to missing")
    out()
    out_table(pd.DataFrame(counts).set_index("table"))
    section_status(m, valid)
    section_slips(m, valid)
    out("## 4. By managing agency and project type (measured projects with slip %, groups of 20+)")
    out()
    for column in ["managing_agency", "project_type"]:
        out_table(group_table(m.merge(projects[["pid", column]], on="pid"), column))
    section_legacy(m, hist, legacy)
    section_osc(osc_tasks, osc_reasons)
    reasons, no_reason, total_pushes = section_reasons(m, pushes, osc_reasons)

    # save the measures (MySQL + parquet) and the charts
    m.to_sql("project_measures", engine, if_exists="replace", index=False, chunksize=5000)
    enriched = projects.merge(m, on="pid", how="left")      # Phase 1 columns (dates cleaned) + measures
    path = cfg.PROCESSED_DIR / "projects.parquet"
    enriched.to_parquet(path, index=False)
    print(f"\nSaved project_measures to MySQL and {path.relative_to(cfg.PROJECT_ROOT)} "
          f"({len(enriched):,} rows x {enriched.shape[1]} columns)")
    for theme_name in charts.THEMES:
        print("Chart:", pareto_chart(reasons, no_reason, total_pushes, theme_name).name)
        print("Chart:", slip_band_chart(m, theme_name).name)
    out("## 8. Charts")
    out()
    out("- `reports/figures/pareto_delay_reasons_{light,dark}.png`: forecast pushes by stated reason (section 7).")
    out("- `reports/figures/slip_bands_{light,dark}.png`: slip bands, finished vs open (section 3).")
    (cfg.DOCS_DIR / "measure_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("Wrote docs/measure_report.md")


if __name__ == "__main__":
    main()
