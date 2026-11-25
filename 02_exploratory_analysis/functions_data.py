"""Data loading, preprocessing, analysis frames and weighted statistics for phase 02.

Imported from the phase 02 notebooks. Functions that depend on the store take a `store`
argument ("apple" or "google"); Google Play has its own cleaning (`clean_play_apps`) and the
harmonised columns (`genre_common`, `age_rating`) prepare the cross-store table.
"""
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIRS = {
    "apple": REPO_ROOT / "data" / "apple_app_store",
    "google": REPO_ROOT / "data" / "google_play",
}
CLEAN_FILES = {
    "apple": REPO_ROOT / "data" / "apple_apps_clean.csv",
    "google": REPO_ROOT / "data" / "google_apps_clean.csv",
    "cross": REPO_ROOT / "data" / "cross_store_apps.csv",        # wide: one row per matched app
    "cross_long": REPO_ROOT / "data" / "cross_store_long.csv",   # long: one row per app x store
}
# Types that CSV loses, per store (inspected once on the clean tables).
CLEAN_DTYPES = {
    "apple": {
        "datetime": ["release_date"],
        "Int64": ["userRatingCount_us", "userRatingCount_es", "privacy_track", "privacy_linked", "n_app_events"],
        "boolean": ["is_free_us", "available_es", "is_free_es", "has_in_app_purchases", "has_external_purchases",
                    "is_featured", "editors_choice", "has_video"],
    },
    "google": {
        "datetime": ["release_date", "currentVersionReleaseDate"],
        "Int64": ["userRatingCount_global", "written_review_count_us", "ratings_1", "ratings_2", "ratings_3",
                  "ratings_4", "ratings_5"],
        "boolean": ["data_encrypted", "data_deletable"],
    },
}
SNAPSHOT_DATE = {"apple": pd.Timestamp("2026-11-22")}   # Apple only: Play ages come per row from the scraper

# Columns that describe the sample design: never used as predictors.
DESIGN_COLS = [
    "weight_screen", "weight_stratified", "in_random_screen", "in_random_stratified",
    "in_charts", "in_search", "in_developer", "in_similar", "page_sample", "has_page",
]
WINNER_FLAGS = ["in_charts", "in_search", "in_developer", "in_similar"]
DESIGN_FLAGS = [c for c in DESIGN_COLS if c.startswith(("in_", "has_"))]

# ---------------------------------------------------------------- cross-store naming (see build_cross_store)
CROSS_MATCH = ["package_name", "bundleId", "match_method", "match_score", "searched_by"]   # once, no suffix
CROSS_DESIGN = DESIGN_COLS + ["available_us", "is_preorder"]                                # once, from Apple
# Scope-specific names that stand for the same concept in both stores (scope dropped from the stem).
SCOPE_STEM = {
    "apple": {"averageUserRating_us": "averageUserRating", "price_us": "price", "is_free_us": "is_free",
              "days_since_update_us": "days_since_update", "app_age_days_us": "app_age_days"},
    "google": {"averageUserRating_us": "averageUserRating", "price_us": "price", "is_free_us": "is_free"},
}
# Dropped from the cross table (they stay in the per-store tables).
CROSS_DROP_GOOGLE = ["available", "country", "currency", "snapshot_date", "collected_at"]
CROSS_DROP_APPLE = ["reference_country", "kind", "snapshot_date", "on_google_play"]  # plus every `_es` column; on_google_play is always True here
CROSS_COMPARE = ["genre_agree", "age_agree", "age_diff", "rating_diff", "free_agree", "price_diff", "iap_agree",
                 "reach_pct_apple", "reach_pct_google", "reach_pct_gap", "log_reach_ratio"]
# Concepts with a common name in the long table (one column, `store` tells the origin).
LONG_SHARED = ["averageUserRating", "has_min_ratings", "price", "is_free", "genre_common", "age_rating",
               "share_1_star", "share_5_star", "has_in_app_purchases", "has_video", "description_length",
               "title_length", "release_notes_length", "days_since_update", "app_age_days", "n_similar_apps",
               "n_app_events", "release_date"]


def _cross_dropped(col, store):
    return col in (CROSS_DROP_GOOGLE if store == "google" else CROSS_DROP_APPLE) or (
        store == "apple" and col.endswith("_es"))


def cross_name(col, store):
    """Name of a per-store column in the cross table: `<concept>_<store>` (design / key / matching stay)."""
    if col == "trackId" or col in CROSS_DESIGN or col in CROSS_MATCH:
        return col
    return f"{SCOPE_STEM[store].get(col, col)}_{store}"


def _cross_types():
    """Types that CSV loses in the cross table, derived from the per-store lists (+ new derived columns)."""
    out = {"datetime": [], "Int64": [], "boolean": ["has_min_ratings_google", "free_agree", "iap_agree"]}
    for store in ("apple", "google"):
        for kind, cols in CLEAN_DTYPES[store].items():
            out[kind] += [cross_name(c, store) for c in cols if not _cross_dropped(c, store)]
    return out


