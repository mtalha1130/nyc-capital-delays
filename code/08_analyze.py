"""Phase 3, step 2 (Analyze): which factors are associated with schedule slip?

1. Spearman rank correlation between each factor and slip %.
2. Our own multiple regression, solved with the normal equations in
   code/regression.py and cross-checked against np.linalg.lstsq and statsmodels.
3. Validation: 80/20 train/test split, plus 5-fold cross-validation: mean absolute
   error (MAE) of the model vs. simply predicting the training mean.
4. Robustness: the same model on other samples and definitions.
5. Predicted slip % for every project with the needed data (used in Phase 4).
6. The dashboard's Predict calculator: the same regression with only the five inputs a
   visitor can enter, scored on the same held-out projects.

Wording rule: results say a factor is *associated with* slip, never that it causes it.

Outputs: docs/analysis_report.md; reports/figures/{spearman,coefficients}_{light,dark}.png;
MySQL table project_predictions; predicted_slip_pct in data/processed/projects.parquet;
data/processed/calculator_model.json (copied to app_data/ by 10_build_app_data.py).

Run:  python code/08_analyze.py
"""
import json
from datetime import date

import numpy as np
import pandas as pd
import statsmodels.api as sm
from matplotlib.patches import Patch
from scipy.stats import spearmanr

import charts
import config as cfg
import db
import regression as reg
from reporting import Report, p_value, pct

SEED = 310                      # fixed so the train/test split is the same every run
# Materials-price growth and supply-chain pressure move together (r = 0.96 across projects,
# variance inflation ~15), so the regression uses one combined index of the two; the
# Spearman table still shows each one separately.
EXPOSURES = ["bad_weather_share", "cost_supply_pressure", "employment_yoy",
             "dot_permits_per_yr", "dob_permits_per_yr"]
TRAITS = ["log_budget", "budget_growth_pct", "noncity_share", "log_planned_years"]
NUMERIC = EXPOSURES + TRAITS
SPEARMAN_FACTORS = ["bad_weather_share", "ppi_yoy", "gscpi_avg", "cost_supply_pressure", "employment_yoy",
                    "dot_permits_per_yr", "dob_permits_per_yr"] + TRAITS + ["ddc_managed"]
CATEGORICAL = ["type_group", "ddc_managed", "borough_group", "first_report_year", "is_open"]
REFERENCES = {"type_group": "Parks & recreation", "ddc_managed": 0, "borough_group": "Manhattan",
              "first_report_year": 2023, "is_open": False}
# features with many missing values: filled with the training mean plus a 0/1 flag
FLAGS = {"flag: no usable location (permit counts)": ["dot_permits_per_yr", "dob_permits_per_yr"],
         "flag: no legacy budget (budget growth)": ["budget_growth_pct"],
         "flag: no funding split": ["noncity_share"]}
REQUIRED = ["bad_weather_share", "ppi_yoy", "employment_yoy", "gscpi_avg", "log_budget", "log_planned_years"]
LABELS = {
    "bad_weather_share": "Bad-weather days (share of window)",
    "ppi_yoy": "Materials price growth (PPI, % per year)",
    "employment_yoy": "NYC construction job growth (% per year)",
    "gscpi_avg": "Supply chain pressure (GSCPI)",
    "cost_supply_pressure": "Price & supply-chain pressure (combined index)",
    "dot_permits_per_yr": "Utility street permits within 250 m (per year)",
    "dob_permits_per_yr": "Building permits within 250 m (per year)",
    "log_budget": "Budget (log10 $)",
    "budget_growth_pct": "Budget growth before tracking (%)",
    "noncity_share": "Non-city funding share",
    "log_planned_years": "Planned length (log10 years)",
    "ddc_managed": "Managed by DDC",
}
# The dashboard's Predict calculator: the same regression, but only with what a visitor can
# type in (type, agency, borough, budget, planned length), plus the two tracking controls.
CALC_NUMERIC = ["log_budget", "log_planned_years"]
CALC_CATEGORICAL = ["type_group", "agency_group", "borough_group", "first_report_year", "is_open"]
CALC_REFERENCES = {"type_group": "Parks & recreation", "agency_group": "DPR", "borough_group": "Manhattan",
                   "first_report_year": 2023, "is_open": False}
