"""Build the Google Play tables in the App Store layout (César's AppStore-DB-Map), plus a quality report.

Usage, from the repo root:
    # one crawl -> <crawl>/tables/
    01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/build_tables.py 01_data_collection/GooglePlay/output/crawl_2026-11-21
    # several crawls (network + sitemap sample) -> one database
    01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/build_tables.py 01_data_collection/GooglePlay/output/crawl_2026-11-21 \
        01_data_collection/GooglePlay/output/crawl_2026-11-22_sitemap --out 01_data_collection/GooglePlay/output/db_2026-11-22

Naming rule agreed with the team: where a Play column means the same as an App Store column it takes
César's exact name (trackId holds the package name, trackName, artistId, averageUserRating,
userRatingCount, ...). Play-only columns keep their own names (listed in PLAY_ONLY); App Store
columns that Play cannot fill are left out. All rows are the Spanish store (country = "es").

App pages are re-parsed offline from each crawl's httpcache/ (no network), so fields added to
parse.py later fill older crawls too. Writes <out>/<table>.csv, data_dictionary.csv,
field_completeness.csv and crawl_report.md.
"""
import argparse
import gzip
import hashlib
import json
import pickle
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from match_apple import score_match  # noqa: E402
from package_names import candidate_method  # noqa: E402
from parse import parse_app_page  # noqa: E402

COUNTRY = "es"
STRATA_EDGES = [1, 10, 100, 1_000, 10_000]   # same as the App Store notebook: E0 = 0/none ... E5 = >= 10k
MIN_RATINGS = 10                             # has_min_ratings, as in the App Store notebook
CRAWL_FIELDS = ["snapshot_date", "crawled_at", "depth", "seed_rank", "seed_category", "discovered_via",
                "in_seed_category"]
# Page fields expected on (almost) every app page; the report flags them below 95 % completeness.
CORE_FIELDS = ["title", "developer", "developer_id", "category", "installs_label", "min_installs", "installs_exact",
               "rating_count", "last_updated", "content_rating", "price", "currency"]

