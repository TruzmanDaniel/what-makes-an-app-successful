"""match_apple.py: name normalisation, match scoring, crawl order, and the crosswalk in build_tables."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_tables as bt  # noqa: E402
import match_apple as ma  # noqa: E402


def test_normalize_title_keeps_the_brand():
    assert ma.normalize_title("Evernote: AI Notes & Notebook") == "evernote"
    assert ma.normalize_title("Booking.com - Hotels and more") == "booking com"
    assert ma.normalize_title("WeatherBug | Weather Forecast") == "weatherbug"
    assert ma.normalize_title(None) == ""


def test_normalize_developer_drops_company_suffixes():
    assert ma.normalize_developer("Evernote Corporation") == "evernote"
    assert ma.normalize_developer("Supercell Oy") == "supercell"
    assert ma.normalize_developer("Spotify AB") == "spotify"


def test_score_match_verifies_on_domain_title_or_developer():
    apple = {"trackName": "Evernote: AI Notes", "artistName": "Evernote Corporation", "sellerName": "Evernote Corp",
             "sellerUrl": "http://www.evernote.com"}
    same = ma.score_match(apple, {"title": "Evernote - Note Organizer", "developer": "Evernote Corporation",
                                  "developer_website_domain": "evernote.com"})
    assert same["verified"] and same["same_website_domain"] and same["title_similarity"] == 1.0
    other = ma.score_match(apple, {"title": "Flashlight Pro", "developer": "Random Tools Ltd",
                                   "developer_website_domain": "randomtools.io"})
    assert not other["verified"] and not other["same_website_domain"]
    missing = ma.score_match({**apple, "sellerUrl": float("nan")}, {"title": "X", "developer": "Y",
                                                                    "developer_website_domain": float("nan")})
    assert missing["same_website_domain"] is False


def test_valid_package_rejects_non_android_names():
    assert ma.valid_package("com.Epocrates.Rx") and ma.valid_package("jp.co.app_1")
    assert not ma.valid_package("evernote") and not ma.valid_package("com.app-name") and not ma.valid_package(None)


def test_priority_tiers_order_and_shuffle_is_reproducible():
    flags = dict(in_charts=False, in_random_stratified=False, in_search=False, in_developer=False, in_similar=False,
                 in_random_screen=True, page_sample=None)
    rows = [dict(flags, trackId=i, bundleId=f"a.b{i}") for i in range(6)]
    rows[4].update(in_charts=True)
    rows[2].update(in_search=True)
    tiers = ma.priority_tiers(pd.DataFrame(rows))
    assert tiers.tier.tolist() == [1, 2, 3, 3, 3, 3] and tiers.trackId.tolist()[:2] == [4, 2]
    assert tiers.trackId.tolist() == ma.priority_tiers(pd.DataFrame(rows)).trackId.tolist()


def test_apple_matches_crosswalk_found_lowercase_and_not_found():
    apple = pd.DataFrame({"trackId": [1, 2, 3], "bundleId": ["com.a.App", "com.b", "com.Gone"],
                          "trackName": ["App A", "B", "Gone"], "artistName": ["A Inc", "B", "G"],
                          "sellerName": ["A Inc", "B", "G"], "sellerUrl": ["https://a.com", None, None]})
    app_rows = pd.DataFrame({"app_id": ["com.a.app", "com.b"], "discovered_via": ["apple:1", "apple:2"],
                             "title": ["App A", "Bee"], "developer": ["A Inc", "Someone"],
                             "developer_website_domain": ["a.com", None], "snapshot_date": "2026-11-22"})
    errors = pd.DataFrame({"stage": "app", "target": ["com.a.App", "com.Gone", "com.gone"],
                           "discovered_via": ["apple:1", "apple:3", "apple:3"], "status": 404,
                           "snapshot_date": "2026-11-22"})
    m = bt.apple_matches(app_rows, errors, apple).set_index("apple_trackId")
    assert m.loc[1, "match_method"] == "bundle_id_lowercase" and m.loc[1, "verified"]
    assert m.loc[2, "match_method"] == "bundle_id"
    assert m.loc[3, "match_method"] == "not_found" and pd.isna(m.loc[3, "trackId"])
    assert len(m) == 3


# ------------------------------------------------------------ fallbacks: bundleId rewrites and developer titles

from types import SimpleNamespace  # noqa: E402

import package_names as pn  # noqa: E402
import spider as sp  # noqa: E402


def test_package_candidates_start_with_the_bundle_id_then_rewrites():
    assert pn.package_candidates("com.ss.iphone.tt.creator")[:2] == ["com.ss.iphone.tt.creator", "com.ss.android.tt.creator"]
    assert "com.mymixtapez" in pn.package_candidates("com.mymixtapez.ios")
    assert "com.foo.app" in pn.package_candidates("com.foo.appiOS")
    assert pn.package_candidates("com.adobe.Adobe-Reader")[0] == "com.adobe.AdobeReader"  # invalid id never tried
    assert "com.adobe.adobe_reader" in pn.package_candidates("com.adobe.Adobe-Reader")
    assert pn.package_candidates("evernote") == [] and pn.package_candidates(None) == []


def test_package_candidates_leave_ordinary_words_alone():
    assert pn.package_candidates("com.acme.studios") == ["com.acme.studios"]
    assert pn.package_candidates("com.bio.radio") == ["com.bio.radio"]


def test_candidate_method():
    assert pn.candidate_method("com.A.b", "com.A.b") == "bundle_id"
    assert pn.candidate_method("com.A.b", "com.a.b") == "bundle_id_lowercase"
    assert pn.candidate_method("com.x.iphone", "com.x.android") == "bundle_id_rewrite"
    assert pn.candidate_method("com.x.iphone", "org.other.app") is None


def test_spider_tries_the_next_candidate_after_a_404():
    spider = sp.GooglePlaySpider(snapshot="2026-11-22")
    request = spider.app_request("com.x.iphone", 0, 0, None, "apple:7", fallbacks=["com.x.android", "com.x"])
    failure = SimpleNamespace(request=request, value=SimpleNamespace(response=SimpleNamespace(status=404)),
                              check=lambda *_: True)
    error, retry = list(spider.app_failed(failure))
    assert error["status"] == 404 and error["discovered_via"] == "apple:7"
    assert retry.cb_kwargs["app_id"] == "com.x.android" and retry.cb_kwargs["fallbacks"] == ["com.x"]
    assert retry.cb_kwargs["discovered_via"] == "apple:7"


def test_developer_candidates_same_developer_same_title_and_numbers():
    apple = pd.DataFrame({"trackId": [1, 2, 3, 4], "trackName": ["Dev Hit", "BBC News", "Villagers 3", "Other"],
                          "artistId": [10, 10, 10, 99]})
    matches = pd.DataFrame({"apple_trackId": [1, 2, 3, 4], "trackId": ["dev.hit", None, None, None],
                            "verified": [True, False, False, False]})
    play_apps = pd.DataFrame({"trackId": ["dev.hit"], "trackName": ["Dev Hit"], "artistName": ["Dev Ltd"]})
    cards = pd.DataFrame({"trackId": ["dev.news", "dev.v7", "x.other"], "trackName": ["BBC News", "Villagers 7", "Other"],
                          "artistName": ["Dev Ltd", "Dev Ltd", "Someone"]})
    c = ma.developer_candidates(apple, matches, play_apps, cards)
    assert c[["apple_trackId", "package"]].values.tolist() == [[2, "dev.news"]]  # 3: numbers differ; 4: unknown dev


def test_apple_matches_keeps_one_row_per_apple_app_preferring_direct_verified():
    apple = pd.DataFrame({"trackId": [1], "bundleId": ["com.x.iphone"], "trackName": ["X Maps"], "artistName": ["X"],
                          "sellerName": ["X"], "sellerUrl": [None]})
    app_rows = pd.DataFrame({"app_id": ["com.x.android", "dev.other"], "discovered_via": ["apple:1", "apple:1"],
                             "title": ["X Maps", "X Maps"], "developer": ["X", "X"],
                             "developer_website_domain": [None, None], "snapshot_date": "2026-11-22"})
    m = bt.apple_matches(app_rows, pd.DataFrame(), apple)
    assert len(m) == 1 and m.loc[0, "match_method"] == "bundle_id_rewrite" and m.loc[0, "trackId"] == "com.x.android"
    only_dev = bt.apple_matches(app_rows.iloc[[1]], pd.DataFrame(), apple)
    assert only_dev.loc[0, "match_method"] == "developer_title"
