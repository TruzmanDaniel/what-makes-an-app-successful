"""Apple App Store: official iTunes Search/Lookup API and RSS charts (requests, as in the API labs).

Apple documents about 20 calls per minute, so we wait 3 s between calls.
The API never returns downloads; ratings are per country storefront.
"""
import time

import requests

SLEEP = 3
FIELDS = ["trackId", "trackName", "bundleId", "artistId", "artistName", "primaryGenreId", "primaryGenreName",
          "price", "currency", "averageUserRating", "userRatingCount", "releaseDate", "currentVersionReleaseDate",
          "version", "fileSizeBytes", "contentAdvisoryRating", "languageCodesISO2A"]


def _get(url, **params):
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    time.sleep(SLEEP)
    return r.json()


def top_chart(country="es", chart="topfreeapplications", genre=None, limit=100):
    """App ids of a top chart. With a genre id (6000-6027) it uses the legacy per-genre feed (max 100).

    chart: topfreeapplications, toppaidapplications or topgrossingapplications.
    """
    genre_part = f"/genre={genre}" if genre else ""
    j = _get(f"https://itunes.apple.com/{country}/rss/{chart}/limit={limit}{genre_part}/json")
    return [e["id"]["attributes"]["im:id"] for e in j["feed"].get("entry", [])]


def lookup(ids, country="es", batch=100):
    """Metadata for many app ids; several ids go in one call."""
    rows = []
    for i in range(0, len(ids), batch):
        j = _get("https://itunes.apple.com/lookup", id=",".join(map(str, ids[i:i + batch])), country=country)
        for r in j["results"]:
            rows.append({"store": "app_store", "country": country, **{k: r.get(k) for k in FIELDS}})
    return rows


def lookup_bundle_ids(bundle_ids, country="es"):
    """Find iOS apps by bundle id (useful to match Android package names)."""
    j = _get("https://itunes.apple.com/lookup", bundleId=",".join(bundle_ids), country=country)
    return j["results"]


def ratings_by_country(app_ids, countries):
    """Rating and rating count of the same apps in each country (for the choropleth map)."""
    rows = []
    for c in countries:
        for r in lookup(app_ids, country=c):
            rows.append({"app_id": r["trackId"], "country": c, "rating": r["averageUserRating"], "rating_count": r["userRatingCount"]})
    return rows


def reviews(app_id, country="es", pages=10):
    """Most recent reviews from Apple's customer reviews feed: up to 10 pages x 50.

    The author name is not kept (personal data).
    """
    out = []
    for p in range(1, pages + 1):
        j = _get(f"https://itunes.apple.com/{country}/rss/customerreviews/page={p}/id={app_id}/sortby=mostrecent/json")
        entries = j["feed"].get("entry", [])
        if not entries:
            break
        for e in entries:
            out.append({"app_id": app_id, "country": country, "rating": int(e["im:rating"]["label"]),
                        "title": e["title"]["label"], "text": e["content"]["label"],
                        "version": e["im:version"]["label"], "date": e["updated"]["label"]})
    return out
