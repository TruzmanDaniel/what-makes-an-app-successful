"""iOS or Android first? Where apps do better (notebook 2.10), ready to plug into the dashboard.

Same app, two stores: an app's position by number of ratings inside each store (percentile 0-100, computed over
the same set of apps) and the gap = Android percentile - iOS percentile (> 0: relatively stronger on Google Play).

Three layers:
  1. market    build_gap_table() + group_gap() / profile_table() + fig_* charts (one characteristic at a time)
  2. your app  app_levels() + where_is_your_app(): the same charts with the user's app highlighted
  3. model     fit_store_model() + predict_store_fit() + fig_prediction(): all characteristics at once

Only characteristics a developer knows before launch (genre, price, IAP, video, age rating, title and description
length), measured on the same app in both stores. Findings are associations, not effects.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "02_exploratory_analysis"))
OUT = HERE / "output"

MIN_RATINGS = 10                          # same threshold as the rest of the project, in BOTH stores
MIN_EFFECT = 2                            # a level "points to" a store only with a median gap of >= 2 points
IOS, ANDROID = "#0a84ff", "#34a853"       # store colours of 2.2
GREY = "#9aa5b1"

# ---------------------------------------------------------------- characteristics (known before launch)
# name -> (column in cross_store_apps, readable label). IAP and video come from Play because Apple has them only
# for the ~6 % of apps with a scraped page; both describe the app itself, not the store.
PROFILE = {
    "genre": ("genre_common_apple", "Genre"),
    "price": ("price_apple", "Price"),
    "has_iap": ("has_in_app_purchases_google", "In-app purchases"),
    "has_video": ("has_video_google", "Promo video"),
    "age_rating": ("age_rating_apple", "Age rating"),
    "title_length": ("title_length_apple", "Title length"),
    "description_length": ("description_length_apple", "Description length"),
}
# bins for the numeric characteristics: (edges, labels), intervals [a, b). Apple caps titles at 30 characters and
# descriptions at 4,000, so the last bins are open.
BINS = {
    "price": ([0, 0.01, 3, 10, np.inf], ["Free", "$0.99–2.99", "$3–9.99", "$10+"]),
    "title_length": ([0, 15, 25, np.inf], ["< 15 chars", "15–24", "25–30"]),
    "description_length": ([0, 1000, 2000, 3000, np.inf], ["< 1k chars", "1–2k", "2–3k", "3–4k"]),
}
AGE_LEVELS = {4: "4+", 9: "9+", 12: "12+", 17: "17+", 18: "18+"}
YES_NO = {True: "Yes", False: "No"}
LEVEL_ORDER = {k: v[1] for k, v in BINS.items()} | {"has_iap": ["No", "Yes"], "has_video": ["No", "Yes"],
                                                     "age_rating": ["4+", "9+", "12+", "17+", "18+"]}


def _pct(x):
    """Percentile 0-100 inside the set (average rank for ties)."""
    return x.rank(pct=True) * 100


# ---------------------------------------------------------------- 1. the market
def build_gap_table(cross, apple=None, min_ratings=MIN_RATINGS):
    """One row per app on both stores with >= `min_ratings` ratings in each: profile, percentiles and gaps.

    pct_ios / pct_android      percentile of the rating count (US on Apple, global on Play) over this same set
    gap                        pct_android - pct_ios (> 0 = relatively stronger on Google Play)
    *_adj                      the same after dividing both counts by the genre's rating propensity
                               (median Play ratings per 100 installs of the genre), see `propensity`
    gap_intl (if `apple`)      gap with the Apple count = US + Spain ratings (check of the US-only limitation)
    """
    ok = cross["available_us"].fillna(False).astype(bool) & ~cross["is_preorder"].fillna(False).astype(bool)
    n_ios = cross["userRatingCount_us_apple"].astype(float).fillna(0)
    n_and = cross["userRatingCount_global_google"].astype(float).fillna(0)
    keep = ok & (n_ios >= min_ratings) & (n_and >= min_ratings)
    c = cross[keep]
    d = pd.DataFrame({"trackId": c["trackId"], "name": c["trackName_apple"],
                      "random": c["in_random_screen"].fillna(False).astype(bool),
                      "n_ios": n_ios[keep], "n_android": n_and[keep],
                      "installs": c["installs_exact_google"].astype(float)})
    for k, (col, _) in PROFILE.items():
        d[k] = c[col]
    d = d.reset_index(drop=True)
    d["genre"] = d["genre"].astype(str)
    d["pct_ios"], d["pct_android"] = _pct(d["n_ios"]), _pct(d["n_android"])
    d["gap"] = d["pct_android"] - d["pct_ios"]
    prop = propensity(d)
    f = d["genre"].map(prop).fillna(prop.median())
    d["pct_ios_adj"], d["pct_android_adj"] = _pct(d["n_ios"] / f), _pct(d["n_android"] / f)
    d["gap_adj"] = d["pct_android_adj"] - d["pct_ios_adj"]
    if apple is not None:
        es = d["trackId"].map(apple.drop_duplicates("trackId").set_index("trackId")["userRatingCount_es"]).astype(float)
        d["n_es"] = es
        d["es_share"] = es / (es + d["n_ios"])
        d["gap_intl"] = d["pct_android"] - _pct(d["n_ios"] + es.fillna(0))
    for k in PROFILE:
        if k != "genre":
            d[f"{k}_level"] = level_of(k, d[k])
    return d


def propensity(d):
    """Rating propensity per genre: median Play ratings per 100 installs (apps with known installs)."""
    r = d.loc[d["installs"] > 0].assign(per100=lambda t: 100 * t["n_android"] / t["installs"])
    return r.groupby("genre")["per100"].median()


def level_of(key, values):
    """Characteristic values -> readable levels (bins for numbers, Yes/No, 4+ … 18+)."""
    v = pd.Series(values)
    if key in BINS:
        edges, labels = BINS[key]
        return pd.cut(v.astype(float), edges, labels=labels, right=False).astype(object)
    if key in ("has_iap", "has_video"):
        return v.map(lambda x: YES_NO.get(bool(x)) if pd.notna(x) else np.nan)
    if key == "age_rating":
        return v.map(lambda x: AGE_LEVELS.get(int(x)) if pd.notna(x) else np.nan)
    return v.astype(object)


def _boot_ci(values, n_boot=500, seed=0):
    """95 % bootstrap interval of the median."""
    v = np.asarray(values, float)
    rng = np.random.default_rng(seed)
    med = np.median(v[rng.integers(0, len(v), size=(n_boot, len(v)))], axis=1)
    return np.percentile(med, [2.5, 97.5])


def group_gap(d, by, gap="gap", min_n=30):
    """Median gap per group with 95 % bootstrap CI, share of apps stronger on Android, and n (groups >= min_n)."""
    rows = []
    for lev, g in d.dropna(subset=[by]).groupby(by):
        if len(g) < min_n:
            continue
        lo, hi = _boot_ci(g[gap])
        rows.append({"level": lev, "median_gap": g[gap].median(), "ci_low": lo, "ci_high": hi,
                     "share_android": (g[gap] > 0).mean(), "n": len(g)})
    return pd.DataFrame(rows).set_index("level")


def profile_table(d, gap="gap", min_n=30):
    """Long table: one row per characteristic level (genre included) with its median gap, CI, share and n."""
    out = []
    for k, (_, lab) in PROFILE.items():
        by = "genre" if k == "genre" else f"{k}_level"
        t = group_gap(d, by, gap, min_n)
        if k in LEVEL_ORDER:
            t = t.reindex([x for x in LEVEL_ORDER[k] if x in t.index])
        out.append(t.reset_index().assign(characteristic=lab, key=k))
    cols = ["key", "characteristic", "level", "median_gap", "ci_low", "ci_high", "share_android", "n"]
    return pd.concat(out, ignore_index=True)[cols]


def genre_feature_table(d, key, gap="gap", min_n=20):
    """Median gap for genre × characteristic level (cells with >= min_n apps), for the heatmap."""
    by = f"{key}_level"
    g = d.dropna(subset=[by]).groupby(["genre", by])[gap].agg(["median", "size"])
    g = g[g["size"] >= min_n]["median"].unstack(by)
    return g.reindex(columns=[x for x in LEVEL_ORDER.get(key, g.columns) if x in g.columns])


# ---------------------------------------------------------------- plotly figures
def _toggle(n_traces_each, labels=("Raw", "Corrected by rating propensity")):
    """Two buttons that show the first or the second half of the traces."""
    n = n_traces_each
    return [dict(type="buttons", direction="right", x=0, y=1.13, xanchor="left", yanchor="bottom", showactive=True,
                 buttons=[dict(label=labels[0], method="update", args=[{"visible": [True] * n + [False] * n}]),
                          dict(label=labels[1], method="update", args=[{"visible": [False] * n + [True] * n}])])]


def _layout(fig, title, height):
    fig.update_layout(title=dict(text=title, x=0, font=dict(size=15)), height=height, template="plotly_white",
                      margin=dict(l=10, r=20, t=110, b=40), showlegend=False, font=dict(size=12))
    return fig


def fig_genre(d, highlight=None, min_n=30):
    """Median gap by genre with 95 % CI; button to switch to the propensity-corrected gap."""
    import plotly.graph_objects as go
    fig = go.Figure()
    order = group_gap(d, "genre", "gap", min_n).sort_values("median_gap").index
    for gap in ("gap", "gap_adj"):
        t = group_gap(d, "genre", gap, min_n).reindex(order)
        col = [ANDROID if v > 0 else IOS for v in t["median_gap"]]
        if highlight in t.index:
            col = ["#e8590c" if g == highlight else c for g, c in zip(t.index, col)]
        fig.add_trace(go.Scatter(
            x=t["median_gap"], y=t.index, mode="markers", visible=gap == "gap",
            marker=dict(size=np.clip(np.sqrt(t["n"]) * 0.9, 7, 28), color=col, line=dict(width=1, color="white")),
            error_x=dict(type="data", symmetric=False, array=t["ci_high"] - t["median_gap"],
                         arrayminus=t["median_gap"] - t["ci_low"], color="#c3cad3", thickness=1.5),
            customdata=np.c_[t["n"], 100 * t["share_android"]],
            hovertemplate="<b>%{y}</b><br>median gap %{x:+.1f} pts<br>%{customdata[1]:.0f} % of apps stronger on "
                          "Android<br>%{customdata[0]:,} apps<extra></extra>"))
    fig.add_vline(x=0, line=dict(color="#555", width=1))
    fig.update_xaxes(title="← relatively stronger on iOS · median gap (percentile points) · stronger on Android →",
                     zeroline=False)
    fig.update_layout(updatemenus=_toggle(1))
    return _layout(fig, "Where apps do better, by genre (same apps, ≥ 10 ratings in both stores)",
                   max(420, 24 * len(order) + 160))


def fig_profile(d, highlight=None, min_n=30):
    """One panel per characteristic (not genre): median gap per level with CI; user's levels highlighted."""
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    keys = [k for k in PROFILE if k != "genre"]
    fig = make_subplots(rows=2, cols=3, subplot_titles=[PROFILE[k][1] for k in keys], horizontal_spacing=0.09,
                        vertical_spacing=0.22)
    highlight = highlight or {}
    n_each = 0
    for gap in ("gap", "gap_adj"):
        for i, k in enumerate(keys):
            t = group_gap(d, f"{k}_level", gap, min_n)
            t = t.reindex([x for x in LEVEL_ORDER[k] if x in t.index])
            col = [("#e8590c" if highlight.get(k) == lev else (ANDROID if v > 0 else IOS))
                   for lev, v in zip(t.index, t["median_gap"])]
            fig.add_trace(go.Scatter(
                x=t.index, y=t["median_gap"], mode="markers+lines", visible=gap == "gap",
                line=dict(color="#d0d5db", width=1), marker=dict(size=11, color=col),
                error_y=dict(type="data", symmetric=False, array=t["ci_high"] - t["median_gap"],
                             arrayminus=t["median_gap"] - t["ci_low"], color="#c3cad3"),
                customdata=np.c_[t["n"], 100 * t["share_android"]],
                hovertemplate="<b>%{x}</b><br>median gap %{y:+.1f} pts<br>%{customdata[1]:.0f} % stronger on "
                              "Android<br>%{customdata[0]:,} apps<extra></extra>"),
                row=i // 3 + 1, col=i % 3 + 1)
            if gap == "gap":
                n_each += 1
    for i in range(len(keys)):
        fig.add_hline(y=0, line=dict(color="#555", width=1), row=i // 3 + 1, col=i % 3 + 1)
    fig.update_yaxes(title_text="gap (pts)", col=1)
    fig.update_layout(updatemenus=_toggle(n_each))
    return _layout(fig, "Where apps do better, by characteristic (> 0 = stronger on Android)", 620)


def fig_map(d, top_genres=8, hover_apps=True):
    """Each app: percentile on iOS (x) vs on Android (y). Above the diagonal = stronger on Android.

    `hover_apps=False` leaves app names and rating counts out of the figure (for files saved in git: the
    app-level store data stays in data/)."""
    import plotly.graph_objects as go
    fig = go.Figure()
    top = d["genre"].value_counts().index[:top_genres]
    g = d["genre"].where(d["genre"].isin(top), "Other genres")
    palette = ["#4c6ef5", "#f76707", "#2b8a3e", "#c2255c", "#7048e8", "#e67700", "#1098ad", "#5c940d", "#adb5bd"]
    for i, name in enumerate(list(top) + ["Other genres"]):
        s = d[g == name]
        if hover_apps:
            extra = dict(customdata=np.c_[s["name"].fillna(""), s["n_ios"], s["n_android"]],
                         hovertemplate="<b>%{customdata[0]}</b><br>iOS: %{x:.0f}th pct (%{customdata[1]:,.0f} US "
                                       "ratings)<br>Android: %{y:.0f}th pct (%{customdata[2]:,.0f} global ratings)"
                                       "<extra></extra>")
        else:
            extra = dict(hovertemplate=f"{name}<br>iOS: %{{x:.0f}}th pct · Android: %{{y:.0f}}th pct<extra></extra>")
        fig.add_trace(go.Scattergl(
            x=s["pct_ios"].round(0), y=s["pct_android"].round(0), mode="markers", name=f"{name} ({len(s):,})",
            marker=dict(size=4, opacity=0.55, color=palette[i % len(palette)]), **extra))
    fig.add_shape(type="line", x0=0, y0=0, x1=100, y1=100, line=dict(color="#333", dash="dot"))
    fig.add_annotation(x=18, y=92, text="stronger on Android", showarrow=False, font=dict(color=ANDROID))
    fig.add_annotation(x=82, y=8, text="stronger on iOS", showarrow=False, font=dict(color=IOS))
    fig.update_xaxes(title="percentile on iOS (US ratings)", range=[0, 100])
    fig.update_yaxes(title="percentile on Android (global ratings)", range=[0, 100], scaleanchor="x")
    _layout(fig, "Same app, two stores: position by number of ratings (click a genre to hide it)", 640)
    fig.update_layout(showlegend=True, legend=dict(itemsizing="constant"), margin=dict(t=60))
    return fig


def fig_heatmap(d, key="has_iap", gap="gap", min_n=20):
    """Genre × characteristic: median gap in each cell (blue = iOS, green = Android)."""
    import plotly.graph_objects as go
    t = genre_feature_table(d, key, gap, min_n)
    t = t.loc[t.notna().sum(axis=1) >= 2]
    t = t.loc[t.mean(axis=1).sort_values().index]
    lim = float(np.nanmax(np.abs(t.to_numpy()))) if t.size else 1
    fig = go.Figure(go.Heatmap(z=t.to_numpy(), x=list(t.columns), y=list(t.index), zmid=0, zmin=-lim, zmax=lim,
                               colorscale=[[0, IOS], [0.5, "#f8f9fa"], [1, ANDROID]],
                               text=np.where(np.isnan(t.to_numpy()), "", np.round(t.to_numpy(), 0).astype(str)),
                               texttemplate="%{text}", colorbar=dict(title="gap"),
                               hovertemplate="%{y} · %{x}<br>median gap %{z:+.1f} pts<extra></extra>"))
    return _layout(fig, f"Genre × {PROFILE[key][1].lower()}: median gap (cells with ≥ {min_n} apps)",
                   max(380, 24 * len(t) + 140))


def fig_international(d, q=5):
    """Check of the US-only Apple count: gap by the share of the app's Apple ratings that come from Spain."""
    import plotly.graph_objects as go
    s = d.dropna(subset=["es_share"])
    s = s.assign(bin=pd.qcut(s["es_share"].rank(method="first"), q, labels=[f"Q{i + 1}" for i in range(q)]))
    t = s.groupby("bin", observed=True).agg(share=("es_share", "median"), gap=("gap", "median"),
                                            gap_intl=("gap_intl", "median"), n=("gap", "size"))
    labels = [f"{b}<br>{100 * v:.0f} % from Spain" for b, v in zip(t.index, t["share"])]
    fig = go.Figure([go.Bar(x=labels, y=t["gap"], name="gap (Apple US only)", marker_color=GREY),
                     go.Bar(x=labels, y=t["gap_intl"], name="gap (Apple US + Spain)", marker_color="#495057")])
    fig.add_hline(y=0, line=dict(color="#555", width=1))
    fig.update_yaxes(title="median gap (pts, > 0 = Android)")
    _layout(fig, "Is 'stronger on Android' really 'more international'? Gap by share of Spanish Apple ratings", 430)
    fig.update_layout(showlegend=True, barmode="group", margin=dict(t=60))
    return fig


# ---------------------------------------------------------------- 2. where is your app?
def app_levels(profile):
    """User inputs -> level of each characteristic. `profile` keys (all optional):
    genre (str), price (0 = free), has_iap (bool), has_video (bool), age_rating (4/9/12/17/18),
    title_length (chars), description_length (chars)."""
    out = {}
    for k, v in profile.items():
        if k == "genre" or v is None:
            out[k] = v
        elif k in PROFILE:
            out[k] = level_of(k, [v]).iat[0]
    return out


def where_is_your_app(profile, d, gap="gap", min_n=30):
    """Place an app on the market charts.

    Returns (figure with the user's levels highlighted in orange, table: for each characteristic its level,
    the median gap of the apps at that level, the share stronger on Android and n). No model: only our data.
    """
    lv = app_levels(profile)
    rows = []
    for k, level in lv.items():
        if level is None or (isinstance(level, float) and np.isnan(level)):
            continue
        by = "genre" if k == "genre" else f"{k}_level"
        g = d.loc[d[by] == level, gap]
        lo, hi = _boot_ci(g) if len(g) >= min_n else (np.nan, np.nan)
        med = g.median() if len(g) else np.nan
        points = ("too few apps" if len(g) < min_n else "neither" if abs(med) < MIN_EFFECT
                  else "Android" if lo > 0 else "iOS" if hi < 0 else "neither")
        rows.append({"characteristic": PROFILE[k][1], "your app": level, "median_gap": g.median() if len(g) else np.nan,
                     "ci_low": lo, "ci_high": hi, "share_android": (g > 0).mean() if len(g) else np.nan, "n": len(g),
                     "points to": points})
    table = pd.DataFrame(rows)
    fig = fig_profile(d, highlight={k: v for k, v in lv.items() if k != "genre"}, min_n=min_n)
    if lv.get("genre"):
        fig_g = fig_genre(d, highlight=lv["genre"], min_n=min_n)
        return (fig_g, fig), table
    return (fig,), table


# ---------------------------------------------------------------- 3. model
NUMERIC = ["price", "has_iap", "has_video", "age_rating", "title_length", "description_length"]


def model_matrix(d, genres):
    """Features of the model: the pre-launch characteristics (numbers) + one column per genre."""
    X = pd.DataFrame({k: pd.to_numeric(d[k], errors="coerce").astype(float) for k in NUMERIC})
    X["description_length"] = np.log1p(X["description_length"])
    for g in genres:
        X[f"genre={g}"] = (d["genre"] == g).astype(float).to_numpy()
    return X


def fit_store_model(d, folds=5, seed=0, min_genre=30):
    """Boosting models on the pre-launch characteristics, with 5-fold CV:

    store     classifier, P(app relatively stronger on Android) = P(gap > 0)   → out-of-fold AUC
    ios / android   regressors of each store's percentile (score per store) → out-of-fold R²
    Returns a dict with the fitted models (on all data), the genres used, the CV scores and the training matrix.
    """
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
    from sklearn.metrics import r2_score, roc_auc_score
    from sklearn.model_selection import KFold
    genres = sorted(d["genre"].value_counts().loc[lambda s: s >= min_genre].index)
    X = model_matrix(d, genres)
    y = (d["gap"] > 0).astype(int).to_numpy()
    params = dict(max_iter=250, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=40, l2_regularization=1.0,
                  random_state=seed)
    oof = {"store": np.zeros(len(d)), "ios": np.zeros(len(d)), "android": np.zeros(len(d))}
    for tr, te in KFold(folds, shuffle=True, random_state=seed).split(X):
        oof["store"][te] = HistGradientBoostingClassifier(**params).fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[te])[:, 1]
        for k, col in (("ios", "pct_ios"), ("android", "pct_android")):
            oof[k][te] = HistGradientBoostingRegressor(**params).fit(X.iloc[tr], d[col].iloc[tr]).predict(X.iloc[te])
    models = {"store": HistGradientBoostingClassifier(**params).fit(X, y),
              "ios": HistGradientBoostingRegressor(**params).fit(X, d["pct_ios"]),
              "android": HistGradientBoostingRegressor(**params).fit(X, d["pct_android"])}
    scores = {"auc_store": roc_auc_score(y, oof["store"]), "r2_ios": r2_score(d["pct_ios"], oof["ios"]),
              "r2_android": r2_score(d["pct_android"], oof["android"]), "n": len(d),
              "base_share_android": y.mean()}
    return {"models": models, "genres": genres, "scores": scores, "X": X}


def _profile_row(profile, genres):
    p = {"genre": profile.get("genre"), **{k: profile.get(k) for k in NUMERIC}}
    if p["price"] is None:
        p["price"] = 0.0
    for k in ("has_iap", "has_video"):
        if p[k] is not None:
            p[k] = float(bool(p[k]))
    return model_matrix(pd.DataFrame([p]).assign(genre=str(p["genre"])), genres)


FEATURE_LABEL = {"price": "price", "has_iap": "in-app purchases", "has_video": "promo video",
                 "age_rating": "age rating", "title_length": "title length", "description_length": "description length"}


def predict_store_fit(fit, profile):
    """P(stronger on Android), expected percentile in each store, and what pushes the answer (SHAP, log-odds).

    `profile` as in `app_levels`; missing characteristics are treated as unknown (NaN), genre outside the
    model's genres counts as 'other'."""
    import shap
    x = _profile_row(profile, fit["genres"])
    m = fit["models"]
    p_android = float(m["store"].predict_proba(x)[:, 1][0])
    sv = np.asarray(shap.TreeExplainer(m["store"]).shap_values(x))
    sv = sv[..., -1] if sv.ndim == 3 else sv
    contrib = pd.Series(sv[0], index=x.columns)
    genre_part = contrib[[c for c in contrib.index if c.startswith("genre=")]].sum()
    contrib = contrib[[c for c in contrib.index if not c.startswith("genre=")]].rename(FEATURE_LABEL)
    contrib["genre"] = genre_part
    return {"p_android": p_android, "p_ios": 1 - p_android,
            "pct_ios": float(np.clip(m["ios"].predict(x)[0], 0, 100)),
            "pct_android": float(np.clip(m["android"].predict(x)[0], 0, 100)),
            "contributions": contrib.sort_values(key=np.abs, ascending=False)}


def fig_prediction(pred, title="Which store does your app fit better?"):
    """Probability bar (iOS vs Android) + what pushes towards each store."""
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    fig = make_subplots(rows=1, cols=2, column_widths=[0.38, 0.62], horizontal_spacing=0.14,
                        subplot_titles=["Expected position (percentile)", "What pushes the answer (← iOS · Android →)"])
    fig.add_trace(go.Bar(x=["iOS", "Android"], y=[pred["pct_ios"], pred["pct_android"]], marker_color=[IOS, ANDROID],
                         text=[f"{pred['pct_ios']:.0f}", f"{pred['pct_android']:.0f}"], textposition="outside",
                         hovertemplate="%{x}: %{y:.0f}th percentile<extra></extra>"), row=1, col=1)
    c = pred["contributions"].iloc[::-1]
    fig.add_trace(go.Bar(x=c.to_numpy(), y=c.index, orientation="h",
                         marker_color=[ANDROID if v > 0 else IOS for v in c],
                         hovertemplate="%{y}: %{x:+.2f} log-odds<extra></extra>"), row=1, col=2)
    fig.update_yaxes(range=[0, 110], row=1, col=1)
    fig.add_vline(x=0, line=dict(color="#555", width=1), row=1, col=2)
    store = "Android" if pred["p_android"] >= 0.5 else "iOS"
    share = max(pred["p_android"], pred["p_ios"])
    return _layout(fig, f"{title}  →  {share:.0%} {store}", 420)
