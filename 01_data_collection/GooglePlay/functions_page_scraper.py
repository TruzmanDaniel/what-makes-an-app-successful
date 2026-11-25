"""Google Play app pages: HTTP client and page reader, used by google_play_collect.py.

Where the data lives on an app page (https://play.google.com/store/apps/details?id=...&hl=en&gl=us):
- JSON-LD: one <script type="application/ld+json"> with name, category, rating, price, content rating.
- Data blocks: <script> tags calling AF_initDataCallback({key: 'ds:N', data: [...]}). They are nested
  JSON lists with no field names, so each variable is a path of indices, e.g. installs = ds:5[1][2][13].
  ds:5 = the app itself, ds:8 = "More by" and "Similar apps" (app cards), ds:10 = up to 20 reviews,
  ds:6 = events & offers. read_page() lists every path used.
- Developer pages (/store/apps/developer?id=<name>) carry the same app cards as ds:8.

Rules: robots.txt is checked before every request, DELAY seconds between requests, back-off on 429/5xx.
No reviewer names or ids are kept (the review id is hashed).
"""
import datetime as dt
import hashlib
import json
import re
import time
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

BASE = "https://play.google.com"
COUNTRY = "us"   # same reference storefront as the App Store tables
LANG = f"hl=en&gl={COUNTRY}"
DELAY = 3        # seconds between requests (team rule: 2-3 s)
HEADERS = {"User-Agent": "Mozilla/5.0 (UC3M Web Analytics student project)"}

robots = RobotFileParser(BASE + "/robots.txt")
robots.read()


# ----------------------------------------------------------------------------- HTTP

_last = [0.0]


def fetch(url, tries=4):
    """GET with robots check, a fixed delay and back-off. Returns (status, html)."""
    if not robots.can_fetch("*", url):
        raise PermissionError(f"robots.txt disallows {url}")
    for i in range(tries):
        wait = DELAY - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            _last[0] = time.time()
        except requests.RequestException:
            _last[0] = time.time()
            time.sleep(10 * (i + 1))
            continue
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(int(r.headers.get("Retry-After", 0)) or 30 * (i + 1))
            continue
        return r.status_code, r.text
    return None, ""


# ----------------------------------------------------------------------------- data blocks

def data_blocks(html):
    """{'ds:5': [...], ...}: the JSON inside each AF_initDataCallback script."""
    pattern = r"AF_initDataCallback\(\{key: '(ds:\d+)', hash: '\d+', data:(.*?), sideChannel: \{\}\}\);</script>"
    return {key: json.loads(data) for key, data in re.findall(pattern, html, re.S)}


def at(obj, *path):
    """obj[p0][p1]... or None when any step is missing."""
    for p in path:
        try:
            obj = obj[p]
        except (IndexError, KeyError, TypeError):
            return None
    return obj


def json_ld(soup):
    tag = soup.find("script", type="application/ld+json")
    return json.loads(tag.string) if tag else {}


def app_sections(ds8):
    """{'Similar apps': [item, ...], 'More by Duolingo': [...]} from block ds:8."""
    sections = {}
    for sec in at(ds8, 1, 1) or []:
        title = at(sec, 21, 1, 0)
        if title:
            sections[title] = at(sec, 21, 0) or []
    return sections


def list_item(item):
    """The fields every app card carries in a list (Similar apps, More by, category pages)."""
    return {
        "app_id": at(item, 0, 0), "title": at(item, 3), "developer": at(item, 14),
        "score": at(item, 4, 1), "category": at(item, 5), "installs": at(item, 15),
        "price": (at(item, 8, 1, 0, 0) or 0) / 1e6, "content_rating": at(item, 24, 0),
        "in_app_range": at(item, 29, 0),
    }


def in_app_range(text):
    """'€0.99 - €239.99 if billed through Play' -> (0.99, 239.99)."""
    prices = [float(p.replace(",", "")) for p in re.findall(r"(\d[\d,]*\.?\d*)", text or "")]
    return (min(prices), max(prices)) if prices else None


# ----------------------------------------------------------------------------- app page

def g(d, i, *rest):
    """d[i][...] from ds:5[1][2]. Small apps keep the high indices in a sparse dict at the end
    of the list, keyed by str(i + 1) (e.g. the update date at [112]['146'] instead of [145])."""
    v = at(d, i, *rest)
    if v is None and isinstance(d, list) and d and isinstance(d[-1], dict):
        v = at(d[-1], str(i + 1), *rest)
    return v


