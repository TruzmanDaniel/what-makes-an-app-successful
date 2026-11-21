"""
App Store page scraper: functions to read the data of one app page.

Every App Store app page (https://apps.apple.com/{cc}/app/id{trackId}) carries a JSON block
<script id="serialized-server-data"> with all the information the page shows. These functions
read that JSON. They do NOT make network requests: the notebook downloads the page (http_get,
cache, pauses, budget) and passes the HTML or the parsed JSON here.

Usage from the notebook (same folder):
    from functions_scrapper import page_data, extract_page
    d = page_data(html)
    row = extract_page(d)

Each get_* function receives `d` = page_data(html) and returns one piece of information.
Missing sections return None / [] / 0 instead of failing (Apple can change the JSON any time).
Reviewer names are never read (GDPR).
"""

import json
import re

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# 1. Reading the page and small helpers
# ---------------------------------------------------------------------------

def page_data(html):
    """JSON shown by the page (<script id="serialized-server-data">) -> dict, or None."""
    m = re.search(r'<script[^>]*id="serialized-server-data"[^>]*>(.*?)</script>', html or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))["data"][0]["data"]
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def shelf(d, name):
    """Items of one section of the page (shelfMapping[name].items); [] if missing."""
    return ((d.get("shelfMapping") or {}).get(name) or {}).get("items") or []