# column -> (description, origin). "table.column" overrides a generic entry.
DOCS = {
    "trackId": ("App id: the Play package name, e.g. com.duolingo (string, unlike Apple's numeric id)", "app page"),
    "trackName": ("App name", "app page"),
    "artistId": ("Play developer id (from the developer link)", "app page"),
    "artistName": ("Developer name as shown", "app page"),
    "primaryGenreId": ("Play category id, e.g. EDUCATION, GAME_STRATEGY", "app page"),
    "primaryGenreName": ("Play category name, e.g. Education", "app page"),
    "contentAdvisoryRating": ("Age rating (PEGI in Spain), e.g. PEGI 3", "app page"),
    "advisories": ("Content descriptors next to the age rating, e.g. 'Mild Violence'", "app page"),
    "minimumOsVersion": ("Minimum Android version, e.g. 7.0", "app page"),
    "trackViewUrl": ("Play page of the app", "derived"),
    "release_date": ("Release date (YYYY-MM-DD); often missing on Play", "app page"),
    "n_genres": ("Number of categories (always 1 on Play)", "derived"),
    "description_length": ("Characters in the full description (plain text)", "derived"),
    "release_notes_length": ("Characters in the 'What's new' text", "derived"),
    "title_length": ("Characters in the app name", "derived"),
    "reference_country": ("Store the page was read from (es)", "request parameter"),
    "snapshot_date": ("Collection snapshot (YYYY-MM-DD)", "request parameter"),
    "collected_at": ("UTC time the page was downloaded (ISO 8601)", "request parameter"),
    "country": ("Store country (es)", "request parameter"),
    "averageUserRating": ("Average rating 1-5; empty when Play shows none in Spain", "app page"),
    "userRatingCount": ("Number of ratings in Spain's store page", "app page"),
    "price": ("Price in EUR (0 = free)", "app page"),
    "currency": ("Currency of the price (EUR)", "app page"),
    "is_free": ("price == 0", "derived"),
    "version": ("Current version string; often absent on Play ('varies with device')", "app page"),
    "currentVersionReleaseDate": ("Date of the last update (YYYY-MM-DD)", "app page"),
    "app_age_days": ("download date (collected_at, UTC) - release_date, in days", "derived"),
    "days_since_update": ("download date (collected_at, UTC) - currentVersionReleaseDate, in days", "derived"),
    "log_rating_count": ("log(1 + userRatingCount); reach proxy", "derived / proxy"),
    "available": ("True if the app page exists in this store", "derived"),
    "sample": ("Why the app is in the data: category_page, similar_app or random_screen", "derived"),
    "source_detail": ("category:<CAT>/<section>, the parent app id (similar_app) or the sitemap leaf", "derived"),
    "app_samples.position": ("Position in the section, in the parent's 'Similar apps', or in the sitemap leaf", "derived"),
    "rating_stratum": ("Success stratum from userRatingCount: E0 = 0/none, E1 = 1-9, E2 = 10-99, E3 = 100-999, "
                       "E4 = 1k-9,999, E5 = >= 10k", "derived"),
    "weight": ("Design weight of a random_screen app (= weight_screen); empty for the other samples", "derived"),
    "sitemap_leaf": ("Sitemap leaf file the app id was read from", "sitemap"),
    "leaf": ("Sitemap leaf file name", "sitemap"),
    "leaf_url": ("URL of the leaf", "sitemap"),
    "leaf_group": ("Group of contiguous leaves; one leaf is drawn per group", "derived"),
    "group_size": ("Leaves in the group", "derived"),
    "selected": ("True if this leaf was drawn and downloaded", "derived"),
    "n_ids": ("App ids in the leaf (apps only; books and authors are skipped)", "sitemap"),
    "position_in_leaf": ("1-based position of the id in its leaf", "sitemap"),
    "leaf_n_ids": ("App ids in that leaf", "sitemap"),
    "selected_for_screen": ("True if the id was drawn for crawling", "derived"),
    "weight_screen": ("group_size * leaf_n_ids / ids drawn from the leaf; sums to the sitemap's app count", "derived"),
    "available_es": ("True if the Spanish app page exists (False = 404 / no app data); empty if not drawn", "derived"),
    "description": ("Full description (plain text)", "app page"),
    "releaseNotes": ("'What's new' text of the current version", "app page"),
    "genreId": ("Category id", "app page"),
    "genreName": ("Category name", "app page"),
    "is_primary": ("True for the main category (Play has only one)", "derived"),
    "media_type": ("icon, screenshot or video", "app page"),
    "apps_media.position": ("1-based order within media_type", "app page"),
    "url": ("Image or video URL", "app page"),
    "chart": ("Chart shown on the page, e.g. 'top grossing strategy' (Spain)", "app page"),
    "rank": ("Position in that chart", "app page"),
    "review_id_hash": ("sha256 of Play's review id (the id itself and the author are not stored)", "derived"),
    "rating": ("Stars 1-5", "app page"),
    "content": ("Review text", "app page"),
    "app_version": ("App version reviewed", "app page"),
    "vote_count": ("'Helpful' votes", "app page"),
    "updated": ("Review time (UTC, ISO 8601)", "app page"),
    "n_apps_in_sample": ("Apps of this developer in apps_metadata", "derived"),
    "n_primary_genres": ("Distinct categories among those apps", "derived"),
    "total_rating_count": ("Sum of userRatingCount over those apps", "sum"),
    "weighted_avg_rating": ("Average rating weighted by userRatingCount", "derived"),
    "first_release_date": ("Earliest release_date among those apps", "derived"),
    "last_update_date": ("Latest update among those apps", "derived"),
    "share_free": ("Share of those apps that are free", "derived"),
    "page_sample": ("Sample that led to the page request (every Play app in the data has its page)", "derived"),
    "has_in_app_purchases": ("Page says 'In-app purchases'", "app page"),
    "ratings_5": ("5-star ratings", "app page"), "ratings_4": ("4-star ratings", "app page"),
    "ratings_3": ("3-star ratings", "app page"), "ratings_2": ("2-star ratings", "app page"),
    "ratings_1": ("1-star ratings", "app page"),
    "is_featured": ("App page links to at least one 'From the editors' story right now", "app page"),
    "n_featured_stories": ("Editorial stories linked from the page right now (not a historical count)", "app page"),
    "n_app_events": ("'Events & offers' cards on the page (live operations)", "app page"),
    "has_video": ("Listing has a promo video", "app page"),
    "iap_min_price": ("Lowest in-app item price (EUR), from the page's price range", "app page"),
    "iap_max_price": ("Highest in-app item price (EUR), from the page's price range", "app page"),
    "n_similar_apps": ("Apps in the visible 'Similar apps' / 'Similar games' section", "app page"),
    "share_1_star": ("ratings_1 / sum of ratings_1..5", "derived"),
    "share_5_star": ("ratings_5 / sum of ratings_1..5", "derived"),
    "similar_trackId": ("App recommended in 'Similar apps' / 'Similar games'", "app page"),
    "similar_apps.position": ("1-based position in the section", "app page"),
    "similar_in_sample": ("True if the recommended app is in apps_metadata", "derived"),
    "featured_stories.position": ("1-based order of the story on the page", "app page"),
    "story_heading": ("Story heading, e.g. 'Everything Pokémon in one place'", "app page"),
    "story_title": ("Story subtitle, e.g. 'Your Pokémon destination'", "app page"),
    "has_min_ratings": ("userRatingCount >= MIN_RATINGS (10)", "derived"),
    "in_random_screen": ("App is in the random sitemap sample", "derived"),
    "in_similar": ("App was reached through 'Similar apps'", "derived"),
    "has_page": ("App page scraped (always True on Play)", "derived"),
    "table": ("Table name", "derived"), "column": ("Column name", "derived"), "dtype": ("pandas dtype", "derived"),
    "origin": ("Where the value comes from", "derived"), "field": ("Field of the parsed app page", "derived"),
    "n_present": ("Apps with a value", "derived"), "pct_present": ("Share of apps with a value (%)", "derived"),
    # ---- Play-only columns
    "summary": ("Short description (one line)", "app page"),
    "developer_page": ("Link to the developer page", "app page"),
    "developer_country": ("Last line of the EU trader address (country); empty without trader info", "app page"),
    "developer_has_trader_info": ("Page shows EU trader details (company-like developers)", "app page"),
    "developer_website_domain": ("Registered domain of the developer website (for cross-store matching)", "app page"),
    "has_privacy_policy": ("Privacy policy link present", "app page"),
    "n_screenshots": ("Number of screenshots (Play does not split phone / tablet)", "app page"),
    "min_sdk": ("Minimum Android API level", "app page"),
    "target_sdk": ("Target Android API level (how up to date the app is)", "app page"),
    "permission_groups": ("JSON list of permission groups, e.g. ['Camera', 'Location']", "app page"),
    "permission_group_count": ("Number of permission groups", "app page"),
    "data_safety": ("JSON list of the Data safety summary statements", "app page"),
    "installs_label": ("Install bucket shown on the page, e.g. 10,000,000+", "app page"),
    "min_installs": ("Lower bound of the install bucket", "app page"),
    "installs_exact": ("Exact install count (in the page data, not shown): main Play success measure", "app page"),
    "written_review_count": ("Ratings with written text", "app page"),
    "score_by_device": ("JSON {device code: average rating}; code 2 = phone", "app page"),
    "contains_ads": ("Page says 'Contains ads'", "app page"),
    "n_more_by_apps": ("Apps in the visible 'More by <developer>' section", "app page"),
    "depth": ("0 = sampled directly (category page or sitemap), 1 = similar of a seed, 2 = similar of similar", "derived"),
    "shard": ("Leaf number NNNNN in the file name (sort order of the leaves)", "sitemap"),
    "n_shards": ("Total leaves MMMMM in the file name", "sitemap"),
    "has_reply": ("Developer replied", "app page"),
    "reply_date": ("Developer reply time (UTC, ISO 8601)", "app page"),
    "story_id": ("Play's id of the editorial story", "app page"),
    "more_by_trackId": ("App listed in 'More by <developer>'", "app page"),
    "more_by_apps.position": ("1-based position in the section", "app page"),
    "more_by_in_sample": ("True if that app is in apps_metadata", "derived"),
    "seen_on": ("First page where the card was seen (category:<CAT> or an app id)", "derived"),
    "times_seen": ("Cards of this app seen across all pages (in-degree-like count)", "derived"),
    "in_sample": ("True if the app's own page was crawled (full record in apps_metadata)", "derived"),
    "in_app_range_text": ("In-app price range text on the card", "app page"),
    "in_category_page": ("App was a category-page seed", "derived"),
    "in_apple_match": ("App was looked up from César's App Store sample (see apple_matches)", "derived"),
    "apple_trackId": ("Apple trackId of the App Store app this Play app was matched from", "App Store CSV"),
    "bundleId": ("Apple bundleId, tried as the Play package name", "App Store CSV"),
    "match_method": ("bundle_id (package = bundleId), bundle_id_lowercase, bundle_id_rewrite (e.g. iphone -> android, "
                     "hyphens removed; see package_names.py), developer_title (same developer's Play app with the same "
                     "title) or not_found", "derived"),
    "title_similarity": ("0-1 similarity of the brand part of the names (before ':' / ' - ')", "derived"),
    "developer_similarity": ("0-1 similarity of the developer names (best of artistName / sellerName)", "derived"),
    "same_website_domain": ("Apple sellerUrl and Play developer website share the domain", "derived"),
    "verified": ("same_website_domain or title_similarity >= 0.8 or developer_similarity >= 0.8; "
                 "filter on this before comparing stores", "derived"),
    "min_installs_es": ("min_installs (Spain)", "app page"), "installs_exact_es": ("installs_exact (Spain)", "app page"),
    "stage": ("Crawl step that failed: category or app", "derived"), "target": ("Category or app id", "derived"),
    "status": ("HTTP status, if any", "derived"), "error": ("Error message", "derived"),
}
for _suffix_column in ["averageUserRating", "userRatingCount", "price", "is_free", "days_since_update", "app_age_days",
                       "log_rating_count"]:
    DOCS[f"{_suffix_column}_es"] = (DOCS[_suffix_column][0] + " (Spain)", DOCS[_suffix_column][1])

