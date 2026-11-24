"""build_tables.py on a tiny synthetic crawl: César's column names, Play-only columns, privacy."""
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent))
sys.path.insert(0, str(TESTS))
import build_tables as bt  # noqa: E402
import parse  # noqa: E402
from test_parse import full_app_ds5, page  # noqa: E402

DB_MAP = TESTS.parents[2] / "AppStore-DB-Map_es.html"  # 01_data_collection/


def cesar_columns():
    """{table: [columns]} from the `const T=[...]` array of César's AppStore-DB-Map_es.html."""
    html = DB_MAP.read_text(encoding="utf-8")
    start = html.index("const T=[") + len("const T=")
    array = json.loads(html[start:html.index("];", start) + 1])
    return {row[0]: [c.strip() for c in row[7].split(",")] for row in array}


def synthetic_items():
    def app(app_id, discovered_via, depth, rating_count):
        record = parse.parse_app_page(page(ds_5=full_app_ds5()), app_id)
        record.update(rating_count=rating_count)
        return {"snapshot_date": "2026-11-22", "crawled_at": 1795000000, "depth": depth, "seed_rank": 0,
                "seed_category": None if discovered_via.startswith("sitemap") else "GAME",
                "discovered_via": discovered_via, "in_seed_category": True, "collected_at_ts": 1795000000.5, **record}

    apps = [app("com.seed", "category:GAME/Top", 0, 500), app("com.sim", "similar:com.seed", 1, 0),
            app("com.rand", "sitemap:leaf-1", 0, 42)]
    edges = [{"snapshot_date": "2026-11-22", "source": "com.seed", "target": "com.sim", "relation": "similar", "position": 3},
             {"snapshot_date": "2026-11-22", "source": "com.seed", "target": "x.dev", "relation": "more_by", "position": 1}]
    reviews = [{"snapshot_date": "2026-11-22", "app_id": "com.seed", "review_id": "gp:AOqp", "score": 5, "text": "ok",
                "date_ts": 1794000000, "thumbs_up": 2, "app_version": "1.0", "has_reply": False, "reply_ts": None}]
    seeds = [{"snapshot_date": "2026-11-22", "app_id": "com.seed", "category": "GAME", "section": "Top",
              "section_position": 1, "seed_rank": 0}]
    frame = pd.DataFrame({"trackId": ["com.rand", "com.dead", "com.other"], "sitemap_leaf": "leaf-1", "leaf_group": 0,
                          "position_in_leaf": [1, 2, 3], "leaf_n_ids": 3, "selected_for_screen": [True, True, False],
                          "weight_screen": [30.0, 30.0, None], "snapshot_date": "2026-11-22"})
    leaves = pd.DataFrame({"leaf": ["leaf-1", "leaf-2"], "leaf_url": ["u1", "u2"], "shard": [1, 2], "n_shards": 2,
                           "leaf_group": 0, "group_size": 2, "selected": [True, False], "n_ids": [3, None],
                           "snapshot_date": "2026-11-22"})
    errors = [{"snapshot_date": "2026-11-22", "stage": "app", "target": "com.dead", "status": 404, "error": "404"}]
    return {"app": pd.DataFrame(apps), "edge": pd.DataFrame(edges), "card": pd.DataFrame(), "seed": pd.DataFrame(seeds),
            "review": pd.DataFrame(reviews), "error": pd.DataFrame(errors), "sitemap_frame": frame,
            "sitemap_leaves": leaves}


@pytest.fixture(scope="module")
def tables():
    return bt.build(synthetic_items())


def test_every_column_is_cesars_or_declared_play_only(tables):
    reference = cesar_columns()
    for name, df in tables.items():
        if name in bt.PLAY_ONLY_TABLES:
            continue
        assert name in reference, f"{name} is not one of César's tables"
        unknown = set(df.columns) - set(reference[name]) - set(bt.PLAY_ONLY.get(name, []))
        assert not unknown, f"{name}: columns neither in César's map nor PLAY_ONLY: {sorted(unknown)}"


def test_shared_columns_keep_cesars_order(tables):
    reference = cesar_columns()
    for name, df in tables.items():
        if name in reference:
            shared = [c for c in df.columns if c in reference[name]]
            assert shared == [c for c in reference[name] if c in shared], name


def test_every_column_is_documented(tables):
    assert len(bt.data_dictionary(tables)) == sum(len(df.columns) for df in tables.values())


def test_review_ids_are_hashed_never_raw(tables):
    reviews = tables["apps_reviews"]
    assert reviews.review_id_hash.iloc[0] == hashlib.sha256(b"gp:AOqp").hexdigest()
    assert "gp:AOqp" not in reviews.to_csv()


def test_samples_positions_weights_and_availability(tables):
    s = tables["app_samples"].set_index("trackId")
    assert s.loc["com.seed", "sample"] == "category_page" and s.loc["com.seed", "position"] == 1
    assert s.loc["com.sim", "sample"] == "similar_app" and s.loc["com.sim", "position"] == 3
    assert s.loc["com.rand", "sample"] == "random_screen" and s.loc["com.rand", "weight"] == 30
    assert s.loc["com.rand", "rating_stratum"] == "E2" and pd.isna(s.loc["com.seed", "weight"])
    available = tables["sitemap_frame"].set_index("trackId")["available_es"]
    assert available["com.rand"] == True and available["com.dead"] == False  # noqa: E712
    assert pd.isna(available["com.other"])


def test_reference_day_is_the_download_date_then_the_snapshot():
    from datetime import date
    assert bt.reference_day("2026-11-22", "2026-11-24T01:00:00+00:00") == date(2026, 11, 24)  # crawl spanned days
    assert bt.reference_day("pilot", "2026-11-23T01:00:00+00:00") == date(2026, 11, 23)
    assert bt.reference_day("2026-11-22", None) == date(2026, 11, 22)
    assert bt.reference_day("pilot", None) is None


def test_rating_stratum_matches_app_store_thresholds():
    assert [bt.rating_stratum(x) for x in (float("nan"), 0, 1, 9, 10, 10000)] == ["E0", "E0", "E1", "E1", "E2", "E5"]


def test_edges_split_into_similar_and_more_by(tables):
    assert tables["similar_apps"].similar_in_sample.tolist() == [True]
    assert tables["more_by_apps"].more_by_trackId.tolist() == ["x.dev"]
