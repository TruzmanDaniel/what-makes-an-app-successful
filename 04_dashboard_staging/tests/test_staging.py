"""tables.py (aggregations) and charts.py (figures for every filter value the dashboard can send)."""
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

STAGING = Path(__file__).resolve().parents[1]
ROOT = STAGING.parent
sys.path.insert(0, str(STAGING))
import staging_charts as charts  # noqa: E402
import tables  # noqa: E402  (puts the analysis folders on sys.path)

OUT = STAGING / "output"
STORES = ["Both", "App Store", "Google Play"]


def test_palette_mirrors_the_dashboard_theme():
    theme = (ROOT / "04_dashboard" / "core" / "theme.py").read_text()
    def hexes(name):
        return re.search(rf"^{name}\s*=\s*(.+)$", theme, re.M).group(1)
    assert f'"{charts.APPLE}", "{charts.GOOGLE}"' in hexes("APPLE, GOOGLE")
    assert f'"{charts.ORANGE}"' in hexes("ORANGE")
    assert f'"{charts.MUTED}"' in hexes("TEXT, TEXT_2, MUTED, ACCENT") and f'"{charts.ACCENT}"' in hexes("TEXT, TEXT_2, MUTED, ACCENT")


def test_default_view_mirrors_2_8():
    import functions_extended as fx
    assert charts.DEFAULT_VIEW_2_8 == fx.DEFAULT_VIEW


def test_lorenz_points():
    flat = tables.lorenz_points(np.ones(100), np.ones(100))
    assert np.allclose(flat["share_apps"], flat["share_total"])
    skew = tables.lorenz_points(np.r_[np.zeros(99), 100.0], np.ones(100))
    assert np.isclose(tables.top_share_from_lorenz(skew), 1.0)
    assert skew["share_total"].is_monotonic_increasing and skew["share_total"].iloc[-1] == 1


def test_store_gap_random_rule():
    genres = ["A", "B", "C", "D"]
    every = pd.DataFrame({"median_gap": [5.0, -6.0, 3.0, -4.0], "ci_low": [2.0, -9.0, -1.0, -7.0],
                          "ci_high": [8.0, -3.0, 6.0, -1.0], "n": 100}, index=pd.Index(genres, name="level"))
    rand = pd.DataFrame({"median_gap": [4.0, 1.0, 5.0], "n": 30}, index=pd.Index(["A", "B", "C"], name="level"))
    sf = SimpleNamespace(MIN_EFFECT=2, build_gap_table=lambda c, a: pd.DataFrame({"random": [True]}),
                         group_gap=lambda d, by, gap, min_n=30: rand if min_n == 20 else every)
    t = tables.store_gap_random(sf, None, None).set_index("genre")
    # A: significant, same sign, >= 2 · B: sign flips · C: all-apps CI includes 0 · D: no random apps
    assert t["robust"].to_dict() == {"A": True, "B": False, "C": False, "D": False}
    assert t.loc["B", "leans_to"] == "App Store" and np.isnan(t.loc["D", "median_gap_random"])


# ---------------------------------------------------------------- charts on the real tables

@pytest.fixture(scope="module")
def t():
    ext = ROOT / "02_extended_analysis" / "output"
    return {"conc": pd.read_csv(OUT / "concentration.csv"), "win": pd.read_csv(OUT / "winners_by_genre.csv"),
            "imp": pd.read_csv(OUT / "importance.csv"), "cad": pd.read_csv(OUT / "cadence_by_stratum.csv"),
            "comp": pd.read_csv(OUT / "rating_complaints.csv"), "gap": pd.read_csv(OUT / "store_gap_random.csv"),
            "truly": pd.read_csv(OUT / "truly_by_genre.csv"),
            "map": pd.read_csv(ext / "2.8_genre_map.csv"), "iap": pd.read_csv(ext / "2.10_genre_x_has_iap.csv"),
            "video": pd.read_csv(ext / "2.10_genre_x_has_video.csv"),
            "neglect": pd.read_csv(ROOT / "02_platform_neglect" / "output" / "groups.csv")}