# Columns with no App Store counterpart (the schema test checks every other column is in César's map).
PLAY_ONLY = {
    "apps_metadata": ["n_screenshots", "summary", "developer_page", "developer_country", "developer_has_trader_info",
                      "developer_website_domain", "has_privacy_policy", "min_sdk", "target_sdk", "permission_groups",
                      "permission_group_count", "data_safety"],
    "apps_storefront_metrics": ["installs_label", "min_installs", "installs_exact", "written_review_count",
                                "score_by_device"],
    "app_samples": ["depth"],
    "sitemap_leaves": ["shard", "n_shards"],
    "apps_reviews": ["has_reply", "reply_date"],
    "apps_page_features": ["contains_ads", "n_more_by_apps"],
    "featured_stories": ["story_id"],
    "analysis_apps": ["n_screenshots", "in_category_page", "in_apple_match", "apple_trackId", "min_installs_es", "installs_exact_es", "contains_ads"],
}
PLAY_ONLY_TABLES = ["more_by_apps", "app_cards", "crawl_errors", "apple_matches"]


# ------------------------------------------------------------ loading

def unzip(raw):
    """Cached bodies are gzipped by the cache and often again by Play: undo every layer."""
    while raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw


def cached_app_pages(crawl_dir):
    """{app_id: (download unix time, response_body path)} for every cached app page of a crawl."""
    pages = {}
    for meta_path in (crawl_dir / "httpcache").glob("*/*/*/pickled_meta"):
        meta = pickle.loads(unzip(meta_path.read_bytes()))
        url = meta.get("url", "")
        if "/store/apps/details?id=" in url and meta.get("status") == 200:
            app_id = url.split("id=", 1)[1].split("&", 1)[0]
            pages[app_id] = (meta.get("timestamp"), meta_path.with_name("response_body"))
    return pages


def load_crawl(crawl_dir):
    """Items of one crawl by type; app records re-parsed from the cache when the page is there."""
    by_type = {}
    for line in open(crawl_dir / "items.jsonl", encoding="utf-8"):
        if line.strip():
            row = json.loads(line)
            by_type.setdefault(row.pop("type"), []).append(row)
    pages = cached_app_pages(crawl_dir)
    apps = []
    for item in by_type.get("app", []):
        downloaded_at, body = pages.get(item["app_id"], (None, None))
        record = parse_app_page(unzip(body.read_bytes()).decode("utf-8", "replace"), item["app_id"]) if body else None
        merged = {**item, **record} if record else dict(item)
        merged["collected_at_ts"] = downloaded_at or item.get("crawled_at")
        apps.append(merged)
    by_type["app"] = apps
    frames = {kind: pd.DataFrame(rows) for kind, rows in by_type.items()}
    sitemap = crawl_dir / "sitemap"
    if (sitemap / "sitemap_frame.csv.gz").exists():
        frames["sitemap_leaves"] = pd.read_csv(sitemap / "sitemap_leaves.csv")
        frames["sitemap_frame"] = pd.read_csv(sitemap / "sitemap_frame.csv.gz")
    print(f"{crawl_dir.name}: {len(apps)} apps ({sum(a['app_id'] in pages for a in by_type['app'])} re-parsed from cache)")
    return frames


def combine(crawls):
    keys = {k for c in crawls for k in c}
    combined = {k: pd.concat([c[k] for c in crawls if k in c and not c[k].empty], ignore_index=True)
                if any(k in c and not c[k].empty for c in crawls) else pd.DataFrame() for k in keys}
    for k in ["app", "edge", "card", "seed", "review", "error"]:
        combined.setdefault(k, pd.DataFrame())
    return combined


# ------------------------------------------------------------ helpers

def iso_date(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).date().isoformat() if pd.notna(ts) else None


