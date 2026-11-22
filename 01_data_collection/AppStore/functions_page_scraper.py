"""Functions of the app-page scraper: download an apps.apple.com page, parse its embedded JSON and build the page tables.

The notebook calls setup() first (section 4) to hand over its config and state containers; the HTTP client is reused from functions_api.
Used by the notebook sections 8.4 (page sample and download) and 10.2 (page tables).
"""
import json
import re
import time

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup

import functions_api as api

# ---- 1. Setup ----
# Config and state live in the notebook; setup() assigns them here (containers are shared by reference).

# config (set by the notebook)
PAGE_COUNTRY = None
PAGE_DELAY = None
SNAPSHOT_DATE = None

# state containers (created by the notebook, filled by the functions)
PAGE_ROWS = None
PAGE_STATUS = None
PAGE_SAMPLE = None

SNAP_TS = None      # SNAPSHOT_DATE as a UTC Timestamp (derived in setup)

_SETTABLE = {"PAGE_COUNTRY", "PAGE_DELAY", "SNAPSHOT_DATE", "PAGE_ROWS", "PAGE_STATUS", "PAGE_SAMPLE"}

def setup(**values):
    """Hand the notebook's config and state containers to this module (call before using its functions)."""
    global SNAP_TS
    unknown = set(values) - _SETTABLE
    if unknown: raise TypeError(f"setup(): unknown names {sorted(unknown)}")
    globals().update(values)
    if "SNAPSHOT_DATE" in values:
        SNAP_TS = pd.Timestamp(SNAPSHOT_DATE, tz="UTC")

# ---- 2. Reading a page ----
# Parse the JSON embedded in an app page into the fields we keep.

PAGE_URL = "https://apps.apple.com/{cc}/app/id{tid}"

def page_data(html):
    """JSON shown by the page (<script id="serialized-server-data">), or None.
    BeautifulSoup only finds that <script>; all page data is inside it as JSON (no browser needed)."""
    tag = BeautifulSoup(html or "", "html.parser").find("script", id="serialized-server-data")
    if tag is None: return None
    try: return json.loads(tag.string)["data"][0]["data"]
    except (ValueError, KeyError, IndexError, TypeError): return None

def shelf(d, name):
    """Items of one named shelf of the page data (empty list when missing)."""
    return ((d.get("shelfMapping") or {}).get(name) or {}).get("items") or []

def parse_price(txt):
    """'$4.99' / '4,99 €' / '1,299.00' -> float (None if no number)."""
    s = re.sub(r"[^\d.,]", "", txt or "")
    if not s: return None
    if "," in s and "." in s: s = s.replace(",", "")
    elif "," in s: s = s.replace(",", ".") if len(s.split(",")[-1]) == 2 else s.replace(",", "")
    try: return float(s)
    except ValueError: return None

def parse_page_date(txt):
    """'Sat Oct 31 2026 17:37:31 GMT+0000 (...)' -> UTC Timestamp."""
    m = re.match(r"\w{3} (\w{3} \d{1,2} \d{4} \d{2}:\d{2}:\d{2})", txt or "")
    return pd.to_datetime(m.group(1), format="%b %d %Y %H:%M:%S", utc=True) if m else pd.NaT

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

PRIVACY_TYPES = {"DATA_USED_TO_TRACK_YOU": "privacy_track", "DATA_LINKED_TO_YOU": "privacy_linked",
                 "DATA_NOT_LINKED_TO_YOU": "privacy_not_linked"}