def _long_types(cross_types):
    """Long table types: a stem takes the type of its `_apple` / `_google` columns."""
    out = {}
    for kind, cols in cross_types.items():
        stems = {c.rsplit("_", 1)[0] for c in cols if c.endswith(("_apple", "_google"))}
        out[kind] = [c for c in LONG_SHARED if c in stems]
    return out


CLEAN_DTYPES["cross"] = _cross_types()
CLEAN_DTYPES["cross_long"] = _long_types(CLEAN_DTYPES["cross"])

# Page-only variables: NaN = page not scraped ("not observed"), never "does not have".
PAGE_BOOL_COLS = ["has_in_app_purchases", "has_external_purchases", "is_featured", "editors_choice", "has_video"]

# Extra predictors taken from apps_metadata (not in analysis_apps).
METADATA_EXTRA = ["kind", "minimumOsVersion", "isGameCenterEnabled", "n_genres", "n_screenshots_ipad",
                  "title_length", "release_notes_length"]

# Table inventory per store: key and what each table is used for in phase 02.
TABLES = {
    "apple": {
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
    },
    "google": {
        "gp_app_match":          (["trackId"], "matching Apple -> Play (all 45,220 Apple apps)"),
        "gp_apps_metadata":      (["trackId"], "core: listing"),
        "gp_storefront_metrics": (["trackId"], "core: success metrics"),
        "gp_page_features":      (["trackId"], "core: page signals"),
        "gp_apps_text":          (["trackId"], "NLP (later)"),
        "gp_reviews":            (["review_id_hash"], "NLP, RQ6 (later)"),
        "gp_similar_apps":       (["trackId", "position"], "network, RQ5 (later)"),
        "gp_more_by_developer":  (["trackId", "position"], "network, RQ5 (later)"),
        "gp_app_cards":          (["package_name"], "network nodes (later)"),
    },
}

# Why a column can be empty (structural missingness, by design), per store.
MISSING_REASON = {
    "apple": [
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
    ],
    "google": [
        (("weight_screen",), "not in the random sample"),
        (("weight_stratified",), "not in the stratified subsample (300)"),
        (("page_sample",), "page not scraped (only 2,300 apps)"),
        (("averageUserRating", "userRatingCount", "log_rating_count", "written_review_count", "ratings_",
          "share_1_star", "share_5_star", "score_by_device"), "Play hides the rating of small apps"),
        (("iap_",), "no in-app purchases, or price > $999.99 (parse error)"),
        (("release_date", "app_age_days"), "no release date on the page, or update before release"),
        (("release_notes_length",), "no release notes"),
        (("chart_",), "not in a Play chart"),
        (("sellerUrl",), "no website"),
        (("content_descriptors",), "no extra descriptors"),
        (("permission_groups",), "no permissions"),
        (("data_shared_types", "data_collected_types"), "nothing shared/collected"),
        (("version", "min_android"), "varies with device"),
        (("target_sdk",), "not reported on the page"),
        (("data_encrypted", "data_deletable"), "nothing collected nor shared (does not apply)"),
    ],
}

# Role of every column in the analysis (see notebook 1.1), per store.
ROLES = {
    "apple": {
        "id":        ["trackId", "trackName", "bundleId", "artistId", "artistName", "primaryGenreId", "snapshot_date",
                      "reference_country", "release_date", "kind"],
        "outcome":   ["userRatingCount_us", "log_rating_count_us", "averageUserRating_us", "rating_stratum",
                      "has_min_ratings", "share_1_star", "share_5_star", "is_featured", "editors_choice"],
        "design":    DESIGN_COLS + ["available_us", "is_preorder"],
        "robustness": [],   # filled below: every *_es column
        "excluded":  ["has_external_purchases", "minimumOsVersion", "contentAdvisoryRating", "history_window_days"],
    },
    "google": {
        "id":       ["trackId", "package_name", "trackName", "artistId", "artistName", "sellerName", "sellerUrl",
                     "primaryGenreId", "release_date", "currentVersionReleaseDate", "version", "snapshot_date",
                     "collected_at", "developer_country"],
        "outcome":  ["userRatingCount_global", "log_rating_count_global", "written_review_count_us",
                     "averageUserRating_us", "installs_exact", "installs_label", "log_installs", "share_1_star",
                     "share_5_star", "in_play_chart", "chart_rank", "chart_name"],
        "design":   DESIGN_COLS + ["available_us", "is_preorder", "match_method", "match_score", "searched_by"],
        "robustness": [],
        "excluded": ["ratings_1", "ratings_2", "ratings_3", "ratings_4", "ratings_5", "available", "country",
                     "currency", "contentAdvisoryRating", "primaryGenreName", "min_android", "score_by_device",
                     "data_shared_types", "data_collected_types", "permission_groups", "content_descriptors",
                     "genre_common_approx"],
    },
}