# The calculator holds the tracking controls at one scenario: still open, first reported in
# 2023 (the first dashboard year). Those projects were watched the longest, so their slip so
# far is the closest the data gets to a final slip.
CALC_SCENARIO = {"first_report_year": 2023, "is_open": True}
SIMILAR_K = 20                  # the "most similar past projects" rule it is compared with

report = Report()


# ------------------------------------------------------------------- data
def combined_pressure(df, ppi, gscpi, ref):
    """Average of the two measures in standard-deviation units (z-scores, scaled on the
    measured projects): one index for 'price and supply-chain pressure'."""
    z = lambda col, base: (df[col] - ref[base].mean()) / ref[base].std()
    return (z(ppi, "ppi_yoy") + z(gscpi, "gscpi_avg")) / 2


def load():
    m = pd.read_parquet(cfg.PROCESSED_DIR / "projects.parquet")
    counts = m.loc[m["slip_pct"].notna(), "managing_agency"].value_counts()
    keep = set(counts[counts >= 20].index)
    m["agency_group"] = m["managing_agency"].where(m["managing_agency"].isin(keep), "Other")
    ref = m[m["slip_pct"].notna()]
    m["cost_supply_pressure"] = combined_pressure(m, "ppi_yoy", "gscpi_avg", ref)
    m["cost_supply_pressure_actual"] = combined_pressure(m, "ppi_yoy_actual", "gscpi_avg_actual", ref)
    d = m[m["slip_pct"].notna()].copy()
    complete = d[REQUIRED].notna().all(axis=1)
    return m, d[complete].copy(), int((~complete).sum())


# ------------------------------------------------------------------ models
def fit_model(train, numeric=NUMERIC, categorical=CATEGORICAL, references=REFERENCES,
              flags=FLAGS, winsorize=True):
    """Build X from the training data and solve the normal equations."""
    y_limits = reg.winsor_limits(train["slip_pct"]) if winsorize else (-np.inf, np.inf)
    spec = reg.design_spec(train, numeric, categorical, references)
    X = reg.build_X(train, spec, flags)
    # a column that never varies (all 0, or all 1 like the intercept) can't be estimated:
    # it would make X^T X impossible to invert, so it is left out
    keep = [c for c in X.columns if c == "intercept" or X[c].std() > 0]
    X = X[keep]
    y = train["slip_pct"].clip(*y_limits).to_numpy()
    b = reg.fit(X.to_numpy(), y)
    return {"spec": spec, "flags": flags, "columns": keep, "b": b, "X": X, "y": y, "y_limits": y_limits}


def predict(model, df):
    X = reg.build_X(df, model["spec"], model["flags"])[model["columns"]]
    return X.to_numpy() @ model["b"]


def coefficient_table(model):
    X, y, b = model["X"].to_numpy(), model["y"], model["b"]
    se_classic, se_robust, t, p = reg.standard_errors(X, y, b)
    names = [LABELS.get(c, c) for c in model["columns"]]
    return pd.DataFrame({"key": model["columns"], "feature": names, "coef": b, "se_robust": se_robust,
                         "se_classic": se_classic, "t": t, "p": p})


def variance_inflation(model):
    """VIF of each numeric feature: regress it on every other column of X with the same
    normal equations; VIF = 1 / (1 - R^2). Values above 10 mean the feature is nearly a
    combination of the others, so its own coefficient is unreliable."""
    X = model["X"]
    vifs = {}
    for c in [c for c in NUMERIC if c in X.columns]:
        others = X.drop(columns=[c]).to_numpy()
        target = X[c].to_numpy()
        fitted = others @ reg.fit(others, target)
        vifs[LABELS[c]] = 1 / (1 - reg.r_squared(target, fitted))
    return pd.Series(vifs)