def iso_time(ts):
    return datetime.fromtimestamp(float(ts), timezone.utc).isoformat(timespec="seconds") if pd.notna(ts) else None


def rating_stratum(count):
    if pd.isna(count) or count == 0:
        return "E0"
    return "E" + str(int(np.searchsorted(STRATA_EDGES, count, side="right")))


def reference_day(snapshot, collected_at):
    """The day the page was downloaded (UTC), else the snapshot date. A snapshot's crawl can span several days,
    so measuring from the snapshot label gives negative ages for apps updated after it."""
    if isinstance(collected_at, str) and collected_at:
        return date.fromisoformat(collected_at[:10])
    try:
        return date.fromisoformat(snapshot)
    except (TypeError, ValueError):
        return None


def days_between(reference, day):
    return (reference - date.fromisoformat(day)).days if reference and isinstance(day, str) else None


def as_json_text(df, columns):
    for column in columns:
        if column in df:
            df[column] = df[column].map(lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
    return df


def whole_numbers_as_int(df):
    """Float columns holding only whole numbers (ints with gaps) -> nullable Int64, so CSVs show 147503 not 147503.0."""
    for column in df.select_dtypes(include="object", exclude="str").columns:  # numbers mixed with None arrive as object
        values = df[column].dropna()
        if len(values) and values.map(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)).all():
            df[column] = pd.to_numeric(df[column])
    for column in df.select_dtypes("float").columns:
        values = df[column].dropna()
        if len(values) and (values % 1 == 0).all():
            df[column] = df[column].astype("Int64")
    return df


def sample_of(discovered_via):
    if discovered_via.startswith("apple:"):
        return "apple_match"
    if discovered_via.startswith("sitemap:"):
        return "random_screen"
    return "category_page" if discovered_via.startswith("category:") else "similar_app"


# ------------------------------------------------------------ tables

MATCH_METHOD_RANK = {"bundle_id": 0, "bundle_id_lowercase": 1, "bundle_id_rewrite": 2, "developer_title": 3}


def apple_matches(app_rows, errors, apple):
    """One row per Apple app looked up: the Play package found (or not_found) and how well it matches."""
    apple = apple.set_index("trackId")
    rows = []
    found = app_rows[app_rows.discovered_via.str.startswith("apple:")]
    for r in found.itertuples():
        apple_id = int(r.discovered_via.split(":", 1)[1])
        record = apple.loc[apple_id].to_dict() if apple_id in apple.index else {}
        rows.append({"apple_trackId": apple_id, "bundleId": record.get("bundleId"), "trackId": r.app_id,
                     "match_method": candidate_method(record.get("bundleId"), r.app_id) or "developer_title",
                     **score_match(record, r._asdict()), "snapshot_date": r.snapshot_date})
    # several candidates of one Apple app may answer: keep a verified one, then the most direct method
    rows.sort(key=lambda row: (not row["verified"], MATCH_METHOD_RANK[row["match_method"]]))
    rows = list({row["apple_trackId"]: row for row in reversed(rows)}.values())
    matched = {row["apple_trackId"] for row in rows}
    if not errors.empty and "discovered_via" in errors:
        for r in errors[errors.discovered_via.fillna("").str.startswith("apple:") & (errors.status == 404)].itertuples():
            apple_id = int(r.discovered_via.split(":", 1)[1])
            if apple_id not in matched:
                matched.add(apple_id)
                rows.append({"apple_trackId": apple_id, "bundleId": apple.bundleId.get(apple_id), "trackId": None,
                             "match_method": "not_found", "title_similarity": None, "developer_similarity": None,
                             "same_website_domain": False, "verified": False, "snapshot_date": r.snapshot_date})
    return pd.DataFrame(rows, columns=["apple_trackId", "bundleId", "trackId", "match_method", "title_similarity",
                                       "developer_similarity", "same_website_domain", "verified", "snapshot_date"])


