"""Functions of the iTunes Search/Lookup API pipeline: HTTP client, endpoints, RSS feeds, sitemaps and table builders.

The notebook calls setup() first (section 4) to hand over its config and state containers; the functions read them as module globals.
Used by the notebook sections 4 (HTTP client), 5-8 (API tests, discovery, sitemaps, charts, screening, feeds) and 10 (tables).
"""
import gzip
import hashlib
import json
import random
import re
import time
import datetime as dt

import numpy as np
import pandas as pd
import requests

# ---- 1. Setup ----
# Config and state live in the notebook; setup() assigns them here (containers are shared by reference).

# config (set by the notebook)
RAW = None
REQUEST_LOG = None
USER_AGENT = None
SNAPSHOT_DATE = None
REQUEST_DELAY = None
MAX_RETRIES = None
BACKOFF_BASE = None
BACKOFF_MAX = None
TIMEOUT = None
MAX_CONSECUTIVE_FAILURES = None
CIRCUIT_COOLDOWN = None
MAX_REQUESTS_PER_RUN = None
SITEMAP_DELAY = None
STRATA_EDGES = None
LEGACY_CHART_LIMIT = None
BATCH_SIZE = None

# state containers (created by the notebook, filled by the functions)
STATS = None
RAW_RECORDS = None
SOURCES = None
CHART_ROWS = None
MISSING = None
CHART_STATUS = None
LEGACY_STATUS = None
DEV_PORTFOLIO = None

# internals created at import
SESSION = requests.Session()
_HOST_FAILS = {}   # host -> [consecutive failed requests, time the circuit opened]
_last_call = [0.0]
SNAP_TS = None      # SNAPSHOT_DATE as a UTC Timestamp (derived in setup)

_SETTABLE = {"RAW", "REQUEST_LOG", "USER_AGENT", "SNAPSHOT_DATE", "REQUEST_DELAY", "MAX_RETRIES", "BACKOFF_BASE", "BACKOFF_MAX", "TIMEOUT", "MAX_CONSECUTIVE_FAILURES", "CIRCUIT_COOLDOWN", "MAX_REQUESTS_PER_RUN", "SITEMAP_DELAY", "STRATA_EDGES", "LEGACY_CHART_LIMIT", "BATCH_SIZE", "STATS", "RAW_RECORDS", "SOURCES", "CHART_ROWS", "MISSING", "CHART_STATUS", "LEGACY_STATUS", "DEV_PORTFOLIO"}