# ---------------------------------------------------------------- harmonised columns (Apple = reference)
# Play primaryGenreId -> Apple genre name (Apple's 26 genres are the common taxonomy). All GAME_* -> Games.
GENRE_COMMON = {
    "EDUCATION": "Education", "BUSINESS": "Business", "HEALTH_AND_FITNESS": "Health & Fitness",
    "FINANCE": "Finance", "LIFESTYLE": "Lifestyle", "PRODUCTIVITY": "Productivity",
    "FOOD_AND_DRINK": "Food & Drink", "TRAVEL_AND_LOCAL": "Travel", "SHOPPING": "Shopping",
    "TOOLS": "Utilities", "ENTERTAINMENT": "Entertainment", "SPORTS": "Sports", "MUSIC_AND_AUDIO": "Music",
    "COMMUNICATION": "Social Networking", "SOCIAL": "Social Networking", "MEDICAL": "Medical",
    "MAPS_AND_NAVIGATION": "Navigation", "NEWS_AND_MAGAZINES": "News", "BOOKS_AND_REFERENCE": "Reference",
    "PHOTOGRAPHY": "Photo & Video", "VIDEO_PLAYERS": "Photo & Video", "ART_AND_DESIGN": "Graphics & Design",
    "WEATHER": "Weather", "AUTO_AND_VEHICLES": "Lifestyle", "HOUSE_AND_HOME": "Lifestyle", "BEAUTY": "Lifestyle",
    "PARENTING": "Lifestyle", "DATING": "Social Networking", "EVENTS": "Entertainment", "PERSONALIZATION": "Utilities",
    "LIBRARIES_AND_DEMO": "Developer Tools", "COMICS": "Book",
}
GENRE_COMMON.update({g: "Games" for g in [
    "GAME_PUZZLE", "GAME_SIMULATION", "GAME_CASUAL", "GAME_ACTION", "GAME_BOARD", "GAME_CARD", "GAME_ROLE_PLAYING",
    "GAME_EDUCATIONAL", "GAME_WORD", "GAME_ARCADE", "GAME_STRATEGY", "GAME_CASINO", "GAME_SPORTS", "GAME_ADVENTURE",
    "GAME_TRIVIA", "GAME_RACING", "GAME_MUSIC"]})
# Mappings that are only approximate (flagged in `genre_common_approx`).
GENRE_CONFIRM_MIN = 0.70    # a non-game mapping is "confirmed" if >= 70 % of matched apps share that Apple genre
GENRE_APPROX = {"LIBRARIES_AND_DEMO", "AUTO_AND_VEHICLES", "EVENTS", "PARENTING", "PERSONALIZATION",
                "BOOKS_AND_REFERENCE", "COMMUNICATION", "COMICS", "HOUSE_AND_HOME", "TOOLS", "MAPS_AND_NAVIGATION",
                "BEAUTY", "PRODUCTIVITY"}   # result of `genre_crosswalk` on the matched apps (fallback if no Apple table)
# Play contentAdvisoryRating -> minimum age on Apple's scale (4 / 9 / 12 / 17, plus 18 for adults only).
AGE_COMMON = {"Everyone": 4, "Everyone 10+": 9, "Teen": 12, "Mature 17+": 17, "Adults only 18+": 18}
# Highest real in-app price point (same as Apple IAP max); above it = parse errors.
PLAY_IAP_MAX_USD = 999.99


def _map_strict(series, mapping, what):
    """Map a column with a dict and fail loudly (no silent NaN) on any unknown label."""
    unknown = sorted(set(series.dropna().unique()) - set(mapping))
    if unknown or series.isna().any():
        raise ValueError(f"{what}: no mapping for {unknown} (missing values: {int(series.isna().sum())})")
    return series.map(mapping)


def genre_crosswalk(apple_apps, gp_apps):
    """Check each Play category against the Apple genre of the *same* matched apps.

    `agree_%` = share of the category's apps whose Apple genre is the mapped `genre_common`. Non-game categories
    below `GENRE_CONFIRM_MIN` are approximate (flagged in `genre_common_approx`); `GAME_*` -> Games is a rule.
    """
    m = gp_apps[["trackId", "primaryGenreId"]].merge(apple_apps[["trackId", "primaryGenreName"]], on="trackId")
    m["mapped_to"] = m["primaryGenreId"].map(GENRE_COMMON)
    g = m.groupby("primaryGenreId")
    out = pd.DataFrame({
        "n_apps": g.size(),
        "mapped_to": g["mapped_to"].first(),
        "agree_%": (g.apply(lambda d: (d["mapped_to"] == d["primaryGenreName"]).mean(), include_groups=False) * 100).round(1),
        "top_apple_genre": g["primaryGenreName"].agg(lambda x: x.value_counts().index[0]),
        "top_%": (g["primaryGenreName"].agg(lambda x: x.value_counts(normalize=True).iloc[0]) * 100).round(1),
    })
    game = out.index.str.startswith("GAME_")
    out["status"] = np.where(game, "rule (GAME_* -> Games)",
                             np.where(out["agree_%"] >= 100 * GENRE_CONFIRM_MIN, "✅ confirmed", "⚠️ approximate"))
    return out.sort_values(["status", "agree_%"], ascending=[False, True])


