"""
Apple APIs and feeds: functions to call them politely and turn their answers into rows.

Covers the iTunes Search / Lookup API, the RSS v2 charts, the legacy per-genre RSS charts and the
legacy customer-reviews RSS. Moved out of the notebook (sections 4-8.3) so they can be imported.

Usage from the notebook (same folder):
    import functions_api as api
    api.setup(raw_dir=RAW, request_log=REQUEST_LOG, user_agent=USER_AGENT,
              request_delay=3.5, max_requests=350)
    payload = api.api_lookup("us", id="284882215,389801252")
    ids = api.ingest(payload, "us", RAW_RECORDS)

Every request goes through http_get(): disk cache, minimum delay between calls, retries with
exponential backoff (429 / 403 / 5xx), a JSON-lines request log and a hard request budget per run.
The budget counter is api.STATS.

Unlike the notebook, the collection containers (RAW_RECORDS, SOURCES, chart rows, reviews) are
passed in or returned, never kept here as globals.
"""

import datetime as dt
import hashlib
import json
import random
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests


# ---------------------------------------------------------------------------
# 1. Configuration and request state
# ---------------------------------------------------------------------------

BASE = "https://itunes.apple.com"
RSS_V2 = "https://rss.marketingtools.apple.com/api/v2"

CONFIG = {
    "raw_dir": Path("raw"),                  # cached responses
    "request_log": Path("logs/requests.jsonl"),
    "request_delay": 3.5,                    # s between network calls (Apple documents ~20 calls/min)
    "max_requests": 350,                     # hard cap of network attempts per run
    "max_retries": 5,
    "backoff_base": 5.0,
    "backoff_max": 120.0,
    "timeout": 30,
}

SESSION = requests.Session()
STATS = {"network": 0, "cache_hits": 0, "failures": 0, "budget_hit": False}
_last_call = [0.0]


def setup(raw_dir=None, request_log=None, user_agent=None, **options):
    """Set folders, User-Agent and limits (request_delay, max_requests, max_retries, backoff_base,
    backoff_max, timeout). Creates the folders. Call once at the start of the notebook."""
    if raw_dir is not None:
        CONFIG["raw_dir"] = Path(raw_dir)
    if request_log is not None:
        CONFIG["request_log"] = Path(request_log)
    for key, value in options.items():
        if key not in CONFIG:
            raise KeyError(f"unknown option: {key}")
        CONFIG[key] = value
    CONFIG["raw_dir"].mkdir(parents=True, exist_ok=True)
    CONFIG["request_log"].parent.mkdir(parents=True, exist_ok=True)
    if user_agent:
        SESSION.headers.update({"User-Agent": user_agent, "Accept": "application/json, text/plain, */*"})


def reset_stats():
    """Start a new budget (e.g. a new run in the same kernel)."""
    STATS.update({"network": 0, "cache_hits": 0, "failures": 0, "budget_hit": False})


# ---------------------------------------------------------------------------
# 2. The single entry point for HTTP
# ---------------------------------------------------------------------------

def _cache_path(url, params, kind):
    key = hashlib.sha1(json.dumps([url, sorted((params or {}).items())]).encode()).hexdigest()[:16]
    return CONFIG["raw_dir"] / f"{kind}_{key}.json"


def is_cached(url, params=None, kind="api"):
    """True if this request is already on disk (no network needed)."""
    return _cache_path(url, params or {}, kind).exists()