def setup(**values):
    """Hand the notebook's config and state containers to this module (call before using its functions)."""
    global SNAP_TS
    unknown = set(values) - _SETTABLE
    if unknown: raise TypeError(f"setup(): unknown names {sorted(unknown)}")
    globals().update(values)
    if "USER_AGENT" in values:
        SESSION.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json, text/plain, */*"})
    if "SNAPSHOT_DATE" in values:
        SNAP_TS = pd.Timestamp(SNAPSHOT_DATE, tz="UTC")
    if "STATS" in values:                      # a new run starts: reset the circuit breaker and the request clock
        _HOST_FAILS.clear()
        _last_call[0] = 0.0

# ---- 2. HTTP client ----
# Single entry point for all HTTP: disk cache, request log, retries with backoff, request budget and per-host circuit breaker.

def _cache_path(url, params, kind):
    """Path of the cached response file for a (url, params, kind) request."""
    key = hashlib.sha1(json.dumps([url, sorted((params or {}).items())]).encode()).hexdigest()[:16]
    return RAW / f"{kind}_{key}.json"

def _log(entry):
    """Append one JSON line to the request log."""
    with open(REQUEST_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

def _sleep_backoff(attempt, retry_after=None):
    """Exponential backoff with jitter; honour Retry-After when the server sends it."""
    wait = min(BACKOFF_MAX, BACKOFF_BASE * (2 ** attempt)) * random.uniform(0.7, 1.3)
    if retry_after:
        try: wait = max(wait, float(retry_after))
        except ValueError: pass
    time.sleep(wait)

def http_get(url, params=None, kind="api", expect="json", max_retries=None, use_cache=True, transform=None):
    """Single entry point for all HTTP. Returns parsed JSON (dict) / {'text': ...} (expect='gzip': gunzipped text, optionally reduced by `transform`) or None on failure."""
    max_retries = MAX_RETRIES if max_retries is None else max_retries
    params = params or {}
    path = _cache_path(url, params, kind)
    if use_cache and path.exists():
        STATS["cache_hits"] += 1
        return json.loads(path.read_text(encoding="utf-8"))
    host = url.split("/")[2]
    hf = _HOST_FAILS.setdefault(host, [0, 0.0])
    if hf[0] >= MAX_CONSECUTIVE_FAILURES and time.time() - hf[1] < CIRCUIT_COOLDOWN:   # circuit open: fail fast, no request
        STATS["circuit_skips"] += 1
        _log({"ts": time.time(), "kind": kind, "url": url, "params": params, "event": "circuit_open"})
        return None
    for attempt in range(max_retries + 1):
        if STATS["network"] >= MAX_REQUESTS_PER_RUN:
            STATS["budget_hit"] = True
            _log({"ts": time.time(), "kind": kind, "url": url, "params": params, "event": "budget_exhausted"})
            return None
        gap = REQUEST_DELAY - (time.time() - _last_call[0])
        if gap > 0: time.sleep(gap)
        t0 = time.time(); status = None; retry_after = None; err = None
        STATS["network"] += 1
        try:
            r = SESSION.get(url, params=params, timeout=TIMEOUT)
            status, retry_after = r.status_code, r.headers.get("Retry-After")
        except requests.RequestException as e:
            err = type(e).__name__
        _last_call[0] = time.time()
        _log({"ts": round(t0, 3), "utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "kind": kind,
              "url": url, "params": params, "attempt": attempt, "status": status, "error": err,
              "elapsed_s": round(time.time() - t0, 3), "bytes": len(r.content) if status else 0})
        if status == 200:
            try:
                if expect == "gzip":
                    raw = gzip.decompress(r.content).decode("utf-8")
                    data = transform(raw) if transform else {"text": raw}
                else:
                    data = r.json() if expect == "json" else {"text": r.text}
            except (OSError, ValueError, EOFError):
                data = None
            if data is not None:
                if isinstance(data, dict):
                    data["_collected_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
                path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                hf[0] = 0
                return data
        if status is not None and status < 500 and status not in (403, 429, 200):
            break                                   # non-retryable 4xx (e.g. 400/404)
        if attempt < max_retries:
            _sleep_backoff(attempt, retry_after)
    STATS["failures"] += 1
    if status is None or status in (403, 429) or status >= 500:      # blocking-type failure (not a plain 404)
        hf[0] += 1
        if hf[0] >= MAX_CONSECUTIVE_FAILURES:
            hf[1] = time.time()
            print(f"  circuit open for {host}: {hf[0]} failed requests in a row; skipping it for {CIRCUIT_COOLDOWN // 60} min")
    return None

# ---- 3. Endpoints ----
# Thin wrappers around the /search and /lookup endpoints.

BASE = "https://itunes.apple.com"

def api_search(term, country, limit=200, entity="software", **extra):
    """GET /search with the given term and country; returns the payload or None."""
    p = {"term": term, "entity": entity, "country": country, "limit": limit, **extra}
    return http_get(f"{BASE}/search", p, kind="search")

def api_lookup(country, **ids_or_keys):
    """Documented form /lookup?... ; ids_or_keys e.g. id='1,2,3' | bundleId='x' | entity='software'."""
    p = {"country": country, **ids_or_keys}
    return http_get(f"{BASE}/lookup", p, kind="lookup")

def results_of(payload):
    """Return the 'results' list of a payload (empty list when the payload is None)."""
    return (payload or {}).get("results", []) or []

# ---- 4. Collection containers ----
# Store the raw records and their provenance in the notebook's containers; run_search and enrich fill them.

def ingest(payload, country):
    """Store software rows of a search/lookup payload; return list of trackIds in response order."""
    ids = []
    for row in results_of(payload):
        if row.get("wrapperType") != "software" or "trackId" not in row:   # drops the 'artist' wrapper row etc.
            continue
        row = dict(row); row["_collected_at"] = payload.get("_collected_at")
        RAW_RECORDS[(int(row["trackId"]), country)] = row
        ids.append(int(row["trackId"]))
    return ids

def add_source(ids, source_type, detail, country):
    """Record the provenance (source type, detail, position) of each trackId."""
    for pos, tid in enumerate(ids, 1):
        SOURCES.append({"trackId": tid, "source_type": source_type, "source_detail": detail,
                        "country": country, "position": pos, "snapshot_date": SNAPSHOT_DATE})

def run_search(term, country, source_type, detail, **extra):
    """Search one term, store the software rows and their provenance; return (payload, trackIds)."""
    payload = api_search(term, country, **extra)
    ids = ingest(payload, country)
    add_source(ids, source_type, detail, country)
    return payload, ids

def enrich(countries, max_requests):
    """Look up the known apps missing in each storefront, in batches; return the number of requests used."""
    known = list(dict.fromkeys([s["trackId"] for s in SOURCES if s["source_type"] == "chart"] + [s["trackId"] for s in SOURCES]))
    used = 0
    for cc in countries:
        todo = [t for t in known if (t, cc) not in RAW_RECORDS and (t, cc) not in MISSING]
        for i in range(0, len(todo), BATCH_SIZE):
            if used >= max_requests or STATS["budget_hit"]:
                print(f"  stop: request cap reached for enrichment ({cc}); {len(todo) - i} ids left")
                break
            chunk = todo[i:i + BATCH_SIZE]
            payload = api_lookup(cc, id=",".join(map(str, chunk))); used += 1
            got = set(ingest(payload, cc)) if payload else set()
            if payload: MISSING.update((t, cc) for t in chunk if t not in got)
    return used

# ---- 5. Genres ----
# Genre names (used only as search terms) and helpers to search by genre.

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
    """Search term used for a genre id (generic 'app' when the genre has no real name)."""
    n = GENRE_NAMES[gid]
    return n + (" games" if gid >= 7000 else "") if not n.startswith("(") else "app"

def genre_match_share(payload, gid):
    """Share of the software results whose genreIds contain gid; returns (share, n_results)."""
    rows = [r for r in results_of(payload) if r.get("wrapperType") == "software"]
    if not rows: return np.nan, 0
    hit = sum(str(gid) in map(str, r.get("genreIds", [])) for r in rows)
    return hit / len(rows), len(rows)

# ---- 6. Field inventory ----
# Which API fields are present in the records, against the 44 fields of the plan.

EXPECTED_FIELDS = """advisories appletvScreenshotUrls artistId artistName artistViewUrl artworkUrl60 artworkUrl100 artworkUrl512 averageUserRating
averageUserRatingForCurrentVersion bundleId contentAdvisoryRating currency currentVersionReleaseDate description features fileSizeBytes
formattedPrice genreIds genres ipadScreenshotUrls isGameCenterEnabled isVppDeviceBasedLicensingEnabled kind languageCodesISO2A minimumOsVersion
price primaryGenreId primaryGenreName releaseDate releaseNotes screenshotUrls sellerName sellerUrl supportedDevices trackCensoredName
trackContentRating trackId trackName trackViewUrl userRatingCount userRatingCountForCurrentVersion version wrapperType""".split()

def is_present(v):
    """True when a field value is neither missing, None nor an empty list/str/dict."""
    if isinstance(v, float) and np.isnan(v): return False
    return v is not None and not (isinstance(v, (list, str, dict)) and len(v) == 0)

def field_inventory(records):
    """Table with the number and percentage of records where each field is present."""
    rows = list(records)
    seen = set().union(*[set(r) for r in rows]) - {"_collected_at"}
    fields = sorted(seen | set(EXPECTED_FIELDS))
    out = [{"field": f, "n_present": sum(is_present(r.get(f)) for r in rows)} for f in fields]
    df = pd.DataFrame(out); df["pct_present"] = (100 * df.n_present / len(rows)).round(2)
    df["in_plan_list"] = df.field.isin(EXPECTED_FIELDS)
    return df.sort_values("pct_present").reset_index(drop=True)

# ---- 7. Sitemaps ----
# Helpers for the random sample drawn from the App Store sitemaps.

def sitemap_wait(url, kind):
    """Extra delay before a sitemap download (only when it is not cached)."""
    if not _cache_path(url, {}, kind).exists():
        gap = SITEMAP_DELAY - (time.time() - _last_call[0])
        if gap > 0: time.sleep(gap)

def leaf_ids(xml):
    """Keep only the trackId of the first <loc> of each <url> (unique, in order); the 42 MB XML is not cached."""
    found = re.findall(r"<url>\s*<loc>[^<]*/id(\d+)", xml)
    return {"ids": list(dict.fromkeys(int(i) for i in found)), "n_urls": len(found)}