def harmonise_apple(apps):
    """Copy of the clean Apple table with the common genre (Apple is the reference taxonomy)."""
    out = apps.copy()
    out["genre_common"] = out["primaryGenreName"]
    return out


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


def save_clean(df, store):
    """Save the clean table of a store to `data/` (CSV, no index, utf-8) and return the path."""
    path = CLEAN_FILES[store]
    df.to_csv(path, index=False, encoding="utf-8")
    print(f"{path.name}: {len(df):,} rows x {df.shape[1]} cols")
    return path


def load_clean(store):
    """Load the clean table of a store (saved by the 2.1 notebook) with its types restored."""
    df = pd.read_csv(CLEAN_FILES[store], low_memory=False)
    types = CLEAN_DTYPES[store]
    for c in types["datetime"]:
        df[c] = pd.to_datetime(df[c])
    for c in types["Int64"]:
        df[c] = df[c].round().astype("Int64")
    for c in types["boolean"]:
        df[c] = df[c].map({True: True, False: False, "True": True, "False": False}).astype("boolean")
    return df


# ---------------------------------------------------------------- audit
def audit_tables(store="apple"):
    """One row per table: size, key uniqueness, share of empty cells and use in phase 02."""
    rows = []
    for name, (key, use) in TABLES[store].items():
        df = load_table(name, store)
        rows.append({"table": name, "rows": len(df), "cols": df.shape[1], "key": " + ".join(key),
                     "key_unique": not df.duplicated(key).any(), "dup_rows": int(df.duplicated().sum()),
                     "empty_cells_%": round(100 * df.isna().mean().mean(), 1), "use_in_phase_02": use})
    return pd.DataFrame(rows).set_index("table")


def missing_report(df, store="apple"):
    """Columns with missing values, their share and the structural reason."""
    miss = df.isna().mean().mul(100).round(1)
    miss = miss[miss > 0].sort_values(ascending=False)

    def reason(col):
        for keys, why in MISSING_REASON[store]:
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

    # 10. Harmonised columns for the cross-store table (Apple = reference taxonomy).
    df = harmonise_apple(df)
    note("harmonise", "genre_common", len(df), "genre_common = primaryGenreName (reference taxonomy)")

    return df.reset_index(drop=True), pd.DataFrame(log)


def variable_roles(df, store="apple"):
    """Role of every column: id / outcome / predictor / design / robustness (_es) / excluded."""
    roles = {c: r for r, cols in ROLES[store].items() for c in cols}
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