def cross_check(model):
    """Our normal-equation solution vs. two independent implementations."""
    X, y, b = model["X"].to_numpy(), model["y"], model["b"]
    b_lstsq = np.linalg.lstsq(X, y, rcond=None)[0]
    sm_robust = sm.OLS(y, X).fit(cov_type="HC1")
    sm_classic = sm.OLS(y, X).fit()
    _, se_robust, _, _ = reg.standard_errors(X, y, b)
    se_classic, _, _, _ = reg.standard_errors(X, y, b)
    return {"coef vs lstsq": np.abs(b - b_lstsq).max(),
            "coef vs statsmodels": np.abs(b - sm_robust.params).max(),
            "robust SE vs statsmodels HC1": np.abs(se_robust - sm_robust.bse).max(),
            "classic SE vs statsmodels": np.abs(se_classic - sm_classic.bse).max(),
            "condition number of X^T X": np.linalg.cond(X.T @ X),
            "R2 (training data)": reg.r_squared(y, X @ b),
            "R2 (statsmodels)": sm_classic.rsquared}


# ------------------------------------------------------------ validation
def split(d, share=0.8):
    order = np.random.default_rng(SEED).permutation(len(d))
    cut = int(share * len(d))
    return d.iloc[order[:cut]], d.iloc[order[cut:]]


def evaluate(train, test):
    """Fit on train, score on test. The target is capped with the TRAINING caps."""
    model = fit_model(train)
    y_test = test["slip_pct"].clip(*model["y_limits"]).to_numpy()
    pred = predict(model, test)
    mean_guess = np.full(len(test), model["y"].mean())
    return {"model MAE": reg.mae(y_test, pred), "baseline MAE (training mean)": reg.mae(y_test, mean_guess),
            "baseline MAE (training median)": reg.mae(y_test, np.full(len(test), np.median(model["y"]))),
            "test R2": reg.r_squared(y_test, pred),
            "model MAE on uncapped slip %": reg.mae(test["slip_pct"].to_numpy(), pred),
            "baseline MAE on uncapped slip %": reg.mae(test["slip_pct"].to_numpy(), mean_guess)}


def cross_validate(d, k=5):
    order = np.random.default_rng(SEED).permutation(len(d))
    results = []
    for fold in np.array_split(order, k):
        test = d.iloc[fold]
        train = d.drop(index=test.index)
        results.append(evaluate(train, test))
    return pd.DataFrame(results)


# ------------------------------------------------------------- robustness
def robustness(d):
    """Re-fit the model on other samples/definitions; collect the exposure coefficients."""
    actual = d.copy()
    for c in EXPOSURES:
        actual[c] = d[f"{c}_actual"]
    loose = d.copy()
    loose["bad_weather_share"] = d["bad_weather_share_loose"]
    agency_cats = ["agency_group", "borough_group", "first_report_year", "is_open"]
    agency_refs = {"agency_group": "DPR", "borough_group": "Manhattan", "first_report_year": 2023, "is_open": False}
    variants = [
        ("Main model (all measured projects)", d, {}),
        ("Finished projects only", d[d["status"] == "finished during tracking"], {}),
        ("Open projects only", d[d["status"] == "open: still in progress"], {}),
        ("Without projects sharing an FMS ID", d[~d["has_shared_fms"].fillna(False).astype(bool)], {}),
        ("Exposures over the actual window", actual, {}),
        ("Looser bad-weather rule", loose, {}),
        ("Slip % not capped (no winsorizing)", d, {"winsorize": False}),
        ("Agency dummies instead of type + DDC flag", d, {"categorical": agency_cats, "references": agency_refs}),
    ]
    rows = []
    for name, sample, kwargs in variants:
        model = fit_model(sample, **kwargs)
        table = coefficient_table(model).set_index("key")
        row = {"model": name, "n": f"{len(sample):,}"}
        for c in EXPOSURES:
            if c not in table.index:                     # dropped because it never varies in this sample
                row[LABELS[c].split(" (")[0]] = "-"
                continue
            coef, p = table.loc[c, "coef"], table.loc[c, "p"]
            row[LABELS[c].split(" (")[0]] = f"{coef:+.2f}{'*' if p < 0.05 else ''}"
        rows.append(row)
    return pd.DataFrame(rows).set_index("model")


# -------------------------------------------------------------- calculator
def fit_calculator(train):
    return fit_model(train, numeric=CALC_NUMERIC, categorical=CALC_CATEGORICAL, references=CALC_REFERENCES,
                     flags={})


