"""Outcomes, predictors, importance and cross-store comparison for phase 02 (notebook 2.2).

Works on the clean tables of notebook 2.1 (`functions_data.load_clean`). Every statistic takes the frame
weight (`weight_screen` for the catalogue), so numbers describe the store catalogue, not our sample.
Findings are associations, not causes.
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# ---------------------------------------------------------------- outcomes
# Success measures per store: name in the table -> short label. Rating only with >= 10 ratings (has_min_ratings).
OUTCOMES = {
    "apple": {"log_rating_count_us": "reach (log ratings, us)", "averageUserRating_us": "rating (us)"},
    "google": {"log_installs": "reach (log installs)", "log_rating_count_global": "log ratings (global)",
               "averageUserRating_us": "rating (us)"},
}
RATING_COUNT = {"apple": "userRatingCount_us", "google": "userRatingCount_global"}
MIN_RATINGS = 10

# ---------------------------------------------------------------- predictors
# kind: num = numeric, log = log(1 + x), bool = yes/no, cat = categorical (one-hot in the models).
# Only catalogue-level variables (known for every app); page-only Apple variables are in PAGE_SPEC.
# Price is left out: 97-99 % of apps are free, so it carries the same information as `is_free` (rho = -1).
SPEC = {
    "apple": {
        "genre_common": "cat", "is_free_us": "bool", "size_mb": "log",
        "n_languages": "log", "n_screenshots_iphone": "num", "n_screenshots_ipad": "num",
        "description_length": "log", "title_length": "num", "release_notes_length": "log",
        "app_age_days_us": "log", "days_since_update_us": "log", "min_os_major": "num", "n_genres": "num",
        "age_rating": "num", "isGameCenterEnabled": "bool",
    },
    "google": {
        "genre_common": "cat", "is_free_us": "bool", "has_in_app_purchases": "bool",
        "contains_ads": "bool", "has_video": "bool", "n_screenshots": "num", "description_length": "log",
        "title_length": "num", "release_notes_length": "log", "app_age_days": "log", "days_since_update": "log",
        "n_permission_groups": "num", "data_shared": "bool", "data_collected": "bool", "target_sdk": "num",
        "min_android_major": "num", "age_rating": "num", "developer_is_us": "bool", "n_more_by_developer": "num",
    },
}
# Apple page variables (only the ~1.7k random apps with a scraped page): monetisation, privacy, updates.
PAGE_SPEC = {"has_in_app_purchases": "bool", "n_iap_items": "num", "privacy_track": "num", "privacy_linked": "num",
             "updates_per_30d": "log", "has_video": "bool", "n_app_events": "num"}
# Left out on purpose: they are consequences of success shown on the page (leakage), not choices.
LEAKAGE = {
    "apple": ["n_similar_apps", "is_featured", "editors_choice", "share_1_star", "share_5_star", "rating_stratum"],
    "google": ["n_reviews_on_page", "n_similar_apps", "written_review_count_us", "share_1_star", "share_5_star",
               "in_play_chart", "chart_rank"],
}
# Shared concepts of the cross-store long table (same name and scale in both stores).
CROSS_SPEC = {"genre_common": "cat", "is_free": "bool", "age_rating": "num",
              "description_length": "log", "title_length": "num", "release_notes_length": "log",
              "app_age_days": "log", "days_since_update": "log"}

LABELS = {
    "genre_common": "genre", "price_us": "price", "price": "price", "is_free_us": "free", "is_free": "free",
    "size_mb": "size (MB)", "n_languages": "languages", "n_screenshots_iphone": "iPhone screenshots",
    "n_screenshots_ipad": "iPad screenshots", "n_screenshots": "screenshots", "description_length": "description length",
    "title_length": "title length", "release_notes_length": "release notes length", "app_age_days_us": "app age",
    "app_age_days": "app age", "days_since_update_us": "days since update", "days_since_update": "days since update",
    "min_os_major": "min iOS", "n_genres": "n genres", "age_rating": "age rating", "isGameCenterEnabled": "Game Center",
    "has_in_app_purchases": "in-app purchases", "contains_ads": "ads", "has_video": "video",
    "n_permission_groups": "permission groups", "data_shared": "shares data", "data_collected": "collects data",
    "target_sdk": "target SDK", "min_android_major": "min Android", "developer_is_us": "US developer",
    "n_more_by_developer": "developer portfolio", "n_iap_items": "n IAP items", "privacy_track": "tracking types",
    "privacy_linked": "linked data types", "updates_per_30d": "updates / 30 days", "n_app_events": "in-app events",
}


def label(c):
    """Readable name of a predictor."""
    return LABELS.get(c, c)


def with_rating_rule(df, store):
    """Average rating only where the app has at least MIN_RATINGS ratings (otherwise NaN: too noisy)."""
    out = df.copy()
    few = out[RATING_COUNT[store]].astype(float).fillna(0) < MIN_RATINGS
    out.loc[few, "averageUserRating_us"] = np.nan
    return out


# ---------------------------------------------------------------- weighted statistics
def _ok(*cols):
    m = np.ones(len(cols[0]), dtype=bool)
    for c in cols:
        m &= pd.notna(np.asarray(c, dtype=float))
    return m


def wquantile(x, w, q):
    """Weighted quantile(s) of x (missing values ignored)."""
    x, w = np.asarray(x, float), np.asarray(w, float)
    ok = _ok(x, w)
    x, w = x[ok], w[ok]
    o = np.argsort(x)
    cw = np.cumsum(w[o]) - 0.5 * w[o]
    return np.interp(np.atleast_1d(q), cw / w.sum(), x[o])


def wrank(x, w):
    """Weighted percentile rank in [0, 1] (ties share their mid rank)."""
    s = pd.DataFrame({"x": np.asarray(x, float), "w": np.asarray(w, float)})
    g = s.groupby("x")["w"].sum().sort_index()
    mid = (g.cumsum() - 0.5 * g) / g.sum()
    return s["x"].map(mid).to_numpy()


def wcorr(x, y, w):
    """Weighted Pearson correlation (rows with any missing value are dropped)."""
    x, y, w = (np.asarray(v, float) for v in (x, y, w))
    ok = _ok(x, y, w)
    if ok.sum() < 3:
        return np.nan
    x, y, w = x[ok], y[ok], w[ok]
    mx, my = np.average(x, weights=w), np.average(y, weights=w)
    cov = np.average((x - mx) * (y - my), weights=w)
    sd = np.sqrt(np.average((x - mx) ** 2, weights=w) * np.average((y - my) ** 2, weights=w))
    return cov / sd if sd > 0 else np.nan


def wspearman(x, y, w):
    """Weighted Spearman: weighted Pearson of the weighted ranks."""
    x, y, w = (np.asarray(v, float) for v in (x, y, w))
    ok = _ok(x, y, w)
    if ok.sum() < 3:
        return np.nan
    return wcorr(wrank(x[ok], w[ok]), wrank(y[ok], w[ok]), w[ok])


def wcorr_matrix(df, cols, w, method="spearman"):
    """Matrix of weighted correlations between the columns (pairwise complete)."""
    f = wspearman if method == "spearman" else wcorr
    m = pd.DataFrame(np.eye(len(cols)), index=cols, columns=cols)
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            m.loc[a, b] = m.loc[b, a] = f(df[a], df[b], w)
    return m


def wr2(y, pred, w):
    """Weighted R squared."""
    y, pred, w = (np.asarray(v, float) for v in (y, pred, w))
    my = np.average(y, weights=w)
    return 1 - np.sum(w * (y - pred) ** 2) / np.sum(w * (y - my) ** 2)


# ---------------------------------------------------------------- 7. outcomes
def outcome_summary(df, store, w):
    """Weighted distribution of each outcome in the frame: coverage, median, p10 / p90."""
    rows = []
    for c, lab in OUTCOMES[store].items():
        x = df[c].astype(float)
        ok = x.notna()
        q = wquantile(x[ok], w[ok], [0.1, 0.5, 0.9])
        rows.append({"outcome": c, "meaning": lab, "n": int(ok.sum()),
                     "coverage_%": round(100 * w[ok].sum() / w.sum(), 1),
                     "p10": round(q[0], 2), "median": round(q[1], 2), "p90": round(q[2], 2)})
    return pd.DataFrame(rows).set_index("outcome")


def reliability_curve(df, store, w, bins=(10, 20, 50, 100, 1000, 10000, np.inf)):
    """Weighted spread of the average rating by number of ratings: few ratings -> noisy, extreme averages."""
    n = df[RATING_COUNT[store]].astype(float)
    r = df["averageUserRating_us"].astype(float)
    edges = (1,) + tuple(bins)
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (n >= lo) & (n < hi) & r.notna()
        if m.sum() < 5:
            continue
        q = wquantile(r[m], w[m], [0.1, 0.5, 0.9])
        rows.append({"ratings": f"{int(lo)}-{int(hi) - 1}" if np.isfinite(hi) else f"{int(lo)}+", "n_apps": int(m.sum()),
                     "p10": round(q[0], 2), "median": round(q[1], 2), "p90": round(q[2], 2),
                     "share_5.0_%": round(100 * np.average(r[m].ge(4.95), weights=w[m]), 1)})
    return pd.DataFrame(rows).set_index("ratings")


def top_share(df, col, w, top=0.01):
    """Share of the total of `col` held by the top `top` fraction of apps (weighted): how concentrated success is."""
    x = df[col].astype(float).fillna(0).to_numpy()
    ww = np.asarray(w, float)
    o = np.argsort(-x)
    cw = np.cumsum(ww[o]) / ww.sum()
    return np.sum((x[o] * ww[o])[cw <= top]) / np.sum(x * ww)


def reach_per_year(df, count_col, age_col, min_years=0.25):
    """log(1 + count / years since release): reach without the head start of older apps (robustness check)."""
    years = (df[age_col].astype(float) / 365.25).clip(lower=min_years)
    return np.log1p(df[count_col].astype(float) / years)


# ---------------------------------------------------------------- 8. predictors
def features(df, spec, dummies=True):
    """Model matrix from a predictor spec: log1p for `log`, 0/1 for `bool`, one-hot (or codes) for `cat`.

    Missing numeric values stay NaN (the boosting handles them; the linear models fill them, see `fill_missing`).
    """
    out = {}
    for c, kind in spec.items():
        s = df[c]
        if kind == "cat":
            if dummies:
                d = pd.get_dummies(s.astype("string"), prefix=c, prefix_sep="=", dtype=float)
                out.update({k: d[k] for k in d})
            else:
                out[c] = s.astype("category").cat.codes.astype(float).replace(-1, np.nan)
        elif kind == "bool":
            out[c] = s.astype("boolean").astype("Float64").astype(float)
        elif kind == "log":
            out[c] = np.log1p(s.astype(float).clip(lower=0))
        else:
            out[c] = s.astype(float)
    return pd.DataFrame(out, index=df.index)


def group_of(col):
    """Predictor a model column belongs to (`genre_common=Games` -> `genre_common`)."""
    return col.split("=")[0]


def association_table(df, y, spec, w):
    """One predictor at a time vs the outcome: weighted Spearman, and for yes/no the outcome gap (yes - no).

    For the genre, `eta` = sqrt of the share of the outcome variance explained by the genre means (0-1, no sign).
    """
    yv = df[y].astype(float)
    rows = []
    for c, kind in spec.items():
        ok = yv.notna() & df[c].notna()
        if ok.sum() < 30:
            continue
        r = {"predictor": label(c), "column": c, "kind": kind, "n": int(ok.sum())}
        if kind == "cat":
            d = pd.DataFrame({"g": df.loc[ok, c], "y": yv[ok], "w": w[ok]})
            mu = np.average(d["y"], weights=d["w"])
            gm = d.groupby("g").apply(lambda t: np.average(t["y"], weights=t["w"]), include_groups=False)
            between = np.sum(d.groupby("g")["w"].sum() * (gm - mu) ** 2)
            total = np.sum(d["w"] * (d["y"] - mu) ** 2)
            r["strength"] = np.sqrt(between / total)
            big = gm[d.groupby("g").size() >= 30]                       # best / worst among genres with >= 30 apps
            r["direction"] = f"best: {big.idxmax()} · worst: {big.idxmin()}"
        else:
            x = features(df.loc[ok, [c]], {c: kind})[c]
            rho = wspearman(x, yv[ok], w[ok])
            r["strength"] = abs(rho)
            r["rho"] = rho
            if kind == "bool":
                yes = x.eq(1)
                r["gap_yes_minus_no"] = (np.average(yv[ok][yes], weights=w[ok][yes])
                                         - np.average(yv[ok][~yes], weights=w[ok][~yes])) if yes.any() and (~yes).any() else np.nan
                r["share_yes_%"] = 100 * np.average(yes, weights=w[ok])
            r["direction"] = "+" if rho > 0 else "-"
        rows.append(r)
    t = pd.DataFrame(rows).set_index("predictor").sort_values("strength", ascending=False)
    cols = ["column", "kind", "n", "strength", "rho", "direction", "gap_yes_minus_no", "share_yes_%"]
    return t[[c for c in cols if c in t]].round(3)


def redundant_pairs(df, spec, w, threshold=0.6):
    """Pairs of non-categorical predictors with |weighted Spearman| above the threshold."""
    cols = [c for c, k in spec.items() if k != "cat"]
    X = features(df[cols], {c: spec[c] for c in cols})
    m = wcorr_matrix(X, cols, w)
    rows = [{"a": label(a), "b": label(b), "rho": round(m.loc[a, b], 2)}
            for i, a in enumerate(cols) for b in cols[i + 1:] if abs(m.loc[a, b]) >= threshold]
    return pd.DataFrame(rows).sort_values("rho", key=abs, ascending=False) if rows else pd.DataFrame(columns=["a", "b", "rho"])


def smd_table(winners, catalogue, spec, w_cat):
    """Standardised mean difference winners vs catalogue (weighted catalogue): |SMD| > 0.2 is a visible gap."""
    rows = []
    for c, kind in spec.items():
        if kind == "cat":
            continue
        xw = features(winners[[c]], {c: kind})[c].dropna()
        xc = features(catalogue[[c]], {c: kind})[c]
        ok = xc.notna()
        if len(xw) < 30 or ok.sum() < 30:
            continue
        mc = np.average(xc[ok], weights=w_cat[ok])
        vc = np.average((xc[ok] - mc) ** 2, weights=w_cat[ok])
        sd = np.sqrt((vc + xw.var()) / 2)
        rows.append({"predictor": label(c), "catalogue": mc, "winners": xw.mean(),
                     "smd": (xw.mean() - mc) / sd if sd > 0 else np.nan})
    t = pd.DataFrame(rows).set_index("predictor")
    return t.reindex(t["smd"].abs().sort_values(ascending=False).index).round(3)


def genre_table(winners, catalogue, w_cat, col="genre_common", top=12):
    """Genre shares: weighted catalogue vs winners, and the over-representation ratio."""
    c = catalogue.groupby(col).apply(lambda t: w_cat[t.index].sum(), include_groups=False) / w_cat.sum()
    wv = winners[col].value_counts(normalize=True)
    t = pd.DataFrame({"catalogue_%": 100 * c, "winners_%": 100 * wv}).fillna(0)
    t["ratio"] = t["winners_%"] / t["catalogue_%"].replace(0, np.nan)
    return t.sort_values("catalogue_%", ascending=False).head(top).round(2)


def genre_means(df, y, w, col="genre_common", min_n=50):
    """Weighted mean of the outcome per genre (genres with at least `min_n` apps), highest first."""
    d = df[df[y].notna()]
    g = d.groupby(col).apply(lambda t: pd.Series({"mean": np.average(t[y].astype(float), weights=w[t.index]),
                                                  "n": len(t)}), include_groups=False)
    return g[g["n"] >= min_n].sort_values("mean", ascending=False)


# ---------------------------------------------------------------- 9. importance
def fill_missing(X):
    """Linear models: numeric NaN -> weighted-free median plus a `<col>_missing` flag when anything was missing."""
    X = X.copy()
    for c in list(X):
        if X[c].isna().any():
            X[f"{c}_missing"] = X[c].isna().astype(float)
            X[c] = X[c].fillna(X[c].median())
    return X


def wls_table(df, y, spec, w, ref_genre=None):
    """Weighted least squares of the outcome on the standardised predictors (+ genre dummies), robust SE (HC1).

    Coefficients of numeric / yes-no predictors are in outcome units per 1 SD of the predictor, so they are
    comparable with each other. Returns (table without the genre dummies, fitted model).
    """
    import statsmodels.api as sm
    d = df[df[y].notna()]
    X = fill_missing(features(d, spec))
    genre = [c for c in X if c.startswith("genre_common=")]
    if genre:
        ref = f"genre_common={ref_genre}" if ref_genre else X[genre].sum().idxmax()
        X = X.drop(columns=ref)
    std_cols = [c for c in X if not c.startswith("genre_common=") and not c.endswith("_missing")]
    ww = w[d.index].to_numpy()
    for c in std_cols:
        m = np.average(X[c], weights=ww)
        s = np.sqrt(np.average((X[c] - m) ** 2, weights=ww))
        X[c] = (X[c] - m) / s if s > 0 else 0.0
    X = X.loc[:, X.std() > 0]
    fit = sm.WLS(d[y].astype(float), sm.add_constant(X), weights=ww).fit(cov_type="HC1")
    t = pd.DataFrame({"coef_per_sd": fit.params, "ci_low": fit.conf_int()[0], "ci_high": fit.conf_int()[1],
                      "p": fit.pvalues}).drop(index="const")
    t = t[[c in std_cols for c in t.index]]
    t.index = [label(c) for c in t.index]
    t["significant"] = t["p"] < 0.01
    return t.reindex(t["coef_per_sd"].abs().sort_values(ascending=False).index).round(3), fit


def boosting_importance(df, y, spec, w, folds=5, seed=0, shap_rows=3000):
    """Gradient boosting (weighted) with K-fold CV: out-of-fold R², grouped permutation importance and mean |SHAP|.

    - Permutation: drop in weighted R² on the held-out fold when a predictor (all its genre dummies together)
      is shuffled. Measures how much the model *needs* it.
    - SHAP: average size of each predictor's contribution to the prediction (genre dummies summed).
    """
    import shap
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.model_selection import KFold
    d = df[df[y].notna()]
    X = features(d, spec)
    yy, ww = d[y].astype(float).to_numpy(), w[d.index].to_numpy()
    groups = {}
    for c in X:
        groups.setdefault(group_of(c), []).append(c)
    rng = np.random.default_rng(seed)
    oof = np.zeros(len(d))
    perm = {g: [] for g in groups}
    model = None
    for tr, te in KFold(folds, shuffle=True, random_state=seed).split(X):
        model = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                                              min_samples_leaf=40, l2_regularization=1.0, random_state=seed)
        model.fit(X.iloc[tr], yy[tr], sample_weight=ww[tr])
        Xte = X.iloc[te]
        pred = model.predict(Xte)
        oof[te] = pred
        base = wr2(yy[te], pred, ww[te])
        for g, cols in groups.items():
            Xp = Xte.copy()
            Xp[cols] = Xte[cols].to_numpy()[rng.permutation(len(Xte))]
            perm[g].append(base - wr2(yy[te], model.predict(Xp), ww[te]))
    idx = rng.choice(len(X), size=min(shap_rows, len(X)), replace=False)
    sv = shap.TreeExplainer(model).shap_values(X.iloc[idx])
    sv = pd.DataFrame(np.abs(sv), columns=X.columns)
    shap_g = {g: sv[cols].sum(axis=1).mean() for g, cols in groups.items()}
    t = pd.DataFrame({"permutation_dR2": {g: np.mean(v) for g, v in perm.items()}, "mean_abs_shap": shap_g})
    t.index = [label(g) for g in t.index]
    t = t.sort_values("permutation_dR2", ascending=False)
    return t.round(4), {"cv_r2": wr2(yy, oof, ww), "n": len(d), "model": model, "X": X}


def consensus(tables):
    """Average rank of each predictor across importance measures ({name: Series of scores, higher = stronger})."""
    ranks = pd.DataFrame({k: v.abs().rank(ascending=False) for k, v in tables.items()})
    ranks["mean_rank"] = ranks.mean(axis=1)
    return ranks.sort_values("mean_rank")


def shap_direction(info, predictors, n=3000, seed=0):
    """Sign of each predictor's effect in the boosting: correlation between its value and its SHAP value."""
    import shap
    X = info["X"]
    idx = np.random.default_rng(seed).choice(len(X), size=min(n, len(X)), replace=False)
    Xs = X.iloc[idx]
    sv = pd.DataFrame(shap.TreeExplainer(info["model"]).shap_values(Xs), columns=X.columns, index=Xs.index)
    out = {}
    for c in predictors:
        if c in X and Xs[c].nunique() > 1:
            ok = Xs[c].notna()
            out[label(c)] = np.corrcoef(Xs.loc[ok, c], sv.loc[ok, c])[0, 1]
    return pd.Series(out, name="shap_sign_corr").round(2)