def extract_page(d):
    """Everything we keep from one app page. Reviewer names are never read."""
    offer = d.get("titleOfferDisplayProperties") or {}
    iap = [{"iap_name": p.get("leadingText"), "iap_price_text": p.get("trailingText"), "iap_price": parse_price(p.get("trailingText"))}
           for it in shelf(d, "information") if it.get("title") == "In-App Purchases" for p in it.get("items", [])]
    counts = (shelf(d, "productRatings") or [{}])[0].get("ratingCounts")
    hist = {f"ratings_{s}": round(n) for s, n in zip((5, 4, 3, 2, 1), counts)} if counts and len(counts) == 5 \
           else {f"ratings_{s}": None for s in (5, 4, 3, 2, 1)}      # Apple sends some counts as decimals -> rounded
    ec = [i.get("review") or {} for i in shelf(d, "allProductReviews") + shelf(d, "editorsChoiceProductReviews")
          if i.get("sourceType") == "editorsChoice"]
    ptypes = shelf(d, "privacyTypes")
    privacy = {v: None for v in PRIVACY_TYPES.values()}                 # section missing -> unknown, not zero
    other = {}
    if ptypes:
        privacy = {v: 0 for v in PRIVACY_TYPES.values()}
        for it in ptypes:
            n = len(it.get("categories") or [])
            if it.get("identifier") in PRIVACY_TYPES: privacy[PRIVACY_TYPES[it["identifier"]]] = n
            else: other[it.get("identifier")] = n
    media = [i for k in (d.get("shelfMapping") or {}) if k.startswith("product_media") or k == "videos" for i in shelf(d, k)]
    versions = [{"version_string": (v.get("primarySubtitle") or "").replace("Version ", "") or None,
                 "version_date": parse_page_date(v.get("secondarySubtitle")), "version_notes": v.get("text")}
                for v in find_version_history(d)]
    return {
        "features": {"has_in_app_purchases": offer.get("hasInAppPurchases"), "has_external_purchases": offer.get("hasExternalPurchases"),
                     **hist, "is_featured": len(shelf(d, "featuredIn")) > 0, "n_featured_stories": len(shelf(d, "featuredIn")),
                     "editors_choice": bool(ec and ec[0].get("showsBadge")), "editors_notes": (ec[0].get("notes") if ec else None),
                     **privacy, "privacy_other": json.dumps(other) if other else None,
                     "n_app_events": len(shelf(d, "appEvents")), "has_video": any("video" in i for i in media)},
        "iap": iap,
        "similar": [int(i["adamId"]) for i in shelf(d, "similarItems") if str(i.get("adamId", "")).isdigit()],
        "featured": [{"story_heading": i.get("heading"), "story_title": i.get("title")} for i in shelf(d, "featuredIn")],
        "versions": versions,
    }

# ---- 3. Download ----
# Fetch one app page (cached, with an extra delay only when the network is hit) and store its parsed content.

def fetch_app_page(tid, cc=None):
    """Download and parse one app page; store the result in PAGE_ROWS and return its status."""
    cc = PAGE_COUNTRY if cc is None else cc
    url = PAGE_URL.format(cc=cc, tid=tid)
    if not api._cache_path(url, {}, "app_page").exists():           # extra wait only when we really hit the network
        gap = PAGE_DELAY - (time.time() - api._last_call[0])
        if gap > 0: time.sleep(gap)
    payload = api.http_get(url, {}, kind="app_page", expect="text", max_retries=2)
    d = page_data((payload or {}).get("text"))
    status = "ok" if d else ("no_page_data" if payload else "failed")
    PAGE_STATUS.append({"trackId": tid, "country": cc, "status": status})
    if d: PAGE_ROWS[tid] = dict(extract_page(d), collected_at=payload.get("_collected_at"), page_sample=PAGE_SAMPLE.get(tid))
    return status

# ---- 4. Page tables ----
# Helpers used to build the app-page tables (features, in-app purchases, featured stories, version history).

def version_summary(vers):
    """Update-frequency summary computed from the version history of one app page."""
    dts = sorted([v["version_date"] for v in vers if pd.notna(v["version_date"])])
    if not dts: return {"n_versions_listed": 0, "first_listed_version_date": None, "history_window_days": np.nan,
                        "updates_per_30d": np.nan, "median_days_between_updates": np.nan}
    gaps = np.diff([d.value for d in dts]) / 86_400e9
    window = (SNAP_TS - dts[0]).days
    return {"n_versions_listed": len(dts), "first_listed_version_date": dts[0].strftime("%Y-%m-%d"), "history_window_days": window,
            "updates_per_30d": round(len(dts) / window * 30, 3) if window > 0 else np.nan,
            "median_days_between_updates": round(float(np.median(gaps)), 2) if len(gaps) else np.nan}

def page_row_base(t, p):
    """Common key columns shared by the rows of every page table."""
    return {"trackId": t, "country": PAGE_COUNTRY, "snapshot_date": SNAPSHOT_DATE, "collected_at": p["collected_at"], "page_sample": p.get("page_sample")}

def page_child_table(pages, key, cols):
    """Page table with one row per item of pages[...][key] (iap, featured, versions)."""
    rows = [{**page_row_base(t, p), "position": i, **r} for t, p in pages.items() for i, r in enumerate(p[key], 1)]
    return pd.DataFrame(rows, columns=["trackId", "country", "snapshot_date", "collected_at", "position"] + cols)