@pytest.mark.parametrize("store", STORES)
def test_store_filtered_charts(t, store):
    n = 1 if store != "Both" else 2
    assert len(charts.concentration_curve(t["conc"], store).data) == 1 + n       # + equal-share line
    assert len(charts.top_share_curve(pd.read_csv(OUT / "top_share.csv"), store).data) == n
    assert len(charts.winners_vs_typical(t["win"], store).data) == n
    assert len(charts.importance_bars(t["imp"], "Reach", store).data) == n
    assert len(charts.importance_bars(t["imp"], "Truly successful", store).data) == n
    quality = charts.importance_bars(t["imp"], "Quality", store)
    assert len(quality.data) == (0 if store == "Google Play" else 1)             # Play rating model is not shown
    assert len(charts.success_by_genre(t["map"], store).data) == 1
    assert len(charts.truly_by_genre(t["truly"], store).data) == n
    assert len(charts.update_cadence(t["cad"], store).data) == 1


def test_genre_filtered_charts_for_every_genre(t):
    for genre in [charts.ALL] + sorted(t["map"]["genre"].unique()):
        assert len(charts.success_by_genre(t["map"], "Both", genre).data) == 1
        assert len(charts.opportunity_map(t["map"], genre).data) == 1
        assert len(charts.store_gap_by_genre(t["gap"], genre).data) == 1
    for genre in t["neglect"]["genre"].unique():
        for threshold in ("> 6 months", "> 1 year"):
            assert len(charts.neglect_slopegraph(t["neglect"], genre, threshold).data) >= 1
            assert len(charts.neglect_gap(t["neglect"], genre, threshold).data) == 1


def test_market_filters_select_every_2_8_view(t):
    for lens in charts.VIEW_LENS:
        for cohort in ("All apps", "Launched last 2 years"):         # the Market page's options
            for threshold in ("Top 10 %", "Top 5 %"):
                view = charts.view_from_filters(lens, cohort, threshold)
                fig = charts.opportunity_map(t["map"], charts.ALL, view)
                assert len(fig.data[0].x) == t["map"]["genre"].nunique()
                assert len(charts.success_by_genre(t["map"], "Both", charts.ALL, view).data[0].x) == t["map"]["genre"].nunique()


def test_neglect_charts_fall_back_to_all_genres(t):
    fig = charts.neglect_slopegraph(t["neglect"], "Not a genre")
    assert len(fig.data) == 4 and "showing all genres" in fig.layout.annotations[0].text
    assert len(charts.neglect_gap(t["neglect"], "Not a genre").data) == 1


def test_store_fit_for_every_genre_and_choice(t):
    for genre in t["gap"]["genre"]:
        for iap in (False, True):
            for video in (False, True):
                fig = charts.store_fit(t["gap"], t["iap"], t["video"], genre, iap, video)
                assert len(fig.data) == 1 and len(fig.data[0].x) >= 1
    assert len(charts.store_fit(t["gap"], t["iap"], t["video"], "Not a genre").data) == 0


def test_rating_complaints_orders_complaints_first(t):
    fig = charts.rating_complaints(t["comp"])
    x = np.asarray(fig.data[0].x)
    assert (np.diff(x) >= 0).all() and x[0] < 0 < x[-1]


def test_client_versions_of_drivers_and_market_charts(t):
    """Dani's dashboard review: importance on a 0–100 scale with arrows, neglect cost per store, robust genres only."""
    for genre in t["neglect"]["genre"].unique():
        for threshold in t["neglect"]["definition"].unique():
            assert len(charts.neglect_cost(t["neglect"], genre, threshold).data) == 1
    assert len(charts.neglect_cost(t["neglect"], "Not a genre").data) == 1
    robust = charts.store_gap_by_genre(t["gap"], charts.ALL, only_robust=True)
    assert len(robust.data[0].y) == int(t["gap"]["robust"].sum())
    one_more = t["gap"].loc[~t["gap"]["robust"], "genre"].iloc[0]
    assert len(charts.store_gap_by_genre(t["gap"], one_more, only_robust=True).data[0].y) == len(robust.data[0].y) + 1
    for lens in ["Reach", "Truly successful"]:
        fig = charts.importance_bars(t["imp"], lens, "Both")
        assert max(max(v for v in tr.x if v == v) for tr in fig.data) == 100
        assert all(a in ("↑", "↓", "–", "") for tr in fig.data for a in tr.text)
    assert list(charts.update_cadence(t["cad"]).data[0].x) == list(charts.STRATUM_WORDS.values())