# ---------------------------------------------------------------- 10. cross-store
def interaction_table(long, y, spec, w):
    """Pooled WLS on the long table: outcome ~ predictors + store + predictors × store (google vs apple).

    `apple` = slope on the App Store; `google_minus_apple` = how much the slope changes on Play, with its p-value.
    Predictors standardised on the pooled data; genre dummies enter as controls (not interacted).
    """
    import statsmodels.api as sm
    d = long[long[y].notna()]
    X = fill_missing(features(d, spec))
    genre = [c for c in X if c.startswith("genre_common=")]
    if genre:
        X = X.drop(columns=X[genre].sum().idxmax())
    ww = w[d.index].to_numpy()
    main = [c for c in X if not c.startswith("genre_common=") and not c.endswith("_missing")]
    for c in main:
        m = np.average(X[c], weights=ww)
        s = np.sqrt(np.average((X[c] - m) ** 2, weights=ww))
        X[c] = (X[c] - m) / s if s > 0 else 0.0
    g = d["store"].eq("google").astype(float).to_numpy()
    X["store_google"] = g
    for c in main:
        X[f"{c}:google"] = X[c] * g
    X = X.loc[:, X.std() > 0]
    fit = sm.WLS(d[y].astype(float), sm.add_constant(X), weights=ww).fit(cov_type="cluster",
                                                                           cov_kwds={"groups": d["trackId"]})
    rows = []
    for c in main:
        if c in fit.params and f"{c}:google" in fit.params:
            rows.append({"predictor": label(c), "apple": fit.params[c],
                         "google": fit.params[c] + fit.params[f"{c}:google"],
                         "google_minus_apple": fit.params[f"{c}:google"], "p_difference": fit.pvalues[f"{c}:google"]})
    t = pd.DataFrame(rows).set_index("predictor")
    t["same_sign"] = np.sign(t["apple"]) == np.sign(t["google"])
    t["differs"] = t["p_difference"] < 0.01
    return t.reindex(t["apple"].abs().sort_values(ascending=False).index).round(3), fit


