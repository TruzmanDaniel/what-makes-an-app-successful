"""functions_extended.py: review aggregation, release-note classifier, update cadence, description features."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import functions_extended as fx  # noqa: E402


def test_clean_review_text_strips_urls_emojis_and_digits():
    assert fx.clean_review_text("LOVE it 😍 see https://x.com v2.0!") == "love it see v"
    assert fx.clean_review_text(None) == ""


def test_review_app_features_reply_shares_and_delay():
    r = pd.DataFrame({"trackId": [1, 1, 1, 2], "rating": [1, 2, 5, 4],
                      "updated": ["2026-11-01", "2026-11-02", "2026-11-03", "2026-11-01"],
                      "has_dev_reply": [True, False, True, False],
                      "reply_date": ["2026-11-04", None, "2026-11-03", None]})
    f = fx.review_app_features(r)
    assert f.loc[1, "n_reviews"] == 3 and f.loc[1, "reply_share"] == 2 / 3
    assert f.loc[1, "reply_share_negative"] == 0.5 and f.loc[1, "reply_share_positive"] == 1.0
    assert f.loc[1, "median_reply_delay_days"] == 1.5  # delays 3 and 0
    assert not f.loc[2, "replies_at_all"] and np.isnan(f.loc[2, "median_reply_delay_days"])


def test_topic_shares_normalises_rows_and_drops_small_apps():
    doc_topic = [[2, 0], [0, 1], [1, 1], [0, 0]]
    s = fx.topic_shares(doc_topic, [1, 1, 1, 2], ["a", "b"], min_reviews=2)
    assert list(s.index) == [1]
    assert np.isclose(s.loc[1, "a"], (1 + 0 + 0.5) / 3) and np.isclose(s.loc[1, "b"], (0 + 1 + 0.5) / 3)


def test_name_topics_by_signature_with_fallback():
    words = {0: ["ads", "ad", "watch"], 1: ["love", "ads", "great"], 2: ["fun", "play", "level"]}
    assert fx.name_topics(words, [("Ads", "ads"), ("Love it", "love")]) == ["Ads", "Love it", "fun / play / level"]


def test_classify_release_note():
    assert fx.classify_release_note("Bug fixes and performance improvements.") == "boilerplate"
    assert fx.classify_release_note("Bug fixes and a new dark mode for the reader") == "feature"
    assert fx.classify_release_note("You can now share playlists with friends and family members.") == "feature"
    assert fx.classify_release_note("v2.1 bug fix") == "boilerplate"
    assert fx.classify_release_note("We're always working on new features, bug fixes, and performance.") == "boilerplate"
    assert fx.classify_release_note("This update introduces fixes and improvements.") == "boilerplate"
    assert fx.classify_release_note("Corrección de errores y mejoras de rendimiento") == "unknown"
    assert fx.classify_release_note("   ") == "empty" and fx.classify_release_note(None) == "empty"


def test_update_features_rates_use_the_observed_window():
    v = pd.DataFrame({"trackId": [1, 1, 1],
                      "version_string": ["1.0", "1.1", "2.0"],
                      "version_date": ["2026-05-26", "2026-08-24", "2026-11-22"],
                      "version_notes": ["Initial release: track habits, set reminders and see weekly charts.",
                                        "Bug fixes", None]})
    f = fx.update_features(v, "2026-11-22").loc[1]
    assert f["cadence_window_days"] == 180 and np.isclose(f["updates_per_year"], 3 / 180 * 365.25)
    assert f["gap_cv"] == 0 and f["boilerplate_share"] == 0.5  # empty note ignored
    assert np.isclose(f["major_bumps_per_year"], 1 / 180 * 365.25) and not f["history_capped"]


def test_update_features_handles_abandoned_apps_with_text_dtype():
    # pandas 3 with pyarrow (installed by streamlit) reads text as the "str" dtype; an app with no version in the
    # 24-month window left an empty str column whose .diff() failed
    v = pd.DataFrame({"trackId": [1, 1], "version_string": pd.Series(["1.0", "2.0"], dtype="str"),
                      "version_date": ["2022-01-10", "2023-06-01"], "version_notes": [None, None]})
    f = fx.update_features(v, "2026-11-22").loc[1]
    assert f["updates_per_year"] == 0 and f["major_bumps_per_year"] == 0


def test_description_features():
    text = "Join millions of users! #1 notes app.\n- Fast sync\n- Dark mode 🌙\nDownload now. Premium free trial."
    f = fx.description_features(text, title="Notes Pro")
    assert f["n_bullets"] == 2 and f["n_emojis"] == 1 and f["n_social_proof"] == 2
    assert f["has_call_to_action"] and f["mentions_subscription"] and not f["has_contact"]
    assert f["title_word_rate"] > 0 and f["non_ascii_share"] == 0
    empty = fx.description_features(None)
    assert empty["n_bullets"] == 0 and np.isnan(empty["mean_word_length"])


def test_paired_cosine_identical_vs_different_vs_missing():
    a = ["track your runs and workouts daily", "photo editor with filters", None]
    b = ["track your runs and workouts daily", "cooking recipes for dinner", "x"]
    s = fx.paired_cosine(a, b, min_df=1)
    assert np.isclose(s[0], 1.0) and s[1] < 0.2 and np.isnan(s[2])


def test_save_results_merges_sections(tmp_path):
    p = tmp_path / "results.json"
    fx.save_results("a", {"x": np.int64(1)}, p)
    r = fx.save_results("b", {"y": 2.5}, p)
    assert r == {"a": {"x": 1}, "b": {"y": 2.5}}


# ---------------------------------------------------------------- 2.8 genre map


def test_play_propensity_factors_and_small_genre_fallback():
    gp = pd.DataFrame({
        "genre_common": ["A"] * 4 + ["B"] * 4 + ["C"] * 2,
        "installs_exact": [1000 * 10] * 8 + [10000, 10000],
        "userRatingCount_global": [100] * 4 + [400] * 4 + [1, 1]})
    p = fx.play_propensity(gp, min_apps=4).set_index("genre")
    assert np.isclose(p.loc["A", "p_g"], 0.01) and np.isclose(p.loc["B", "p_g"], 0.04)
    assert np.isclose(p.loc["A", "factor_g"], p.loc["A", "p_overall"] / 0.01)
    assert p.loc["A", "factor_g"] > p.loc["B", "factor_g"] > 0   # rates less -> larger factor
    assert p.loc["C", "factor_g"] == 1.0                          # fewer than min_apps


def test_weighted_success_and_bootstrap():
    assert np.isclose(fx.weighted_success([5, 50, 500], [1, 1, 2], 50), 3 / 4)
    assert np.isnan(fx.weighted_success([], [], 10))
    b = fx.bootstrap_success(np.array([0, 0, 100, 100]), np.ones(4), (50, 1000), n_boot=100, seed=0)
    assert b[50][0] == 0.5 and b[50][1] <= 0.5 <= b[50][2] and b[1000] == (0.0, 0.0, 0.0)
    assert fx.bootstrap_success(np.array([1, 2]), np.ones(2), (1,), 50, 0) == fx.bootstrap_success(
        np.array([1, 2]), np.ones(2), (1,), 50, 0)  # fixed seed -> reproducible


def _toy_cat():
    n = 6
    return pd.DataFrame({
        "genre_common": ["A"] * n + ["B"] * n,
        "weight_screen": [1, 1, 1, 1, 2, 2] + [1] * n,
        "userRatingCount_us": [0, 5, 20, 2000, 2000, 50] + [0] * 5 + [100],
        "days_since_update_us": [10, 400, 800, 10, 10, 10] + [10] * n,
        "averageUserRating_us": [np.nan, 4.0, 4.0, 4.5, 4.5, 3.0] + [np.nan] * 5 + [4.0],
        "is_free_us": [True, True, False, True, True, True] + [True] * n,
        "release_date": pd.to_datetime(["2023-01-01"] * 12)})


def test_genre_map_table_kish_active_and_percentiles():
    cat = _toy_cat()
    t = fx.genre_map_table(cat, pd.Series({"A": 2.0}), min_apps=3, n_boot=20)
    cuts = fx.store_cutoffs(cat, pd.Series({"A": 2.0}))
    a = t[(t.genre == "A") & (t["mode"] == "users") & (t.cohort == "all") & (t.threshold == "top10")].iloc[0]
    w = np.array([1, 1, 1, 1, 2, 2.0])
    assert np.isclose(a.n_eff, w.sum() ** 2 / (w ** 2).sum())
    assert np.isclose(a.supply_active, 1 + 1 + 2 + 2)  # app 2 (400 days) is not active
    assert np.isclose(a.share_stale_2y, 1 / 8)
    assert np.isclose(a.share_paid, 1 / 8)
    assert a.threshold_pct == 10 and np.isclose(a.threshold_count, cuts["users"]["top10"])
    # success = weighted share with count (ratings x 2) >= the store-wide cutoff
    cnt = np.array([0, 5, 20, 2000, 2000, 50.0]) * 2
    assert np.isclose(a.success_rate, (w * (cnt >= a.threshold_count)).sum() / w.sum())
    pop = t[(t.genre == "A") & (t["mode"] == "popularity") & (t.cohort == "all") & (t.threshold == "top5")].iloc[0]
    raw = np.array([0, 5, 20, 2000, 2000, 50.0])
    assert np.isclose(pop.success_rate, (w * (raw >= pop.threshold_count)).sum() / w.sum())
    assert len(t) == 2 * 2 * 3 * 3
    assert set(t.threshold) == {"top10", "top5", "top1"} and set(t.threshold_pct) == {10, 5, 1}
    full = t[t.cohort.isin(["all", "2022-2025"])]   # 2016-2019 is empty in this toy table -> NaN rates
    assert full["success_lo"].le(full["success_rate"]).all() and full["opportunity_score"].between(0, 1).all()
    assert t[t.cohort == "2016-2019"]["success_rate"].isna().all()


def test_demand_open_is_total_minus_top1_and_score_uses_it():
    n = 150                                            # 1 app = 0.67 % of the weight -> the top 1 % is exactly the biggest app
    cnt = [0.0] * (n - 2) + [100.0, 10000.0]
    cat = pd.DataFrame({
        "genre_common": ["A"] * n + ["B"] * n, "weight_screen": [1.0] * (2 * n),
        "userRatingCount_us": cnt + [50.0] * n, "days_since_update_us": [10] * (n // 2) + [900] * (n // 2) + [10] * n,
        "averageUserRating_us": [4.0] * (2 * n), "is_free_us": [True] * (2 * n),
        "release_date": pd.to_datetime(["2023-01-01"] * (2 * n))})
    t = fx.genre_map_table(cat, pd.Series({"A": 1.0}), min_apps=3, n_boot=10)
    a = t[(t.genre == "A") & (t["mode"] == "users") & (t.cohort == "all") & (t.threshold == "top5")].iloc[0]
    assert np.isclose(a.demand_total, 10100) and np.isclose(a.demand_open, 100)
    assert np.isclose(a.demand_open, a.demand_total * (1 - a.concentration))
    assert np.isclose(a.demand_open_per_active_app, a.demand_open / a.supply_active)
    b = t[(t.genre == "B") & (t["mode"] == "users") & (t.cohort == "all") & (t.threshold == "top5")].iloc[0]
    assert np.isclose(b.demand_open, b.demand_total - 50)   # flat genre: the top 1 % is one app of 50
    assert (t["demand_open"] <= t["demand_total"] + 1e-9).all()
    assert "pct_demand_open_per_active_app" in fx.SCORE_PARTS and "pct_demand_per_active_app" not in t.columns
    sc = t[["pct_supply_active", "pct_demand_open_per_active_app", "pct_success_rate", "pct_concentration"]].mean(axis=1, skipna=False)
    assert np.allclose(sc.dropna(), t.loc[sc.notna(), "opportunity_score"])


def test_store_wide_cutoff_same_across_genres_differs_between_lenses():
    cat = _toy_cat()
    factors = pd.Series({"A": 2.0})
    t = fx.genre_map_table(cat, factors, min_apps=3, n_boot=20)
    for mode in ("users", "popularity"):
        for lab in ("top10", "top5", "top1"):
            c = t[(t["mode"] == mode) & (t.threshold == lab)]["threshold_count"]
            assert c.nunique() == 1                      # same cutoff for every genre and cohort
    u = t[(t["mode"] == "users")].groupby("threshold")["threshold_count"].first()
    p = t[(t["mode"] == "popularity")].groupby("threshold")["threshold_count"].first()
    assert (u != p).any()                                # the lenses count differently
    assert u["top10"] <= u["top5"] <= u["top1"]
    # cutoffs use the whole frame: with min_apps=100 every genre is dropped, cutoffs are still defined
    cuts = fx.store_cutoffs(cat, factors)
    assert np.isclose(cuts["popularity"]["top1"], fa_wq(cat, 0.99))


def fa_wq(cat, q):
    import functions_analysis as fa
    return float(fa.wquantile(cat["userRatingCount_us"].astype(float), cat["weight_screen"].astype(float), q)[0])


def test_pct_rank_inversion_and_quadrants():
    assert list(fx.pct_rank([1, 2, 3, 4])) == [0.25, 0.5, 0.75, 1.0]
    assert list(fx.pct_rank([1, 2, 3, 4], invert=True)) == [1.0, 0.75, 0.5, 0.25]
    q = fx.assign_quadrant([1, 2, 10, 20], [0.9, 0.1, 0.8, 0.2])
    assert list(q) == ["Blue ocean", "Niche", "Battlefield", "Saturated"]


def test_launch_year_table_counts_weighted_launches_and_successes():
    cat = pd.DataFrame({"weight_screen": [1.0, 2.0, 3.0, 4.0], "userRatingCount_us": [10, 500, np.nan, 900],
                        "release_date": pd.to_datetime(["2022-05-01", "2022-06-01", "2023-01-01", "2030-01-01"])})
    t = fx.launch_year_table(cat, 100, years=range(2022, 2025))
    assert t.loc[2022, "launches"] == 3 and t.loc[2022, "successes"] == 2 and np.isclose(t.loc[2022, "share"], 2 / 3)
    assert t.loc[2023, "successes"] == 0 and t.loc[2023, "share"] == 0
    assert t.loc[2024, "launches"] == 0 and np.isnan(t.loc[2024, "share"])   # nothing launched -> NaN, not 0


def _opp_view():
    return pd.DataFrame({
        "genre": ["A", "B", "C", "D"], "quadrant": ["Blue ocean", "Niche", "Battlefield", "Saturated"],
        "n_sample": [100, 200, 300, 400], "supply_active": [10.0, 20.0, np.nan, 400.0],
        "share_active": [0.5] * 4, "share_stale_2y": [0.2] * 4, "demand_per_active_app": [100.0, 50.0, 80.0, 10.0],
        "demand_open_per_active_app": [60.0, 30.0, 40.0, 5.0], "success_rate": [0.2, 0.05, 0.1, 0.02],
        "success_lo": [0.1] * 4, "success_hi": [0.3] * 4, "quality_bar": [4.1, 4.3, 4.5, 4.0],
        "concentration": [0.6] * 4, "share_paid": [0.05] * 4, "opportunity_score": [0.9, 0.5, 0.6, 0.1]})


def test_opportunity_figure_traces_hover_highlight_and_nan_rows():
    v = _opp_view()
    fig = fx.opportunity_figure(v)
    assert len(fig.data) == 2 and "opportunity score" in fig.data[0].hovertemplate
    assert len(fig.data[0].x) == 3   # NaN row dropped
    f2 = fx.opportunity_figure(v, highlight="B")
    assert sum(o >= 0.9 for o in f2.data[0].marker.opacity) == 1
    assert len(fx.opportunity_figure(v, highlight="All genres").data[0].x) == 3


def test_opportunity_figure_on_real_table():
    path = Path(__file__).resolve().parents[1] / "output" / "2.8_genre_map.csv"
    if not path.exists():
        return
    t = pd.read_csv(path)
    v = t[(t["mode"] == "users") & (t["cohort"] == "2022-2025") & (t["threshold"] == "top5")]
    assert len(fx.opportunity_figure(v).data[0].x) > 0


def test_bubble_diameters_shared_scale_and_cap():
    d = np.array([1.0, 4.0, 9.0, 16.0, 400.0])
    o = d / 4                                  # open demand = 25 % of demand -> inner diameter = half the outer
    outer, inner, capped = fx.bubble_diameters(d, o, ref_px=400, cap_px=300, min_px=1)
    assert capped.tolist() == [False, False, False, False, True]
    assert np.allclose(inner[:4], outer[:4] / 2)               # same area scale for both circles
    assert np.isclose(inner[4], outer[4] / 2) and outer[4] == 300  # capped: proportion kept
    assert np.allclose(outer[1] / outer[0], 2)                  # area proportional to demand
