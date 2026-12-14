"""Multiple linear regression built from the normal equations, as in class.

    (X^T X) b = X^T y      ->      b = np.linalg.solve(X^T X, X^T y)

X has a column of ones (the intercept) plus one column per feature:
  - numeric features are standardized with the TRAINING data's mean and standard
    deviation, so a coefficient reads "change in slip (percentage points) for a
    one-standard-deviation increase in this feature, holding the others fixed";
  - categories enter as 0/1 dummy columns with one reference level left out
    (if every level got a column, the dummies would add up to the intercept column
    and X^T X could not be inverted - the "dummy variable trap");
  - features with many missing values are filled with the training mean (0 after
    standardizing) and get a 0/1 "missing" flag column, so no project is dropped.
"""
import numpy as np
import pandas as pd
from scipy import stats


def winsor_limits(values, lower=0.01, upper=0.99):
    """1st and 99th percentiles: values beyond them are capped so a handful of extreme
    projects can't dominate the fit."""
    return values.quantile(lower), values.quantile(upper)


def design_spec(train, numeric, categorical, references):
    """Everything the design matrix needs, learned from the training data only."""
    capped = pd.DataFrame({c: train[c].clip(*winsor_limits(train[c])) for c in numeric})
    return {
        "numeric": numeric,
        "limits": {c: winsor_limits(train[c]) for c in numeric},
        "means": capped.mean(),
        "sds": capped.std(),
        "levels": {c: sorted(train[c].dropna().unique()) for c in categorical},
        "references": references,
    }


def build_X(df, spec, flags):
    """Design matrix: intercept, standardized numeric columns, missing flags, dummies.
    flags = {flag name: [columns]} -> 1 when any of those columns is missing."""
    cols = {"intercept": np.ones(len(df))}
    for c in spec["numeric"]:
        z = (df[c].clip(*spec["limits"][c]) - spec["means"][c]) / spec["sds"][c]
        cols[c] = z.fillna(0.0).to_numpy()           # missing -> training mean
    for name, sources in flags.items():
        cols[name] = df[sources].isna().any(axis=1).astype(float).to_numpy()
    for c, levels in spec["levels"].items():
        for level in levels:
            if level != spec["references"][c]:
                cols[f"{c} = {level}"] = (df[c] == level).astype(float).to_numpy()
    return pd.DataFrame(cols, index=df.index)


def fit(X, y):
    """Coefficients from the normal equations (X^T X) b = X^T y."""
    XtX = X.T @ X
    Xty = X.T @ y
    return np.linalg.solve(XtX, Xty)


def standard_errors(X, y, b):
    """Classic and heteroskedasticity-robust (HC1) standard errors, t and p values.

    Classic:  Var(b) = sigma^2 (X^T X)^-1, with sigma^2 = residual sum of squares / (n - p)
    Robust:   Var(b) = (X^T X)^-1 [sum e_i^2 x_i x_i^T] (X^T X)^-1 * n / (n - p)
    The robust version doesn't assume every project's errors have the same spread,
    which is unlikely for slip %. t and p values use the robust errors.
    """
    n, p = X.shape
    resid = y - X @ b
    xtx_inv = np.linalg.inv(X.T @ X)
    sigma2 = resid @ resid / (n - p)
    se_classic = np.sqrt(np.diag(sigma2 * xtx_inv))
    meat = X.T @ (X * (resid ** 2)[:, None])
    se_robust = np.sqrt(np.diag(xtx_inv @ meat @ xtx_inv * n / (n - p)))
    t = b / se_robust
    p_values = 2 * stats.t.sf(np.abs(t), df=n - p)
    return se_classic, se_robust, t, p_values


def r_squared(y, y_hat):
    return 1 - np.sum((y - y_hat) ** 2) / np.sum((y - np.mean(y)) ** 2)


def mae(y, y_hat):
    return float(np.mean(np.abs(y - y_hat)))