# ---- 8. Charts and legacy feeds ----
# RSS v2 charts, legacy genre charts and customer-review entries.

def fetch_chart(country, feed, n=100, retries=3):
    """Download one RSS v2 chart, record its rows and provenance; return the trackIds in rank order."""
    url = f"https://rss.marketingtools.apple.com/api/v2/{country}/apps/{feed}/{n}/apps.json"
    payload = http_get(url, {}, kind="rss_v2", max_retries=retries)
    status = "ok" if payload else "unavailable"
    results = ((payload or {}).get("feed") or {}).get("results", [])
    CHART_STATUS.append({"country": country, "chart": feed, "status": status, "n_items": len(results)})
    if not payload: return []
    ids = [int(r["id"]) for r in results]
    collected = payload.get("_collected_at")
    for rank, tid in enumerate(ids, 1):
        CHART_ROWS.append({"snapshot_date": SNAPSHOT_DATE, "collected_at": collected, "country": country,
                           "chart": feed, "genre_id": None, "rank": rank, "trackId": tid})
    add_source(ids, "chart", feed, country)
    return ids

def feed_entries(payload):
    """Entries of a legacy RSS feed payload as a list (a single entry comes as a dict)."""
    e = ((payload or {}).get("feed") or {}).get("entry", [])
    return [e] if isinstance(e, dict) else (e or [])