def similar_projects_estimate(train, test, k=SIMILAR_K):
    """For comparison only: estimate each test project by the median (capped) slip of the k
    most similar training projects: same type and status, closest in log budget and log
    planned length (distances measured in standard deviations)."""
    sd = train[CALC_NUMERIC].std().to_numpy()
    y = train["slip_pct"].clip(*reg.winsor_limits(train["slip_pct"]))
    estimates = []
    for _, row in test.iterrows():
        pool = train[(train["type_group"] == row["type_group"]) & (train["is_open"] == row["is_open"])]
        if len(pool) < k:                                # a rare type: any project with the same status
            pool = train[train["is_open"] == row["is_open"]]
        here = row[CALC_NUMERIC].astype(float).to_numpy()
        distance = (((pool[CALC_NUMERIC].astype(float) - here) / sd) ** 2).sum(axis=1)
        estimates.append(y.loc[distance.nsmallest(k).index].median())
    return np.array(estimates)


def plain(v):
    """numpy numbers and flags -> plain Python values, which json can save."""
    return v.item() if hasattr(v, "item") else v


def calculator_model(d, train, test):
    """Score the calculator on the held-out projects (fit on train only), then refit it on
    every measured project for the app. Returns what the app needs, as plain JSON values."""
    held = fit_calculator(train)
    y_test = test["slip_pct"].clip(*held["y_limits"]).to_numpy()
    estimate = predict(held, test)
    errors = y_test - estimate                           # actual minus estimate
    baseline = np.full(len(test), held["y"].mean())
    is_open = test["is_open"].to_numpy(dtype=bool)
    in_scenario = is_open & (test["first_report_year"] == CALC_SCENARIO["first_report_year"]).to_numpy()
    similar = similar_projects_estimate(train, test)

    model = fit_calculator(d)
    spec = model["spec"]
    everyone = predict(model, d.assign(**CALC_SCENARIO))   # every project, scored as if in the scenario
    return {
        "spec": {"numeric": CALC_NUMERIC,
                 "limits": {c: [float(v) for v in spec["limits"][c]] for c in CALC_NUMERIC},
                 "means": {c: float(spec["means"][c]) for c in CALC_NUMERIC},
                 "sds": {c: float(spec["sds"][c]) for c in CALC_NUMERIC},
                 "levels": {c: [plain(v) for v in spec["levels"][c]] for c in CALC_CATEGORICAL},
                 "references": CALC_REFERENCES},
        "columns": model["columns"],
        "coefficients": [float(b) for b in model["b"]],
        "y_limits": [float(v) for v in model["y_limits"]],
        "scenario": CALC_SCENARIO,
        "n": len(model["y"]),
        "holdout": {"n": len(test), "mae": reg.mae(y_test, estimate), "baseline_mae": reg.mae(y_test, baseline),
                    "r2": float(reg.r_squared(y_test, estimate)),
                    "error_q25": float(np.percentile(errors, 25)), "error_q75": float(np.percentile(errors, 75)),
                    "scenario_n": int(in_scenario.sum()),
                    "scenario_mae": reg.mae(y_test[in_scenario], estimate[in_scenario]),
                    "open_n": int(is_open.sum()), "open_mae": reg.mae(y_test[is_open], estimate[is_open]),
                    "similar_k": SIMILAR_K, "similar_mae": reg.mae(y_test, similar),
                    "similar_open_mae": reg.mae(y_test[is_open], similar[is_open])},
        "scenario_estimates": sorted(round(float(v), 2) for v in everyone),   # for the app's percentile rank
    }