# ---------------------------------------------------------------- charts
STORE_COLOR = {"apple": "#0a84ff", "google": "#34a853"}


def barh(series, ax, color, title="", xlabel="", ci=None):
    """Horizontal bars, largest on top; optional (low, high) DataFrame for error bars."""
    s = series[::-1]
    err = None
    if ci is not None:
        ci = ci.loc[s.index]
        err = np.vstack([s - ci.iloc[:, 0], ci.iloc[:, 1] - s])
    ax.barh(range(len(s)), s.values, color=color, xerr=err, ecolor="#555", capsize=2)
    ax.set_yticks(range(len(s)), s.index)
    ax.axvline(0, color="#999", lw=0.8)
    ax.set_title(title, loc="left", fontsize=11)
    ax.set_xlabel(xlabel)
    ax.spines[["top", "right"]].set_visible(False)


def binned_means(df, x, y, w, bins=10, log=False):
    """Weighted mean of y by weighted-quantile bins of x (for the 'shape' of an association)."""
    xv = df[x].astype(float)
    xv = np.log1p(xv.clip(lower=0)) if log else xv
    ok = xv.notna() & df[y].notna()
    edges = np.unique(wquantile(xv[ok], w[ok], np.linspace(0, 1, bins + 1)))
    b = pd.cut(xv[ok], edges, include_lowest=True, duplicates="drop")
    t = pd.DataFrame({"b": b, "x": xv[ok], "y": df.loc[ok, y].astype(float), "w": w[ok]})
    return t.groupby("b", observed=True).apply(
        lambda s: pd.Series({"x": np.average(s["x"], weights=s["w"]), "y": np.average(s["y"], weights=s["w"]),
                             "n": len(s)}), include_groups=False)
