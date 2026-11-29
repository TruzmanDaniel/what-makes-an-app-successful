"""functions_neglect.py (groups, statistics, tables) and charts.py (figures from the saved tables)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import charts  # noqa: E402
import functions_neglect as fn  # noqa: E402


def cross_rows(**cols):
    base = {"userRatingCount_us_apple": 50, "userRatingCount_global_google": 50, "averageUserRating_apple": 4.5,
            "averageUserRating_google": 4.2, "days_since_update_apple": 10, "days_since_update_google": 10,
            "genre_common_apple": "Games", "app_age_days_apple": 400, "app_age_days_google": 500}
    n = max(len(v) if isinstance(v, list) else 1 for v in cols.values()) if cols else 1
    return pd.DataFrame({k: cols.get(k, [v] * n) for k, v in base.items()})


def test_rated_both_needs_ten_ratings_in_each_store_and_computes_gap_and_lag():
    d = fn.rated_both(cross_rows(userRatingCount_us_apple=[50, 9, 50], averageUserRating_google=[4.0, 4.0, None],
                                 days_since_update_google=[200, 10, 10]))
    assert len(d) == 1
    assert np.isclose(d["gap"].iloc[0], -0.5) and d["lag"].iloc[0] == 190 and d["genre"].iloc[0] == "Games"


def test_maintenance_group_definitions():
    ios = pd.Series([10, 10, 400, 400, 100, 10])
    android = pd.Series([20, 400, 10, 400, 10, 150])
    g = fn.maintenance_group(ios, android, fresh=90, stale=180)
    assert g.tolist()[:4] == ["both current", "Android neglected", "iOS neglected", "both stale"]
    assert g.iloc[4:].isna().all()  # 100 d is neither current nor stale; 150 d is not yet neglected


def test_lag_bins_put_the_older_store_on_its_side():
    b = fn.lag_bin(pd.Series([-400, -100, 0, 29, 30, 400]))
    assert b.tolist() == ["iOS ≥ 1 y behind", "iOS 3–6 m behind", "within 1 month", "within 1 month",
                          "Android 1–3 m behind", "Android ≥ 1 y behind"]


def test_bootstrap_intervals_contain_the_mean_and_handle_tiny_samples():
    m, lo, hi = fn.bootstrap_mean_ci(np.arange(100.0))
    assert lo < m < hi and np.isclose(m, 49.5)
    m, lo, hi = fn.bootstrap_mean_ci([1.0, 2.0])
    assert m == 1.5 and np.isnan(lo)
    d, lo, hi = fn.bootstrap_diff_ci(np.full(50, 1.0) + np.linspace(0, .1, 50), np.zeros(50))
    assert lo < d < hi and 1.0 < d < 1.1


def test_group_stats_change_versus_baseline():
    d = pd.DataFrame({"group": ["both current"] * 30 + ["Android neglected"] * 30,
                      "gap": [-0.2] * 30 + [-0.5] * 30, "rating_ios": 4.5, "rating_android": 4.0})
    t = fn.group_stats(d).set_index("group")
    assert list(t.index) == ["both current", "Android neglected"]
    assert np.isclose(t.loc["Android neglected", "change_vs_baseline"], -0.3)
    assert t.loc["both current", "change_vs_baseline"] == 0 and t["reliable"].all()


def test_tables_by_genre_keeps_only_genres_with_enough_apps():
    d = pd.DataFrame({"group": ["both current"] * 150, "gap": -0.2, "rating_ios": 4.5, "rating_android": 4.3,
                      "genre": ["Games"] * 120 + ["Travel"] * 30})
    t = fn.tables_by_genre(d, "group", ["Games", "Travel"], "> 6 months", n_boot=100)
    assert set(t["genre"]) == {fn.ALL, "Games"} and (t["definition"] == "> 6 months").all()


def test_charts_build_from_saved_tables(tmp_path):
    groups = pd.DataFrame({"definition": "> 6 months", "genre": fn.ALL, "group": ["both current", "Android neglected"],
                           "n": [100, 10], "rating_ios": [4.5, 4.4], "rating_android": [4.3, 3.9], "gap_mean": [-0.2, -0.5],
                           "gap_ci_low": [-0.25, -0.8], "gap_ci_high": [-0.15, -0.2], "gap_median": [-0.2, -0.5],
                           "change_vs_baseline": [0, -0.3], "change_ci_low": [0, -0.6], "change_ci_high": [0, 0.0],
                           "reliable": [True, False]})
    lag = groups.drop(columns="definition").assign(group=["within 1 month", "Android ≥ 1 y behind"])
    counts = pd.DataFrame({"definition": ["> 6 months"], "genre": ["Games"], "both current": [100]})
    for name, df in (("groups", groups), ("lag_curve", lag), ("genre_counts", counts)):
        fn.save_table(df, name, tmp_path)
    t = charts.load_tables(tmp_path)
    assert charts.genres(t) == [fn.ALL]
    assert len(charts.slopegraph(t["groups"]).data) == 2
    assert len(charts.gap_chart(t["groups"]).data) == 1
    assert len(charts.lag_curve(t["lag_curve"]).data) == 2
    assert len(charts.counts_table(t["genre_counts"]).data) == 1
    assert json.loads((tmp_path / "groups.json").read_text(encoding="utf-8"))[1]["group"] == "Android neglected"