# ------------------------------------------------------------------ charts
def spearman_chart(sp, theme_name):
    theme = charts.THEMES[theme_name]
    rows = sp.sort_values("rho").reset_index(drop=True)
    k = len(rows)
    width, height = 920, 130 + 32 * k
    margins = (300, 150, 40, 100)
    fig, ax = charts.new_figure(theme, width, height, margins)
    lim = max(0.15, rows["rho"].abs().max() * 1.25)
    ax.set_xlim(-lim, lim)
    ax.set_ylim(k - 0.4, -0.6)
    charts.gridlines(ax, theme, "x")
    ax.axvline(0, color=theme["axis"], linewidth=1)
    scale = charts.pixel_scale(ax)
    for i, row in rows.iterrows():
        color = theme["muted"] if row["p"] >= 0.05 else (theme["positive"] if row["rho"] > 0 else theme["negative"])
        charts.hbar(ax, i, row["rho"], color, scale)
        # labels always sit right of the bar's right end (for negative bars: right of zero),
        # so they never run into the factor names on the left
        x = max(row["rho"], 0) + 8 * scale[0]
        ax.text(x, i, f"{row['rho']:+.2f}  (n = {row['n']:,})", ha="left", va="center",
                fontsize=8.5, color=theme["ink2"])
    ax.set_yticks(range(k), labels=rows["factor"])
    ax.tick_params(axis="x", labelcolor=theme["muted"])
    legend = [Patch(facecolor=theme["positive"], label="more slip (p < 0.05)"),
              Patch(facecolor=theme["negative"], label="less slip (p < 0.05)"),
              Patch(facecolor=theme["muted"], label="not significant")]
    fig.legend(handles=legend, loc="upper left", bbox_to_anchor=(12 / width, 1 - 56 / height), ncol=3,
               frameon=False, fontsize=9, labelcolor=theme["ink2"], handlelength=1.2, columnspacing=1.6)
    charts.titles(fig, theme, "Which factors move with schedule slip?",
                  "Spearman rank correlation of each factor with slip % (measured projects). "
                  "Association, not causation.", 16, width, height)
    return charts.save(fig, "spearman", theme_name)


def coefficient_chart(coefs, theme_name):
    """Dots with 95% confidence intervals for the standardized numeric features."""
    theme = charts.THEMES[theme_name]
    rows = coefs[coefs["key"].isin(NUMERIC)].sort_values("coef").reset_index(drop=True)
    rows["lo"], rows["hi"] = rows["coef"] - 1.96 * rows["se_robust"], rows["coef"] + 1.96 * rows["se_robust"]
    k = len(rows)
    width, height = 920, 130 + 32 * k
    margins = (300, 40, 56, 80)
    fig, ax = charts.new_figure(theme, width, height, margins)
    lim = max(rows["hi"].abs().max(), rows["lo"].abs().max()) * 1.15
    ax.set_xlim(-lim, lim)
    ax.set_ylim(k - 0.4, -0.6)
    charts.gridlines(ax, theme, "x")
    ax.axvline(0, color=theme["axis"], linewidth=1)
    color = theme["series"][0]
    for i, row in rows.iterrows():
        ax.plot([row["lo"], row["hi"]], [i, i], color=color, linewidth=2, solid_capstyle="round")
        ax.plot(row["coef"], i, "o", markersize=8, color=color, markeredgecolor=theme["surface"], markeredgewidth=2)
    ax.set_yticks(range(k), labels=rows["feature"])
    ax.tick_params(axis="x", labelcolor=theme["muted"])
    ax.set_xlabel("change in slip (percentage points) per one-standard-deviation increase",
                  color=theme["ink2"], fontsize=9)
    charts.titles(fig, theme, "Regression: which factors are associated with slip, holding the others fixed",
                  "Dots = coefficients from our normal-equation fit; lines = 95% confidence intervals "
                  "(robust standard errors)", 16, width, height)
    return charts.save(fig, "coefficients", theme_name)