def ts_date(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d") if isinstance(ts, (int, float)) else None


def strip_html(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).replace("&amp;", "&").strip() if s else None


def safety(d):
    rows = {at(r, 1) or "": at(r, 2, 1) for r in (g(d, 136, 1) or [])}
    text = " | ".join(rows).lower()
    if not rows:
        return {}
    return {
        "data_shared": None if not text else "no data shared" not in text,
        "data_collected": None if not text else "no data collected" not in text,
        "data_encrypted": "encrypted in transit" in text and "not encrypted" not in text,
        "data_deletable": "deleted" in text and "can't be deleted" not in text,
        "data_shared_types": next((v for k, v in rows.items() if "share" in k.lower() and "no data" not in k.lower()), None),
        "data_collected_types": next((v for k, v in rows.items() if "collect" in k.lower() and "no data" not in k.lower()), None),
    }


def read_card(c):
    """Basic info shown on an app card in the 'Similar apps' / 'More by' sections (so linked apps we
    never open still have a title, rating, genre and installs for the graph)."""
    p = at(c, 8, 1, 0)
    return {"package_name": at(c, 0, 0), "trackName": at(c, 3), "artistName": at(c, 14),
            "averageUserRating": at(c, 4, 1), "primaryGenreName": at(c, 5), "installs_label": at(c, 15),
            "price": (at(p, 0) or 0) / 1e6 if p else None, "currency": at(p, 1) if p else None,
            "contentAdvisoryRating": at(c, 24, 0), "in_app_range_text": at(c, 29, 0)}


def read_page(html):
    """Everything we keep from one Play app page. Paths are inside ds:5[1][2] (d) unless noted."""
    ds = data_blocks(html)
    d = at(ds.get("ds:5"), 1, 2)
    if not d:
        return None
    ld = json_ld(BeautifulSoup(html, "html.parser"))
    hist = [g(d, 51, 1, i, 1) for i in range(1, 6)] if g(d, 51, 1) else [None] * 5
    chart = g(d, 58)
    iap = in_app_range(g(d, 19, 0))
    sections = app_sections(ds.get("ds:8"))
    similar = next(([at(i, 0, 0) for i in v] for k, v in sections.items() if k.startswith("Similar")), [])
    more_by = next(([at(i, 0, 0) for i in v] for k, v in sections.items() if k.startswith("More by")), [])
    cards = [read_card(i) for k, v in sections.items() if k.startswith(("Similar", "More by")) for i in v]
    reviews = []
    for r in at(ds.get("ds:10"), 0) or []:
        rid = at(r, 0)
        reviews.append({
            "review_id_hash": hashlib.sha256(rid.encode()).hexdigest()[:16] if isinstance(rid, str) else None,
            "rating": at(r, 2), "content": at(r, 4), "updated": ts_date(at(r, 5, 0)),
            "thumbs_up": at(r, 6), "app_version": at(r, 10), "has_dev_reply": at(r, 7, 1) is not None,
            "reply_date": ts_date(at(r, 7, 2, 0)),
        })
    return {
        "package_name": g(d, 77, 0), "trackName": g(d, 0, 0), "artistName": g(d, 68, 0), "artistId": g(d, 68, 2),
        "sellerName": g(d, 69, 4, 0),
        "developer_country": ((g(d, 69, 4, 2, 0) or "").split("\n")[-1] or None),
        "sellerUrl": g(d, 69, 0, 5, 2),
        "primaryGenreId": g(d, 79, 0, 0, 2), "primaryGenreName": g(d, 79, 0, 0, 0),
        "contentAdvisoryRating": g(d, 9, 0), "content_descriptors": g(d, 9, 3, 1),
        "release_date": ts_date(g(d, 10, 1, 0)), "currentVersionReleaseDate": ts_date(g(d, 145, 0, 1, 0)),
        "version": g(d, 140, 0, 0, 0), "min_android": g(d, 140, 1, 1, 0, 0, 1), "target_sdk": g(d, 140, 1, 0, 0, 0),
        "n_screenshots": len(g(d, 78, 0) or []), "has_video": g(d, 100, 0, 0, 3, 2) is not None,
        "description": strip_html(g(d, 72, 0, 1)), "summary": strip_html(g(d, 73, 0, 1)),
        "releaseNotes": strip_html(g(d, 144, 1, 1)),
        "installs_exact": g(d, 13, 2), "installs_label": g(d, 13, 0),
        "averageUserRating": g(d, 51, 0, 1), "userRatingCount": g(d, 51, 2, 1),
        "written_review_count": g(d, 51, 3, 1), "ratings_1_to_5": hist,
        # rating per device type, keyed by Play's device code (same codes as Rohan's score_by_device)
        "score_by_device": {str(at(x, 0)): at(x, 1, 1) for x in g(d, 150, 1) or [] if at(x, 1, 1) is not None} or None,
        "chart_rank": int(re.sub(r"\D", "", chart[2])) if chart and isinstance(at(chart, 2), str) and re.search(r"\d", chart[2]) else None,
        "chart_name": at(chart, 0) if chart else None,
        "price": (g(d, 57, 0, 0, 0, 0, 1, 0, 0) or 0) / 1e6,
        "currency": at(ld, "offers", 0, "priceCurrency"),
        "contains_ads": g(d, 48) is not None, "has_in_app_purchases": g(d, 19) is not None,
        "iap_min_price": iap[0] if iap else None, "iap_max_price": iap[1] if iap else None,
        "permission_groups": [at(x, 0) for x in g(d, 74, 2, 0) or []],
        **safety(d),
        "n_app_events": len(at(ds.get("ds:6"), 1, 1) or []),
        "similar": similar, "more_by": more_by, "cards": cards, "reviews": reviews,
    }
