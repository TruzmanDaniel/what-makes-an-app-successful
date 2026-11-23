"""Unit tests for parse.py on small hand-made fixtures (no real Play pages are stored in the repo).

Run from the repo root:  01_data_collection/GooglePlay/.venv/bin/pytest 01_data_collection/GooglePlay/crawler/tests
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import parse  # noqa: E402


def nested(path, value):
    """Build the smallest nested list where list[path[0]][path[1]]... == value."""
    if not path:
        return value
    out = [None] * (path[0] + 1)
    out[path[0]] = nested(path[1:], value)
    return out


def merge(a, b):
    """Merge two nested lists built by nested() (b wins on conflicts)."""
    if not isinstance(a, list) or not isinstance(b, list):
        return b if b is not None else a
    out = [None] * max(len(a), len(b))
    for i in range(len(out)):
        out[i] = merge(a[i] if i < len(a) else None, b[i] if i < len(b) else None)
    return out


def build(*pairs):
    tree = None
    for path, value in pairs:
        tree = merge(tree, nested(path, value)) if tree is not None else nested(path, value)
    return tree


def page(**blocks):
    """HTML with one AF_initDataCallback script per block, as Play serves them."""
    scripts = "".join(
        f"<script>AF_initDataCallback({{key: '{key.replace('_', ':')}', hash: '1', data:{json.dumps(data)}, "
        f"sideChannel: {{}}}});</script>" for key, data in blocks.items())
    return f"<html><body>{scripts}</body></html>"


def app_card(app_id, title="T", developer="Dev"):
    return build(([0, 0], app_id), ([3], title), ([14], developer), ([4, 1], 4.5), ([5], "Education"),
                 ([15], "1,000+"), ([8, 1, 0, 0], 1990000), ([24, 0], "PEGI 3"))


def section(title, cards):
    return build(([21, 0], cards), ([21, 1, 0], title))


# ---------------------------------------------------------------- helpers

def test_at_returns_none_on_any_missing_step():
    data = [[1, [2, 3]]]
    assert parse.at(data, 0, 1, 1) == 3
    assert parse.at(data, 0, 5) is None
    assert parse.at(data, 0, 0, 0) is None      # int is not subscriptable
    assert parse.at(None, 0) is None


def test_data_blocks_skips_malformed_block():
    html = page(ds_5=[1, 2]) + "<script>AF_initDataCallback({key: 'ds:8', hash: '1', data:[1,, sideChannel: {}});</script>"
    assert parse.data_blocks(html) == {"ds:5": [1, 2]}


def test_in_app_range_parses_euro_text():
    assert parse.in_app_range("€0.99 - €1,239.99 if billed through Play") == (0.99, 1239.99)
    assert parse.in_app_range(None) == (None, None)


def test_domain_strips_www_and_path():
    assert parse.domain("https://www.spotify.com/es/") == "spotify.com"
    assert parse.domain(None) is None


def test_chart_splits_name_and_rank():
    d = build(([58], ["top grossing strategy", [], "#8"]))
    assert parse.chart(d) == ("top grossing strategy", 8)
    assert parse.chart(build(([0], "x"))) == (None, None)


# ---------------------------------------------------------------- android versions (shape-based)

def test_android_versions_full_block():
    d = build(([140, 1], [[[36]], [[[24, "7.0"]]]]))
    assert parse.android_versions(d) == (36, 24, "7.0")


def test_android_versions_without_target_entry():
    # AnkiDroid-like page: target missing, min entry shifted and less nested
    d = build(([140, 1], [[[24, "7.0"]], [None, []]]))
    assert parse.android_versions(d) == (None, 24, "7.0")


def test_android_versions_missing_block():
    assert parse.android_versions(build(([0], "x"))) == (None, None, None)


# ---------------------------------------------------------------- sections: select by title, never by position

def test_similar_selected_by_title_even_when_more_by_comes_first():
    ds8 = build(([1, 1], [section("More by Spotify AB", [app_card("com.spotify.tv")]),
                          section("Similar apps", [app_card("com.audiomack"), app_card("com.shazam")])]))
    similar, more_by = parse.similar_and_more_by(ds8)
    assert [c["app_id"] for c in similar] == ["com.audiomack", "com.shazam"]
    assert [c["app_id"] for c in more_by] == ["com.spotify.tv"]


def test_similar_games_title_is_recognised():
    ds8 = build(([1, 1], [section("Similar games", [app_card("com.supercell.brawlstars")])]))
    similar, more_by = parse.similar_and_more_by(ds8)
    assert [c["app_id"] for c in similar] == ["com.supercell.brawlstars"]
    assert more_by == []


def test_unknown_sections_are_ignored():
    ds8 = build(([1, 1], [section("You might also like", [app_card("x.y")])]))
    assert parse.similar_and_more_by(ds8) == ([], [])


def test_card_fields():
    c = parse.card(app_card("com.duolingo", "Duolingo", "Duolingo"))
    assert c == {"app_id": "com.duolingo", "title": "Duolingo", "developer": "Duolingo", "score": 4.5,
                 "category_name": "Education", "installs_label": "1,000+", "price": 1.99,
                 "content_rating": "PEGI 3", "in_app_range_text": None}


# ---------------------------------------------------------------- category and cluster pages

def test_category_page_sections_skip_empty_ones():
    see_more = "/store/apps/collection/cluster?gsr=abc"
    sections = [merge(section("Learn a language", [app_card("a.b"), app_card("c.d")]),
                      nested([21, 1, 2, 4, 2], see_more)),
                section("Empty", [])]
    html = page(ds_3=build(([0, 1], sections)))
    result = parse.parse_category_page(html)
    assert [(s["title"], len(s["cards"]), s["see_more"]) for s in result] == [("Learn a language", 2, see_more)]


def test_cluster_page_cards():
    html = page(ds_3=build(([0, 1, 0], section("Educational apps", [app_card("a.b"), app_card("c.d")]))))
    assert [c["app_id"] for c in parse.parse_cluster_page(html)] == ["a.b", "c.d"]


# ---------------------------------------------------------------- app page

def full_app_ds5():
    d = build(
        ([0, 0], "Clash Royale"), ([68, 0], "Supercell"), ([68, 2], "6715068722362591614"),
        ([68, 1, 4, 2], "/store/apps/dev?id=6715068722362591614"),
        ([69, 1, 0], "support@example.com"), ([69, 3], "+358 50 0000000"),
        ([69, 4, 0], "Supercell Oy"), ([69, 4, 1, 0], "support@example.com"),
        ([69, 4, 2, 0], "Street 1\n00180 HELSINKI\nFinland"), ([69, 0, 5, 2], "https://www.supercell.com/"),
        ([79, 0, 0, 2], "GAME_STRATEGY"), ([79, 0, 0, 0], "Strategy"),
        ([13], ["500,000,000+", 500000000, 637516540, "500M+"]),
        ([51, 0, 1], 4.42), ([51, 2, 1], 41875008), ([51, 3, 1], 426439),
        *[([51, 1, s, 1], s * 100) for s in range(1, 6)],
        ([58], ["top grossing strategy", [], "#8"]),
        ([57, 0, 0, 0, 0, 1, 0], [0, "EUR"]),
        ([19, 0], "€0.29 - €279.99 if billed through Play"),
        ([9, 0], "PEGI 16"), ([10], ["Mar 1, 2016", [1456901912, 0]]),
        ([145, 0], ["Nov 13, 2026", [1794584181, 0]]),
        ([140, 1], [[[36]], [[[24, "7.0"]]]]),
        ([74, 2, 0], [["Camera"], ["Wi-Fi connection information"]]),
        ([136, 1], [[None, "Data is encrypted in transit"]]),
        ([78, 0], ["s1", "s2", "s3"]),
    )
    return build(([1, 2], d))


def test_parse_app_page_reads_core_variables():
    ds8 = build(([1, 1], [section("Similar games", [app_card("a.b")]), section("More by Supercell", [])]))
    rec = parse.parse_app_page(page(ds_5=full_app_ds5(), ds_8=ds8), "com.supercell.clashroyale")
    assert rec["installs_exact"] == 637516540 and rec["min_installs"] == 500000000
    assert rec["score"] == 4.42 and rec["rating_count"] == 41875008
    assert [rec[f"hist_{s}"] for s in range(1, 6)] == [100, 200, 300, 400, 500]
    assert (rec["chart_name"], rec["chart_rank"]) == ("top grossing strategy", 8)
    assert rec["price"] == 0 and rec["currency"] == "EUR"
    assert rec["in_app_purchases"] and (rec["in_app_min"], rec["in_app_max"]) == (0.29, 279.99)
    assert rec["contains_ads"] is False
    assert rec["released_ts"] == 1456901912 and rec["last_updated"] == "Nov 13, 2026"
    assert (rec["target_sdk"], rec["min_sdk"]) == (36, 24)
    assert rec["developer_country"] == "Finland" and rec["developer_website_domain"] == "supercell.com"
    assert rec["permission_group_count"] == 2 and rec["screenshot_count"] == 3
    assert (rec["similar_count"], rec["more_by_count"]) == (1, 0)


def test_parse_app_page_never_returns_developer_contact_details():
    rec = parse.parse_app_page(page(ds_5=full_app_ds5()), "x")
    flat = json.dumps(rec)
    for secret in ("support@example.com", "+358", "Supercell Oy", "Street 1"):
        assert secret not in flat


def test_parse_app_page_tolerates_missing_fields():
    rec = parse.parse_app_page(page(ds_5=build(([1, 2, 0, 0], "Tiny app"))), "tiny.app")
    assert rec["title"] == "Tiny app"
    assert rec["installs_exact"] is None and rec["chart_rank"] is None and rec["similar_count"] == 0


def test_parse_app_page_returns_none_without_app_block():
    assert parse.parse_app_page(page(ds_3=[1]), "x") is None


def test_parse_app_page_text_media_and_version():
    shots = [build(([3, 2], "https://img/s1")), build(([3, 2], "https://img/s2"))]
    ds5 = build(([1, 2], build(
        ([0, 0], "App"), ([72, 0, 1], "Learn fast.<br>Tom &amp; Jerry<br/><b>Free</b>"),
        ([144, 1, 1], "Bug fixes"), ([140, 0, 0, 0], "1.17.0"), ([95, 0, 3, 2], "https://img/icon"),
        ([78, 0], shots), ([100, 0, 0, 3, 2], "https://youtube/v"))))
    rec = parse.parse_app_page(page(ds_5=ds5), "a.b")
    assert rec["description"] == "Learn fast.\nTom & Jerry\nFree"
    assert rec["description_length"] == len("Learn fast.\nTom & Jerry\nFree")
    assert (rec["whats_new"], rec["whats_new_length"]) == ("Bug fixes", 9)
    assert rec["version"] == "1.17.0" and rec["icon_url"] == "https://img/icon"
    assert rec["screenshot_urls"] == ["https://img/s1", "https://img/s2"]
    assert rec["video_url"] == "https://youtube/v" and rec["has_video"] is True
    assert rec["editorial_stories"] is None


def test_last_updated_falls_back_to_visible_text():
    html = page(ds_5=build(([1, 2, 0, 0], "Small app"))) + \
        '<div class="q078ud">Updated on</div><div class="xg1aie">Nov 6, 2026</div>'
    rec = parse.parse_app_page(html, "small.app")
    assert rec["last_updated"] == "Nov 6, 2026" and rec["last_updated_ts"] == 1793923200  # 2026-11-06 00:00 UTC
    assert parse.visible_last_updated("<p>no date</p>") == (None, None)


def test_editorial_stories_read_heading_and_title():
    html = ('<a class="x" href="/store/apps/editorial?id=mc_pokemon_hub"><div>&gt;</div><div>From the editors</div>'
            '<div>Everything Pok&eacute;mon</div><span>Your destination</span></a>'
            '<a href="/store/apps/details?id=x">not editorial</a>')
    assert parse.editorial_stories(html) == [
        {"story_id": "mc_pokemon_hub", "story_heading": "Everything Pokémon", "story_title": "Your destination"}]


# ---------------------------------------------------------------- reviews

def test_page_reviews_drop_reviewer_identity():
    review = [None] * 11
    review[0], review[1], review[2], review[4] = "rid", ["Ricky", "avatar-url"], 5, "Great app"
    review[5], review[6], review[9], review[10] = [1789765447, 0], 12, ["1139", "Ricky"], "2.19.2"
    rows = parse.page_reviews([[review]])
    assert rows == [{"review_id": "rid", "score": 5, "text": "Great app", "date_ts": 1789765447,
                     "thumbs_up": 12, "app_version": "2.19.2", "has_reply": False, "reply_ts": None}]
    assert "Ricky" not in json.dumps(rows)