# ---------------------------------------------------------------- Google Play
def clean_play_apps(store="google", apple_apps=None):
    """Return (gp_apps, log): one row per Apple app found on Google Play, with the same log format as Apple."""
    log = []

    def note(step, cols, n, action):
        log.append({"step": step, "columns": cols, "rows_affected": int(n), "action": action})

    # 1. Build: metadata + storefront metrics + page features + matching info, one row per trackId.
    meta = load_table("gp_apps_metadata", store)
    sf = load_table("gp_storefront_metrics", store)
    pf = load_table("gp_page_features", store)
    match = load_table("gp_app_match", store)
    for name, t in (("gp_apps_metadata", meta), ("gp_storefront_metrics", sf), ("gp_page_features", pf)):
        assert not t["trackId"].duplicated().any(), f"{name}: duplicated trackId"
    df = meta.merge(sf.drop(columns=["snapshot_date", "collected_at"]), on=["trackId", "package_name"], how="inner")
    df = df.merge(pf.drop(columns=["has_video", "country", "snapshot_date", "collected_at"]),
                  on=["trackId", "package_name"], how="inner")
    assert len(df) == len(meta), "package_name differs between Play tables"
    df = df.merge(match[["trackId", "match_method", "match_score", "searched_by"]], on="trackId", how="left")
    assert not df["trackId"].duplicated().any()
    note("build", "metadata + storefront + page features + match", len(df),
         "merged on trackId (+ package_name equal); dropped duplicated has_video / country / dates")

    # 2. Rename so that the name says where the number comes from.
    df = df.rename(columns={"userRatingCount": "userRatingCount_global", "log_rating_count": "log_rating_count_global",
                            "written_review_count": "written_review_count_us", "averageUserRating": "averageUserRating_us",
                            "price": "price_us", "is_free": "is_free_us"})
    note("rename", "userRatingCount_global, log_rating_count_global, written_review_count_us, averageUserRating_us, "
         "price_us, is_free_us", len(df),
         "scope in the name: Play rating count is global, the rest comes from the us storefront")
    note("keep", "installs_*, log_installs, app_age_days, days_since_update", len(df),
         "Play-only global installs and store-independent dates keep their names")

    # 3. Types.
    for c in ("release_date", "currentVersionReleaseDate"):
        df[c] = pd.to_datetime(df[c])
    for c in ["userRatingCount_global", "written_review_count_us"] + [f"ratings_{i}" for i in range(1, 6)]:
        df[c] = df[c].round().astype("Int64")
    note("types", "release_date, currentVersionReleaseDate, counts, ratings_1..5", len(df),
         "datetime / Int64 (counts read as float because of NaN)")

    # 4. No rating shown: kept as NaN.
    nr = df["averageUserRating_us"].isna()
    assert not df["averageUserRating_us"].eq(0).any()
    note("keep", "averageUserRating_us, userRatingCount_global, share_*", nr.sum(),
         "no rating shown (Play hides it for small apps): kept NaN; no 0-star averages exist")

    # 5. Data safety: False is "not declared"; with nothing collected nor shared, encryption/deletion do not apply.
    none = ~df["data_collected"] & ~df["data_shared"]
    n_cell = {}
    for c in ("data_encrypted", "data_deletable"):
        df[c] = df[c].astype("boolean")
        fix = none & df[c].eq(False)
        n_cell[c] = int(fix.sum())
        df.loc[fix, c] = pd.NA                                               # True stays True
    n_rows = int(sum(n_cell.values()))
    n_false = int((df["data_encrypted"].eq(False) | df["data_deletable"].eq(False)).sum())
    note("fix", "data_encrypted, data_deletable", n_rows,
         f"no data collected nor shared: False -> NA (does not apply; True kept): cells changed "
         f"encrypted {n_cell['data_encrypted']:,} + deletable {n_cell['data_deletable']:,}; "
         f"elsewhere False = 'not declared' ({n_false:,} rows keep a False)")

    # 6. Inconsistent dates: last update before the release date.
    bad = df["days_since_update"] > df["app_age_days"]
    df.loc[bad, "app_age_days"] = np.nan
    note("fix", "app_age_days", bad.sum(), "update before release -> app_age_days NaN")
    note("keep", "release_date, app_age_days", df["release_date"].isna().sum(), "no release date on the page: age NaN")

    # 7. IAP prices above the Play cap are parsing errors.
    big = (df["iap_min_price"] > PLAY_IAP_MAX_USD) | (df["iap_max_price"] > PLAY_IAP_MAX_USD)
    df.loc[df["iap_min_price"] > PLAY_IAP_MAX_USD, "iap_min_price"] = np.nan
    df.loc[df["iap_max_price"] > PLAY_IAP_MAX_USD, "iap_max_price"] = np.nan
    note("fix", "iap_min_price, iap_max_price", big.sum(), f"> ${PLAY_IAP_MAX_USD} (highest real price point) -> NaN")

    # 8. Derived columns (including the harmonised genre and age).
    df["min_android_major"] = pd.to_numeric(df["min_android"].astype(str).str.extract(r"^(\d+)")[0], errors="coerce")
    df["developer_is_us"] = df["developer_country"].eq("United States")
    df["in_play_chart"] = df["chart_rank"].notna()
    df["genre_common"] = _map_strict(df["primaryGenreId"], GENRE_COMMON, "primaryGenreId -> genre_common")
    if apple_apps is not None:      # data-driven: categories whose mapping the matched apps do not confirm
        approx = set(genre_crosswalk(apple_apps, df).query("status == '⚠️ approximate'").index)
    else:
        approx = GENRE_APPROX
    df["genre_common_approx"] = df["primaryGenreId"].isin(approx)
    df["age_rating"] = _map_strict(df["contentAdvisoryRating"], AGE_COMMON, "contentAdvisoryRating -> age_rating")
    note("add", "min_android_major, developer_is_us, in_play_chart, genre_common, genre_common_approx, age_rating",
         len(df), f"derived; {int(df['genre_common_approx'].sum()):,} apps have an approximate genre mapping")

    # 9. Star histogram is the US mix scaled to the global total.
    note("exclude", "ratings_1..5", int(df["ratings_1"].notna().sum()),
         "US star mix scaled to the global total: only share_1_star / share_5_star are used")

    # 10. Sample-design columns come from the clean Apple table (the Play sample is the Apple sample).
    if apple_apps is not None:
        add = ["trackId"] + DESIGN_COLS + ["available_us", "is_preorder"]
        df = df.merge(apple_apps[add], on="trackId", how="left")
        for c in DESIGN_FLAGS + ["available_us", "is_preorder"]:
            df[c] = df[c].eq(True)
        n_rand, n_chart = int(df["in_random_screen"].sum()), int(df["in_charts"].sum())
        note("join", "design columns, available_us, is_preorder", df["weight_screen"].notna().sum(),
             f"from clean Apple table; Play apps in the random sample: {n_rand:,}, in Apple charts: {n_chart:,}")

    # 11. Constants.
    const = [c for c in ("available", "country", "currency") if c in df]
    note("exclude", ", ".join(const), len(df), "constant: kept but marked 'excluded'")

    return df.reset_index(drop=True), pd.DataFrame(log)