def type_chart(coefs, theme_name):
    """Project-type and DDC coefficients: extra slip (percentage points) compared with a
    similar Parks & recreation project not managed by DDC, other factors held fixed."""
    theme = charts.THEMES[theme_name]
    rows = coefs[coefs["key"].str.startswith("type_group = ") | (coefs["key"] == "ddc_managed = 1")].copy()
    rows["feature"] = rows["key"].str.replace("type_group = ", "", regex=False).str.replace(
        "ddc_managed = 1", "Managed by DDC (any type)", regex=False)
    rows = rows.sort_values("coef").reset_index(drop=True)
    rows["lo"], rows["hi"] = rows["coef"] - 1.96 * rows["se_robust"], rows["coef"] + 1.96 * rows["se_robust"]
    k = len(rows)
    width, height = 920, 130 + 32 * k
    margins = (300, 40, 56, 80)
    fig, ax = charts.new_figure(theme, width, height, margins)
    ax.set_xlim(min(rows["lo"].min() * 1.1, -5), rows["hi"].max() * 1.1)
    ax.set_ylim(k - 0.4, -0.6)
    charts.gridlines(ax, theme, "x")
    ax.axvline(0, color=theme["axis"], linewidth=1)
    color = theme["series"][0]
    for i, row in rows.iterrows():
        ax.plot([row["lo"], row["hi"]], [i, i], color=color, linewidth=2, solid_capstyle="round")
        ax.plot(row["coef"], i, "o", markersize=8, color=color, markeredgecolor=theme["surface"], markeredgewidth=2)
    ax.set_yticks(range(k), labels=rows["feature"])
    ax.tick_params(axis="x", labelcolor=theme["muted"])
    ax.set_xlabel("extra slip (percentage points of planned length) vs. a similar Parks & recreation project",
                  color=theme["ink2"], fontsize=9)
    charts.titles(fig, theme, "Project type is the strongest signal: slip by type, other factors held fixed",
                  "Dots = coefficients from our normal-equation fit; lines = 95% confidence intervals "
                  "(robust standard errors)", 16, width, height)
    return charts.save(fig, "slip_by_type", theme_name)


# ------------------------------------------------------------------ report
def report_exposures(d, dropped):
    checks = json.loads((cfg.PROCESSED_DIR / "exposure_checks.json").read_text(encoding="utf-8"))
    report.line("## 1. Exposures and traits")
    report.line()
    report.line("Each exposure is measured over the project's **as-planned window** (design start to first reported "
                "finish), as a rate or an average, so a delay cannot inflate its own exposure. Bad-weather day = rain "
                ">= 0.5 in, snow >= 1 in, or a high <= 32 F or >= 95 F (our assumption; "
                f"{pct(checks['bad_weather_days_overall'])} of all days since 1990). Permit counts need a single-site map "
                "location; the 250 m distance is computed in MySQL with `ST_Distance_Sphere`, and a Python re-count "
                f"agreed for {checks['spot_check_agree']} of {checks['spot_check_n']} sampled projects.")
    report.line()
    rows = []
    for c in SPEARMAN_FACTORS[:-1]:
        v = d[c]
        rows.append({"factor": LABELS[c], "projects with data": f"{v.notna().sum():,} ({pct(v.notna().mean())})",
                     "median": f"{v.median():.3g}", "middle half": f"{v.quantile(0.25):.3g} to {v.quantile(0.75):.3g}"})
    report.table(pd.DataFrame(rows).set_index("factor"))
    report.line(f"Regression sample: {len(d):,} measured projects with slip % and the required exposures "
                f"({dropped} more lack a required value and are left out).")
    report.line()


def report_spearman(sp):
    report.line("## 2. Spearman rank correlations with slip %")
    report.line()
    shown = sp.sort_values("rho", ascending=False)[["factor", "n", "rho", "p"]].copy()
    shown["n"] = shown["n"].map(lambda n: f"{n:,}")
    shown["rho"] = shown["rho"].map(lambda r: f"{r:+.3f}")
    shown["p"] = shown["p"].map(p_value)
    report.table(shown.set_index("factor"))
    report.line(f"p-values are not adjusted for testing {len(sp)} factors; with a Bonferroni correction the "
                f"threshold would be {0.05 / len(sp):.4f}.")
    report.line()