def fetch_legacy_chart(cc, chart, gid, n=None):
    """Download one legacy genre chart, record its rows and provenance; return the trackIds in rank order."""
    n = LEGACY_CHART_LIMIT if n is None else n
    url = f"{BASE}/{cc}/rss/{chart}/limit={n}/genre={gid}/json"
    payload = http_get(url, {}, kind="rss_legacy", max_retries=3)
    ids = [int(e["id"]["attributes"]["im:id"]) for e in feed_entries(payload)]
    name = {"topfreeapplications": "legacy_top_free", "topgrossingapplications": "legacy_top_grossing"}[chart]
    LEGACY_STATUS.append({"country": cc, "chart": name, "genre_id": gid, "status": "ok" if payload else "unavailable", "n_items": len(ids)})
    for rank, tid in enumerate(ids, 1):
        CHART_ROWS.append({"snapshot_date": SNAPSHOT_DATE, "collected_at": (payload or {}).get("_collected_at"), "country": cc,
                           "chart": name, "genre_id": gid, "rank": rank, "trackId": tid})
    add_source(ids, "chart_genre", f"{name}:{gid}", cc)
    return ids

def parse_review_entry(e, tid, cc, collected):
    """Keep only minimised, non-identifying fields. 'author' is deliberately never read."""
    if "im:rating" not in e:      # first entry is often the app-info entry, not a review
        return None
    lab = lambda k: (e.get(k) or {}).get("label")
    return {"review_id_hash": hashlib.sha256(str(lab("id")).encode()).hexdigest(), "trackId": tid, "country": cc,
            "rating": pd.to_numeric(lab("im:rating"), errors="coerce"), "title": lab("title"), "content": lab("content"),
            "app_version": lab("im:version"), "vote_count": pd.to_numeric(lab("im:voteCount"), errors="coerce"),
            "vote_sum": pd.to_numeric(lab("im:voteSum"), errors="coerce"), "updated": lab("updated"),
            "snapshot_date": SNAPSHOT_DATE, "collected_at": collected}

# ---- 9. Sampling ----
# Success stratum of an app from its rating count.

