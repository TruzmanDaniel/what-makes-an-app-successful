"""Google Play collection for the apps of the App Store sample.

The App Store notebook already chose WHICH apps to study (random sitemap sample, strata, charts,
search, developers, similar apps). This script finds those same apps on Google Play and scrapes
their Play page, so both stores can be merged on trackId.

Matching (Apple trackId -> Google Play package name):
  1. bundleId: open /store/apps/details?id=<bundleId>. Often the iOS bundle id is the Android package.
  2. developer: open /store/apps/developer?id=<developer name> (Apple artistName, then sellerName,
     then in capitals, since Play ids are case-sensitive, then without "Inc.", "LLC"...) and match
     the app title among that developer's apps (word order ignored).
  3. seller_url: open the developer's website (Apple sellerUrl, its own robots.txt respected) and
     follow its links to Google Play, keeping the one whose title matches.
  4. package_variant (chart apps only): try usual Android renamings of the bundleId
     (last part -> android or gp, or <id>.android).
  Search pages are disallowed by robots.txt, so an app that fails all of them is recorded as not found.
  A manual check of 25 not-found apps (23-11) showed that chart apps were mostly matching failures
  (different package, developer page only by numeric id) while random apps really were iOS-only;
  --rematch reruns the not-found apps with the current matching.
  build() drops wrong matches (one Play app per App Store app, plus MANUAL_REJECT), and
  --manual opens the known packages in MANUAL_PACKAGES for big apps that can't be found automatically.

Order: apps are processed by priority so a partial run is already useful:
  1 page_sample (apps whose App Store page was also scraped: stratified, chart winners, random fill)
  2 random_stratified   3 charts   4 random_screen (random sitemap)   5 the rest (search, developer, similar)

Output (data/google_play/, gitignored like data/apple_app_store/):
  raw/collected.jsonl   one line per Apple app processed: match result + everything read from its Play page.
                        It is the resume point: rerunning skips the trackIds already there.
  *.csv                 the tables, rebuilt from the jsonl with --build (names follow the App Store tables).

Rules: robots.txt checked before every request, DELAY seconds between requests, back-off on 429/5xx,
no reviewer names or ids kept (review id is hashed), no data in git.

Run from the repo root:
  python 01_data_collection/GooglePlay/google_play_collect.py --limit 50     # first 50 apps by priority
  python 01_data_collection/GooglePlay/google_play_collect.py                # everything (long; resumable)
  python 01_data_collection/GooglePlay/google_play_collect.py --build        # only rebuild the CSVs
  python 01_data_collection/GooglePlay/google_play_collect.py --rematch --max-priority 3   # retry not-found
  python 01_data_collection/GooglePlay/google_play_collect.py --manual       # known packages of big apps
  python 01_data_collection/GooglePlay/google_play_collect.py --from-rohan data/google_play/rohan/apple_matches.csv
        # plan A: open the packages Rohan matched (es store) in the US store, one request each
  python 01_data_collection/GooglePlay/google_play_collect.py --refresh      # re-download pages saved before the
        # 25-11 fields (score_by_device, reply_date, app cards)
"""
import argparse
import datetime as dt
import difflib
import hashlib
import json
import math
import re
import sys
import time
import unicodedata
import urllib.parse
from pathlib import Path
from urllib.robotparser import RobotFileParser

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).parent))
from google_play_inventory import BASE, HEADERS, robots, data_blocks, at, json_ld, app_sections, list_item, in_app_range  # noqa: E402
from bs4 import BeautifulSoup  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
APPLE = ROOT / "data" / "apple_app_store"
OUT = ROOT / "data" / "google_play"
RAW = OUT / "raw" / "collected.jsonl"

COUNTRY = "us"   # same reference storefront as the App Store tables
LANG = f"hl=en&gl={COUNTRY}"
DELAY = 3        # seconds between requests (team rule: 2-3 s)
TITLE_MIN = 0.80  # minimum title similarity to accept a developer-page match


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


# ----------------------------------------------------------------------------- matching

