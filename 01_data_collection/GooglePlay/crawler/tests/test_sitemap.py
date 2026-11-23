"""Unit tests for the sitemap sampler's pure functions (no network)."""
import random
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sitemap_sample as sm  # noqa: E402

LEAF = "https://play.google.com/sitemaps/play_sitemaps_2026-11-19_1795118315-{:05d}-of-00010.xml.gz"


def test_sitemap_urls_from_robots():
    robots = "User-Agent: *\nDisallow: /_\nSitemap: https://play.google.com/a.xml\nsitemap: https://play.google.com/b.xml\n"
    assert sm.sitemap_urls_from_robots(robots) == ["https://play.google.com/a.xml", "https://play.google.com/b.xml"]


def test_leaf_table_sorts_by_shard_across_index_files():
    index_1 = f"<sitemapindex><sitemap><loc>{LEAF.format(7)}</loc></sitemap></sitemapindex>"
    index_0 = f"<sitemapindex><sitemap><loc>{LEAF.format(2)}</loc></sitemap><sitemap><loc>{LEAF.format(0)}</loc></sitemap></sitemapindex>"
    leaves = sm.leaf_table([index_1, index_0])
    assert list(leaves.shard) == [0, 2, 7] and set(leaves.n_shards) == {10}
    assert leaves.leaf.iloc[0].endswith("-00000-of-00010.xml.gz")


def test_leaf_app_ids_keeps_apps_only_first_loc_unique():
    xml = ("<urlset>"
           "<url><loc>https://play.google.com/store/books/details/X?id=b1</loc></url>"
           "<url><loc>https://play.google.com/store/apps/details?id=com.a</loc>"
           "<xhtml:link rel='alternate' hreflang='es-es' href='https://play.google.com/store/apps/details?id=com.a'/></url>"
           "<url><loc>https://play.google.com/store/info/name/Someone</loc></url>"
           "<url><loc>https://play.google.com/store/apps/details?id=com.b</loc></url>"
           "<url><loc>https://play.google.com/store/apps/details?id=com.a</loc></url>"
           "</urlset>")
    assert sm.leaf_app_ids(xml) == ["com.a", "com.b"]


def test_select_leaves_one_per_contiguous_group():
    leaves = pd.DataFrame({"leaf": [f"l{i}" for i in range(10)], "shard": range(10)})
    chosen = sm.select_leaves(leaves, k=3, rng=random.Random(1))
    assert list(chosen.leaf_group) == [0, 0, 0, 0, 1, 1, 1, 2, 2, 2]
    assert chosen.groupby("leaf_group").selected.sum().tolist() == [1, 1, 1]
    assert chosen.groupby("leaf_group").group_size.first().tolist() == [4, 3, 3]


def test_draw_frame_weights_sum_to_estimated_frame_size():
    leaves = sm.select_leaves(pd.DataFrame({"leaf": [f"l{i}" for i in range(6)], "shard": range(6)}), 2, random.Random(3))
    selected = leaves[leaves.selected]
    ids = {name: [f"{name}.app{j}" for j in range(n)] for name, n in zip(selected.leaf, (5, 8))}
    frame = sm.draw_frame(selected, ids, m_target=4, rng=random.Random(3), snapshot="2026-11-22")
    assert len(frame) == 13 and frame.selected_for_screen.sum() == 8
    estimated = sum(row.group_size * len(ids[row.leaf]) for row in selected.itertuples())
    assert abs(frame.weight_screen.sum() - estimated) < 1e-9
    assert frame[~frame.selected_for_screen].weight_screen.isna().all()
    assert list(frame.columns) == sm.FRAME_COLS


def test_draw_frame_takes_whole_leaf_when_smaller_than_target():
    leaves = sm.select_leaves(pd.DataFrame({"leaf": ["l0", "l1"], "shard": [0, 1]}), 1, random.Random(0))
    selected = leaves[leaves.selected]
    frame = sm.draw_frame(selected, {selected.leaf.iloc[0]: ["a", "b"]}, m_target=10, rng=random.Random(0), snapshot="s")
    assert frame.selected_for_screen.all() and set(frame.weight_screen) == {2.0}  # group of 2 leaves x 2 ids / 2 drawn