def parse_price(txt):
    """'$4.99' / '4,99 €' / '1,299.00' -> float (None if there is no number)."""
    s = re.sub(r"[^\d.,]", "", txt or "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if len(s.split(",")[-1]) == 2 else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def parse_count(txt):
    """Abbreviated counts shown by Apple -> int: '87K' -> 87000, '1.2M' -> 1200000, '95' -> 95."""
    if txt is None:
        return None
    if isinstance(txt, (int, float)):
        return int(txt)
    m = re.match(r"\s*([\d.,]+)\s*([KMB]?)", str(txt), re.I)
    if not m:
        return None
    number = float(m.group(1).replace(",", ""))
    factor = {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[m.group(2).upper()]
    return int(round(number * factor))


def parse_page_date(txt):
    """'Sat Oct 31 2026 17:37:31 GMT+0000 (...)' -> UTC Timestamp (NaT if it cannot be read)."""
    m = re.match(r"\w{3} (\w{3} \d{1,2} \d{4} \d{2}:\d{2}:\d{2})", txt or "")
    return pd.to_datetime(m.group(1), format="%b %d %Y %H:%M:%S", utc=True) if m else pd.NaT


# ---------------------------------------------------------------------------
# 2. Identification and listing
# ---------------------------------------------------------------------------

def get_subtitle(d):
    """Subtitle under the app name (not given by the iTunes API). E.g. 'Play Millions of Games'."""
    return (d.get("lockup") or {}).get("subtitle")


def get_platforms(d):
    """Devices the app page lists, e.g. ['phone', 'pad']."""
    return list(d.get("appPlatforms") or [])


def get_capabilities(d):
    """'Supports' section, e.g. ['Game Center', 'SharePlay'] ([] if missing)."""
    return [i.get("title") for i in shelf(d, "capabilities") if i.get("title")]


def get_media(d):
    """Promo video and screenshots: has_video, n_videos."""
    sm = d.get("shelfMapping") or {}
    media = [i for k in sm if k.startswith("product_media") or k == "videos" for i in shelf(d, k)]
    n_videos = sum(1 for i in media if i.get("video"))
    return {"has_video": n_videos > 0, "n_videos": n_videos}


# ---------------------------------------------------------------------------
# 3. Monetisation
# ---------------------------------------------------------------------------

def get_in_app_purchases(d):
    """IAP flag and the items Apple lists (only the top ~10) with their prices."""
    offer = d.get("titleOfferDisplayProperties") or {}
    items = [{"iap_name": p.get("leadingText"),
              "iap_price_text": p.get("trailingText"),
              "iap_price": parse_price(p.get("trailingText"))}
             for it in shelf(d, "information") if it.get("title") == "In-App Purchases"
             for p in it.get("items", [])]
    return {"has_in_app_purchases": offer.get("hasInAppPurchases"), "iap_items": items}


def get_external_purchases(d):
    """True if the app offers purchases outside Apple's payment system."""
    return (d.get("titleOfferDisplayProperties") or {}).get("hasExternalPurchases")


# ---------------------------------------------------------------------------
# 4. Ratings and visibility
# ---------------------------------------------------------------------------

def get_histogram(d):
    """Number of ratings per star (5 to 1). Apple sends some counts as decimals -> rounded."""
    counts = (shelf(d, "productRatings") or [{}])[0].get("ratingCounts")
    if not counts or len(counts) != 5:
        return {f"ratings_{s}": None for s in (5, 4, 3, 2, 1)}
    return {f"ratings_{s}": round(n) for s, n in zip((5, 4, 3, 2, 1), counts)}


def get_chart_position(d):
    """Rank in its category chart, shown at the top of the page (None if the app is not in a chart).
    E.g. Roblox -> {'chart_position': 2, 'chart_category': 'Action'}."""
    for item in shelf(d, "informationRibbon"):
        if item.get("heading") == "Chart":
            pos = (item.get("content") or {}).get("position")
            return {"chart_position": int(pos) if str(pos or "").isdigit() else None,
                    "chart_category": item.get("caption")}
    return {"chart_position": None, "chart_category": None}


def get_featured(d):
    """Apple editorial stories that feature the app right now ('Featured In')."""
    stories = [{"story_heading": i.get("heading"), "story_title": i.get("title")} for i in shelf(d, "featuredIn")]
    return {"is_featured": len(stories) > 0, "n_featured_stories": len(stories), "stories": stories}


def get_editors_choice(d):
    """Editors' Choice badge and Apple's note about the app."""
    ec = [i.get("review") or {} for i in shelf(d, "allProductReviews") + shelf(d, "editorsChoiceProductReviews")
          if i.get("sourceType") == "editorsChoice"]
    return {"editors_choice": bool(ec and ec[0].get("showsBadge")),
            "editors_notes": ec[0].get("notes") if ec else None}


def get_app_events(d):
    """Live in-app events shown on the page (title, type, dates)."""
    return [{"event_title": e.get("title"), "event_subtitle": e.get("subtitle"), "event_kind": e.get("kind"),
             "event_start": e.get("startDate"), "event_end": e.get("endDate")}
            for e in shelf(d, "appEvents")]


# ---------------------------------------------------------------------------
# 5. Privacy
# ---------------------------------------------------------------------------

PRIVACY_TYPES = {"DATA_USED_TO_TRACK_YOU": "privacy_track",
                 "DATA_LINKED_TO_YOU": "privacy_linked",
                 "DATA_NOT_LINKED_TO_YOU": "privacy_not_linked"}


def get_privacy(d):
    """Number of data categories per privacy type. None = section missing (unknown, not zero)."""
    ptypes = shelf(d, "privacyTypes")
    if not ptypes:
        return {**{v: None for v in PRIVACY_TYPES.values()}, "privacy_other": None}
    privacy = {v: 0 for v in PRIVACY_TYPES.values()}
    other = {}
    for it in ptypes:
        n = len(it.get("categories") or [])
        if it.get("identifier") in PRIVACY_TYPES:
            privacy[PRIVACY_TYPES[it["identifier"]]] = n
        else:
            other[it.get("identifier")] = n
    privacy["privacy_other"] = json.dumps(other) if other else None
    return privacy


def get_privacy_categories(d):
    """Which data each privacy type covers, one row per (type, category).
    E.g. ('DATA_LINKED_TO_YOU', 'Location')."""
    return [{"privacy_type": it.get("identifier"), "data_category": c.get("title")}
            for it in shelf(d, "privacyTypes") for c in (it.get("categories") or [])]


# ---------------------------------------------------------------------------
# 6. Network: similar apps and developer's other apps
# ---------------------------------------------------------------------------

def _lockup_row(item):
    """Fields Apple shows for a recommended app (node attributes without opening its page)."""
    return {"adamId": int(item["adamId"]) if str(item.get("adamId", "")).isdigit() else None,
            "name": item.get("title"),
            "subtitle": item.get("subtitle"),
            "developer": item.get("developerName"),
            "rating": item.get("rating"),
            "rating_count": parse_count(item.get("ratingCount")),     # Apple shows '87K', '1.2M'
            "age_rating": item.get("ageRating"),
            "is_editors_choice": item.get("isEditorsChoice")}


def get_similar_apps(d):
    """Ids of 'You Might Also Like', in display order (edges of the recommendation network)."""
    return [int(i["adamId"]) for i in shelf(d, "similarItems") if str(i.get("adamId", "")).isdigit()]


def get_similar_apps_details(d):
    """Same apps with the metrics the page shows for each one (rating, rating count, subtitle...)."""
    return [_lockup_row(i) for i in shelf(d, "similarItems")]


def get_more_by_developer(d):
    """'More by <developer>' apps with their metrics (developer network). [] if the developer has one app."""
    return [_lockup_row(i) for i in shelf(d, "moreByDeveloper")]


# ---------------------------------------------------------------------------
# 7. Version history (maintenance)
# ---------------------------------------------------------------------------

def find_version_history(o):
    """The 'See All' version-history page is embedded in the same JSON (flowAction page='versionHistory')."""
    stack = [o]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            if x.get("page") == "versionHistory" and isinstance(x.get("pageData"), dict):
                return [i for sh in x["pageData"].get("shelves", []) for i in sh.get("items", [])]
            stack.extend(x.values())
        elif isinstance(x, list):
            stack.extend(x)
    return []


def get_version_history(d):
    """Last ~25 versions (Apple's limit): version number, date and release notes."""
    return [{"version_string": (v.get("primarySubtitle") or "").replace("Version ", "") or None,
             "version_date": parse_page_date(v.get("secondarySubtitle")),
             "version_notes": v.get("text")}
            for v in find_version_history(d)]


def version_summary(versions, snapshot_ts):
    """Update-frequency summary of get_version_history() at the collection date (UTC Timestamp)."""
    dts = sorted([v["version_date"] for v in versions if pd.notna(v["version_date"])])
    if not dts:
        return {"n_versions_listed": 0, "first_listed_version_date": None, "history_window_days": np.nan,
                "updates_per_30d": np.nan, "median_days_between_updates": np.nan}
    gaps = np.diff([t.value for t in dts]) / 86_400e9
    window = (snapshot_ts - dts[0]).days
    return {"n_versions_listed": len(dts),
            "first_listed_version_date": dts[0].strftime("%Y-%m-%d"),
            "history_window_days": window,
            "updates_per_30d": round(len(dts) / window * 30, 3) if window > 0 else np.nan,
            "median_days_between_updates": round(float(np.median(gaps)), 2) if len(gaps) else np.nan}


# ---------------------------------------------------------------------------
# 8. Everything together
# ---------------------------------------------------------------------------

def extract_page(d):
    """Everything we keep from one app page.

    Same keys as the notebook's extract_page (features, iap, similar, featured, versions),
    plus new ones: similar_details, more_by_developer, privacy_categories, events.
    """
    iap = get_in_app_purchases(d)
    featured = get_featured(d)
    media = get_media(d)
    events = get_app_events(d)
    features = {
        "subtitle": get_subtitle(d),
        "has_in_app_purchases": iap["has_in_app_purchases"],
        "has_external_purchases": get_external_purchases(d),
        **get_histogram(d),
        **get_chart_position(d),
        "is_featured": featured["is_featured"],
        "n_featured_stories": featured["n_featured_stories"],
        **get_editors_choice(d),
        **get_privacy(d),
        "n_app_events": len(events),
        "has_video": media["has_video"],
        "platforms": "|".join(get_platforms(d)),
        "capabilities": "|".join(get_capabilities(d)),
    }
    return {
        "features": features,
        "iap": iap["iap_items"],
        "similar": get_similar_apps(d),
        "similar_details": get_similar_apps_details(d),
        "more_by_developer": get_more_by_developer(d),
        "featured": featured["stories"],
        "privacy_categories": get_privacy_categories(d),
        "events": events,
        "versions": get_version_history(d),
    }
