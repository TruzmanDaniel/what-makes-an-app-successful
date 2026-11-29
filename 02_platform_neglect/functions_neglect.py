"""Does neglecting one platform cost you? Grouping, statistics and dashboard tables (notebook 2.7).

The same app is compared with itself across stores: its Play rating minus its App Store rating (the "gap"), by
how current each store's version is. Comparing an app with itself removes its own quality, genre and brand; what
is left is still an association, not an effect (developers may abandon the store where the app already did worse).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "02_exploratory_analysis"))
OUT = HERE / "output"

MIN_RATINGS = 10            # per store, as in the rest of the project
FRESH_DAYS = 90             # "current": updated within the last 3 months
STALE_DAYS = (180, 365)     # "neglected": not updated for more than 6 months / 1 year
MIN_CELL = 20               # fewer apps than this in a genre x group cell: shown, but flagged as unreliable
GROUPS = ["both current", "Android neglected", "iOS neglected", "both stale"]
LAG_EDGES = [-np.inf, -365, -180, -90, -30, 30, 90, 180, 365, np.inf]
LAG_LABELS = ["iOS ≥ 1 y behind", "iOS 6–12 m behind", "iOS 3–6 m behind", "iOS 1–3 m behind", "within 1 month",
              "Android 1–3 m behind", "Android 3–6 m behind", "Android 6–12 m behind", "Android ≥ 1 y behind"]
ALL = "All genres"


# ---------------------------------------------------------------- sample and groups

def rated_both(cross, min_ratings=MIN_RATINGS):
    """Apps with a reliable rating in both stores (>= min_ratings each), plus the columns used below.

    gap = Play rating - App Store rating (negative: Play rates the app lower).
    lag = Play days since update - App Store days since update (positive: the Android version is the older one).
    """
    ok = (cross["userRatingCount_us_apple"].astype(float) >= min_ratings) \
        & (cross["userRatingCount_global_google"].astype(float) >= min_ratings) \
        & cross["averageUserRating_apple"].notna() & cross["averageUserRating_google"].notna()
    d = cross[ok].copy()
    d["rating_ios"] = d["averageUserRating_apple"].astype(float)
    d["rating_android"] = d["averageUserRating_google"].astype(float)
    d["gap"] = d["rating_android"] - d["rating_ios"]
    d["days_ios"] = d["days_since_update_apple"].astype(float)
    d["days_android"] = d["days_since_update_google"].astype(float)
    d["lag"] = d["days_android"] - d["days_ios"]
    d["genre"] = d["genre_common_apple"].astype("string").fillna("Unknown")
    return d


def maintenance_group(days_ios, days_android, fresh=FRESH_DAYS, stale=STALE_DAYS[0]):
    """'both current' / 'Android neglected' / 'iOS neglected' / 'both stale', or NaN for the apps in between.

    Neglected = that store not updated for more than `stale` days while the other was updated within `fresh` days.
    """
    a, g = np.asarray(days_ios, float), np.asarray(days_android, float)
    cases = [(a <= fresh) & (g <= fresh), (a <= fresh) & (g > stale), (g <= fresh) & (a > stale), (a > stale) & (g > stale)]
    out = np.select(cases, GROUPS, default="")
    return pd.Series(out, index=getattr(days_ios, "index", None)).replace("", np.nan)


def lag_bin(lag):
    return pd.cut(lag, LAG_EDGES, labels=LAG_LABELS, right=False)


# ---------------------------------------------------------------- statistics

def bootstrap_mean_ci(values, n_boot=2000, seed=0, level=0.95):
    """Mean and percentile bootstrap interval; NaN interval with fewer than 3 values."""
    x = np.asarray(values, float)
    x = x[~np.isnan(x)]
    if len(x) < 3:
        return (x.mean() if len(x) else np.nan), np.nan, np.nan
    rng = np.random.default_rng(seed)
    means = x[rng.integers(0, len(x), (n_boot, len(x)))].mean(axis=1)
    lo, hi = np.quantile(means, [(1 - level) / 2, 1 - (1 - level) / 2])
    return x.mean(), lo, hi


def bootstrap_diff_ci(a, b, n_boot=2000, seed=0, level=0.95):
    """Mean(a) - mean(b) with a percentile bootstrap interval (independent resampling of the two groups)."""
    a, b = (np.asarray(v, float) for v in (a, b))
    a, b = a[~np.isnan(a)], b[~np.isnan(b)]
    if len(a) < 3 or len(b) < 3:
        return a.mean() - b.mean() if len(a) and len(b) else np.nan, np.nan, np.nan
    rng = np.random.default_rng(seed)
    diffs = a[rng.integers(0, len(a), (n_boot, len(a)))].mean(axis=1) - b[rng.integers(0, len(b), (n_boot, len(b)))].mean(axis=1)
    lo, hi = np.quantile(diffs, [(1 - level) / 2, 1 - (1 - level) / 2])
    return a.mean() - b.mean(), lo, hi


def group_stats(d, group_col="group", baseline="both current", n_boot=2000, seed=0):
    """One row per group: n, mean iOS / Android rating, mean gap with CI, median gap, and the change of the gap
    versus the baseline group with CI (the 'cost' of neglect)."""
    base = d.loc[d[group_col] == baseline, "gap"]
    rows = []
    for g, s in d.dropna(subset=[group_col]).groupby(group_col, observed=True, sort=False):
        mean, lo, hi = bootstrap_mean_ci(s["gap"], n_boot, seed)
        change, clo, chi = (0.0, 0.0, 0.0) if g == baseline else bootstrap_diff_ci(s["gap"], base, n_boot, seed)
        rows.append({"group": g, "n": len(s), "rating_ios": s["rating_ios"].mean(), "rating_android": s["rating_android"].mean(),
                     "gap_mean": mean, "gap_ci_low": lo, "gap_ci_high": hi, "gap_median": s["gap"].median(),
                     "change_vs_baseline": change, "change_ci_low": clo, "change_ci_high": chi,
                     "reliable": len(s) >= MIN_CELL})
    out = pd.DataFrame(rows)
    order = [g for g in GROUPS + LAG_LABELS if g in set(out["group"])]
    return out.set_index("group").loc[order].reset_index()


def tables_by_genre(d, group_col, genres, label, baseline="both current", n_boot=2000, seed=0, min_genre_apps=100):
    """group_stats for all apps and for every genre with >= min_genre_apps apps (and a usable baseline group),
    stacked with a `genre` column."""
    parts = [group_stats(d, group_col, baseline, n_boot, seed).assign(genre=ALL)]
    for genre in genres:
        s = d[d["genre"] == genre]
        if len(s) >= min_genre_apps and (s[group_col] == baseline).sum() >= MIN_CELL:
            parts.append(group_stats(s, group_col, baseline, n_boot, seed).assign(genre=genre))
    t = pd.concat(parts, ignore_index=True)
    t.insert(0, "definition", label)
    return t


def gap_regression(d, group_col="group", baseline="both current", controls=("genre", "log_age", "log_size")):
    """OLS of the gap on the maintenance group (baseline = both current) plus controls, robust (HC1) errors.

    Controls: genre (dummies), log app age (the older store) and log size (ratings on both stores, a size proxy).
    Coefficients are in stars: how much more negative the gap is than for an up-to-date app.
    """
    import statsmodels.formula.api as smf
    m = d.dropna(subset=[group_col]).copy()
    m["log_age"] = np.log1p(m[["app_age_days_apple", "app_age_days_google"]].astype(float).max(axis=1))
    m["log_size"] = np.log1p(m["userRatingCount_us_apple"].astype(float)) + np.log1p(m["userRatingCount_global_google"].astype(float))
    m["grp"] = pd.Categorical(m[group_col], categories=[baseline] + [g for g in GROUPS if g != baseline and g in set(m[group_col])])
    terms = {"genre": "C(genre)", "log_age": "log_age", "log_size": "log_size", "log_reach_ratio": "log_reach_ratio"}
    rhs = " + ".join(["C(grp)"] + [terms[c] for c in controls])
    fit = smf.ols(f"gap ~ {rhs}", data=m).fit(cov_type="HC1")
    rows = [(k.split("[T.")[1].rstrip("]"), fit.params[k], *fit.conf_int().loc[k], fit.pvalues[k])
            for k in fit.params.index if k.startswith("C(grp)")]
    t = pd.DataFrame(rows, columns=["group", "coef_stars", "ci_low", "ci_high", "p"])
    t["n"] = t["group"].map(m["grp"].value_counts())
    return t, fit


# ---------------------------------------------------------------- output

def save_table(df, name, out=None):
    """Write a table as CSV and JSON (records) for the dashboard."""
    out = Path(out or OUT)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / f"{name}.csv", index=False)
    (out / f"{name}.json").write_text(df.to_json(orient="records", indent=1, force_ascii=False), encoding="utf-8")


def save_results(values, out=None):
    out = Path(out or OUT)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(values, indent=2, default=lambda v: v.item() if hasattr(v, "item") else str(v)), encoding="utf-8")