def build(items, apple=None):
    apps = items["app"].drop_duplicates("app_id").reset_index(drop=True)  # first crawl wins for metrics
    app_rows = items["app"]                                               # every (app, sample) pair
    in_sample = set(apps["app_id"])
    edges = items["edge"].drop_duplicates(["source", "target", "relation"]) if not items["edge"].empty else items["edge"]
    t = {}

    a = apps
    a["collected_at"] = a["collected_at_ts"].map(iso_time)
    a["release_date"] = a["released_ts"].map(iso_date)
    a["currentVersionReleaseDate"] = a["last_updated_ts"].map(iso_date)
    a["sample"] = a["discovered_via"].map(sample_of)
    base = pd.DataFrame({"trackId": a.app_id, "snapshot_date": a.snapshot_date, "collected_at": a.collected_at})

    t["apps_metadata"] = base.assign(
        trackName=a.title, artistId=a.developer_id, artistName=a.developer, primaryGenreId=a.category,
        primaryGenreName=a.category_name, contentAdvisoryRating=a.content_rating, advisories=a.content_descriptors,
        minimumOsVersion=a.min_android, trackViewUrl="https://play.google.com/store/apps/details?id=" + a.app_id,
        release_date=a.release_date, n_genres=a.category.notna().astype(int), description_length=a.description_length,
        release_notes_length=a.whats_new_length, title_length=a.title.str.len(), reference_country=COUNTRY,
        n_screenshots=a.screenshot_count, summary=a.summary, developer_page=a.developer_page,
        developer_country=a.developer_country, developer_has_trader_info=a.developer_has_trader_info,
        developer_website_domain=a.developer_website_domain, has_privacy_policy=a.has_privacy_policy,
        min_sdk=a.min_sdk, target_sdk=a.target_sdk, permission_groups=a.permission_groups,
        permission_group_count=a.permission_group_count, data_safety=a.data_safety)[
        ["trackId", "trackName", "artistId", "artistName", "primaryGenreId", "primaryGenreName",
         "contentAdvisoryRating", "minimumOsVersion", "trackViewUrl", "release_date", "n_genres", "advisories",
         "description_length", "release_notes_length", "title_length", "reference_country", "snapshot_date",
         "collected_at", *PLAY_ONLY["apps_metadata"]]]

    metrics = base.assign(country=COUNTRY, averageUserRating=a.score, userRatingCount=a.rating_count, price=a.price,
                          currency=a.currency, is_free=a.price == 0, version=a.version,
                          currentVersionReleaseDate=a.currentVersionReleaseDate)
    reference = [reference_day(s, c) for s, c in zip(a.snapshot_date, a.collected_at)]
    metrics["app_age_days"] = [days_between(r, d) for r, d in zip(reference, a.release_date)]
    metrics["days_since_update"] = [days_between(r, d) for r, d in zip(reference, a.currentVersionReleaseDate)]
    metrics["log_rating_count"] = np.log1p(a.rating_count)
    t["apps_storefront_metrics"] = metrics.assign(
        available=True, installs_label=a.installs_label, min_installs=a.min_installs, installs_exact=a.installs_exact,
        written_review_count=a.written_review_count, score_by_device=a.score_by_device)[
        ["trackId", "country", "snapshot_date", "collected_at", "averageUserRating", "userRatingCount", "price",
         "currency", "is_free", "version", "currentVersionReleaseDate", "app_age_days", "days_since_update",
         "log_rating_count", "available", "installs_label", "min_installs", "installs_exact",
         "written_review_count", "score_by_device"]]

    t["app_samples"], t["sitemap_leaves"], t["sitemap_frame"] = samples(app_rows, items, edges, apps)

    t["apps_text"] = base.assign(description=a.description, releaseNotes=a.whats_new)[
        ["trackId", "description", "releaseNotes", "snapshot_date", "collected_at"]]
    t["apps_genres"] = pd.DataFrame({"trackId": a.app_id, "genreId": a.category, "genreName": a.category_name,
                                     "is_primary": True, "snapshot_date": a.snapshot_date})[a.category.notna()]
    media = []
    for r in a.itertuples():
        for media_type, urls in (("icon", [r.icon_url] if r.icon_url else []),
                                 ("screenshot", r.screenshot_urls if isinstance(r.screenshot_urls, list) else []),
                                 ("video", [r.video_url] if r.video_url else [])):
            media += [(r.app_id, media_type, i, u, r.snapshot_date) for i, u in enumerate(urls, 1)]
    t["apps_media"] = pd.DataFrame(media, columns=["trackId", "media_type", "position", "url", "snapshot_date"])
    charting = a[a.chart_rank.notna()]
    t["chart_ranks"] = pd.DataFrame({"snapshot_date": charting.snapshot_date, "collected_at": charting.collected_at,
                                     "country": COUNTRY, "chart": charting.chart_name, "rank": charting.chart_rank,
                                     "trackId": charting.app_id})

    reviews = items["review"].drop_duplicates(["app_id", "review_id"]) if not items["review"].empty else None
    collected = a.set_index("app_id")["collected_at"]
    t["apps_reviews"] = pd.DataFrame(columns=["review_id_hash"]) if reviews is None else pd.DataFrame({
        "review_id_hash": reviews.review_id.map(lambda v: hashlib.sha256(str(v).encode()).hexdigest()),
        "trackId": reviews.app_id, "country": COUNTRY, "rating": reviews.score, "content": reviews.text,
        "app_version": reviews.app_version, "vote_count": reviews.thumbs_up, "updated": reviews.date_ts.map(iso_time),
        "snapshot_date": reviews.snapshot_date, "collected_at": reviews.app_id.map(collected),
        "has_reply": reviews.has_reply, "reply_date": reviews.reply_ts.map(iso_time)})

    t["developers"] = developers(t["apps_metadata"], t["apps_storefront_metrics"])

    hist = a[[f"hist_{s}" for s in range(1, 6)]]
    total = hist.sum(axis=1, min_count=5)
    stories = a.editorial_stories.map(lambda v: len(v) if isinstance(v, list) else 0)
    page_sample = a.set_index("app_id")["sample"]
    t["apps_page_features"] = base.assign(
        country=COUNTRY, page_sample=a["sample"], has_in_app_purchases=a.in_app_purchases,
        **{f"ratings_{s}": a[f"hist_{s}"] for s in (5, 4, 3, 2, 1)}, is_featured=stories > 0,
        n_featured_stories=stories, n_app_events=a.events_count, has_video=a.has_video, iap_min_price=a.in_app_min,
        iap_max_price=a.in_app_max, n_similar_apps=a.similar_count,
        share_1_star=(a.hist_1 / total.where(total > 0)).round(4), share_5_star=(a.hist_5 / total.where(total > 0)).round(4),
        contains_ads=a.contains_ads, n_more_by_apps=a.more_by_count)[
        ["trackId", "country", "snapshot_date", "collected_at", "page_sample", "has_in_app_purchases", "ratings_5",
         "ratings_4", "ratings_3", "ratings_2", "ratings_1", "is_featured", "n_featured_stories", "n_app_events",
         "has_video", "iap_min_price", "iap_max_price", "n_similar_apps", "share_1_star", "share_5_star",
         "contains_ads", "n_more_by_apps"]]

    def edge_table(relation, target_name, flag_name):
        rows = edges[edges.relation == relation] if not edges.empty else pd.DataFrame(columns=["source", "target", "position", "snapshot_date"])
        return pd.DataFrame({"trackId": rows.source, target_name: rows.target, "position": rows.position,
                             "country": COUNTRY, flag_name: rows.target.isin(in_sample),
                             "snapshot_date": rows.snapshot_date})
    t["similar_apps"] = edge_table("similar", "similar_trackId", "similar_in_sample")

    featured = [(r.app_id, COUNTRY, r.snapshot_date, r.collected_at, i, s["story_heading"], s["story_title"], s["story_id"])
                for r in a.itertuples() if isinstance(r.editorial_stories, list)
                for i, s in enumerate(r.editorial_stories, 1)]
    t["featured_stories"] = pd.DataFrame(featured, columns=["trackId", "country", "snapshot_date", "collected_at",
                                                            "position", "story_heading", "story_title", "story_id"])

    t["analysis_apps"] = analysis(t, a, page_sample)
    t["more_by_apps"] = edge_table("more_by", "more_by_trackId", "more_by_in_sample")
    t["app_cards"] = cards_table(items["card"], in_sample)
    errors = items["error"]
    t["crawl_errors"] = errors.reindex(columns=["snapshot_date", "stage", "target", "status", "error"]) \
        if not errors.empty else pd.DataFrame(columns=["snapshot_date", "stage", "target", "status", "error"])
    if apple is not None:
        t["apple_matches"] = apple_matches(app_rows, errors, apple)
        t["analysis_apps"]["apple_trackId"] = t["analysis_apps"].trackId.map(
            t["apple_matches"].dropna(subset=["trackId"]).drop_duplicates("trackId").set_index("trackId")["apple_trackId"])

    for name in ["apps_metadata", "apps_storefront_metrics"]:
        t[name] = as_json_text(t[name], ["advisories", "permission_groups", "data_safety", "score_by_device"])
    return {name: whole_numbers_as_int(df.reset_index(drop=True)) for name, df in t.items()}