def play_frames(gp_apps):
    """Analysis frames of the Play table: same logic as `analysis_frames`.

    The weights describe *Apple catalogue apps that are also on Play* (the Play sample is the Apple sample),
    not the whole Play store.
    """
    return analysis_frames(gp_apps)


# ---------------------------------------------------------------- cross-store readiness
def harmonised_check(apple_apps, gp_apps):
    """Compare `genre_common` and `age_rating` for the matched apps only (a readiness check, not the union)."""
    a = apple_apps if "genre_common" in apple_apps else harmonise_apple(apple_apps)
    m = a[["trackId", "genre_common", "age_rating"]].merge(
        gp_apps[["trackId", "genre_common", "age_rating"]], on="trackId", suffixes=("_apple", "_google"))

    def share(col, top=None):
        t = pd.DataFrame({"apple_%": m[f"{col}_apple"].value_counts(normalize=True) * 100,
                          "google_%": m[f"{col}_google"].value_counts(normalize=True) * 100}).fillna(0).round(1)
        t = t.sort_values("apple_%", ascending=False)
        return t.head(top) if top else t
    return {"genre": share("genre_common", 12), "age": share("age_rating"),
            "genre_agreement_%": round(100 * (m["genre_common_apple"] == m["genre_common_google"]).mean(), 1),
            "age_agreement_%": round(100 * (m["age_rating_apple"] == m["age_rating_google"]).mean(), 1),
            "n_matched": len(m)}


def union_readiness(apple_apps, gp_apps):
    """Checklist of what must hold before building the cross-store table (values computed, not hardcoded)."""
    rows = []

    def add(item, ok, detail):
        rows.append({"item": item, "status": "✅" if ok else "⚠️", "detail": detail})

    add("trackId unique in both tables", apple_apps["trackId"].is_unique and gp_apps["trackId"].is_unique,
        f"Apple {len(apple_apps):,} rows · Play {len(gp_apps):,} rows")
    miss = int((~gp_apps["trackId"].isin(apple_apps["trackId"])).sum())
    add("all Play trackIds exist in the Apple clean table", miss == 0, f"{miss} Play apps missing in Apple")
    shared = ["averageUserRating_us", "price_us", "is_free_us", "genre_common", "age_rating", "share_1_star",
              "share_5_star", "has_in_app_purchases", "n_similar_apps", "has_video", "description_length",
              "title_length", "release_notes_length", "days_since_update", "app_age_days"]
    apple_name = {"days_since_update": "days_since_update_us", "app_age_days": "app_age_days_us"}
    absent = [c for c in shared if c not in gp_apps or apple_name.get(c, c) not in apple_apps]
    add("same names for shared concepts", not absent,
        f"{len(shared)} concepts checked" + (f"; missing: {', '.join(absent)}" if absent else "")
        + "; Play days_since_update / app_age_days = Apple *_us")
    add("rating count level", False,
        f"Play userRatingCount_global (median {gp_apps['userRatingCount_global'].median():,.0f}) vs Apple "
        f"userRatingCount_us (median {apple_apps['userRatingCount_us'].median():,.0f}): not comparable in level")
    add("n_similar_apps cap", False,
        f"max Play {int(gp_apps['n_similar_apps'].max())} vs Apple {int(apple_apps['n_similar_apps'].max())}: "
        "compare ranks, not levels")
    add("artistId", False, "different ID systems in each store: never compare")
    add("reviews", False, "not comparable as samples (different scrapers and sort orders)")
    return pd.DataFrame(rows).set_index("item")


