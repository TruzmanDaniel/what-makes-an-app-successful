"""Aggregated tables behind the staging charts that no analysis saves yet.

Every function recomputes a number already shown in an analysis notebook, by calling that analysis' own helpers
(imported, never edited). build.py runs them on the local data/ and writes small CSVs to output/; the dashboard
reads only those CSVs. Outputs that analyses already save (2.7 groups, 2.8 genre map, 2.10 gap tables) are read
in place by the dashboard, not copied here.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in ("02_exploratory_analysis", "02_extended_analysis"):
    if str(ROOT / folder) not in sys.path:
        sys.path.insert(0, str(ROOT / folder))

STORE_NAMES = {"apple": "App Store", "google": "Google Play"}


# ---------------------------------------------------------------- #1 concentration (2.2 §7.2)

def lorenz_points(values, weights, n=201):
    """Weighted Lorenz curve: share of apps (poorest first) vs share of the total held by them, on n points."""
    v, w = np.asarray(values, float), np.asarray(weights, float)
    ok = ~np.isnan(v) & ~np.isnan(w)
    v, w = v[ok], w[ok]
    order = np.argsort(v)
    v, w = v[order], w[order]
    cum_w = np.concatenate([[0], np.cumsum(w) / w.sum()])
    cum_v = np.concatenate([[0], np.cumsum(v * w) / (v * w).sum()])
    grid = np.linspace(0, 1, n)
    return pd.DataFrame({"share_apps": grid, "share_total": np.interp(grid, cum_w, cum_v)})


def top_share_from_lorenz(curve, top=0.01):
    """Share of the total held by the top `top` of apps, read off a Lorenz curve."""
    return 1 - float(np.interp(1 - top, curve["share_apps"], curve["share_total"]))


def concentration(cat, gcat):
    """Lorenz curves of US ratings (App Store) and installs (Google Play) over the weighted catalogue frames."""
    parts = []
    for store, df, col in (("App Store", cat, "userRatingCount_us"), ("Google Play", gcat, "installs_exact")):
        parts.append(lorenz_points(df[col].astype(float), df["weight_screen"]).assign(store=store, measure=col))
    return pd.concat(parts, ignore_index=True)


TOPS = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0)


def top_shares(cat, gcat, tops=TOPS):
    """Share of US ratings (App Store) / installs (Google Play) held by the top x % of apps, read exactly off the
    weighted cumulative curve (not the 201-point Lorenz grid, too coarse below the top 0.5 %)."""
    rows = []
    for store, df, col in (("App Store", cat, "userRatingCount_us"), ("Google Play", gcat, "installs_exact")):
        v, w = df[col].astype(float).to_numpy(), df["weight_screen"].astype(float).to_numpy()
        ok = ~np.isnan(v) & ~np.isnan(w)
        v, w = v[ok], w[ok]
        order = np.argsort(-v)                      # largest first
        v, w = v[order], w[order]
        cum_w = np.concatenate([[0], np.cumsum(w) / w.sum()])
        cum_v = np.concatenate([[0], np.cumsum(v * w) / (v * w).sum()])
        rows += [dict(store=store, measure=col, top=t, share=float(np.interp(t, cum_w, cum_v))) for t in tops]
    return pd.DataFrame(rows)


def entry_thresholds(cat, gcat, tops=(0.5, 0.1, 0.01)):
    """Minimum US ratings (App Store) / installs (Google Play) to be in the top x % of the weighted catalogue
    (top 0.5 = the median app): the "entry ticket" to each tier."""
    rows = []
    for store, df, col in (("App Store", cat, "userRatingCount_us"), ("Google Play", gcat, "installs_exact")):
        v, w = df[col].astype(float).to_numpy(), df["weight_screen"].astype(float).to_numpy()
        ok = ~np.isnan(v) & ~np.isnan(w)
        v, w = v[ok], w[ok]
        order = np.argsort(v)
        v, cw = v[order], np.cumsum(w[order]) / w.sum()
        rows += [dict(store=store, measure=col, top=t, min_value=float(v[np.searchsorted(cw, 1 - t)])) for t in tops]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- #6 winners vs catalogue (2.2 §8.7)

def winners_by_genre(fa, frames, gp_frames):
    """Genre mix of the winners (charts, search, developer, similar) vs the weighted catalogue, both stores."""
    parts = []
    for store, fr in (("App Store", frames), ("Google Play", gp_frames)):
        t = fa.genre_table(fr["winners"], fr["catalogue"], fr["catalogue"]["weight_screen"])
        t = t.reset_index().rename(columns={t.index.name or "index": "genre", "catalogue_%": "catalogue_pct",
                                            "winners_%": "winners_pct"})
        parts.append(t.assign(store=store))
    return pd.concat(parts, ignore_index=True)


# ---------------------------------------------------------------- "truly successful" label (2.2 §9.5)

def truly_labels(fa, fd, cat, gcat, min_ratings=10):
    """2.2 §9.5's combined label (top half of its genre in age-corrected reach AND in reliable rating), with
    quality only from >= min_ratings ratings, the project-wide threshold. Raw ratings, as the notebook requires."""
    raw_apps, raw_gp = fd.load_clean("apple"), fd.load_clean("google")
    pf = fd.load_table("apps_page_features", "apple").drop_duplicates("trackId").set_index("trackId")
    hist = pf[[f"ratings_{i}" for i in range(1, 6)]].reindex(raw_apps["trackId"]).set_axis(raw_apps.index)
    return {"App Store": fa.truly_successful(raw_apps, "apple", cat.index, hist, min_ratings=min_ratings),
            "Google Play": fa.truly_successful(raw_gp, "google", gcat.index, min_ratings=min_ratings)}


def truly_by_genre(cat, gcat, labels, min_apps=100):
    """Weighted share of truly successful catalogue apps by genre (apps old enough to be judged), both stores."""
    rows = []
    for store, df in (("App Store", cat), ("Google Play", gcat)):
        d = df.join(labels[store][["truly"]]).dropna(subset=["truly"])
        d["truly"] = d["truly"].astype(float)
        for genre, s in [("All genres", d)] + list(d.groupby("genre_common")):
            rows.append({"store": store, "genre": genre, "share_truly": np.average(s["truly"], weights=s["weight_screen"]),
                         "apps": len(s)})
    out = pd.DataFrame(rows)
    return out[(out["genre"] == "All genres") | (out["apps"] >= min_apps)].reset_index(drop=True)


# ---------------------------------------------------------------- #7 / #8 importance (2.2 §9.2, §9.3, §9.5)

def importance(fa, cat, gcat, labels):
    """Permutation importance of 2.2's boosting models, one lens per outcome of the Drivers page:
    Reach   = reach per year without app age (2.2 §9.2: age is a head start, not a choice), R² lost
    Quality = average rating, apps with >= 10 ratings (2.2 §9.3), R² lost
    Truly successful = the §9.5 label (>= 10 ratings), AUC lost
    A model that predicts no better than chance (R² <= 0, AUC <= 0.5) is kept but marked shown = False.
    """
    regress = {
        "Reach": [("App Store", cat.assign(y=fa.reach_per_year(cat, "userRatingCount_us", "app_age_days_us")), "apple"),
                  ("Google Play", gcat.assign(y=fa.reach_per_year(gcat, "installs_exact", "app_age_days")), "google")],
        "Quality": [("App Store", cat.assign(y=cat["averageUserRating_us"]), "apple"),
                    ("Google Play", gcat.assign(y=gcat["averageUserRating_us"]), "google")],
        "Truly successful": [("App Store", cat.join(labels["App Store"][["truly"]]).rename(columns={"truly": "y"}), "apple"),
                             ("Google Play", gcat.join(labels["Google Play"][["truly"]]).rename(columns={"truly": "y"}), "google")],
    }
    rows = []
    for lens, items in regress.items():
        classify = lens == "Truly successful"
        for store, df, key in items:
            spec = fa.SPEC[key]
            if lens == "Reach":
                spec = {c: k for c, k in spec.items() if not c.startswith("app_age")}
            gb, info = fa.boosting_importance(df, "y", spec, df["weight_screen"], **({"classify": True} if classify else {}))
            try:
                sign = fa.shap_direction(info, list(spec))
            except Exception:          # SHAP output shape differs for classifiers: direction left empty
                sign = pd.Series(dtype=float)
            t = gb.reset_index().rename(columns={"index": "predictor",
                                                 "permutation_dAUC" if classify else "permutation_dR2": "importance"})
            t["direction"] = t["predictor"].map(sign)
            score = info["cv_auc"] if classify else info["cv_r2"]
            rows.append(t.assign(lens=lens, store=store, metric="AUC" if classify else "R²", score=score, n=info["n"],
                                 shown=score > (0.5 if classify else 0)))
    return pd.concat(rows, ignore_index=True)


# ---------------------------------------------------------------- #17 update cadence (2.4 §3)

def cadence_by_stratum(fd, fx, apps):
    """Median cadence of the stratified page apps (~50 per rating stratum E0-E5), App Store version history."""
    versions = fd.load_table("version_history", "apple")
    cad = fx.update_features(versions, fd.SNAPSHOT_DATE["apple"])
    strata = fd.analysis_frames(apps)["page_strata"].merge(cad, left_on="trackId", right_index=True)
    g = strata.groupby("rating_stratum")
    out = g[["updates_per_year", "gap_cv", "boilerplate_share", "mean_note_length"]].median()
    out["capped_share"] = g["history_capped"].mean()
    out["apps"] = g.size()
    return out.reset_index()


# ---------------------------------------------------------------- #15 what hurts the rating (2.3 §2.1)

TOPIC_SIGNATURES = [("Too many ads", "ads"), ("Paywall / subscription", "subscription"),
                    ("Customer service & refunds", "customer service"), ("Doesn't work", "doesn work"),
                    ("Broken after update / won't open", "update"), ("Waste of time / slow", "waste time"),
                    ("Wants & money (requests)", "money"), ("Fun / gameplay", "fun"),
                    ("User-friendly interface", "user friendly"), ("Easy & fast", "navigate"), ("Love it", "absolutely"),
                    ("Works great", "works great"), ("Best / would recommend", "best"), ("Nice & useful", "nice"),
                    ("Good (generic)", "pretty good")]


def rating_complaints(fd, fx, gcat, k=15, seed=0):
    """Topic share in low-rated (< 4.0★) vs high-rated (>= 4.5★) Play catalogue apps: 2.3's NMF, same settings."""
    from sklearn.decomposition import NMF
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
    reviews = fd.load_table("gp_reviews", "google")
    reviews["clean"] = reviews["content"].map(fx.clean_review_text)
    docs = reviews[reviews["clean"].str.split().str.len() >= 3].reset_index(drop=True)
    stop = list(ENGLISH_STOP_WORDS | {"app", "apps", "game", "games", "please", "just", "really", "use", "using", "used",
                                      "im", "dont", "it's", "i'm", "don't", "can't", "cant", "ive", "i've", "get", "got",
                                      "would", "also", "one", "even", "like"})
    vec = TfidfVectorizer(stop_words=stop, min_df=20, max_df=0.4, ngram_range=(1, 2), max_features=30000, sublinear_tf=True)
    X = vec.fit_transform(docs["clean"])
    nmf = NMF(n_components=k, init="nndsvda", random_state=seed, max_iter=400).fit(X)
    W = nmf.transform(X)
    names = fx.name_topics(fx.top_words(nmf, vec.get_feature_names_out(), 10), TOPIC_SIGNATURES)
    shares = fx.topic_shares(W, docs["trackId"], names, min_reviews=5)
    d = gcat.merge(shares, left_on="trackId", right_index=True)
    d = d[d["averageUserRating_us"].notna()]
    w = d["weight_screen"]
    low, high = d["averageUserRating_us"] < 4.0, d["averageUserRating_us"] >= 4.5
    out = pd.DataFrame({"topic": names,
                        "share_low_rated": [np.average(d.loc[low, t], weights=w[low]) for t in names],
                        "share_high_rated": [np.average(d.loc[high, t], weights=w[high]) for t in names]})
    out["difference"] = out["share_high_rated"] - out["share_low_rated"]
    out.attrs.update(n_apps=len(d), n_low=int(low.sum()), n_high=int(high.sum()))
    return out.sort_values("difference").reset_index(drop=True)