def samples(app_rows, items, edges, apps):
    """app_samples (one row per app x sample x source), sitemap_leaves, sitemap_frame (+ available_es)."""
    seeds = items["seed"].set_index("app_id")["section_position"] if not items["seed"].empty else pd.Series(dtype=float)
    parent_position = {}
    if not edges.empty:
        for r in edges[edges.relation == "similar"].itertuples():
            parent_position.setdefault((r.source, r.target), r.position)
    frame = items.get("sitemap_frame", pd.DataFrame())
    drawn = frame[frame.selected_for_screen].set_index("trackId") if not frame.empty else pd.DataFrame()
    stratum = apps.set_index("app_id")["rating_count"].map(rating_stratum)

    rows = []
    for r in app_rows.drop_duplicates(["app_id", "discovered_via"]).itertuples():
        sample = sample_of(r.discovered_via)
        row = {"trackId": r.app_id, "sample": sample, "country": COUNTRY, "snapshot_date": r.snapshot_date,
               "rating_stratum": None, "weight": None, "sitemap_leaf": None, "depth": r.depth}
        if sample == "random_screen":
            leaf = r.discovered_via.split(":", 1)[1]
            info = drawn.loc[r.app_id] if r.app_id in drawn.index else None
            row.update(source_detail=leaf, sitemap_leaf=leaf, rating_stratum=stratum.get(r.app_id),
                       position=None if info is None else info.position_in_leaf,
                       weight=None if info is None else info.weight_screen)
        elif sample == "category_page":
            row.update(source_detail=r.discovered_via, position=seeds.get(r.app_id))
        else:
            parent = r.discovered_via.split(":", 1)[1]
            row.update(source_detail=parent, position=parent_position.get((parent, r.app_id)))
        rows.append(row)
    app_samples = pd.DataFrame(rows, columns=["trackId", "sample", "source_detail", "country", "position",
                                              "snapshot_date", "rating_stratum", "weight", "sitemap_leaf", "depth"])

    leaves = items.get("sitemap_leaves", pd.DataFrame(columns=["leaf"]))
    if not frame.empty:
        reached = set(apps.app_id)
        errors = items["error"]
        missing = set(errors.loc[errors["stage"] == "app", "target"]) if not errors.empty else set()
        frame = frame.copy()
        frame["available_es"] = [True if i in reached else (False if i in missing else None) if drawn_flag else None
                                 for i, drawn_flag in zip(frame.trackId, frame.selected_for_screen)]
        leaves = leaves[["leaf", "leaf_url", "shard", "n_shards", "leaf_group", "group_size", "selected", "n_ids",
                         "snapshot_date"]]
    return app_samples, leaves, frame


def developers(metadata, metrics):
    m = metadata.merge(metrics[["trackId", "averageUserRating", "userRatingCount", "is_free",
                                "currentVersionReleaseDate"]], on="trackId")
    rows = []
    for (artist_id, artist_name), g in m.groupby(["artistId", "artistName"], dropna=True):
        w = g.userRatingCount.fillna(0)
        rated = g.averageUserRating.notna() & (w > 0)
        rows.append({"artistId": artist_id, "artistName": artist_name, "n_apps_in_sample": len(g),
                     "n_primary_genres": g.primaryGenreId.nunique(), "total_rating_count": float(w.sum()),
                     "weighted_avg_rating": round(float((g.averageUserRating[rated] * w[rated]).sum() / w[rated].sum()), 4)
                     if rated.any() else None,
                     "first_release_date": g.release_date.dropna().min() if g.release_date.notna().any() else None,
                     "last_update_date": g.currentVersionReleaseDate.dropna().max()
                     if g.currentVersionReleaseDate.notna().any() else None,
                     "share_free": round(float(g.is_free.astype(float).mean()), 4),
                     "snapshot_date": g.snapshot_date.iloc[0]})
    return pd.DataFrame(rows)


def analysis(t, a, page_sample):
    meta, met, feat, samp = t["apps_metadata"], t["apps_storefront_metrics"], t["apps_page_features"], t["app_samples"]
    wide = meta[["trackId", "trackName", "artistId", "artistName", "primaryGenreId", "primaryGenreName", "release_date",
                 "contentAdvisoryRating", "n_screenshots", "description_length", "reference_country"]]
    es = met.set_index("trackId")[["available", "averageUserRating", "userRatingCount", "price", "is_free",
                                   "days_since_update", "app_age_days", "log_rating_count"]].add_suffix("_es")
    wide = wide.join(es, on="trackId")
    wide["rating_stratum"] = wide.userRatingCount_es.map(rating_stratum)
    wide["has_min_ratings"] = wide.userRatingCount_es.fillna(0) >= MIN_RATINGS
    random_rows = samp[samp["sample"] == "random_screen"].drop_duplicates("trackId").set_index("trackId")
    wide["weight_screen"] = wide.trackId.map(random_rows["weight"])
    for flag, sample in (("in_random_screen", "random_screen"), ("in_similar", "similar_app"),
                         ("in_category_page", "category_page"), ("in_apple_match", "apple_match")):
        wide[flag] = wide.trackId.isin(samp.loc[samp["sample"] == sample, "trackId"])
    wide["page_sample"] = wide.trackId.map(page_sample)
    f = feat.set_index("trackId")
    for column in ["has_in_app_purchases", "share_1_star", "share_5_star", "is_featured", "n_similar_apps",
                   "n_app_events", "has_video", "contains_ads"]:
        wide[column] = wide.trackId.map(f[column])
    wide["has_page"] = True
    m = met.set_index("trackId")
    wide["min_installs_es"] = wide.trackId.map(m["min_installs"])
    wide["installs_exact_es"] = wide.trackId.map(m["installs_exact"])
    wide["snapshot_date"] = wide.trackId.map(meta.set_index("trackId")["snapshot_date"])
    return wide