# ---------------------------------------------------------------- cross-store tables
def build_cross_store(apps, gp, verbose=False):
    """Wide table, one row per matched app (inner join on trackId).

    Sample-design columns appear once (from Apple); matching info once; every other column carries a
    `_apple` / `_google` suffix, with the same stem for the same concept (scope in the name only where the
    level differs: `userRatingCount_us_apple` vs `userRatingCount_global_google`). Comparison columns are derived.
    """
    assert apps["trackId"].is_unique and gp["trackId"].is_unique
    a = apps.set_index("trackId")
    g = gp.set_index("trackId")
    assert g.index.isin(a.index).all(), "Play apps missing in the Apple table"
    a = a.loc[g.index]                                                      # Apple rows of the matched apps
    for c in CROSS_DESIGN:                                                  # design copies must be identical
        same = a[c].eq(g[c]) | (a[c].isna() & g[c].isna())
        assert same.all(), f"design column {c} differs between stores"

    drop_a = [c for c in a if _cross_dropped(c, "apple")]
    drop_g = [c for c in g if _cross_dropped(c, "google")]
    keep_a = [c for c in a if c not in drop_a + CROSS_DESIGN + CROSS_MATCH]
    keep_g = [c for c in g if c not in drop_g + CROSS_DESIGN + CROSS_MATCH]
    ra = a[keep_a].rename(columns={c: cross_name(c, "apple") for c in keep_a})
    rg = g[keep_g].rename(columns={c: cross_name(c, "google") for c in keep_g})
    clash = set(ra) & set(rg)
    assert not clash, f"name clash: {clash}"

    x = pd.concat([ra, rg], axis=1)
    x["has_min_ratings_google"] = (x["userRatingCount_global_google"] >= 10).astype("boolean")   # NA if count unknown
    # Comparison columns.
    x["genre_agree"] = x["genre_common_apple"].eq(x["genre_common_google"])
    x["age_diff"] = x["age_rating_google"] - x["age_rating_apple"]
    x["age_agree"] = x["age_diff"].eq(0)
    both = x["has_min_ratings_apple"].astype(bool) & x["has_min_ratings_google"].fillna(False).astype(bool)
    x["rating_diff"] = (x["averageUserRating_google"] - x["averageUserRating_apple"]).where(both)
    x["free_agree"] = x["is_free_apple"].astype("boolean").eq(x["is_free_google"].astype("boolean"))
    x["price_diff"] = x["price_google"] - x["price_apple"]
    x["iap_agree"] = x["has_in_app_purchases_apple"].astype("boolean").eq(
        x["has_in_app_purchases_google"].astype("boolean"))
    x["reach_pct_apple"] = x["log_rating_count_us_apple"].rank(pct=True)
    x["reach_pct_google"] = x["log_installs_google"].rank(pct=True)
    x["reach_pct_gap"] = x["reach_pct_google"] - x["reach_pct_apple"]
    x["log_reach_ratio"] = (np.log1p(x["userRatingCount_global_google"].astype(float))
                            - np.log1p(x["userRatingCount_us_apple"].astype(float)))

    # Column order: key, design, matching, comparison, shared pairs, Apple-only, Play-only.
    y = pd.concat([a[CROSS_DESIGN], a[["bundleId"]], g[["package_name", "match_method", "match_score", "searched_by"]],
                   x], axis=1)
    pairs = [f"{s}_{st}" for s in sorted(set(c[:-6] for c in x if c.endswith("_apple"))
                                         & set(c[:-7] for c in x if c.endswith("_google")),
                                         key=lambda s: list(x).index(f"{s}_apple")) for st in ("apple", "google")]
    pairs = [c for c in pairs if c not in CROSS_COMPARE]
    only_a = [c for c in x if c.endswith("_apple") and c not in pairs and c not in CROSS_COMPARE]
    only_g = [c for c in x if c.endswith("_google") and c not in pairs and c not in CROSS_COMPARE]
    order = CROSS_DESIGN + ["package_name", "bundleId", "match_method", "match_score", "searched_by"] \
        + CROSS_COMPARE + pairs + only_a + only_g
    cross = y[order].reset_index()
    assert cross.shape[1] == len(set(cross.columns)) and len(cross) == len(g)
    if verbose:
        keep = ("userRatingCount_us", "log_rating_count_us", "userRatingCount_global", "log_rating_count_global",
                "written_review_count_us")
        print("Scope renames (every other column becomes <name>_apple / <name>_google):")
        for s, d in (("apple", a), ("google", g)):
            for c in d:
                if (c in SCOPE_STEM[s] or c in keep) and not _cross_dropped(c, s):
                    print(f"  [{s:<6}] {c} -> {cross_name(c, s)}")
        print(f"\nDropped from Apple ({len(drop_a)}): {', '.join(drop_a)}")
        print(f"Dropped from Google ({len(drop_g)}): {', '.join(drop_g)}")
        print(f"\nColumns: {len(pairs) // 2} shared concepts as pairs · {len(only_a)} Apple-only · "
              f"{len(only_g)} Play-only · {len(CROSS_COMPARE)} comparisons")
    return cross


def cross_store_long(cross):
    """Long table: two rows per matched app (`store` = apple / google) with the shared concepts under one name.

    `log_reach` has a different level per store (Apple: log of the us rating count, Play: log of installs):
    compare stores with `reach_pct`, the percentile rank of each store's own reach.
    """
    parts = []
    for s in ("apple", "google"):
        d = cross[["trackId"] + CROSS_DESIGN].copy()
        d.insert(1, "store", s)
        for c in LONG_SHARED:
            d[c] = cross[f"{c}_{s}"].values
        d["reach_pct"] = cross[f"reach_pct_{s}"].values
        d["log_reach"] = cross["log_rating_count_us_apple" if s == "apple" else "log_installs_google"].values
        parts.append(d)
    out = pd.concat(parts, ignore_index=True)
    types = CLEAN_DTYPES["cross_long"]
    for c in types["boolean"]:
        out[c] = out[c].astype("boolean")
    for c in types["Int64"]:
        out[c] = out[c].round().astype("Int64")
    return out