# ---------------------------------------------------------------- #63 robust genres (2.10 §3, random apps only)

def store_gap_random(sf, cross, apple):
    """2.10's genre gap with its robustness check (2.10 §3.7: random sitemap apps only, genres with >= 20 of them).

    robust = the all-apps 95 % CI excludes 0 AND the random-only median has the same sign and is at least 2.10's
    minimum effect (MIN_EFFECT = 2 percentile points). 2.10 itself compares the two medians without a formal rule.
    """
    d = sf.build_gap_table(cross, apple)
    every = sf.group_gap(d, "genre", "gap")                       # as in 2.10_gap_by_genre.csv (raw)
    rand = sf.group_gap(d[d["random"]], "genre", "gap", min_n=20)  # as in 2.10 §3.7
    t = every[["median_gap", "ci_low", "ci_high", "n"]].join(
        rand[["median_gap", "n"]].rename(columns={"median_gap": "median_gap_random", "n": "n_random"}), how="left")
    t.index.name = "genre"
    t = t.reset_index()
    significant = (t["ci_low"] > 0) | (t["ci_high"] < 0)
    same_sign = np.sign(t["median_gap"]) == np.sign(t["median_gap_random"])
    t["robust"] = significant & same_sign & (t["median_gap_random"].abs() >= sf.MIN_EFFECT)
    t["leans_to"] = np.where(t["median_gap"] > 0, "Google Play", "App Store")
    return t
