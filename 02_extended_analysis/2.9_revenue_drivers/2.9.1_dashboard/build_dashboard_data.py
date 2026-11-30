"""Build the small data files the 2.9 dashboard reads (run once, from this folder: python build_dashboard_data.py).

The dashboard must load fast, so it never touches the full project data. This script joins, for every chart app
(groups A, B, C of notebook 2.9), the variables a developer knows before launch and saves:

  dashboard_apps.csv     one row per chart app: genre, group, chart ranks, how it charges, price range, listing
                         variables, and (investor tab / targets only) US ratings, years on the store, days since update
  dashboard_genres.csv   one row per genre: the numbers behind the money map (copied from ../output)
  dashboard_model.json   the developer model of 2.9.2 (logistic, scored in plain Python) for the main chart

Run 2.9.2_ml_model.ipynb first: dashboard_apps.csv gets each app's `score` (likeness to the earners) from
../2.9.2_ml_model/output/2.9.2_two_ways.csv. Without it the main chart is skipped.
"""
import sys
from pathlib import Path

import shutil

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))                         # functions_revenue
import functions_revenue as fr                               # noqa: E402  (also adds 02_exploratory_analysis)
import functions_data as fd                                  # noqa: E402

KEEP = ["trackId", "trackName", "artistId", "artistName", "genre", "group", "rank_grossing", "rank_free", "price_us",
        "model", "userRatingCount_us", "app_age_years", "days_since_update_us",
        "has_iap_google", "has_ads_google", "iap_min_google", "iap_max_google", "has_subscription",
        "title_length", "description_length", "n_screenshots_iphone", "n_languages", "size_mb"]


def main():
    groups = pd.read_csv(fr.OUT / "2.9_revenue_groups.csv")  # A / B / C + monetisation (notebook section 4)
    apple = fd.load_clean("apple")
    groups["model"] = fr.money_model(groups)
    iap = fd.load_table("apps_iap", "apple").query("country == 'us'")
    groups = groups.merge(fr.subscription_flags(iap), left_on="trackId", right_index=True, how="left")
    apps = fr.add_profile(groups, apple).merge(apple[["trackId", "artistName"]], on="trackId", how="left")[KEEP]
    ml_out = HERE.parent / "2.9.2_ml_model" / "output"
    if (ml_out / "2.9.2_two_ways.csv").exists():
        scores = pd.read_csv(ml_out / "2.9.2_two_ways.csv")[["trackId", "score"]]
        apps = apps.merge(scores, on="trackId", how="left")
        shutil.copy(ml_out / "2.9.2_model_developer.json", HERE / "dashboard_model.json")
    apps.to_csv(HERE / "dashboard_apps.csv", index=False)
    genres = pd.read_csv(fr.OUT / "2.9_genre_money.csv")
    genres.to_csv(HERE / "dashboard_genres.csv", index=False)
    print(f"dashboard_apps.csv: {len(apps):,} apps · dashboard_genres.csv: {len(genres)} genres")


if __name__ == "__main__":
    main()