def rating_stratum(count):
    """Rating-count stratum label E0..E5 (E0 = no ratings) using STRATA_EDGES."""
    if pd.isna(count) or count == 0: return "E0"
    return "E" + str(int(np.searchsorted(STRATA_EDGES, count, side="right")))

# ---- 10. Tables ----
# Small value helpers and the builders of the output tables.

def to_dt(s):
    """Parse values to UTC datetimes (invalid -> NaT)."""
    return pd.to_datetime(s, utc=True, errors="coerce")

def pipe(v):
    """Join a list with '|' (empty string when the value is not a list)."""
    return "|".join(map(str, v)) if isinstance(v, list) else ""

def n_of(v):
    """Length of a list (0 when the value is not a list)."""
    return len(v) if isinstance(v, list) else 0

def txt_len(v):
    """Length of a string (NaN when the value is not a string)."""
    return len(v) if isinstance(v, str) else np.nan

def build_metadata(ref):
    """One row per app from its reference-storefront record (apps_metadata)."""
    d = pd.DataFrame({"trackId": ref.trackId.values})
    g = lambda col: ref[col].values if col in ref else [None] * len(ref)
    for col in ["bundleId", "trackName", "artistId", "artistName", "sellerName", "primaryGenreId", "primaryGenreName",
                "kind", "contentAdvisoryRating", "minimumOsVersion", "isGameCenterEnabled", "isVppDeviceBasedLicensingEnabled",
                "trackViewUrl", "sellerUrl"]:
        d[col] = g(col)
    d["release_date"] = to_dt(ref.releaseDate).dt.strftime("%Y-%m-%d").values
    d["fileSizeBytes"] = pd.to_numeric(ref.fileSizeBytes, errors="coerce").values
    d["size_mb"] = (d.fileSizeBytes / 1_048_576).round(2)                     # MiB
    d["n_languages"] = ref.languageCodesISO2A.map(n_of).values
    d["languages"] = ref.languageCodesISO2A.map(pipe).values
    d["n_supported_devices"] = ref.supportedDevices.map(n_of).values
    d["n_screenshots_iphone"] = ref.screenshotUrls.map(n_of).values
    d["n_screenshots_ipad"] = ref.ipadScreenshotUrls.map(n_of).values
    d["n_screenshots_appletv"] = ref.appletvScreenshotUrls.map(n_of).values
    d["has_appletv"] = d.n_screenshots_appletv > 0
    d["n_genres"] = ref.genreIds.map(n_of).values
    d["advisories"] = ref.advisories.map(pipe).values
    d["features"] = ref.features.map(pipe).values
    d["description_length"] = ref.description.map(txt_len).values
    d["release_notes_length"] = ref.releaseNotes.map(txt_len).values if "releaseNotes" in ref else np.nan
    d["title_length"] = ref.trackName.map(txt_len).values
    d["reference_country"] = ref.country.values
    d["snapshot_date"] = SNAPSHOT_DATE
    d["collected_at"] = ref._collected_at.values
    for c in ["trackId", "artistId", "primaryGenreId"]: d[c] = pd.to_numeric(d[c], errors="coerce").astype("Int64")
    return d.sort_values("trackId").reset_index(drop=True)

def build_metrics(raw):
    """One row per (app, storefront) with rating, price and version metrics (apps_storefront_metrics)."""
    d = pd.DataFrame({"trackId": raw.trackId.values, "country": raw.country.values, "snapshot_date": SNAPSHOT_DATE,
                      "collected_at": raw._collected_at.values})
    for col in ["averageUserRating", "userRatingCount", "averageUserRatingForCurrentVersion", "userRatingCountForCurrentVersion", "price"]:
        d[col] = pd.to_numeric(raw[col], errors="coerce").values if col in raw else np.nan
    d["currency"] = raw.currency.values; d["formattedPrice"] = raw.formattedPrice.values
    d["is_free"] = (d.price == 0).astype("boolean")
    d.loc[d.price.isna(), "is_free"] = pd.NA
    d["version"] = raw.version.values
    d["currentVersionReleaseDate"] = to_dt(raw.currentVersionReleaseDate).dt.strftime("%Y-%m-%dT%H:%M:%SZ").values
    rel, upd = to_dt(raw.releaseDate), to_dt(raw.currentVersionReleaseDate)
    d["app_age_days"] = (SNAP_TS - rel).dt.days.values
    d["days_since_update"] = (SNAP_TS - upd).dt.days.values
    d["log_rating_count"] = np.log1p(d.userRatingCount)                    # reach PROXY
    d["current_version_rating_share"] = np.where(d.userRatingCount > 0, d.userRatingCountForCurrentVersion / d.userRatingCount, np.nan)
    for c in ["trackId"]: d[c] = d[c].astype("int64")
    for c in ["userRatingCount", "userRatingCountForCurrentVersion"]: d[c] = d[c].astype("Int64")
    return d.sort_values(["trackId", "country"]).reset_index(drop=True)

