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