def cross_check(cross, long, apps=None):
    """Checklist of the cross-store tables (values computed, not hardcoded)."""
    rows = []

    def add(item, ok, detail):
        rows.append({"item": item, "status": "✅" if ok else "⚠️", "detail": detail})

    n = len(cross)
    add("one row per matched app", cross["trackId"].is_unique, f"{n:,} rows · {cross.shape[1]} columns")
    add("long = 2 x wide", len(long) == 2 * n and bool(long.groupby("trackId").size().eq(2).all()),
        f"{len(long):,} rows · {long.shape[1]} columns · stores: {', '.join(sorted(long['store'].unique()))}")
    allowed = set(["trackId"] + CROSS_DESIGN + CROSS_MATCH + CROSS_COMPARE)
    bare = [c for c in cross if c not in allowed and not c.endswith(("_apple", "_google"))]
    add("every other column has a store suffix", not bare, "unsuffixed: " + (", ".join(bare) or "none"))
    stems = {c[:-6] for c in cross if c.endswith("_apple") and c not in CROSS_COMPARE} & {
        c[:-7] for c in cross if c.endswith("_google") and c not in CROSS_COMPARE}
    add("shared concepts come in pairs", len(stems) > 0, f"{len(stems)} concepts with _apple and _google")
    if apps is not None:
        a = apps.set_index("trackId").loc[cross["trackId"]].reset_index(drop=True)
        same = all((cross[c].reset_index(drop=True).eq(a[c]) | (cross[c].isna().reset_index(drop=True) & a[c].isna())).all()
                   for c in CROSS_DESIGN)
        add("design columns = Apple's", same, f"{len(CROSS_DESIGN)} columns, once, no suffix")
    wide_f = {k: len(v) for k, v in analysis_frames(cross).items()}
    long_f = {k: len(v) // 2 for k, v in analysis_frames(long).items()}
    add("analysis_frames works on both tables", wide_f == long_f, ", ".join(f"{k} {v:,}" for k, v in wide_f.items()))
    reach = cross[["reach_pct_apple", "reach_pct_google"]]
    add("reach percentiles in [0, 1]", bool(reach.min().min() >= 0 and reach.max().max() <= 1),
        f"missing: Apple {cross['reach_pct_apple'].isna().sum():,} · Play {cross['reach_pct_google'].isna().sum():,}")
    miss = cross[["rating_diff", "price_diff", "iap_agree", "log_reach_ratio"]].isna().sum()
    add("missing values in comparisons", False, " · ".join(f"{k} {v:,}" for k, v in miss.items()) + f" of {n:,}")
    return pd.DataFrame(rows).set_index("item")


def cross_summary(cross):
    """Comparison columns at a glance: % agreeing (boolean columns) or median (numeric), with apps that have a value."""
    rows = []
    for c in CROSS_COMPARE:
        x = cross[c].dropna()
        if x.dtype == bool or str(x.dtype) == "boolean":
            rows.append({"column": c, "statistic": "% agree", "value": round(100 * x.astype(float).mean(), 1), "n_apps": len(x)})
        else:
            rows.append({"column": c, "statistic": "median", "value": round(float(x.median()), 3), "n_apps": len(x)})
    return pd.DataFrame(rows).set_index("column")


# ---------------------------------------------------------------- selection into Google Play
def add_play_flag(apps, gp):
    """Copy of the Apple clean table with `on_google_play` (bool): was the app found on Google Play?"""
    out = apps.copy()
    out["on_google_play"] = out["trackId"].isin(gp["trackId"])
    return out


def play_coverage(apps):
    """Per frame: share of apps found on Google Play (weighted as in the frame) and median / weighted-mean
    log rating count (us) of found vs not found. Needs `on_google_play` (see `add_play_flag`)."""
    rows = []
    for name, f in analysis_frames(apps).items():
        w = FRAME_WEIGHT[name]
        share = weighted_mean(f["on_google_play"], f[w] if w else np.ones(len(f)))
        med = f.groupby("on_google_play")["log_rating_count_us"].median()
        w_ = f[w] if w else pd.Series(1.0, index=f.index)
        mean = {k: weighted_mean(f.loc[f["on_google_play"].eq(k), "log_rating_count_us"], w_[f["on_google_play"].eq(k)])
                for k in (True, False)}
        rows.append({"frame": name, "n_apps": len(f), "weighting": w or "none",
                     "on_play_%": round(100 * share, 1),
                     "median_log_ratings_found": round(med.get(True, np.nan), 2),
                     "median_log_ratings_not_found": round(med.get(False, np.nan), 2),
                     "mean_log_ratings_found": round(mean[True], 2),
                     "mean_log_ratings_not_found": round(mean[False], 2)})
    return pd.DataFrame(rows).set_index("frame")