def build_text(ref):
    """Description and release notes per app (apps_text)."""
    d = ref[["trackId", "description"]].copy()
    d["releaseNotes"] = ref["releaseNotes"] if "releaseNotes" in ref else np.nan
    d["snapshot_date"] = SNAPSHOT_DATE; d["collected_at"] = ref._collected_at
    return d.sort_values("trackId").reset_index(drop=True)

def build_genres(ref):
    """One row per (app, genre) (apps_genres)."""
    rows = []
    for _, r in ref.iterrows():
        ids = r.genreIds if isinstance(r.genreIds, list) else []
        names = r.genres if isinstance(r.genres, list) else []
        for i, gid in enumerate(ids):
            rows.append({"trackId": r.trackId, "genreId": int(gid), "genreName": names[i] if i < len(names) else None,
                         "is_primary": int(gid) == int(r.primaryGenreId), "snapshot_date": SNAPSHOT_DATE})
    return pd.DataFrame(rows).sort_values(["trackId", "genreId"]).reset_index(drop=True)

def build_media(ref):
    """One row per screenshot / artwork URL (apps_media)."""
    rows = []
    for _, r in ref.iterrows():
        for mtype, col in (("iphone_screenshot", "screenshotUrls"), ("ipad_screenshot", "ipadScreenshotUrls"), ("appletv_screenshot", "appletvScreenshotUrls")):
            for pos, url in enumerate(r[col] if isinstance(r[col], list) else [], 1):
                rows.append({"trackId": r.trackId, "media_type": mtype, "position": pos, "url": url, "snapshot_date": SNAPSHOT_DATE})
        if isinstance(r.get("artworkUrl512"), str):
            rows.append({"trackId": r.trackId, "media_type": "artwork_512", "position": 1, "url": r.artworkUrl512, "snapshot_date": SNAPSHOT_DATE})
    return pd.DataFrame(rows).sort_values(["trackId", "media_type", "position"]).reset_index(drop=True)

def build_developers(meta, metrics):
    """One row per developer with portfolio, rating and release aggregates (developers)."""
    # one metric row per app: the one from its reference storefront
    m = meta[["trackId", "artistId", "artistName", "primaryGenreId", "release_date", "reference_country"]].merge(
        metrics, left_on=["trackId", "reference_country"], right_on=["trackId", "country"], how="left")
    rows = []
    for aid, g in m.groupby("artistId"):
        cnt = g.userRatingCount.astype("float")
        w = cnt.fillna(0)
        rows.append({"artistId": int(aid), "artistName": g.artistName.iloc[0], "n_apps_in_sample": len(g),
                     "n_apps_portfolio": DEV_PORTFOLIO.get(int(aid), np.nan), "n_primary_genres": g.primaryGenreId.nunique(),
                     "total_rating_count": int(w.sum()),
                     "weighted_avg_rating": round(float((g.averageUserRating * w).sum() / w.sum()), 4) if w.sum() > 0 else np.nan,
                     "first_release_date": g.release_date.min(),
                     "last_update_date": pd.to_datetime(g.currentVersionReleaseDate, utc=True, errors="coerce").max().strftime("%Y-%m-%d")
                                         if g.currentVersionReleaseDate.notna().any() else None,
                     "share_free": round(float(g.is_free.astype("float").mean()), 4), "snapshot_date": SNAPSHOT_DATE})
    return pd.DataFrame(rows).sort_values("artistId").reset_index(drop=True)