def cards_table(cards, in_sample):
    columns = ["trackId", "trackName", "artistName", "averageUserRating", "primaryGenreName", "installs_label",
               "price", "contentAdvisoryRating", "in_app_range_text", "seen_on", "times_seen", "in_sample",
               "snapshot_date"]
    if cards.empty:
        return pd.DataFrame(columns=columns)
    times_seen = cards.groupby("app_id").size()
    c = cards.drop_duplicates("app_id")
    return pd.DataFrame({"trackId": c.app_id, "trackName": c.title, "artistName": c.developer,
                         "averageUserRating": c.score, "primaryGenreName": c.category_name,
                         "installs_label": c.installs_label, "price": c.price,
                         "contentAdvisoryRating": c.content_rating, "in_app_range_text": c.in_app_range_text,
                         "seen_on": c.seen_on, "times_seen": c.app_id.map(times_seen),
                         "in_sample": c.app_id.isin(in_sample), "snapshot_date": c.snapshot_date})[columns]


# ------------------------------------------------------------ documentation and quality

def data_dictionary(tables):
    rows, missing = [], []
    for name, df in tables.items():
        for column in df.columns:
            doc = DOCS.get(f"{name}.{column}") or DOCS.get(column)
            if doc is None:
                missing.append(f"{name}.{column}")
                continue
            rows.append({"table": name, "column": column, "dtype": str(df[column].dtype),
                         "description": doc[0], "origin": doc[1]})
    if missing:
        raise SystemExit(f"columns without a description in DOCS: {missing}")
    return pd.DataFrame(rows)


def has_value(v):
    if isinstance(v, (list, dict, str)):
        return len(v) > 0
    return v is not None and not pd.isna(v)


def field_completeness(apps):
    """Share of apps with a value for each parsed page field (crawl bookkeeping columns left out)."""
    skip = set(CRAWL_FIELDS) | {"collected_at_ts", "collected_at", "sample", "release_date", "currentVersionReleaseDate"}
    rows = []
    for field in sorted(c for c in apps.columns if c not in skip):
        present = apps[field].map(has_value)
        rows.append({"field": field, "n_present": int(present.sum()), "pct_present": round(100 * present.mean(), 1)})
    return pd.DataFrame(rows)


def pct(part, whole):
    return f"{100 * part / whole:.1f} %" if whole else "n/a"


