"""Data loading, analysis frames and weighted statistics for phase 02 (exploratory analysis).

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

# Columns that describe the sample design: never used as predictors.
DESIGN_COLS = [
    "weight_screen", "weight_stratified", "in_random_screen", "in_random_stratified",
    "in_charts", "in_search", "in_developer", "in_similar", "page_sample", "has_page",
]
WINNER_FLAGS = ["in_charts", "in_search", "in_developer", "in_similar"]


def load_analysis_apps(store="apple"):
    """Load the one-row-per-app analysis table of a store."""
    path = DATA_DIRS[store] / "analysis_apps.csv"
    df = pd.read_csv(path, low_memory=False)
    # Flags can come back as object when they have NaN: make them clean booleans.
    for col in DESIGN_COLS + ["available_us", "available_es", "has_min_ratings"]:
        if col in df and col not in ("weight_screen", "weight_stratified", "page_sample"):
            df[col] = df[col].eq(True)
    # Apps released on the collection day show -1 days (time-zone lag): treat as 0.
    for col in [c for c in df if c.startswith(("app_age_days", "days_since_update"))]:
        df[col] = df[col].clip(lower=0)
    return df


def analysis_frames(df):
    """Split the table into the analysis frames (see DECISIONS.md, sampling).

    - catalogue: random sitemap sample, weighted with `weight_screen` -> population estimates.
    - page_random: random apps with a scraped page (stratified + random_fill) -> page variables.
    - winners: chart / search / developer / similar apps not in the random sample, no weight.
    """
    return {
        "catalogue": df[df["in_random_screen"]],
        "page_random": df[df["has_page"] & df["page_sample"].isin(["stratified", "random_fill"])],
        "winners": df[~df["in_random_screen"] & df[WINNER_FLAGS].any(axis=1)],
    }


def frame_summary(frames):
    """Rows, share of apps with a page and Kish effective n of each frame."""
    rows = []
    for name, f in frames.items():
        w = f["weight_screen"] if name == "catalogue" else None
        rows.append({
            "frame": name,
            "n_apps": len(f),
            "with_page": int(f["has_page"].sum()),
            "weighted": w is not None,
            "kish_n_eff": round(kish_n_eff(w)) if w is not None else len(f),
        })
    return pd.DataFrame(rows).set_index("frame")


def kish_n_eff(w):
    """Kish effective sample size: (sum w)^2 / sum w^2."""
    w = pd.Series(w).dropna()
    return w.sum() ** 2 / (w ** 2).sum()


def weighted_mean(x, w):
    """Weighted mean ignoring missing values (proportion if x is boolean)."""
    x, w = pd.Series(x, dtype=float), pd.Series(w, dtype=float)
    ok = x.notna() & w.notna()
    return np.average(x[ok], weights=w[ok]) if ok.any() else np.nan
