"""Build the staging tables and check them against the numbers printed in the analysis notebooks.

Run from the repo root (needs the local data/ and the clean tables of 2.1):
    .venv/bin/python 04_dashboard_staging/build.py

Writes small aggregated CSVs to 04_dashboard_staging/output/ (no app-level rows) plus checks.json.
Stops with an error if a recomputed number does not match its notebook.
"""
import json
import sys
import warnings
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tables  # noqa: E402  (also puts the analysis folders on sys.path)

import functions_analysis as fa  # noqa: E402
import functions_data as fd  # noqa: E402
import functions_extended as fx  # noqa: E402
import functions_store_fit as sf  # noqa: E402

warnings.filterwarnings("ignore")
OUT = HERE / "output"

# Numbers printed in the notebooks (cell outputs), which the rebuilt tables must reproduce.
EXPECTED = {
    "top1_ratings_apple": 0.95,     # 2.2 cell 8: top 1 % of apps hold 95 % of US ratings
    "top1_installs_play": 0.86,     # 2.2 cell 8: 86 % of installs
    "games_winner_ratio_apple": 1.95, "games_winner_ratio_play": 2.98,   # 2.2 cell 30
    "r2_reach_per_year_apple": 0.258, "r2_reach_per_year_play": 0.311,   # 2.2 cell 37
    "r2_rating_apple": 0.081, "r2_rating_play": -0.027,                  # 2.2 cell 39
    "auc_truly_apple": 0.827, "auc_truly_play": 0.792,                   # 2.2 cell 46 (quality from >= 10 ratings)
    "truly_share_apple": 0.108, "truly_share_play": 0.097,               # 2.2 README (>= 10 ratings)
    "e5_updates_per_year": 12.02, "e0_updates_per_year": 1.50,           # 2.4 §3
    "broken_after_update_low": 0.205, "broken_after_update_high": 0.094,  # 2.3 §2.1
    # 2.10 §3.7 printed random-only medians: Games +8.3, Finance -9.9 (spot checks of the recomputation)
    "random_median_games": 8.3, "random_median_finance": -9.9,
    # robust rule applied to those printed medians; the review note listed 5 of them (without Sports, -3.3)
    "robust_genres": {"Health & Fitness", "Food & Drink", "Finance", "Shopping", "Games", "Sports"},
}


def check(name, got, expected, tol=0.006):
    ok = got == expected if isinstance(expected, set) else abs(got - expected) <= tol
    print(f"  {'OK ' if ok else 'BAD'} {name}: {got if not isinstance(got, float) else round(got, 3)} (notebook: {expected})")
    return ok


