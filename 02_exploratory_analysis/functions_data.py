"""Data loading, preprocessing, analysis frames and weighted statistics for phase 02.

Imported from the phase 02 notebooks. Every function takes a `store` argument so that
Google Play can be added later without changing the Apple-only analysis.
"""
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIRS = {
    "apple": REPO_ROOT / "data" / "apple_app_store",
    # "google": REPO_ROOT / "data" / "google_play",   # added when the Play CSVs arrive
}
SNAPSHOT_DATE = {"apple": pd.Timestamp("2026-11-22")}

# Columns that describe the sample design: never used as predictors.
DESIGN_COLS = [
    "weight_screen", "weight_stratified", "in_random_screen", "in_random_stratified",
    "in_charts", "in_search", "in_developer", "in_similar", "page_sample", "has_page",
]
WINNER_FLAGS = ["in_charts", "in_search", "in_developer", "in_similar"]
DESIGN_FLAGS = [c for c in DESIGN_COLS if c.startswith(("in_", "has_"))]

# Page-only variables: NaN = page not scraped ("not observed"), never "does not have".
PAGE_BOOL_COLS = ["has_in_app_purchases", "has_external_purchases", "is_featured", "editors_choice", "has_video"]

# Extra predictors taken from apps_metadata (not in analysis_apps).
METADATA_EXTRA = ["kind", "minimumOsVersion", "isGameCenterEnabled", "n_genres", "n_screenshots_ipad",
                  "title_length", "release_notes_length"]

# Table inventory: key and what each table is used for in phase 02.
TABLES = {
    "analysis_apps":           (["trackId"], "core: one row per app"),
    "apps_metadata":           (["trackId"], "extra predictors"),
    "apps_storefront_metrics": (["trackId", "country"], "already in analysis_apps (_us/_es)"),
    "apps_page_features":      (["trackId", "country"], "already in analysis_apps (page vars)"),
    "app_samples":             (["trackId", "sample", "source_detail", "country"], "sample provenance"),
    "chart_ranks":             (["trackId", "country", "chart", "genre_id"], "visibility outcome"),
    "developers":              (["artistId"], "not used yet (sample-dependent)"),
    "apps_genres":             (["trackId", "genreId"], "secondary genres"),
    "apps_iap":                (["trackId", "position"], "IAP detail (later)"),
    "version_history":         (["trackId", "position"], "update detail (later)"),
    "similar_apps":            (["trackId", "position"], "network, RQ5 (later)"),
    "apps_reviews":            (["review_id_hash"], "NLP, RQ6 (later)"),
    "featured_stories":        (["trackId", "position"], "editorial detail"),
    "apps_text":               (["trackId"], "NLP (later)"),
    "apps_media":              (["trackId", "media_type", "position"], "not used (image URLs)"),
    "sitemap_frame":           (["trackId"], "sampling frame (weights)"),
    "sitemap_leaves":          (["leaf"], "sampling frame (weights)"),
}

# Why a column of analysis_apps can be empty (structural missingness, by design).
MISSING_REASON = [
    (("weight_screen",), "not in the random sample"),
    (("weight_stratified",), "not in the stratified subsample (300)"),
    (("updates_per_30d", "median_days_between_updates"), "page only; no versions listed or window < 30 d"),
    (("share_1_star", "share_5_star"), "page only; 0 ratings in the histogram"),
    (("page_sample",) + tuple(PAGE_BOOL_COLS) + ("n_iap_items", "privacy_track", "privacy_linked",
      "n_similar_apps", "n_app_events"), "page not scraped (only 2,300 apps)"),
    (("averageUserRating",), "0 ratings (no average), or not sold in that country"),
    (("history_window_days",), "page only; no versions listed"),
    (("release_notes_length",), "no release notes (e.g. first version)"),
    (("_es",), "app not sold in es (or es not asked)"),
    (("_us",), "app not sold in us"),
    (("n_languages",), "languages not reported by the API"),
    (("app_age_days", "days_since_update"), "pre-order: not released yet"),
]

# Role of every column in the analysis (see notebook 1.1).
ROLES = {
    "id":        ["trackId", "trackName", "bundleId", "artistId", "artistName", "primaryGenreId", "snapshot_date",
                  "reference_country", "release_date", "kind"],
    "outcome":   ["userRatingCount_us", "log_rating_count_us", "averageUserRating_us", "rating_stratum",
                  "has_min_ratings", "share_1_star", "share_5_star", "is_featured", "editors_choice"],
    "design":    DESIGN_COLS + ["available_us", "is_preorder"],
    "robustness": [],   # filled below: every *_es column
    "excluded":  ["has_external_purchases", "minimumOsVersion", "contentAdvisoryRating", "history_window_days"],
}