def report(tables, items, completeness, stats_by_crawl):
    apps = items["app"].drop_duplicates("app_id")
    meta, met, samp = tables["apps_metadata"], tables["apps_storefront_metrics"], tables["app_samples"]
    n = len(meta)
    lines = [f"# Google Play tables report: snapshot(s) {', '.join(sorted(meta.snapshot_date.unique())) if n else '?'}", ""]

    lines += ["## Size", "", f"- Apps: **{n}** · reviews: {len(tables['apps_reviews'])} · similar edges: "
              f"{len(tables['similar_apps'])} · more-by edges: {len(tables['more_by_apps'])} · cards: "
              f"{len(tables['app_cards'])} · errors: {len(tables['crawl_errors'])}", "",
              "| sample | apps |", "|---|---|"] + [f"| {s} | {k} |" for s, k in samp["sample"].value_counts().items()]
    if n:
        lines += ["", "| depth | apps |", "|---|---|"] + \
                 [f"| {d} | {c} |" for d, c in apps["depth"].value_counts().sort_index().items()]
        seeded = apps["seed_category"].dropna()
        if len(seeded):
            lines += ["", "| seed category | apps |", "|---|---|"] + \
                     [f"| {c} | {k} |" for c, k in seeded.value_counts().items()]

    frame = tables["sitemap_frame"]
    if not frame.empty:
        drawn = frame[frame.selected_for_screen]
        random_rows = samp[samp["sample"] == "random_screen"]
        weights = random_rows["weight"]
        lines += ["", "## Sitemap sample", "",
                  f"- Leaves drawn: {int(tables['sitemap_leaves']['selected'].sum())} of {len(tables['sitemap_leaves'])}"
                  f" · ids in those leaves: {len(frame)} · drawn: {len(drawn)}",
                  f"- Drawn ids with a Spanish page: {pct(int((drawn.available_es == True).sum()), len(drawn))} · "  # noqa: E712
                  f"404 / no app data: {pct(int((drawn.available_es == False).sum()), len(drawn))} · "  # noqa: E712
                  f"not crawled yet: {int(drawn.available_es.isna().sum())}",
                  f"- Sum of weight_screen (all drawn ids) ≈ {drawn.weight_screen.sum():,.0f} apps in the sitemaps; "
                  f"over apps with a page: {weights.sum():,.0f}",
                  "", "| rating_stratum (random apps) | apps |", "|---|---|"] + \
                 [f"| {s} | {k} |" for s, k in random_rows["rating_stratum"].value_counts().sort_index().items()]

    if n:
        lines += ["", "## Completeness of the parsed page fields", "", "| field | filled | core? |", "|---|---|---|"]
        for r in completeness.itertuples():
            core = r.field in CORE_FIELDS
            flag = " ⚠️ below 95 %" if core and r.pct_present < 95 else ""
            lines.append(f"| {r.field} | {r.pct_present:.1f} % | {'core' + flag if core else ''} |")

        def violations(mask, label):
            count = int(mask.fillna(False).sum())
            return f"- {label}: **{count}**" + (" ⚠️" if count else " ✅")

        hist_sum = apps[[f"hist_{s}" for s in range(1, 6)]].sum(axis=1, min_count=5)
        ratio = (hist_sum / apps["rating_count"]).dropna()
        lines += ["", "## Sanity checks", "",
                  violations(apps["installs_exact"] < apps["min_installs"], "installs_exact < min_installs"),
                  violations((apps["score"] < 1) | (apps["score"] > 5), "score outside 1-5"),
                  violations(apps["rating_count"] < apps["written_review_count"], "rating_count < written_review_count"),
                  violations(met["app_age_days"] < 0, "app_age_days < 0"),
                  violations(met["days_since_update"] < 0, "days_since_update < 0"),
                  f"- Histogram total / rating_count: median {ratio.median():.4f} (should be ≈ 1)" if len(ratio) else "- Histogram: n/a",
                  f"- Apps without a 'Similar apps' section: {pct(int((apps['similar_count'] == 0).sum()), n)}",
                  f"- App rows in more than one crawl (kept once): {len(items['app']) - n}"]

    similar = tables["similar_apps"]
    if len(similar) and n:
        cards = tables["app_cards"]
        developer_of = pd.concat([cards.set_index("trackId")["artistName"], meta.set_index("trackId")["artistName"]])
        developer_of = developer_of[~developer_of.index.duplicated(keep="last")]
        same = similar["trackId"].map(developer_of) == similar["similar_trackId"].map(developer_of)
        by_category = similar.assign(same=same).merge(meta[["trackId", "primaryGenreId"]], on="trackId")
        top = by_category.groupby("primaryGenreId")["same"].mean().sort_values(ascending=False).head(5)
        lines += ["", "## Network", "",
                  f"- Similar targets also in the data: {pct(int(similar['similar_in_sample'].sum()), len(similar))}",
                  f"- **Similar edges pointing to the same developer: {pct(int(same.sum()), len(similar))}** "
                  "(informational: Play's own 'Similar games' often lists the same studio; "
                  "a sudden jump would suggest 'More by' leaking into 'Similar')",
                  "- Highest same-developer share by category: " + ", ".join(f"{c} {v:.0%}" for c, v in top.items())]

    matches = tables.get("apple_matches")
    if matches is not None and len(matches):
        found = matches[matches.match_method != "not_found"]
        lines += ["", "## App Store matching", "",
                  f"- Apple apps looked up: {len(matches)} · found on Play: {len(found)} ({pct(len(found), len(matches))})"
                  f" · verified: {int(found.verified.sum())} ({pct(int(found.verified.sum()), len(found))} of found)",
                  "- By method: " + ", ".join(f"{k}: {v}" for k, v in matches.match_method.value_counts().items()),
                  f"- Same website domain: {int(found.same_website_domain.sum())} · median title similarity: "
                  f"{found.title_similarity.median():.2f} · median developer similarity: "
                  f"{found.developer_similarity.median():.2f}" if len(found) else "- No app found yet"]
    lines += ["", "## Requests"]
    for crawl, stats in stats_by_crawl.items():
        lines += ["", f"**{crawl}** (close reason: {stats.get('close_reason', '?')})",
                  f"- Downloads: {stats.get('downloader/request_count', 0)} · cache hits: {stats.get('httpcache/hit', 0)} · "
                  f"new pages stored: {stats.get('httpcache/store', 0)}",
                  "- Status codes: " + ", ".join(f"{k.rsplit('/', 1)[-1]}: {v}" for k, v in sorted(stats.items())
                                                  if k.startswith("downloader/response_status_count/")),
                  f"- Retries: {stats.get('retry/count', 0)} · robots.txt-forbidden: {stats.get('robotstxt/forbidden', 0)}",
                  f"- Run time: {float(stats.get('run_seconds', 0)) / 60:.1f} min (includes any time the machine slept)"]
    errors = tables["crawl_errors"]
    if not errors.empty:
        lines += ["", "- Errors by stage/status: " + ", ".join(
            f"{k}: {v}" for k, v in errors.groupby(["stage", "status"], dropna=False).size().items())]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("crawls", nargs="+", type=Path, help="crawl folders (items.jsonl + httpcache/)")
    parser.add_argument("--out", type=Path, help="default: <first crawl>/tables")
    parser.add_argument("--apple-dir", type=Path, help="César's App Store tables (adds apple_matches), "
                                                       "e.g. data/apple_app_store")
    args = parser.parse_args()
    out = args.out or args.crawls[0] / "tables"
    apple = pd.read_csv(args.apple_dir / "apps_metadata.csv",
                        usecols=["trackId", "bundleId", "trackName", "artistName", "sellerName", "sellerUrl"]) \
        if args.apple_dir else None

    items = combine([load_crawl(c) for c in args.crawls])
    if items["app"].empty:
        raise SystemExit("no app records found")
    tables = build(items, apple)
    completeness = field_completeness(items["app"].drop_duplicates("app_id"))
    tables["field_completeness"] = completeness
    tables["data_dictionary"] = data_dictionary(tables)

    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("gp_*.csv"):  # tables of the previous layout
        stale.unlink()
    for name, df in tables.items():
        if name == "sitemap_frame":
            df.to_csv(out / f"{name}.csv.gz", index=False, encoding="utf-8", compression="gzip")
        else:
            df.to_csv(out / f"{name}.csv", index=False, encoding="utf-8")
    stats = {}
    for crawl in args.crawls:
        stats_file = crawl / "stats.json"
        stats[crawl.name] = json.loads(stats_file.read_text()) if stats_file.exists() else {}
    (out / "crawl_report.md").write_text(report(tables, items, completeness, stats), encoding="utf-8")
    print(f"tables and crawl_report.md in {out}")
    for name, df in tables.items():
        print(f"  {name}: {len(df)} rows")


if __name__ == "__main__":
    main()