def report_regression(model, coefs, check):
    report.line("## 3. Our regression: normal equations (X^T X) b = X^T y")
    report.line()
    report.line(f"Outcome: slip % (capped at the 1st and 99th percentiles: {model['y_limits'][0]:.1f}% and "
                f"{model['y_limits'][1]:.1f}%). Numeric features are standardized, so each numeric coefficient is "
                "the change in slip (percentage points) for a one-standard-deviation increase, holding the other "
                "features fixed. Reference groups: Parks & recreation, not DDC-managed, Manhattan, first reported in "
                f"2023, finished. n = {len(model['y']):,}, {len(model['b'])} coefficients.")
    report.line()
    shown = coefs[["feature", "coef", "se_robust", "se_classic", "t", "p"]].copy()
    for col in ["coef", "se_robust", "se_classic", "t"]:
        shown[col] = shown[col].map(lambda v: f"{v:+.2f}" if col in ("coef", "t") else f"{v:.2f}")
    shown["p"] = shown["p"].map(p_value)
    shown.columns = ["feature", "coefficient", "robust SE", "classic SE", "t", "p"]
    report.table(shown.set_index("feature"))
    report.line("**Cross-check** (largest absolute difference across all coefficients):")
    report.line()
    for name, value in check.items():
        shown_value = f"{value:.3g}" if "condition" not in name and "R2" not in name else (
            f"{value:,.0f}" if "condition" in name else f"{value:.3f}")
        report.line(f"- {name}: {shown_value}")
    report.line()
    vif = variance_inflation(model)
    report.line("**Collinearity check** (variance inflation factor of each numeric feature; above 10 is a problem): "
                + ", ".join(f"{name} {v:.1f}" for name, v in vif.items()) + ".")
    report.line()
    report.line("**Reading the citywide factors:** weather, prices, supply-chain pressure and construction jobs are "
                "single citywide series, so they differ between projects only through each project's timing. Their "
                "coefficients therefore can't be separated from anything else that changed over time (COVID, policy, "
                "the mix of projects started in a given year) and should be read with extra caution.")
    report.line()


def report_validation(holdout, cv):
    report.line("## 4. Validation: does the model predict better than the average?")
    report.line()
    report.line(f"80/20 split (seed {SEED}): the model is fit on 80% of projects and scored on the other 20%.")
    report.line()
    table = pd.DataFrame({"80/20 split": holdout,
                          "5-fold mean": cv.mean(), "5-fold sd": cv.std()}).rename_axis("measure")
    report.table(table.map(lambda v: f"{v:.3f}" if abs(v) < 2 else f"{v:.1f}"))
    gain = 1 - holdout["model MAE"] / holdout["baseline MAE (training mean)"]
    report.line(f"The model's mean absolute error is {pct(gain)} lower than always predicting the training mean "
                f"(80/20 split); test R2 = {holdout['test R2']:.3f}.")
    report.line()


def report_calculator(calc):
    h = calc["holdout"]
    report.line("## 8. Calculator model (the dashboard's Predict tab)")
    report.line()
    report.line("The dashboard's calculator is the same normal-equation regression with only what a visitor can "
                "enter: project type, managing agency (agencies with 20+ measured projects; the rest are \"Other\"), "
                "borough, budget and planned length. The first-report year and the open flag stay in the model so "
                "tracking time is accounted for, and the calculator holds them at one scenario: **still open, first "
                "reported in 2023**, the projects watched the longest. Its answer is slip so far, so it is a lower "
                f"bound. n = {calc['n']:,}; {len(calc['columns'])} coefficients.")
    report.line()
    report.line(f"Held-out check (same 80/20 split, {h['n']} test projects): mean absolute error {h['mae']:.1f} "
                f"points vs {h['baseline_mae']:.1f} for always predicting the training mean "
                f"({pct(1 - h['mae'] / h['baseline_mae'])} lower); test R2 = {h['r2']:.3f}. On the "
                f"{h['scenario_n']} test projects in the scenario (open, first reported in 2023) the error is "
                f"{h['scenario_mae']:.1f}. Half of the held-out errors (actual minus estimate) lie between "
                f"{h['error_q25']:+.1f} and {h['error_q75']:+.1f} points; the app shows that band as the typical range.")
    report.line()
    report.line(f"Comparison: estimating each test project by the median slip of the {h['similar_k']} most similar "
                "training projects (same type and status, closest budget and planned length) gives a held-out error "
                f"of {h['similar_mae']:.1f} ({h['similar_open_mae']:.1f} on the {h['open_n']} open test projects, vs "
                f"{h['open_mae']:.1f} for the regression). That rule is more accurate overall but ignores agency and "
                "borough. The app uses the regression, so every input counts, and lists the most similar past "
                "projects under its estimate as evidence.")
    report.line()
    terms = pd.DataFrame({"term": [LABELS.get(c, c) for c in calc["columns"]],
                          "coefficient (points)": [f"{b:+.2f}" for b in calc["coefficients"]]})
    report.table(terms.set_index("term"))