# ---------------------------------------------------------------- loading
def load_table(name, store="apple"):
    """Load one CSV of a store (gz files too) and repair mis-encoded text."""
    d = DATA_DIRS[store]
    path = d / f"{name}.csv" if (d / f"{name}.csv").exists() else d / f"{name}.csv.gz"
    df = pd.read_csv(path, low_memory=False)
    for col in df.select_dtypes("object"):
        if df[col].astype(str).str.contains("Ã|Å|Ä", regex=True).any():
            df[col] = df[col].map(fix_mojibake)
    return df


def fix_mojibake(s):
    """Undo UTF-8 text that was decoded as Latin-1 ('uyumluÄu' -> 'uyumluğu'); leave the rest."""
    if not isinstance(s, str):
        return s
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def load_analysis_apps(store="apple"):
    """Raw one-row-per-app analysis table of a store (no cleaning: see `clean_analysis_apps`)."""
    return pd.read_csv(DATA_DIRS[store] / "analysis_apps.csv", low_memory=False)


# ---------------------------------------------------------------- audit
def audit_tables(store="apple"):
    """One row per table: size, key uniqueness, share of empty cells and use in phase 02."""
    rows = []
    for name, (key, use) in TABLES.items():
        df = load_table(name, store)
        rows.append({"table": name, "rows": len(df), "cols": df.shape[1], "key": " + ".join(key),
                     "key_unique": not df.duplicated(key).any(), "dup_rows": int(df.duplicated().sum()),
                     "empty_cells_%": round(100 * df.isna().mean().mean(), 1), "use_in_phase_02": use})
    return pd.DataFrame(rows).set_index("table")


def missing_report(df):
    """Columns with missing values, their share and the structural reason."""
    miss = df.isna().mean().mul(100).round(1)
    miss = miss[miss > 0].sort_values(ascending=False)

    def reason(col):
        for keys, why in MISSING_REASON:
            if any(k in col for k in keys):
                return why
        return "?"
    return pd.DataFrame({"missing_%": miss, "n_missing": df[miss.index].isna().sum(),
                         "reason": [reason(c) for c in miss.index]})


def constant_columns(df):
    """Columns with a single non-null value: no information for the analysis."""
    return [c for c in df if df[c].nunique(dropna=True) <= 1]


# ---------------------------------------------------------------- cleaning
def clean_analysis_apps(raw, store="apple"):
    """Return (clean table, log of every change). Each step is counted on the raw data."""
    df, log = raw.copy(), []

    def note(step, cols, n, action):
        log.append({"step": step, "columns": cols, "rows_affected": int(n), "action": action})

    # 1. Types: design flags -> bool; page booleans -> nullable boolean (NaN = not observed).
    for col in DESIGN_FLAGS + ["available_us", "has_min_ratings"]:
        df[col] = df[col].eq(True)
    df["available_es"] = df["available_es"].map({True: True, False: False, "True": True, "False": False}).astype("boolean")
    for col in PAGE_BOOL_COLS + [c for c in df if c.startswith("is_free_")]:
        df[col] = df[col].map({True: True, False: False, "True": True, "False": False}).astype("boolean")
    for col in [c for c in df if c.startswith("userRatingCount_")] + ["privacy_track", "privacy_linked", "n_app_events"]:
        df[col] = df[col].astype("Int64")                                   # counts read as float because of NaN
    df["release_date"] = pd.to_datetime(df["release_date"])
    note("types", "flags, is_free_*, page booleans, counts, release_date", len(df),
         "bool / nullable boolean / Int64 / datetime (as in the DB map)")

    # 2. Extra predictors from apps_metadata.
    meta = load_table("apps_metadata", store)[["trackId"] + METADATA_EXTRA]
    df = df.merge(meta, on="trackId", how="left")
    df["isGameCenterEnabled"] = df["isGameCenterEnabled"].eq(True)
    df["min_os_major"] = pd.to_numeric(df["minimumOsVersion"].str.split(".").str[0], errors="coerce")
    df["age_rating"] = df["contentAdvisoryRating"].str.rstrip("+").astype(int)     # 4 / 9 / 12 / 17, ordinal
    note("add", ", ".join(METADATA_EXTRA[1:]) + ", min_os_major, age_rating", len(df),
         "joined from apps_metadata; age_rating (4/9/12/17) replaces contentAdvisoryRating")

    # 3. Non-iOS products (Mac apps reached through developer portfolios).
    mac = df["kind"].ne("software")
    note("drop", "kind", mac.sum(), "drop Mac apps (not iOS)")
    df = df[~mac]

    # 4. Pre-orders: release date after the snapshot -> not released, no ratings, negative age.
    pre = df["release_date"] > SNAPSHOT_DATE[store]
    df["is_preorder"] = pre
    age_cols = [c for c in df if c.startswith(("app_age_days", "days_since_update"))]
    df.loc[pre, age_cols] = np.nan
    note("flag", "is_preorder, app_age_days_*, days_since_update_*", pre.sum(), "flag pre-orders, ages -> NaN; excluded from frames")

    # 5. Same-day releases show -1 days (time-zone lag) -> 0.
    neg = (df[age_cols] < 0).any(axis=1)
    df[age_cols] = df[age_cols].clip(lower=0)
    note("fix", "app_age_days_*, days_since_update_*", neg.sum(), "-1 days -> 0")

    # 6. Average rating of 0 means "no ratings", not a 0-star score.
    for c in ("us", "es"):
        z = df[f"averageUserRating_{c}"].eq(0) & df[f"userRatingCount_{c}"].eq(0)
        df.loc[z, f"averageUserRating_{c}"] = np.nan
        note("fix", f"averageUserRating_{c}", z.sum(), "0 with 0 ratings -> NaN")

    # 7. n_languages = 0 only when the API sent no language list.
    z = df["n_languages"].eq(0)
    df["n_languages"] = df["n_languages"].astype(float).mask(z)
    note("fix", "n_languages", z.sum(), "0 (list not reported) -> NaN")

    # 8. Update frequency is unreliable with a history window shorter than 30 days.
    page = load_table("apps_page_features", store)[["trackId", "history_window_days"]]
    df = df.merge(page, on="trackId", how="left")
    short = df["history_window_days"].lt(30) & df["updates_per_30d"].notna()
    df.loc[short, ["updates_per_30d", "median_days_between_updates"]] = np.nan
    note("fix", "updates_per_30d, median_days_between_updates", short.sum(), "window < 30 days -> NaN")

    # 9. Columns without information.
    const = [c for c in constant_columns(df) if c not in ("snapshot_date", "kind")]
    note("exclude", ", ".join(const), len(df), "constant: kept but marked 'excluded'")

    return df.reset_index(drop=True), pd.DataFrame(log)