def _log(entry):
    with open(CONFIG["request_log"], "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _sleep_backoff(attempt, retry_after=None):
    """Exponential backoff with jitter; honour Retry-After when the server sends it."""
    wait = min(CONFIG["backoff_max"], CONFIG["backoff_base"] * (2 ** attempt)) * random.uniform(0.7, 1.3)
    if retry_after:
        try:
            wait = max(wait, float(retry_after))
        except ValueError:
            pass
    time.sleep(wait)


def wait_since_last_call(seconds):
    """Make sure at least `seconds` passed since the last network call (e.g. 5 s for app pages)."""
    gap = seconds - (time.time() - _last_call[0])
    if gap > 0:
        time.sleep(gap)


def http_get(url, params=None, kind="api", expect="json", max_retries=None, use_cache=True):
    """GET with cache, delay, retries, log and budget.
    Returns the parsed JSON (dict), {'text': ...} when expect='text', or None on failure."""
    params = params or {}
    max_retries = CONFIG["max_retries"] if max_retries is None else max_retries
    path = _cache_path(url, params, kind)
    if use_cache and path.exists():
        STATS["cache_hits"] += 1
        return json.loads(path.read_text(encoding="utf-8"))
    r = None
    for attempt in range(max_retries + 1):
        if STATS["network"] >= CONFIG["max_requests"]:
            STATS["budget_hit"] = True
            _log({"ts": time.time(), "kind": kind, "url": url, "params": params, "event": "budget_exhausted"})
            return None
        wait_since_last_call(CONFIG["request_delay"])
        t0 = time.time()
        status = retry_after = err = None
        STATS["network"] += 1
        try:
            r = SESSION.get(url, params=params, timeout=CONFIG["timeout"])
            status, retry_after = r.status_code, r.headers.get("Retry-After")
        except requests.RequestException as e:
            err = type(e).__name__
        _last_call[0] = time.time()
        _log({"ts": round(t0, 3), "utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "kind": kind,
              "url": url, "params": params, "attempt": attempt, "status": status, "error": err,
              "elapsed_s": round(time.time() - t0, 3), "bytes": len(r.content) if status else 0})
        if status == 200:
            try:
                data = r.json() if expect == "json" else {"text": r.text}
            except ValueError:
                data = None
            if data is not None:
                if isinstance(data, dict):
                    data["_collected_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
                path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                return data
        if status is not None and status < 500 and status not in (403, 429, 200):
            break                                       # non-retryable 4xx (e.g. 400 / 404)
        if attempt < max_retries:
            _sleep_backoff(attempt, retry_after)
    STATS["failures"] += 1
    return None


# ---------------------------------------------------------------------------
# 3. robots.txt
# ---------------------------------------------------------------------------

ROBOTS_URLS = ["https://itunes.apple.com/robots.txt", "https://apps.apple.com/robots.txt",
               "https://rss.marketingtools.apple.com/robots.txt"]


def fetch_robots(url):
    """robots.txt of one host -> {'host', 'status', 'rules', 'text'} (rules = User-agent / Allow / Disallow lines)."""
    host = url.split("/")[2]
    payload = http_get(url, {}, kind="robots", expect="text", max_retries=2)
    if payload is None:
        return {"host": host, "status": "unavailable (failed after retries)", "rules": [], "text": None}
    text = payload["text"]
    rules = [l.strip() for l in text.splitlines() if l.strip().lower().startswith(("disallow", "user-agent", "allow"))]
    return {"host": host, "status": "ok", "rules": rules, "text": text}


# ---------------------------------------------------------------------------
# 4. iTunes Search / Lookup API
# ---------------------------------------------------------------------------

def api_search(term, country, limit=200, entity="software", **extra):
    """/search (max 200 results, offset is ignored). extra: genreId, attribute, lang..."""
    p = {"term": term, "entity": entity, "country": country, "limit": limit, **extra}
    return http_get(f"{BASE}/search", p, kind="search")


def api_lookup(country, **ids_or_keys):
    """/lookup. ids_or_keys e.g. id='1,2,3' | bundleId='x' | id=artistId, entity='software'."""
    p = {"country": country, **ids_or_keys}
    return http_get(f"{BASE}/lookup", p, kind="lookup")


def results_of(payload):
    """'results' list of a search / lookup answer ([] if None)."""
    return (payload or {}).get("results", []) or []


def ingest(payload, country, records):
    """Store the software rows of a search/lookup answer in `records` {(trackId, country): row}.
    Drops the 'artist' wrapper row. Returns the trackIds in response order."""
    ids = []
    for row in results_of(payload):
        if row.get("wrapperType") != "software" or "trackId" not in row:
            continue
        row = dict(row)
        row["_collected_at"] = payload.get("_collected_at")
        records[(int(row["trackId"]), country)] = row
        ids.append(int(row["trackId"]))
    return ids


def add_source(sources, ids, source_type, detail, country, snapshot_date):
    """Append one provenance row per id to `sources` (how each app was discovered)."""
    for pos, tid in enumerate(ids, 1):
        sources.append({"trackId": tid, "source_type": source_type, "source_detail": detail,
                        "country": country, "position": pos, "snapshot_date": snapshot_date})


def run_search(term, country, records, sources, source_type, detail, snapshot_date, **extra):
    """Search + ingest + provenance in one call. Returns (payload, ids)."""
    payload = api_search(term, country, **extra)
    ids = ingest(payload, country, records)
    add_source(sources, ids, source_type, detail, country, snapshot_date)
    return payload, ids


def lookup_in_batches(ids, country, records, missing, batch_size=100, max_requests=None):
    """Lookup many trackIds in batches (comma-separated). Ids not returned go to `missing`
    {(trackId, country)}. Skips ids already in records / missing. Returns the requests used."""
    todo = [t for t in dict.fromkeys(ids) if (t, country) not in records and (t, country) not in missing]
    used = 0
    for i in range(0, len(todo), batch_size):
        if (max_requests is not None and used >= max_requests) or STATS["budget_hit"]:
            print(f"  stop: request cap reached for lookup ({country}); {len(todo) - i} ids left")
            break
        chunk = todo[i:i + batch_size]
        payload = api_lookup(country, id=",".join(map(str, chunk)))
        used += 1
        got = set(ingest(payload, country, records)) if payload else set()
        if payload:
            missing.update((t, country) for t in chunk if t not in got)
    return used


def enrich(sources, countries, records, missing, batch_size=100, max_requests=None):
    """Lookup every discovered app (chart apps first) in every storefront. Returns requests used."""
    known = list(dict.fromkeys([s["trackId"] for s in sources if s["source_type"] == "chart"]
                               + [s["trackId"] for s in sources]))
    used = 0
    for cc in countries:
        left = None if max_requests is None else max_requests - used
        if left is not None and left <= 0:
            break
        used += lookup_in_batches(known, cc, records, missing, batch_size, left)
    return used


def developer_apps(artist_id, country, records):
    """All apps of one developer (/lookup?id=<artistId>&entity=software, max 200). Returns trackIds."""
    payload = api_lookup(country, id=artist_id, entity="software", limit=200)
    return ingest(payload, country, records)


# ---------------------------------------------------------------------------
# 5. Genres
# ---------------------------------------------------------------------------

GENRE_NAMES = {6000: "Business", 6001: "Weather", 6002: "Utilities", 6003: "Travel", 6004: "Sports", 6005: "Social Networking",
               6006: "Reference", 6007: "Productivity", 6008: "Photo & Video", 6009: "News", 6010: "Navigation", 6011: "Music",
               6012: "Lifestyle", 6013: "Health & Fitness", 6014: "Games", 6015: "Finance", 6016: "Entertainment", 6017: "Education",
               6018: "Books", 6019: "(id 6019)", 6020: "Medical", 6021: "Magazines & Newspapers", 6022: "(id 6022)",
               6023: "Food & Drink", 6024: "Shopping", 6025: "Stickers", 6026: "Developer Tools", 6027: "Graphics & Design",
               7001: "Action", 7002: "Adventure", 7003: "Casual", 7004: "Board", 7005: "Card", 7006: "Casino", 7009: "Family",
               7011: "Music", 7012: "Puzzle", 7013: "Racing", 7014: "Role Playing", 7015: "Simulation", 7016: "Sports",
               7017: "Strategy", 7018: "Trivia", 7019: "Word"}   # names used only as search terms (6019/6022 may not exist)
GAME_GENRES_ORDER = [7001, 7002, 7003, 7012, 7014, 7015, 7017, 7019, 7016, 7013, 7005, 7004, 7006, 7009, 7011, 7018]


def genre_term(gid):
    """Search term for a genre id: 'Finance', 'Puzzle games', or 'app' for unknown ids."""
    n = GENRE_NAMES[gid]
    return n + (" games" if gid >= 7000 else "") if not n.startswith("(") else "app"


def genre_match_share(payload, gid):
    """Share of returned apps that really carry genre `gid` -> (share, n_results)."""
    rows = [r for r in results_of(payload) if r.get("wrapperType") == "software"]
    if not rows:
        return np.nan, 0
    hit = sum(str(gid) in map(str, r.get("genreIds", [])) for r in rows)
    return hit / len(rows), len(rows)


# ---------------------------------------------------------------------------
# 6. Field completeness of API records
# ---------------------------------------------------------------------------

EXPECTED_FIELDS = """advisories appletvScreenshotUrls artistId artistName artistViewUrl artworkUrl60 artworkUrl100 artworkUrl512 averageUserRating
averageUserRatingForCurrentVersion bundleId contentAdvisoryRating currency currentVersionReleaseDate description features fileSizeBytes
formattedPrice genreIds genres ipadScreenshotUrls isGameCenterEnabled isVppDeviceBasedLicensingEnabled kind languageCodesISO2A minimumOsVersion
price primaryGenreId primaryGenreName releaseDate releaseNotes screenshotUrls sellerName sellerUrl supportedDevices trackCensoredName
trackContentRating trackId trackName trackViewUrl userRatingCount userRatingCountForCurrentVersion version wrapperType""".split()


def is_present(v):
    """False for None, NaN and empty list / string / dict."""
    if isinstance(v, float) and np.isnan(v):
        return False
    return v is not None and not (isinstance(v, (list, str, dict)) and len(v) == 0)


def field_inventory(records):
    """Table of fields seen in API rows with how often each one has a value."""
    rows = list(records)
    seen = set().union(*[set(r) for r in rows]) - {"_collected_at"}
    fields = sorted(seen | set(EXPECTED_FIELDS))
    out = [{"field": f, "n_present": sum(is_present(r.get(f)) for r in rows)} for f in fields]
    df = pd.DataFrame(out)
    df["pct_present"] = (100 * df.n_present / len(rows)).round(2)
    df["in_plan_list"] = df.field.isin(EXPECTED_FIELDS)
    return df.sort_values("pct_present").reset_index(drop=True)


# ---------------------------------------------------------------------------
# 7. Charts: RSS v2 (overall) and legacy RSS (per genre, robots-disallowed: low volume)
# ---------------------------------------------------------------------------

def fetch_chart(country, feed, snapshot_date, n=100, retries=3):
    """RSS v2 overall chart (feed = 'top-free' | 'top-paid').
    Returns (ids, chart_rows, status_row)."""
    url = f"{RSS_V2}/{country}/apps/{feed}/{n}/apps.json"
    payload = http_get(url, {}, kind="rss_v2", max_retries=retries)
    results = ((payload or {}).get("feed") or {}).get("results", [])
    status = {"country": country, "chart": feed, "status": "ok" if payload else "unavailable", "n_items": len(results)}
    ids = [int(r["id"]) for r in results]
    collected = (payload or {}).get("_collected_at")
    rows = [{"snapshot_date": snapshot_date, "collected_at": collected, "country": country,
             "chart": feed, "genre_id": None, "rank": rank, "trackId": tid} for rank, tid in enumerate(ids, 1)]
    return ids, rows, status


def _entries(payload):
    """'entry' list of a legacy RSS feed (a single entry comes as a dict)."""
    e = ((payload or {}).get("feed") or {}).get("entry", [])
    return [e] if isinstance(e, dict) else (e or [])


LEGACY_CHART_NAMES = {"topfreeapplications": "legacy_top_free",
                      "toppaidapplications": "legacy_top_paid",
                      "topgrossingapplications": "legacy_top_grossing"}


def fetch_legacy_chart(country, chart, genre_id, snapshot_date, n=100):
    """Legacy per-genre chart (itunes.apple.com/{cc}/rss/...). robots.txt disallows /*/rss/*:
    authorised by the professors at low volume only. Returns (ids, chart_rows, status_row)."""
    url = f"{BASE}/{country}/rss/{chart}/limit={n}/genre={genre_id}/json"
    payload = http_get(url, {}, kind="rss_legacy", max_retries=3)
    ids = [int(e["id"]["attributes"]["im:id"]) for e in _entries(payload)]
    name = LEGACY_CHART_NAMES[chart]
    status = {"country": country, "chart": name, "genre_id": genre_id, "status": "ok" if payload else "unavailable", "n_items": len(ids)}
    collected = (payload or {}).get("_collected_at")
    rows = [{"snapshot_date": snapshot_date, "collected_at": collected, "country": country,
             "chart": name, "genre_id": genre_id, "rank": rank, "trackId": tid} for rank, tid in enumerate(ids, 1)]
    return ids, rows, status


# ---------------------------------------------------------------------------
# 8. Customer reviews (legacy RSS, robots-disallowed: low volume, no personal data)
# ---------------------------------------------------------------------------

def parse_review_entry(e, tid, country, collected, snapshot_date):
    """One review -> minimised row. 'author' is deliberately never read; the id is kept only as a hash."""
    if "im:rating" not in e:            # the first entry is often the app itself, not a review
        return None
    lab = lambda k: (e.get(k) or {}).get("label")
    return {"review_id_hash": hashlib.sha256(str(lab("id")).encode()).hexdigest(), "trackId": tid, "country": country,
            "rating": pd.to_numeric(lab("im:rating"), errors="coerce"), "title": lab("title"), "content": lab("content"),
            "app_version": lab("im:version"), "vote_count": pd.to_numeric(lab("im:voteCount"), errors="coerce"),
            "vote_sum": pd.to_numeric(lab("im:voteSum"), errors="coerce"), "updated": lab("updated"),
            "snapshot_date": snapshot_date, "collected_at": collected}


def fetch_reviews(tid, country, snapshot_date, page=1):
    """Newest reviews of one app (<= 50 per page). Returns (rows, status_row)."""
    url = f"{BASE}/{country}/rss/customerreviews/page={page}/id={tid}/sortby=mostrecent/json"
    payload = http_get(url, {}, kind="rss_reviews", max_retries=2)
    collected = (payload or {}).get("_collected_at")
    rows = [r for r in (parse_review_entry(e, tid, country, collected, snapshot_date) for e in _entries(payload)) if r]
    status = {"trackId": tid, "page": page, "status": "ok" if payload else "unavailable", "n_reviews": len(rows)}
    return rows, status