# -------------------------------------------------------------------- main
def main():
    m, d, dropped = load()
    report.line("# Phase 3 analysis (generated)")
    report.line()
    report.line(f"Generated by `code/08_analyze.py` on {date.today()}. Do not edit by hand; re-run the script. "
                "Results describe **associations** in the data, not causes.")
    report.line()
    report_exposures(d, dropped)

    sp = pd.DataFrame([{"key": c, "factor": LABELS[c], "n": len(pair), "rho": r, "p": p}
                       for c in SPEARMAN_FACTORS
                       for pair in [d[[c, "slip_pct"]].dropna()]
                       for r, p in [spearmanr(pair[c], pair["slip_pct"])]])
    report_spearman(sp)

    model = fit_model(d)
    coefs = coefficient_table(model)
    report_regression(model, coefs, cross_check(model))

    train, test = split(d)
    holdout = pd.Series(evaluate(train, test))
    report_validation(holdout, cross_validate(d))
    # saved for the Phase 5 dashboard (code/10_build_app_data.py copies them to app_data/)
    coefs.to_csv(cfg.PROCESSED_DIR / "regression_coefficients.csv", index=False)
    fit_summary = {"n": len(model["y"]), "r2_train": reg.r_squared(model["y"], model["X"].to_numpy() @ model["b"]),
                   "test_r2": holdout["test R2"], "test_mae": holdout["model MAE"],
                   "baseline_mae": holdout["baseline MAE (training mean)"]}
    (cfg.PROCESSED_DIR / "regression_summary.json").write_text(json.dumps(fit_summary, indent=2), encoding="utf-8")
    calc = calculator_model(d, train, test)
    (cfg.PROCESSED_DIR / "calculator_model.json").write_text(json.dumps(calc, indent=2), encoding="utf-8")

    report.line("## 5. Robustness: exposure coefficients across model variants")
    report.line()
    report.line("Each cell is a coefficient (percentage points of slip per one standard deviation); * = p < 0.05 "
                "with robust standard errors.")
    report.line()
    report.table(robustness(d))

    # predictions for Phase 4, from the model fit on all measured projects
    can_predict = m[REQUIRED].notna().all(axis=1)
    m["predicted_slip_pct"] = np.nan
    m.loc[can_predict, "predicted_slip_pct"] = predict(model, m[can_predict])
    preds = m.loc[can_predict, ["pid", "status", "predicted_slip_pct"]]
    preds.to_sql("project_predictions", db.get_engine(), if_exists="replace", index=False)
    m.drop(columns=["agency_group"]).to_parquet(cfg.PROCESSED_DIR / "projects.parquet", index=False)
    open_preds = preds[preds["status"].str.startswith("open")]
    report.line("## 6. Predicted slip % (for Phase 4)")
    report.line()
    report.line(f"The model fit on all {len(d):,} measured projects predicts slip % for {len(preds):,} projects; "
                f"{len(open_preds):,} of them are open (median prediction {open_preds['predicted_slip_pct'].median():.1f}%).")
    report.line()

    for theme_name in charts.THEMES:
        print("Chart:", spearman_chart(sp, theme_name).name)
        print("Chart:", coefficient_chart(coefs, theme_name).name)
        print("Chart:", type_chart(coefs, theme_name).name)
    report.line("## 7. Charts")
    report.line()
    report.line("- `reports/figures/spearman_{light,dark}.png`: Spearman correlations (section 2).")
    report.line("- `reports/figures/coefficients_{light,dark}.png`: numeric coefficients with 95% intervals (section 3).")
    report.line("- `reports/figures/slip_by_type_{light,dark}.png`: project-type and DDC coefficients (section 3).")
    report.line()
    report_calculator(calc)
    report.save(cfg.DOCS_DIR / "analysis_report.md")
    print("Wrote docs/analysis_report.md")


if __name__ == "__main__":
    main()
