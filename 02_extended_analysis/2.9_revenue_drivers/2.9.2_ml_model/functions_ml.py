"""Helpers for 2.9.2: a model that tells "only earn" apps (group A) from "only download" apps (group C).

Two clients, three feature sets:
  dev_no_money   developer, listing only        -> does the store page say anything apart from how you charge?
  dev_money      developer, listing + charging  -> what a developer can decide before launch
  investor       dev_money + size and upkeep    -> what a buyer sees of an app already on the store

Group B (earn and download) is left out of training: A vs C is the clean contrast. Results are associations
learnt from one day of US charts, not effects.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

HERE = Path(__file__).resolve().parent
REV = HERE.parent
OUT = HERE / "output"
sys.path.insert(0, str(REV))
import functions_revenue as fr  # noqa: E402  (also puts 02_exploratory_analysis on the path)

# variable: (plain name, skewed -> log1p)
LISTING = {
    "title_length": ("title characters", False),
    "description_length": ("description characters", True),
    "n_screenshots_iphone": ("iPhone screenshots", False),
    "n_screenshots_ipad": ("iPad screenshots", False),
    "n_languages": ("languages", True),
    "size_mb": ("size (MB)", True),
    "age_rating": ("age rating (4+ ... 17+)", False),
    "min_os_major": ("minimum iOS version", False),
    "n_genres": ("number of store genres", False),
    "isGameCenterEnabled": ("Game Center", False),
}
MONEY = {
    "price_us": ("download price (USD)", True),
    "has_iap_google": ("in-app purchases", False),
    "has_ads_google": ("ads", False),
    "iap_min_google": ("cheapest purchase (USD)", True),
    "iap_max_google": ("most expensive purchase (USD)", True),
}
# "also on Google Play" is left out: it is exactly "the Play variables are missing", which the models already see.
AFTER = {
    "userRatingCount_us": ("US ratings", True),
    "averageUserRating_us": ("average stars", False),
    "app_age_years": ("years on the store", False),
    "days_since_update_us": ("days since last update", True),
}
CATEGORICAL = {"genre": ("genre", False)}

FEATURE_SETS = {
    "genre_only": CATEGORICAL,
    "dev_no_money": {**CATEGORICAL, **LISTING},
    "dev_money": {**CATEGORICAL, **LISTING, **MONEY},
    "investor": {**CATEGORICAL, **LISTING, **MONEY, **AFTER},
}
NAMES = {k: v[0] for k, v in {**CATEGORICAL, **LISTING, **MONEY, **AFTER}.items()}


def load_ml_data():
    """A and C apps with every candidate variable. y = 1 for A (only earn), 0 for C (only download)."""
    import functions_data as fd
    apps = pd.read_csv(REV / "2.9.1_dashboard" / "dashboard_apps.csv")
    apple = fd.load_clean("apple")[["trackId", "n_screenshots_ipad", "age_rating", "min_os_major", "n_genres",
                                    "isGameCenterEnabled", "averageUserRating_us"]]
    df = apps[apps["group"].isin(["A", "C"])].merge(apple, on="trackId", how="left")
    for c in ["has_iap_google", "has_ads_google", "isGameCenterEnabled"]:
        df[c] = df[c].astype(float)               # True/False/NaN -> 1/0/NaN
    df["y"] = df["group"].eq("A").astype(int)
    return df.reset_index(drop=True)


def _num_cols(fs):
    return [c for c in fs if c not in CATEGORICAL]


def logistic(fs):
    """Logistic regression: log for skewed numbers, median fill + 'was missing' flag, scaled; genre one-hot."""
    num = _num_cols(fs)
    logc = [c for c in num if fs[c][1]]
    plain = [c for c in num if not fs[c][1]]
    def numeric(log=False):
        steps = [FunctionTransformer(np.log1p, feature_names_out="one-to-one")] if log else []
        return make_pipeline(*steps, SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
    parts = []
    if logc:
        parts.append(("log", numeric(log=True), logc))
    if plain:
        parts.append(("num", numeric(), plain))
    parts.append(("genre", OneHotEncoder(handle_unknown="ignore", drop="first"), ["genre"]))
    pre = ColumnTransformer(parts, verbose_feature_names_out=True)
    return Pipeline([("pre", pre), ("clf", LogisticRegression(C=1.0, max_iter=2000))])


def boosting(fs, seed=0):
    """Gradient boosting: handles missing values itself; genre as a native categorical variable."""
    num = _num_cols(fs)
    pre = ColumnTransformer([("num", "passthrough", num),
                             ("genre", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["genre"])])
    return Pipeline([("pre", pre),
                     ("clf", HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
                                                            min_samples_leaf=20, l2_regularization=1.0,
                                                            random_state=seed))])


def cv_scores(make_model, df, fs, n_splits=5, seed=0):
    """5-fold CV grouped by developer (one studio's apps never sit in both train and test).

    Returns the AUC of each fold and the out-of-fold probability of every app.
    """
    X, y, groups = df[list(fs)], df["y"].to_numpy(), df["artistId"].to_numpy()
    cv = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    oof = np.full(len(df), np.nan)
    aucs = []
    for tr, te in cv.split(X, y, groups):
        m = make_model(fs).fit(X.iloc[tr], y[tr])
        p = m.predict_proba(X.iloc[te])[:, 1]
        oof[te] = p
        aucs.append(roc_auc_score(y[te], p))
    return np.array(aucs), oof


def compare(df, sets=FEATURE_SETS, models=None):
    """AUC (mean and spread across folds) for every feature set x model."""
    models = models or {"logistic": logistic, "boosting": boosting}
    rows, oofs = [], {}
    for s, fs in sets.items():
        for mname, mk in models.items():
            aucs, oof = cv_scores(mk, df, fs)
            rows.append({"features": s, "model": mname, "auc": aucs.mean(), "auc_sd": aucs.std(), "n_vars": len(fs)})
            oofs[(s, mname)] = oof
    return pd.DataFrame(rows), oofs


def auc_by_genre(df, oof):
    """How well the out-of-fold scores separate A from C inside each genre."""
    rows = []
    for g, d in df.assign(p=oof).groupby("genre"):
        rows.append({"genre": g, "auc": roc_auc_score(d["y"], d["p"]), "n_A": int(d["y"].sum()),
                     "n_C": int((1 - d["y"]).sum())})
    return pd.DataFrame(rows).sort_values("auc", ascending=False)


def perm_importance(make_model, df, fs, n_repeats=10, seed=0):
    """Drop in AUC when one variable is shuffled, measured on held-out folds and averaged."""
    X, y, groups = df[list(fs)], df["y"].to_numpy(), df["artistId"].to_numpy()
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed)
    drops = []
    for tr, te in cv.split(X, y, groups):
        m = make_model(fs).fit(X.iloc[tr], y[tr])
        r = permutation_importance(m, X.iloc[te], y[te], scoring="roc_auc", n_repeats=n_repeats, random_state=seed)
        drops.append(r.importances_mean)
    d = np.array(drops)
    return (pd.DataFrame({"variable": list(fs), "name": [NAMES[c] for c in fs],
                          "auc_drop": d.mean(0), "auc_drop_sd": d.std(0)})
            .sort_values("auc_drop", ascending=False).reset_index(drop=True))


def logistic_effects(df, fs):
    """Fit on all A+C apps and turn each coefficient into 'odds of being an earner x N per 1 SD'."""
    m = logistic(fs).fit(df[list(fs)], df["y"])
    names = m.named_steps["pre"].get_feature_names_out()
    coef = m.named_steps["clf"].coef_[0]
    out = pd.DataFrame({"term": names, "coef": coef, "odds_x": np.exp(coef)})
    return out.reindex(out["coef"].abs().sort_values(ascending=False).index).reset_index(drop=True)


# ---------------------------------------------------------------- plain effects (logistic, real units)

def _plain_matrix(df, fs):
    """Real-unit design matrix: log2 for skewed variables (so a coefficient is 'per doubling'), median fill plus a
    'was missing' column, genre dummies as controls."""
    X = pd.DataFrame(index=df.index)
    for c in _num_cols(fs):
        v = df[c].astype(float)
        if fs[c][1]:
            v = np.log2(1 + v)
        if v.isna().any():
            X[c + "__missing"] = v.isna().astype(float)
        X[c] = v.fillna(v.median())
    X = X.loc[:, X.std() > 0]
    return X.join(pd.get_dummies(df["genre"], prefix="genre", drop_first=True, dtype=float))


def plain_effects(df, fs, n_boot=200, seed=0, min_support=30):
    """Logistic fit in real units: odds of being an earner x N per 'yes', per doubling or per +1.

    Almost no penalty, so each number reads directly; genre is a control (not shown). The 90 % range comes from
    resampling developers (bootstrap), so a studio with many apps does not count as many independent cases.
    """
    X, y = _plain_matrix(df, fs), df["y"].to_numpy()
    fit = lambda Xs, ys: LogisticRegression(C=1e4, max_iter=50000).fit(Xs, ys).coef_[0]
    coef = pd.Series(fit(X, y), index=X.columns)
    rng = np.random.default_rng(seed)
    by_dev = df.groupby("artistId").indices
    devs = list(by_dev)
    boots = []
    for _ in range(n_boot):
        idx = np.concatenate([by_dev[d] for d in rng.choice(devs, len(devs), replace=True)])
        boots.append(fit(X.iloc[idx], y[idx]))
    b = pd.DataFrame(boots, columns=X.columns)
    # An app with in-app purchases also has purchase prices, so "has IAP" must move together with "the prices are
    # known": its effect is the sum of the three columns (at the typical price), not the IAP column alone.
    iap_terms = [t for t in ["iap_min_google__missing", "iap_max_google__missing"] if t in X]
    if "has_iap_google" in X:
        coef["has_iap_google"] -= sum(coef[t] for t in iap_terms)
        b["has_iap_google"] -= b[iap_terms].sum(axis=1) if iap_terms else 0
    rows = []
    for c in _num_cols(fs):
        if c not in X or (df[c].fillna(0) != 0).sum() < min_support:
            continue                          # e.g. paid download: 7 apps, all in A -> no stable number
        binary = set(df[c].dropna().unique()) <= {0, 1}
        unit = "per yes" if binary else ("per doubling" if fs[c][1] else "per +1")
        rows.append({"variable": c, "name": NAMES[c], "unit": unit, "odds_x": np.exp(coef[c]),
                     "low": np.exp(b[c].quantile(0.05)), "high": np.exp(b[c].quantile(0.95))})
    out = pd.DataFrame(rows)
    out["clear"] = (out["low"] > 1) | (out["high"] < 1)
    return out.sort_values("odds_x", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------- export for the dashboard (pure Python scoring)

def export_logistic(df, fs):
    """Fit the scaled logistic on all A+C apps and return a JSON-ready spec that `score` uses without sklearn."""
    m = logistic(fs).fit(df[list(fs)], df["y"])
    pre, clf = m.named_steps["pre"], m.named_steps["clf"]
    coef = dict(zip(pre.get_feature_names_out(), clf.coef_[0]))
    spec = {"intercept": float(clf.intercept_[0]), "num": [], "genre": {}}
    for name, pipe, cols in pre.transformers_:
        if name in ("log", "num"):
            imp, sc = pipe.named_steps["simpleimputer"], pipe.named_steps["standardscaler"]
            ind = list(imp.indicator_.features_) if imp.indicator_ is not None else []
            for i, c in enumerate(cols):
                j = len(cols) + ind.index(i) if i in ind else None
                spec["num"].append({
                    "var": c, "name": NAMES[c], "log": name == "log", "fill": float(imp.statistics_[i]),
                    "mean": float(sc.mean_[i]), "scale": float(sc.scale_[i]), "coef": float(coef[f"{name}__{c}"]),
                    "miss_mean": None if j is None else float(sc.mean_[j]),
                    "miss_scale": None if j is None else float(sc.scale_[j]),
                    "miss_coef": 0.0 if j is None else float(coef[f"{name}__missingindicator_{c}"])})
        elif name == "genre":
            for g in pipe.categories_[0]:
                spec["genre"][g] = float(coef.get(f"genre__genre_{g}", 0.0))
    return spec


def score(spec, app):
    """Probability that an app looks like an earner (A), and each variable's push, in pure Python (runs in Pyodide).

    `app` maps variable -> value (None = unknown). A push > 0 moves the app towards the earners, compared with an
    app that has the average value of every variable.
    """
    import math
    z = spec["intercept"] + spec["genre"].get(app.get("genre"), 0.0)
    pushes = {}
    for v in spec["num"]:
        x = app.get(v["var"])
        missing = x is None or (isinstance(x, float) and math.isnan(x))
        x = v["fill"] if missing else (math.log1p(float(x)) if v["log"] else float(x))
        p = v["coef"] * (x - v["mean"]) / v["scale"]
        if v["miss_scale"]:
            p += v["miss_coef"] * ((1.0 if missing else 0.0) - v["miss_mean"]) / v["miss_scale"]
        pushes[v["var"]] = p
        z += p
    return 1 / (1 + math.exp(-z)), pushes


# ---------------------------------------------------------------- charts

MODEL_COLOR = {"logistic": "#8e8e93", "boosting": "#6b4de6"}
SET_LABEL = {"genre_only": "Genre only", "dev_no_money": "Developer · store page only",
             "dev_money": "Developer · page + how it charges", "investor": "Investor · + size and upkeep"}


def show(fig, name=None):
    """Display a plotly figure as embedded HTML and, with `name`, save it as JSON in output/."""
    from IPython.display import HTML, display
    if name:
        OUT.mkdir(exist_ok=True)
        (OUT / f"2.9.2_{name}.json").write_text(fig.to_json(), encoding="utf-8")
    display(HTML(fig.to_html(include_plotlyjs="cdn", full_html=False)))


def fig_auc(res):
    import plotly.graph_objects as go
    fig = go.Figure()
    for m in ["logistic", "boosting"]:
        d = res[res["model"].eq(m)]
        fig.add_bar(y=d["features"].map(SET_LABEL), x=d["auc"], orientation="h", name=m,
                    marker_color=MODEL_COLOR[m], error_x=dict(type="data", array=d["auc_sd"], thickness=1),
                    text=d["auc"].map("{:.2f}".format), textposition="inside", insidetextanchor="end",
                    textfont_color="white")
    fig.add_vline(x=0.5, line_dash="dot", line_color="#8e8e93", annotation_text="coin toss",
                  annotation_position="top")
    fig.update_layout(barmode="group", template="plotly_white", height=400, margin=dict(l=10, r=30, t=70, b=40),
                      title="How often the model ranks an earner above a download-only app (AUC)",
                      xaxis=dict(range=[0, 1.08], title="AUC (0.5 = coin toss, 1 = always right)"),
                      yaxis=dict(autorange="reversed", title=""), legend=dict(orientation="h", y=-0.2))
    return fig


def fig_importance(imp, title):
    import plotly.graph_objects as go
    d = imp.sort_values("auc_drop")
    fig = go.Figure(go.Bar(y=d["name"], x=d["auc_drop"], orientation="h", marker_color="#6b4de6",
                           error_x=dict(type="data", array=d["auc_drop_sd"], thickness=1, color="#8e8e93"),
                           hovertemplate="%{y}: %{x:.3f}<extra></extra>", showlegend=False))
    # the number sits after the error line, so they never overlap
    fig.add_scatter(y=d["name"], x=d["auc_drop"].clip(lower=0) + d["auc_drop_sd"], mode="text",
                    text=d["auc_drop"].map("{:.3f}".format), textposition="middle right", showlegend=False,
                    hoverinfo="skip")
    fig.update_layout(template="plotly_white", height=110 + 26 * len(d), margin=dict(l=10, r=50, t=60, b=50),
                      title=title, xaxis_title="AUC lost when the variable is shuffled", yaxis_title="")
    return fig


def fig_effects(eff, title):
    import plotly.graph_objects as go
    d = eff.sort_values("odds_x")
    color = np.where(~d["clear"], "#c7c7cc", np.where(d["odds_x"] > 1, "#bf5af2", "#34c759"))
    fig = go.Figure(go.Scatter(
        x=d["odds_x"], y=d["name"] + " (" + d["unit"] + ")", mode="markers", marker=dict(size=10, color=color),
        error_x=dict(type="data", symmetric=False, array=d["high"] - d["odds_x"],
                     arrayminus=d["odds_x"] - d["low"], thickness=1.2, color="#8e8e93"),
        hovertemplate="%{y}: odds x %{x:.2f}<extra></extra>"))
    fig.add_vline(x=1, line_dash="dot", line_color="#8e8e93")
    fig.update_layout(template="plotly_white", height=120 + 28 * len(d), margin=dict(l=10, r=20, t=60, b=50),
                      title=title, xaxis=dict(type="log", title="odds of being an earner, multiplied by (log scale)",
                                              tickvals=[0.25, 0.5, 1, 2, 5, 10, 50, 100, 300],
                                              ticktext=["×0.25", "×0.5", "×1", "×2", "×5", "×10", "×50", "×100",
                                                        "×300"]),
                      yaxis_title="")
    return fig


def fig_by_genre(tabs):
    """tabs: {label: auc_by_genre table}; genres sorted by the first table."""
    import plotly.graph_objects as go
    order = next(iter(tabs.values())).sort_values("auc")["genre"].tolist()
    fig = go.Figure()
    for (lab, t), col in zip(tabs.items(), ["#6b4de6", "#c7c7cc"]):
        t = t.set_index("genre").loc[order]
        fig.add_bar(y=order, x=t["auc"], orientation="h", name=lab, marker_color=col,
                    text=t["auc"].map("{:.2f}".format), textposition="outside")
    fig.add_vline(x=0.5, line_dash="dot", line_color="#8e8e93")
    fig.update_layout(barmode="group", template="plotly_white", height=560, margin=dict(l=10, r=30, t=60, b=40),
                      title="How well the model separates earners from download-only apps, genre by genre",
                      xaxis=dict(range=[0, 1.08], title="AUC inside the genre"), yaxis_title="",
                      legend=dict(orientation="h", y=-0.1))
    return fig


# ---------------------------------------------------------------- the main chart of 2.9: two ways to earn

def two_ways_points(df, fs=None):
    """Every chart app (A, B and C) with its US ratings and its likeness to the earners (developer model, logistic).

    A and C get their out-of-fold score (scored by a model that never saw them); B, never used in training, is scored
    by the model fit on all A + C apps. The result feeds the main chart of 2.9 (functions_dashboard.fig_two_ways).
    """
    import functions_data as fd
    fs = fs or FEATURE_SETS["dev_money"]
    _, oof = cv_scores(logistic, df, fs)
    ac = df.assign(score=oof)
    apps = pd.read_csv(REV / "2.9.1_dashboard" / "dashboard_apps.csv")
    extra = fd.load_clean("apple")[["trackId", "n_screenshots_ipad", "age_rating", "min_os_major", "n_genres",
                                    "isGameCenterEnabled", "averageUserRating_us"]]
    b = apps[apps["group"].eq("B")].drop(columns=["score"], errors="ignore").merge(extra, on="trackId", how="left")
    for c in ["has_iap_google", "has_ads_google", "isGameCenterEnabled"]:
        b[c] = b[c].astype(float)
    b["score"] = logistic(fs).fit(df[list(fs)], df["y"]).predict_proba(b[list(fs)])[:, 1]
    cols = ["trackId", "trackName", "genre", "group", "userRatingCount_us", "score"]
    return pd.concat([ac[cols], b[cols]], ignore_index=True)