SUFFIX = re.compile(r"[,.]?\s+(inc|llc|ltd|limited|corp|corporation|co|gmbh|ag|ab|sa|s\.a|sl|s\.l|srl|bv|oy|plc|pty|pte|oü|ooo|as|spa|s\.p\.a)\.?$", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def title_core(s):
    """'Lyft: Request a Ride' -> 'lyft' ; keeps the part before ':' / ' - ' / ' | '."""
    return norm(re.split(r"\s[-–|:]\s|:\s", str(s or ""))[0])


def title_similarity(a, b):
    full = difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()
    core = difflib.SequenceMatcher(None, title_core(a), title_core(b)).ratio()
    # one title is the other plus extra words ("Telegram Messenger" vs "Telegram"), same developer page
    na, nb = norm(a), norm(b)
    short, long_ = sorted((na, nb), key=len)
    contained = 0.9 if len(short) >= 6 and re.search(rf"\b{re.escape(short)}\b", long_) else 0
    # same words in another order ("MileIQ: Mileage Tracker & Log" vs "Mileage Tracker & Log - MileIQ")
    words = difflib.SequenceMatcher(None, " ".join(sorted(na.split())), " ".join(sorted(nb.split()))).ratio()
    return round(max(full, core, contained, words), 3)


def developer_names(artist, seller):
    """Names to try on /store/apps/developer?id=. Play ids are case-sensitive
    ('MAPLE LABS CO., LTD' works, 'Maple Labs Co., Ltd' is a 404), so capitals are tried too."""
    names = []
    for n in (artist, seller):
        if isinstance(n, str) and n.strip():
            names += [n.strip(), n.strip().upper(), SUFFIX.sub("", n.strip())]
    return list(dict.fromkeys(names))[:4]


# ----------------------------------------------------------------------------- developer website

_robots_ext, _last_ext = {}, [0.0]
PLAY_LINK = re.compile(r"(?:play\.google\.com/store/apps/details\?(?:[^\"'\s<>]*?&(?:amp;)?)?id=|market://details\?id=)([A-Za-z][\w]*(?:\.[\w]+)+)")


def fetch_external(url):
    """GET a developer website if its robots.txt allows it. Returns html or ''."""
    try:
        u = urllib.parse.urlparse(url)
        if u.scheme not in ("http", "https") or not u.netloc or "apple.com" in u.netloc:
            return ""
        host = f"{u.scheme}://{u.netloc}"
        if host not in _robots_ext:
            rp = RobotFileParser(host + "/robots.txt")
            try:
                r = requests.get(host + "/robots.txt", headers=HEADERS, timeout=15)
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except requests.RequestException:
                rp.parse([])
            _robots_ext[host] = rp
        if not _robots_ext[host].can_fetch("*", url):
            return ""
        wait = DELAY - (time.time() - _last_ext[0])
        if wait > 0:
            time.sleep(wait)
        r = requests.get(url, headers=HEADERS, timeout=20)
        _last_ext[0] = time.time()
        return r.text if r.status_code == 200 else ""
    except Exception:
        return ""


_seller_cache = {}


def seller_url_packages(url):
    """Google Play package names linked from the developer's website (cached per URL)."""
    if not isinstance(url, str) or not url.strip():
        return []
    url = url.strip()
    if url not in _seller_cache:
        _seller_cache[url] = list(dict.fromkeys(PLAY_LINK.findall(fetch_external(url))))[:5]
    return _seller_cache[url]


def prefetch_seller_links(urls, workers=16):
    """Read many developer websites in parallel. They are different sites (about one app each),
    so parallel requests never hit the same host twice in a row; Google Play is not touched here."""
    from concurrent.futures import ThreadPoolExecutor
    by_host = {}
    for u in {u.strip() for u in urls if isinstance(u, str) and u.strip()} - set(_seller_cache):
        by_host.setdefault(urllib.parse.urlparse(u).netloc, []).append(u)

    def one_host(us):
        out = {}
        for i, u in enumerate(us):
            if i:
                time.sleep(DELAY)  # same host: keep the delay
            try:
                pu = urllib.parse.urlparse(u)
                if pu.scheme not in ("http", "https") or not pu.netloc or "apple.com" in pu.netloc:
                    out[u] = []
                    continue
                host = f"{pu.scheme}://{pu.netloc}"
                if host not in _robots_ext:
                    rp = RobotFileParser(host + "/robots.txt")
                    try:
                        r = requests.get(host + "/robots.txt", headers=HEADERS, timeout=10)
                        rp.parse(r.text.splitlines() if r.status_code == 200 else [])
                    except requests.RequestException:
                        rp.parse([])
                    _robots_ext[host] = rp
                html = ""
                if _robots_ext[host].can_fetch("*", u):
                    r = requests.get(u, headers=HEADERS, timeout=15)
                    html = r.text if r.status_code == 200 else ""
                out[u] = list(dict.fromkeys(PLAY_LINK.findall(html)))[:5]
            except Exception:
                out[u] = []
        return out

    with ThreadPoolExecutor(workers) as ex:
        for res in ex.map(one_host, by_host.values()):
            _seller_cache.update(res)


def package_variants(bundle):
    """Most common Android renamings of an iOS bundle id, found in the manual check:
    com.getsomeheadspace.headspace -> com.getsomeheadspace.android, com.bubb.app.readshort.as -> ...readshort.gp."""
    b = str(bundle)
    if "." not in b:
        return []
    head = b.rsplit(".", 1)[0]
    return [v for v in dict.fromkeys([head + ".android", b + ".android", head + ".gp"]) if v != b]


_dev_cache = {}


def developer_apps(name):
    """App cards on a developer page, {} if the page does not exist. Cached per name."""
    if name in _dev_cache:
        return _dev_cache[name]
    status, html = fetch(f"{BASE}/store/apps/developer?id={urllib.parse.quote_plus(name)}&{LANG}")
    apps = {}
    if status == 200:
        def walk(o):
            if isinstance(o, list):
                if len(o) > 14 and isinstance(at(o, 0, 0), str) and isinstance(at(o, 3), str) and "." in at(o, 0, 0):
                    it = list_item(o)
                    apps.setdefault(it["app_id"], it)
                for x in o:
                    walk(x)
        for v in data_blocks(html).values():
            walk(v)
    _dev_cache[name] = apps
    return apps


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
    """Everything we keep from one Play app page (see variables_google_play.md for the paths)."""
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


# ----------------------------------------------------------------------------- one app

def process(row):
    rec = {"trackId": int(row.trackId), "bundleId": row.bundleId, "apple_trackName": row.trackName,
           "apple_artistName": row.artistName, "priority": int(row.priority), "priority_group": row.priority_group,
           "country": COUNTRY, "collected_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    # 1. bundleId
    status, html = fetch(f"{BASE}/store/apps/details?id={urllib.parse.quote(str(row.bundleId))}&{LANG}")
    if status == 200 and (page := read_page(html)):
        return {**rec, "match_method": "bundleId", "match_score": 1.0, "requests": 1, "page": page}
    n = 1
    # 2. developer page + title
    best = (0, None)
    for name in developer_names(row.artistName, getattr(row, "sellerName", None)):
        new = name not in _dev_cache
        apps = developer_apps(name)
        n += new
        for pkg, it in apps.items():
            s = title_similarity(row.trackName, it["title"])
            if s > best[0]:
                best = (s, pkg)
        if apps:
            break
    if best[0] >= TITLE_MIN:
        status, html = fetch(f"{BASE}/store/apps/details?id={best[1]}&{LANG}")
        n += 1
        if status == 200 and (page := read_page(html)):
            return {**rec, "match_method": "developer_title", "match_score": best[0], "requests": n, "page": page}
    return later_steps(row, rec, n, best)


def is_chart_app(row):
    return row.priority_group == "charts" or getattr(row, "page_sample", None) == "chart_winner"


def try_packages(row, rec, n, pkgs, method, min_score, max_tries):
    """Open candidate packages; return (record, n) for the first whose Play title matches the Apple title."""
    for pkg in [p for p in pkgs if p != row.bundleId][:max_tries]:
        status, html = fetch(f"{BASE}/store/apps/details?id={urllib.parse.quote(pkg)}&{LANG}")
        n += 1
        if status == 200 and (page := read_page(html)):
            s = title_similarity(row.trackName, page.get("trackName"))
            if s >= min_score:
                return {**rec, "match_method": method, "match_score": s, "requests": n, "page": page}, n
    return None, n


def later_steps(row, rec, n, best):
    # 3. links to Google Play on the developer's website (a link from the developer is strong evidence,
    #    so a looser title threshold is enough)
    links = seller_url_packages(getattr(row, "sellerUrl", None))
    hit, n = try_packages(row, rec, n, links, "seller_url", 0.6, 2)
    if hit:
        return hit
    # 4. usual Android renamings of the bundle id, only for chart apps (they are almost always on Android)
    if is_chart_app(row):
        hit, n = try_packages(row, rec, n, package_variants(row.bundleId), "package_variant", 0.6, 3)
        if hit:
            return hit
    return {**rec, "match_method": "not_found", "match_score": best[0] or None,
            "best_candidate": best[1], "seller_links": links, "requests": n, "page": None}


def rematch_one(row, old):
    """Cheap retry of an app already marked not_found: skips what the first pass already tried
    (bundleId, developer page by its original name) and fixes only the known failure causes.
    Random apps cost no Google Play request unless their website links to Play (the manual check
    found them really iOS-only); chart apps also try capitals in the developer name and package renamings."""
    rec = {k: old.get(k) for k in ["trackId", "bundleId", "apple_trackName", "apple_artistName",
                                   "priority", "priority_group", "country"]}
    rec["collected_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    n = 0
    # a. old best candidate that only failed the title threshold (e.g. words in another order)
    sc, cand = old.get("match_score") or 0, old.get("best_candidate")
    if cand and 0.5 <= sc < TITLE_MIN:
        hit, n = try_packages(row, rec, n, [cand], "developer_title", TITLE_MIN, 1)
        if hit:
            return hit
    best = (sc, cand)
    # b. capitals in the developer name (Play ids are case-sensitive), when no developer page was found before
    if is_chart_app(row) and not cand:
        name = str(row.artistName).strip()
        if name != name.upper():
            n += name.upper() not in _dev_cache
            for pkg, it in developer_apps(name.upper()).items():
                s = title_similarity(row.trackName, it["title"])
                if s > best[0]:
                    best = (s, pkg)
            if best[0] >= TITLE_MIN:
                hit, n = try_packages(row, rec, n, [best[1]], "developer_title", TITLE_MIN, 1)
                if hit:
                    return hit
    # c-d. developer website and package renamings
    return later_steps(row, rec, n, best)


# ----------------------------------------------------------------------------- sample

def load_sample():
    meta = pd.read_csv(APPLE / "apps_metadata.csv", usecols=["trackId", "bundleId", "trackName", "artistName", "sellerName", "sellerUrl"])
    an = pd.read_csv(APPLE / "analysis_apps.csv", usecols=["trackId", "page_sample", "in_random_stratified", "in_charts", "in_random_screen"])
    df = meta.merge(an, on="trackId", how="left")
    df["priority"] = 5
    for p, mask in [(4, df.in_random_screen == True), (3, df.in_charts == True),  # noqa: E712
                    (2, df.in_random_stratified == True), (1, df.page_sample.notna())]:
        df.loc[mask, "priority"] = p
    names = {1: "page_sample", 2: "random_stratified", 3: "charts", 4: "random_screen", 5: "other"}
    df["priority_group"] = df.priority.map(names)
    # stable random order inside each priority, so a partial run is a random subset of that group
    df["_r"] = df.trackId.map(lambda t: hashlib.md5(str(t).encode()).hexdigest())
    return df.sort_values(["priority", "_r"]).drop(columns="_r").reset_index(drop=True)


def latest_records():
    """Last record per trackId (a --rematch run appends a newer record for the same app)."""
    if not RAW.exists():
        return {}
    recs = {}
    for line in RAW.open(encoding="utf-8"):
        if line.strip():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:  # half-written last line of a stopped run
                continue
            recs[r["trackId"]] = r
    return recs


def done_ids():
    return set(latest_records())


def rematch_ids():
    """Apps whose latest record is not_found and that were not retried yet with the current matching."""
    return {t for t, r in latest_records().items() if r.get("match_method") == "not_found" and not r.get("rematch")}


def collect(limit=None, max_priority=5, rematch=False):
    RAW.parent.mkdir(parents=True, exist_ok=True)
    sample = load_sample()
    if rematch:
        todo = sample[(sample.priority <= max_priority) & sample.trackId.isin(rematch_ids())]
    else:
        todo = sample[(sample.priority <= max_priority) & ~sample.trackId.isin(done_ids())]
    if limit:
        todo = todo.head(limit)
    print(f"{len(sample):,} apps in the App Store sample; {len(todo):,} to do now", flush=True)
    old = latest_records() if rematch else {}
    found = 0
    t0 = time.time()
    CHUNK = 500  # developer websites are read in parallel (they are not Google) one chunk ahead of Play
    with RAW.open("a", encoding="utf-8") as f:
        for k, row in enumerate(todo.itertuples(), 1):
            if (k - 1) % CHUNK == 0:
                t = time.time()
                prefetch_seller_links(todo.sellerUrl.iloc[k - 1:k - 1 + CHUNK])
                print(f"  developer websites for apps {k:,}-{min(k + CHUNK - 1, len(todo)):,} read in "
                      f"{time.time() - t:.0f} s", flush=True)
            try:
                rec = rematch_one(row, old[row.trackId]) if rematch else process(row)
            except PermissionError as e:
                rec = {"trackId": int(row.trackId), "match_method": "error", "error": str(e)}
            except Exception as e:  # keep going; the app is retried on the next run if removed
                print("  error", row.trackId, repr(e)[:200], flush=True)
                continue
            if rematch:
                rec["rematch"] = True
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            found += rec.get("page") is not None
            if k % 25 == 0 or k == len(todo):
                rate = (time.time() - t0) / k
                print(f"  {k:,}/{len(todo):,} done, {found:,} found on Play ({found / k:.0%}), "
                      f"{rate:.1f} s/app, ~{rate * (len(todo) - k) / 3600:.1f} h left", flush=True)


# ----------------------------------------------------------------------------- tables

# Wrong matches found by checking by hand (2026-11-24): another app from the same developer, or an app
# with a similar name from another developer. trackId -> Play package that was matched wrongly.
MANUAL_REJECT = {
    1635552708: "cafe.games.toddlers.and.kids",      # Coloring Book - Kids Games 2+ -> Kids Cooking Games
    1036517151: "com.foxandsheep.train",             # Little Fox Animal Doctor -> Little Fox Train Adventures
    6449368882: "com.spartantrackeruk.android",      # AE Tracker -> Spartan Tracker UK
    1605965391: "com.unixtechnology.scanmath",       # Socratic AI -> ScanMath (other developer)
    6761820807: "com.speaker.clean.android",         # Speaker Cleaner -> other developer's app
    1452071632: "com.grubhub.android",               # Grubhub for Drivers -> Grubhub customer app
    6447604690: "ai.art.generator.paint.draw.photo",  # AI Photo Video Editor -> AI Art Generator
    6738210207: "com.piquepic.piquepicsolver",       # Pique Pic game -> a solver app for it
    896501514: "com.popularapp.periodcalendar",      # clone of Simple Design's Period Calendar
}


# Big apps whose Play package cannot be found automatically (their developer page is only reachable by a
# numeric id, and the store search is off limits). Packages are known ones; --manual opens each details
# page and keeps it only if the Play title still looks like the Apple title.
# Start of the Apple title -> candidate packages.
MANUAL_PACKAGES = {
    "Uber - Driver": ["com.ubercab.driver"],
    "DoorDash - Dasher": ["com.doordash.driverapp"],
    "YouTube Studio": ["com.google.android.apps.youtube.creator"],
    "YouTube Kids": ["com.google.android.apps.youtube.kids"],
    "YouTube TV": ["com.google.android.apps.youtube.unplugged"],
    "YouTube Create": ["com.google.android.apps.youtube.create", "com.google.android.apps.youtube.videoeditor"],
    "Google Sheets": ["com.google.android.apps.docs.editors.sheets"],
    "Google Slides": ["com.google.android.apps.docs.editors.slides"],
    "Google Gemini": ["com.google.android.apps.bard"],
    "Google Classroom": ["com.google.android.apps.classroom"],
    "Google Chat": ["com.google.android.apps.dynamite"],
    "Google Voice": ["com.google.android.apps.googlevoice"],
    "Google One": ["com.google.android.apps.subscriptions.red"],
    "Google Earth": ["com.google.earth"],
    "Google Ads": ["com.google.android.apps.adwords"],
    "Google Tasks": ["com.google.android.apps.tasks"],
    "Microsoft Power BI": ["com.microsoft.powerbim"],
    "Grubhub for Drivers": ["com.grubhub.driver"],
    "Little Fox Animal Doctor": ["com.foxandsheep.animaldoctor", "com.foxandsheep.littlefoxanimaldoctor"],
}


def collect_manual():
    """Try MANUAL_PACKAGES for apps that are still not_found after reject_bad_matches()."""
    recs = {r["trackId"]: r for r in reject_bad_matches(list(latest_records().values()))}
    sample = load_sample().set_index("trackId")
    with RAW.open("a", encoding="utf-8") as f:
        for t, r in recs.items():
            if r.get("page") or t not in sample.index:
                continue
            name = r.get("apple_trackName") or ""
            pkgs = next((v for k, v in MANUAL_PACKAGES.items() if name.startswith(k)), None)
            if not pkgs:
                continue
            row = sample.loc[t]
            row = pd.Series({**row.to_dict(), "trackId": t}).rename(None)
            base = {k: r.get(k) for k in ["trackId", "bundleId", "apple_trackName", "apple_artistName",
                                          "priority", "priority_group", "country"]}
            base["collected_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            hit, n = try_packages(row, base, 0, pkgs, "manual_package", 0.5, len(pkgs))
            print(f"  {name[:32]:32} -> {hit['page']['package_name'] + ' | ' + hit['page']['trackName'] if hit else 'not found'}",
                  flush=True)
            if hit:
                f.write(json.dumps({**hit, "rematch": True}, ensure_ascii=False) + "\n")
                f.flush()


def rohan_plan(matches_csv):
    """Which apps to take from Rohan's crosswalk (apple_matches.csv, ES storefront). Returns
    (to_fetch, not_found): to_fetch = [(sample row, package, his method, verified)] to open in the US store;
    not_found = sample rows he looked up and did not find, which we have not looked up ourselves."""
    r = pd.read_csv(matches_csv)
    r = r[r.apple_trackId.notna()].drop_duplicates("apple_trackId").set_index("apple_trackId")
    ours = {x["trackId"]: x for x in reject_bad_matches(list(latest_records().values()))}
    sample = load_sample()
    to_fetch, not_found = [], []
    for row in sample.itertuples():
        if row.trackId not in r.index:
            continue
        h = r.loc[row.trackId]
        o = ours.get(row.trackId)
        if o is not None and o.get("searched_by") == "rohan":
            continue  # already handled by an earlier --from-rohan run
        found_h = h.match_method != "not_found"
        if o is None:
            if found_h:
                to_fetch.append((row, h.trackId, h.match_method, bool(h.verified)))
            else:
                not_found.append(row)
        elif found_h and not o.get("page"):
            to_fetch.append((row, h.trackId, h.match_method, bool(h.verified)))
        elif (found_h and o.get("page") and o["page"]["package_name"] != h.trackId
              and str(h.match_method).startswith("bundle_id") and h.verified and o.get("match_method") != "bundleId"):
            to_fetch.append((row, h.trackId, h.match_method, bool(h.verified)))  # his bundleId-based match wins
    return to_fetch, not_found


def collect_from_rohan(matches_csv, limit=None):
    """Plan A: reuse Rohan's matching for the apps we have not searched, but download every page from the
    US store (ratings, prices and age ratings depend on the country). One Play request per app.
    Matches he did not verify are kept only if the US title is close to the Apple title."""
    to_fetch, not_found = rohan_plan(matches_csv)
    old = latest_records()
    replaces = {row.trackId for row, *_ in to_fetch if (old.get(row.trackId) or {}).get("page")}
    print(f"Rohan's crosswalk: {len(to_fetch):,} packages to open in the US store, "
          f"{len(not_found):,} apps he did not find (kept as not_found)", flush=True)
    now = lambda: dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")  # noqa: E731
    base = lambda row: {"trackId": int(row.trackId), "bundleId": row.bundleId, "apple_trackName": row.trackName,  # noqa: E731
                        "apple_artistName": row.artistName, "priority": int(row.priority),
                        "priority_group": row.priority_group, "country": COUNTRY, "collected_at": now()}
    with RAW.open("a", encoding="utf-8") as f:
        done_nf = latest_records()
        for row in not_found:
            if row.trackId not in done_nf:
                f.write(json.dumps({**base(row), "match_method": "not_found", "searched_by": "rohan",
                                    "requests": 0, "page": None}, ensure_ascii=False) + "\n")
        f.flush()
        found, t0 = 0, time.time()
        todo = to_fetch[:limit] if limit else to_fetch
        for k, (row, pkg, method, verified) in enumerate(todo, 1):
            rec = {**base(row), "searched_by": "rohan", "rohan_method": method, "rohan_verified": verified, "requests": 1}
            try:
                status, html = fetch(f"{BASE}/store/apps/details?id={urllib.parse.quote(pkg)}&{LANG}")
            except Exception as e:  # noqa: BLE001
                print("  error", row.trackId, repr(e)[:200], flush=True)
                continue
            page = read_page(html) if status == 200 else None
            s = title_similarity(row.trackName, page.get("trackName")) if page else None
            if page and (verified or s >= TITLE_MIN):
                rec.update(match_method="rohan_" + method, match_score=s, page=page)
                found += 1
            elif row.trackId in replaces:
                continue  # we already had another package for this app: keep ours
            else:
                why = "not_in_us_store" if not page else "rohan_unverified"
                rec.update(match_method="not_found", best_candidate=pkg, rejected=why, page=None)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            if k % 50 == 0 or k == len(todo):
                rate = (time.time() - t0) / k
                print(f"  {k:,}/{len(todo):,} done, {found:,} on the US store ({found / k:.0%}), "
                      f"{rate:.1f} s/app, ~{rate * (len(todo) - k) / 3600:.1f} h left", flush=True)


def collect_refresh(limit=None):
    """Re-download the pages saved before read_page() kept score_by_device, reply_date and the cards of
    similar / more-by apps (their records have no 'cards'). Same package, one request per app; the match
    is not redone. If the page cannot be read now, the old record stays."""
    raw = latest_records()
    keep = {r["trackId"] for r in reject_bad_matches(list(raw.values())) if r.get("page")}
    todo = [raw[t] for t in keep if "cards" not in raw[t]["page"]]
    todo = todo[:limit] if limit else todo
    print(f"{len(todo):,} pages to refresh", flush=True)
    ok, t0 = 0, time.time()
    with RAW.open("a", encoding="utf-8") as f:
        for k, old in enumerate(todo, 1):
            pkg = old["page"]["package_name"]
            try:
                status, html = fetch(f"{BASE}/store/apps/details?id={urllib.parse.quote(pkg)}&{LANG}")
            except Exception as e:  # noqa: BLE001
                print("  error", old["trackId"], repr(e)[:200], flush=True)
                continue
            page = read_page(html) if status == 200 else None
            if page and page.get("package_name") == pkg:
                f.write(json.dumps({**old, "page": page, "first_collected_at": old.get("collected_at"),
                                    "collected_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                    "refreshed": True}, ensure_ascii=False) + "\n")
                f.flush()
                ok += 1
            if k % 50 == 0 or k == len(todo):
                rate = (time.time() - t0) / k
                print(f"  {k:,}/{len(todo):,} done, {ok:,} refreshed ({ok / k:.0%}), "
                      f"{rate:.1f} s/app, ~{rate * (len(todo) - k) / 3600:.1f} h left", flush=True)


def reject_bad_matches(recs):
    """Turn wrong matches back into not_found (the rejected package is kept in best_candidate).
    1. One Play app can only be one App Store app. When several share a package ('Google Sheets',
       'Google Classroom'... all -> 'Google'; 'Uber - Driver' -> 'Uber'), the bundleId match wins,
       otherwise the one whose title is closest to the Play title; the rest are rejected.
    2. MANUAL_REJECT."""
    by_pkg = {}
    for r in recs:
        if r.get("page"):
            by_pkg.setdefault(r["page"]["package_name"], []).append(r)
    keep = {}
    for pkg, rs in by_pkg.items():
        best = max(rs, key=lambda r: (r.get("match_method") == "bundleId",
                                      difflib.SequenceMatcher(None, norm(r.get("apple_trackName") or ""),
                                                              norm(r["page"].get("trackName") or "")).ratio()))
        keep[pkg] = best["trackId"]
    out = []
    for r in recs:
        p = r.get("page")
        reason = None
        if p and keep[p["package_name"]] != r["trackId"]:
            reason = "package_already_matched"
        elif p and MANUAL_REJECT.get(r["trackId"]) == p["package_name"]:
            reason = "manual_check"
        if reason:
            r = {**r, "page": None, "match_method": "not_found", "rejected": reason,
                 "best_candidate": p["package_name"], "rejected_method": r.get("match_method")}
        out.append(r)
    return out


def build():
    """Rebuild the CSV tables from raw/collected.jsonl. Column names follow the App Store tables."""
    recs = reject_bad_matches(list(latest_records().values()))
    snap = dt.date.today().isoformat()
    meta = pd.read_csv(APPLE / "apps_metadata.csv", usecols=["trackId", "bundleId"])
    pkg_to_track = {}
    for r in recs:
        if r.get("page"):
            pkg_to_track[r["page"]["package_name"]] = r["trackId"]
    T = {k: [] for k in ["gp_app_match", "gp_apps_metadata", "gp_storefront_metrics", "gp_page_features",
                         "gp_apps_text", "gp_similar_apps", "gp_more_by_developer", "gp_reviews"]}
    cards = {}  # linked apps (graph nodes) seen on app cards; pages saved before 2026-11-25 need --refresh
    for r in recs:
        p = r.get("page") or {}
        snap_r = (r.get("collected_at") or snap)[:10]
        key = {"trackId": r["trackId"], "package_name": p.get("package_name")}
        T["gp_app_match"].append({
            "trackId": r["trackId"], "bundleId": r.get("bundleId"), "apple_trackName": r.get("apple_trackName"),
            "apple_artistName": r.get("apple_artistName"), "package_name": p.get("package_name"),
            "play_trackName": p.get("trackName"), "play_artistName": p.get("artistName"),
            "match_method": r.get("match_method"), "match_score": r.get("match_score"),
            "best_candidate": r.get("best_candidate"), "rejected": r.get("rejected"),
            "rejected_method": r.get("rejected_method"), "searched_by": r.get("searched_by", "sergio"),
            "rohan_verified": r.get("rohan_verified"), "priority_group": r.get("priority_group"),
            "found_on_play": bool(p), "n_requests": r.get("requests"), "snapshot_date": snap_r,
            "collected_at": r.get("collected_at")})
        if not p:
            continue
        T["gp_apps_metadata"].append({**key, **{c: p.get(c) for c in [
            "trackName", "artistId", "artistName", "sellerName", "developer_country", "sellerUrl",
            "primaryGenreId", "primaryGenreName", "contentAdvisoryRating", "content_descriptors",
            "release_date", "min_android", "target_sdk", "n_screenshots", "has_video"]},
            "description_length": len(p.get("description") or ""), "release_notes_length": len(p.get("releaseNotes") or "") or None,
            "title_length": len(p.get("trackName") or ""), "n_permission_groups": len(p.get("permission_groups") or []),
            "permission_groups": "|".join(x for x in p.get("permission_groups") or [] if x),
            "snapshot_date": snap_r, "collected_at": r["collected_at"]})
        rel, upd = p.get("release_date"), p.get("currentVersionReleaseDate")
        days = lambda d0: (pd.Timestamp(snap_r) - pd.Timestamp(d0)).days if d0 else None  # noqa: E731
        cnt = p.get("userRatingCount")
        T["gp_storefront_metrics"].append({
            **key, "country": r["country"], "snapshot_date": snap_r, "collected_at": r["collected_at"],
            "averageUserRating": p.get("averageUserRating"), "userRatingCount": cnt,
            "written_review_count": p.get("written_review_count"),
            "installs_exact": p.get("installs_exact"), "installs_label": p.get("installs_label"),
            "log_installs": math.log1p(p["installs_exact"]) if p.get("installs_exact") is not None else None,
            "price": p.get("price"), "currency": p.get("currency"), "is_free": (p.get("price") or 0) == 0,
            "version": p.get("version"), "currentVersionReleaseDate": upd,
            "app_age_days": days(rel), "days_since_update": days(upd),
            "log_rating_count": math.log1p(cnt) if cnt is not None else None,
            "chart_rank": p.get("chart_rank"), "chart_name": p.get("chart_name"),
            "score_by_device": json.dumps(p["score_by_device"]) if p.get("score_by_device") else None,
            "available": True})
        for c in p.get("cards") or []:
            if c.get("package_name"):
                cards.setdefault(c["package_name"], {**c, "seen_on": key["package_name"], "times_seen": 0,
                                                     "snapshot_date": snap_r})["times_seen"] += 1
        h = p.get("ratings_1_to_5") or [None] * 5
        tot = sum(x for x in h if x) or None
        T["gp_page_features"].append({
            **key, "country": r["country"], "snapshot_date": snap_r, "collected_at": r["collected_at"],
            "has_in_app_purchases": p.get("has_in_app_purchases"), "contains_ads": p.get("contains_ads"),
            "ratings_5": h[4], "ratings_4": h[3], "ratings_3": h[2], "ratings_2": h[1], "ratings_1": h[0],
            "share_1_star": round(h[0] / tot, 4) if tot and h[0] is not None else None,
            "share_5_star": round(h[4] / tot, 4) if tot and h[4] is not None else None,
            **{c: p.get(c) for c in ["data_shared", "data_collected", "data_encrypted", "data_deletable",
                                      "data_shared_types", "data_collected_types", "n_app_events",
                                      "has_video", "iap_min_price", "iap_max_price"]},
            "n_similar_apps": len(p.get("similar") or []), "n_more_by_developer": len(p.get("more_by") or []),
            "n_reviews_on_page": len(p.get("reviews") or [])})
        T["gp_apps_text"].append({**key, "description": p.get("description"), "summary": p.get("summary"),
                                  "releaseNotes": p.get("releaseNotes"), "snapshot_date": snap_r})
        for name, col in (("gp_similar_apps", "similar"), ("gp_more_by_developer", "more_by")):
            for i, s in enumerate(p.get(col) or [], 1):
                T[name].append({**key, "target_package": s, "target_trackId": pkg_to_track.get(s), "position": i,
                                "target_in_sample": s in pkg_to_track, "country": r["country"], "snapshot_date": snap_r})
        for i, rv in enumerate(p.get("reviews") or [], 1):
            T["gp_reviews"].append({**key, "country": r["country"], "position": i, **rv,
                                    "snapshot_date": snap_r, "collected_at": r["collected_at"]})
    T["gp_app_cards"] = [{**c, "in_sample": pkg in pkg_to_track, "target_trackId": pkg_to_track.get(pkg)}
                         for pkg, c in cards.items()]
    for name, rows in T.items():
        pd.DataFrame(rows).to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8")
        print(f"{name}.csv: {len(rows):,} rows")
    m = pd.DataFrame(T["gp_app_match"])
    if len(m):
        print(m.groupby("priority_group").found_on_play.agg(["size", "sum", "mean"]).round(3))
        print(m.match_method.value_counts().to_dict())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="process at most N apps this run")
    ap.add_argument("--max-priority", type=int, default=5, help="1 = only page_sample ... 5 = all")
    ap.add_argument("--build", action="store_true", help="only rebuild the CSV tables")
    ap.add_argument("--rematch", action="store_true", help="retry the not-found apps with the current matching")
    ap.add_argument("--manual", action="store_true", help="try MANUAL_PACKAGES for big apps still not found")
    ap.add_argument("--from-rohan", metavar="APPLE_MATCHES_CSV",
                    help="plan A: open Rohan's matched packages in the US store instead of searching")
    ap.add_argument("--refresh", action="store_true",
                    help="re-download pages saved before score_by_device, reply_date and cards were kept")
    a = ap.parse_args()
    if a.refresh:
        collect_refresh(a.limit)
    elif a.from_rohan:
        collect_from_rohan(a.from_rohan, a.limit)
    elif a.manual:
        collect_manual()
    elif not a.build:
        collect(a.limit, a.max_priority, a.rematch)
    build()