def variable_roles(df):
    """Role of every column: id / outcome / predictor / design / robustness (_es) / excluded."""
    roles = {c: r for r, cols in ROLES.items() for c in cols}
    out = {}
    for c in df:
        if c in roles:
            out[c] = roles[c]
        elif c.endswith("_es"):
            out[c] = "robustness"
        else:
            out[c] = "predictor"
    return pd.Series(out, name="role")


# ---------------------------------------------------------------- frames
def analysis_frames(df):
    """Split the clean table into the analysis frames (see DECISIONS.md, sampling).

    All frames keep apps sold in us (outcomes are us-based) and drop pre-orders.
    - catalogue: random sitemap sample, weight `weight_screen` -> the whole store.
    - page_catalogue: random_fill pages, a simple random subsample of the catalogue, weight `weight_screen`.
    - page_strata: stratified pages (50 per stratum E0-E5), compare strata; `weight_stratified` for the catalogue.
    - winners: chart / search / developer / similar apps not in the random sample, no weight.
    """
    base = df[df["available_us"] & ~df["is_preorder"]]
    return {
        "catalogue": base[base["in_random_screen"]],
        "page_catalogue": base[base["page_sample"].eq("random_fill")],
        "page_strata": base[base["page_sample"].eq("stratified")],
        "winners": base[~base["in_random_screen"] & base[WINNER_FLAGS].any(axis=1)],
    }


FRAME_WEIGHT = {"catalogue": "weight_screen", "page_catalogue": "weight_screen",
                "page_strata": "weight_stratified", "winners": None}


def frame_summary(frames):
    """Rows, apps with a page, weight column and Kish effective n of each frame."""
    rows = []
    for name, f in frames.items():
        w = FRAME_WEIGHT.get(name)
        rows.append({"frame": name, "n_apps": len(f), "with_page": int(f["has_page"].sum()),
                     "weight": w or "-", "kish_n_eff": round(kish_n_eff(f[w])) if w else len(f)})
    return pd.DataFrame(rows).set_index("frame")


# ---------------------------------------------------------------- weighted statistics
def kish_n_eff(w):
    """Kish effective sample size: (sum w)^2 / sum w^2."""
    w = pd.Series(w).dropna()
    return w.sum() ** 2 / (w ** 2).sum()


def weighted_mean(x, w):
    """Weighted mean ignoring missing values (proportion if x is boolean)."""
    x, w = pd.Series(x, dtype=float), pd.Series(w, dtype=float)
    ok = x.notna() & w.notna()
    return np.average(x[ok], weights=w[ok]) if ok.any() else np.nan