def main():
    OUT.mkdir(exist_ok=True)
    apps = fa.with_rating_rule(fd.load_clean("apple"), "apple")
    gp = fa.with_rating_rule(fd.load_clean("google"), "google")
    frames, gp_frames = fd.analysis_frames(apps), fd.play_frames(gp)
    cat, gcat = frames["catalogue"], gp_frames["catalogue"]
    results, ok = {}, []

    print("#1 concentration")
    conc = tables.concentration(cat, gcat)
    conc.to_csv(OUT / "concentration.csv", index=False)
    for store, key in (("App Store", "top1_ratings_apple"), ("Google Play", "top1_installs_play")):
        results[key] = tables.top_share_from_lorenz(conc[conc.store == store])
        ok.append(check(key, results[key], EXPECTED[key], tol=0.01))
    tops = tables.top_shares(cat, gcat)
    tops.to_csv(OUT / "top_share.csv", index=False)
    tables.entry_thresholds(cat, gcat).to_csv(OUT / "entry_thresholds.csv", index=False)
    for store, key in (("App Store", "top1_ratings_apple"), ("Google Play", "top1_installs_play")):
        ok.append(check(key + " (exact)", float(tops.query("store == @store and top == 0.01").share.iloc[0]),
                        EXPECTED[key], tol=0.01))

    print("#6 winners vs catalogue")
    win = tables.winners_by_genre(fa, frames, gp_frames)
    win.to_csv(OUT / "winners_by_genre.csv", index=False)
    for store, key in (("App Store", "games_winner_ratio_apple"), ("Google Play", "games_winner_ratio_play")):
        results[key] = float(win.query("store == @store and genre == 'Games'")["ratio"].iloc[0])
        ok.append(check(key, results[key], EXPECTED[key], tol=0.011))

    print("truly successful by genre (2.2 §9.5)")
    labels = tables.truly_labels(fa, fd, cat, gcat)
    truly = tables.truly_by_genre(cat, gcat, labels)
    truly.to_csv(OUT / "truly_by_genre.csv", index=False)
    overall = truly[truly.genre == "All genres"].set_index("store")["share_truly"]
    for store, key in (("App Store", "truly_share_apple"), ("Google Play", "truly_share_play")):
        results[key] = float(overall[store])
        ok.append(check(key, results[key], EXPECTED[key], tol=0.0015))

    print("#7 / #8 importance (three lenses)")
    imp = tables.importance(fa, cat, gcat, labels)
    imp.to_csv(OUT / "importance.csv", index=False)
    score = imp.groupby(["lens", "store"])["score"].first()
    for (lens, store), key in ((("Reach", "App Store"), "r2_reach_per_year_apple"), (("Reach", "Google Play"), "r2_reach_per_year_play"),
                               (("Quality", "App Store"), "r2_rating_apple"), (("Quality", "Google Play"), "r2_rating_play"),
                               (("Truly successful", "App Store"), "auc_truly_apple"),
                               (("Truly successful", "Google Play"), "auc_truly_play")):
        results[key] = float(score[(lens, store)])
        ok.append(check(key, results[key], EXPECTED[key], tol=0.0015))

    print("#17 update cadence")
    cad = tables.cadence_by_stratum(fd, fx, apps)
    cad.to_csv(OUT / "cadence_by_stratum.csv", index=False)
    med = cad.set_index("rating_stratum")["updates_per_year"]
    for stratum, key in (("E5", "e5_updates_per_year"), ("E0", "e0_updates_per_year")):
        results[key] = float(med[stratum])
        ok.append(check(key, results[key], EXPECTED[key], tol=0.02))

    print("#15 what hurts the rating (NMF, ~10 s)")
    comp = tables.rating_complaints(fd, fx, gcat)
    comp.to_csv(OUT / "rating_complaints.csv", index=False)
    row = comp.set_index("topic").loc["Broken after update / won't open"]
    for col, key in (("share_low_rated", "broken_after_update_low"), ("share_high_rated", "broken_after_update_high")):
        results[key] = float(row[col])
        ok.append(check(key, results[key], EXPECTED[key], tol=0.0015))
    results["complaints_n"] = comp.attrs

    print("#63 robust genres (random apps only)")
    rob = tables.store_gap_random(sf, fd.load_clean("cross"), fd.load_clean("apple"))
    med_r = rob.set_index("genre")["median_gap_random"]
    for genre, key in (("Games", "random_median_games"), ("Finance", "random_median_finance")):
        results[key] = float(med_r[genre])
        ok.append(check(key, results[key], EXPECTED[key], tol=0.06))
    rob.to_csv(OUT / "store_gap_random.csv", index=False)
    results["robust_genres"] = sorted(rob.loc[rob["robust"], "genre"])
    ok.append(check("robust_genres", set(results["robust_genres"]), EXPECTED["robust_genres"]))

    (OUT / "checks.json").write_text(json.dumps({"all_match": bool(np.all(ok)), "values": results}, indent=2,
                                                default=lambda v: v.item() if hasattr(v, "item") else str(v)))
    print(f"\n{sum(ok)}/{len(ok)} checks match the notebooks · tables in {OUT}")
    if not all(ok):
        sys.exit(1)


if __name__ == "__main__":
    main()
