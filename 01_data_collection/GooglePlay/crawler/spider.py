"""Scrapy spider for Google Play (ES storefront): category seeds -> app pages -> "Similar apps".

Normally started through run_crawl.py, which sets the output folder. Crawl order:
1. Seeds: for each category, the category page and its sections' "see more" cluster pages. Up to
   `seeds_per_category` distinct apps are taken round-robin across sections (so one big section
   does not fill the quota).
2. App pages, breadth first: all seeds (depth 0), then their "Similar apps" (depth 1), then those
   apps' similar apps (depth 2, `max_depth`). Within a depth, categories are interleaved, so when
   `max_apps` is reached no category has been left without neighbours.
3. Every crawled app yields its "Similar apps" and "More by" edges, even to apps that are never
   crawled; their card (title, developer, score, installs, category, price) is stored instead.

With `ids_file` (Apple apps from match_apple.py, or the sitemap sample from sitemap_sample.py) steps 1
and 2 are replaced by exactly those app pages, with no expansion; a 404 there means the app is gone,
not offered in Spain or (for Apple bundleIds) not on Play under that name.

Output items (one JSON line each), told apart by "type": app, edge, card, seed, review, error.

Rules: robots.txt obeyed (Scrapy/Protego), 3 s between requests and one at a time, no search pages,
no /_/ batchexecute endpoint, no reviewer names, no developer contact details.
"""
import json
import sys
import time
from datetime import date
from pathlib import Path

import scrapy
from scrapy.exceptions import CloseSpider
from scrapy.spidermiddlewares.httperror import HttpError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse import (data_blocks, page_reviews, parse_app_page, parse_category_page,  # noqa: E402
                   parse_cluster_page, similar_and_more_by)
from package_names import package_candidates  # noqa: E402

BASE = "https://play.google.com"
LOCALE = "hl=en&gl=es"  # English text; prices, charts and "Similar apps" from Spain

# Play categories matching César's iOS genres (LEGACY_GENRES in the App Store notebook)
CATEGORY_TO_IOS_GENRE = {
    "BUSINESS": 6000, "TRAVEL_AND_LOCAL": 6003, "SOCIAL": 6005, "PRODUCTIVITY": 6007,
    "PHOTOGRAPHY": 6008, "VIDEO_PLAYERS": 6008, "MUSIC_AND_AUDIO": 6011, "HEALTH_AND_FITNESS": 6013,
    "GAME": 6014, "FINANCE": 6015, "ENTERTAINMENT": 6016, "EDUCATION": 6017, "SHOPPING": 6024,
}

CHAIN_PRIORITY = 10_000_000          # category and cluster pages run before any app page
DEPTH_STEP = 1_000_000               # every app at depth d runs before any app at depth d + 1
CONSECUTIVE_FAILURES_TO_STOP = 5     # e.g. repeated 429s: stop, the cache lets us resume later
ERROR_STATUSES_THAT_COUNT = {403, 429, 500, 502, 503, 504}


def app_url(app_id):
    return f"{BASE}/store/apps/details?id={app_id}&{LOCALE}"


class GooglePlaySpider(scrapy.Spider):
    name = "googleplay"
    custom_settings = {
        "ROBOTSTXT_OBEY": True,
        "USER_AGENT": "Mozilla/5.0 (compatible; UC3M-WebAnalytics-Team6/1.0; university coursework, low volume)",
        "DEFAULT_REQUEST_HEADERS": {"Accept-Language": "en-US,en;q=0.9"},
        "DOWNLOAD_DELAY": 3,
        "DOWNLOAD_DELAY_JITTER": 0,            # no random variation: never go below 3 s
        "CONCURRENT_REQUESTS": 1,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 1,
        "AUTOTHROTTLE_ENABLED": True,          # slows down further if Play gets slower
        "AUTOTHROTTLE_START_DELAY": 3,
        "AUTOTHROTTLE_MAX_DELAY": 10,          # 60 s doubled crawl time on slow-latency stretches; 429s still stop the run
        "AUTOTHROTTLE_TARGET_CONCURRENCY": 1.0,
        "RETRY_ENABLED": True,
        "RETRY_TIMES": 3,
        "DOWNLOAD_TIMEOUT": 30,
        "HTTPCACHE_ENABLED": True,             # raw pages of the snapshot + free resume
        "HTTPCACHE_GZIP": True,
        "HTTPCACHE_EXPIRATION_SECS": 0,        # never expire: a snapshot is fixed once downloaded
        "HTTPCACHE_IGNORE_HTTP_CODES": sorted(ERROR_STATUSES_THAT_COUNT),
        "DEPTH_LIMIT": 0,                      # depth is tracked by the spider itself
        "SCHEDULER_MEMORY_QUEUE": "scrapy.squeues.FifoMemoryQueue",
        "CLOSESPIDER_ERRORCOUNT": 50,
        "FEED_EXPORT_ENCODING": "utf-8",
    }

    def __init__(self, max_apps=5000, seeds_per_category=150, max_depth=2, categories=None,
                 snapshot=None, stats_path=None, ids_file=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_apps = int(max_apps)
        self.seeds_per_category = int(seeds_per_category)
        self.max_depth = int(max_depth)
        self.categories = categories.split(",") if categories else list(CATEGORY_TO_IOS_GENRE)
        unknown = set(self.categories) - set(CATEGORY_TO_IOS_GENRE)
        if unknown:
            raise ValueError(f"unknown categories {sorted(unknown)}; choose from {list(CATEGORY_TO_IOS_GENRE)}")
        self.snapshot = snapshot or date.today().isoformat()
        self.stats_path = stats_path
        self.ids_file = ids_file    # sitemap sample: crawl exactly these apps, no seeding, no expansion
        if ids_file:
            self.max_depth = 0
        self.scheduled = set()      # app ids already requested (or claimed as seeds)
        self.crawled = 0
        self.consecutive_failures = 0
        self.started_at = time.time()

    # ------------------------------------------------------------ seeds

    async def start(self):
        if self.ids_file:
            # one app per line: app_id <TAB> where it came from (apple:<trackId> or sitemap:<leaf>) [<TAB> ...]
            for rank, line in enumerate(Path(self.ids_file).read_text().splitlines()):
                app_id, origin = line.split("\t")[:2]
                discovered_via = origin if ":" in origin else f"sitemap:{origin}"  # older sitemap lists: bare leaf
                # an Apple bundleId is tried as is, then its rewrites one by one after each 404 (package_names.py)
                candidates = package_candidates(app_id) if discovered_via.startswith("apple:") else [app_id]
                candidates = [c for c in candidates if c not in self.scheduled]
                if candidates:
                    yield self.app_request(candidates[0], depth=0, rank=rank, seed_category=None,
                                           discovered_via=discovered_via, fallbacks=candidates[1:])
            return
        for category in self.categories:
            yield scrapy.Request(f"{BASE}/store/apps/category/{category}?{LOCALE}", callback=self.parse_category,
                                 errback=self.category_failed, priority=CHAIN_PRIORITY,
                                 cb_kwargs={"category": category})

    def parse_category(self, response, category):
        sections = parse_category_page(response.text)
        state = {"category": category, "sections": [{"title": s["title"], "cards": s["cards"]} for s in sections],
                 "pending": [(i, s["see_more"]) for i, s in enumerate(sections) if s["see_more"]]}
        if not sections:
            self.logger.warning("category %s: no sections found (layout change?)", category)
        yield from self.next_cluster_or_seeds(state)

    def next_cluster_or_seeds(self, state):
        if state["pending"]:
            index, link = state["pending"].pop(0)
            yield scrapy.Request(f"{BASE}{link}&{LOCALE}", callback=self.parse_cluster, errback=self.cluster_failed,
                                 priority=CHAIN_PRIORITY, cb_kwargs={"state": state, "index": index})
        else:
            yield from self.emit_seeds(state)

    def parse_cluster(self, response, state, index):
        cards = parse_cluster_page(response.text)
        if cards:  # the "see more" list includes the section's first cards, in the same order
            state["sections"][index]["cards"] = cards
        yield from self.next_cluster_or_seeds(state)

    def cluster_failed(self, failure):
        state = failure.request.cb_kwargs["state"]
        self.logger.warning("cluster page failed for %s: %s", state["category"], failure.value)
        yield from self.next_cluster_or_seeds(state)

    def category_failed(self, failure):
        category = failure.request.cb_kwargs["category"]
        yield {"type": "error", "snapshot_date": self.snapshot, "stage": "category", "target": category,
               "error": repr(failure.value)}

    def emit_seeds(self, state):
        """Round-robin over sections until the category's quota of new apps is filled."""
        category, rank = state["category"], 0
        positions = [0] * len(state["sections"])
        while rank < self.seeds_per_category and any(p < len(s["cards"]) for p, s in zip(positions, state["sections"])):
            for i, section in enumerate(state["sections"]):
                # skip apps already claimed (earlier section or category) so each turn adds one new app
                while positions[i] < len(section["cards"]) and section["cards"][positions[i]]["app_id"] in self.scheduled:
                    positions[i] += 1
                if rank >= self.seeds_per_category or positions[i] >= len(section["cards"]):
                    continue
                item, positions[i] = section["cards"][positions[i]], positions[i] + 1
                yield {"type": "seed", "snapshot_date": self.snapshot, "app_id": item["app_id"], "category": category,
                       "section": section["title"], "section_position": positions[i], "seed_rank": rank}
                yield {"type": "card", "snapshot_date": self.snapshot, "seen_on": f"category:{category}", **item}
                yield self.app_request(item["app_id"], depth=0, rank=rank, seed_category=category,
                                       discovered_via=f"category:{category}/{section['title']}")
                rank += 1
        self.logger.info("category %s: %d seeds", category, rank)

    # ------------------------------------------------------------ app pages

    def app_request(self, app_id, depth, rank, seed_category, discovered_via, fallbacks=()):
        self.scheduled.add(app_id)
        return scrapy.Request(app_url(app_id), callback=self.parse_app, errback=self.app_failed,
                              priority=CHAIN_PRIORITY - 1 - depth * DEPTH_STEP - rank,
                              cb_kwargs={"app_id": app_id, "depth": depth, "rank": rank,
                                         "seed_category": seed_category, "discovered_via": discovered_via,
                                         "fallbacks": list(fallbacks)})

    def parse_app(self, response, app_id, depth, rank, seed_category, discovered_via, fallbacks=()):
        self.consecutive_failures = 0
        record = parse_app_page(response.text, app_id)
        if record is None:
            yield {"type": "error", "snapshot_date": self.snapshot, "stage": "app", "target": app_id,
                   "error": "no ds:5 app block in the page"}
            return

        category = record["category"] or ""
        yield {"type": "app", "snapshot_date": self.snapshot, "crawled_at": int(time.time()),
               "depth": depth, "seed_rank": rank, "seed_category": seed_category, "discovered_via": discovered_via,
               "in_seed_category": category in self.categories or ("GAME" in self.categories and category.startswith("GAME")),
               **record}

        blocks = data_blocks(response.text)
        similar, more_by = similar_and_more_by(blocks.get("ds:8"))
        for relation, cards in (("similar", similar), ("more_by", more_by)):
            for position, item in enumerate(cards, 1):
                yield {"type": "edge", "snapshot_date": self.snapshot, "source": app_id, "target": item["app_id"],
                       "relation": relation, "position": position}
                yield {"type": "card", "snapshot_date": self.snapshot, "seen_on": app_id, **item}
        for review in page_reviews(blocks.get("ds:10")):
            yield {"type": "review", "snapshot_date": self.snapshot, "app_id": app_id, **review}

        self.crawled += 1
        if self.crawled >= self.max_apps:
            raise CloseSpider(f"max_apps reached ({self.max_apps})")
        if depth < self.max_depth:
            for item in similar:
                if item["app_id"] not in self.scheduled:
                    yield self.app_request(item["app_id"], depth + 1, rank, seed_category, f"similar:{app_id}")

    def app_failed(self, failure):
        kwargs = failure.request.cb_kwargs
        app_id = kwargs["app_id"]
        status = failure.value.response.status if failure.check(HttpError) else None
        yield {"type": "error", "snapshot_date": self.snapshot, "stage": "app", "target": app_id,
               "discovered_via": kwargs["discovered_via"], "status": status, "error": repr(failure.value)}
        if status == 404:
            # next package-name candidate of the same Apple app (lower-case, iphone -> android, ...)
            remaining = [c for c in kwargs.get("fallbacks", []) if c not in self.scheduled]
            if remaining:
                yield self.app_request(remaining[0], kwargs["depth"], kwargs["rank"], kwargs["seed_category"],
                                       kwargs["discovered_via"], fallbacks=remaining[1:])
            return  # removed, region-locked or not on Play: not a sign of blocking
        self.consecutive_failures += 1
        if self.consecutive_failures >= CONSECUTIVE_FAILURES_TO_STOP:
            raise CloseSpider(f"{self.consecutive_failures} consecutive failures (last status {status}): "
                              "stopping; rerun later, cached pages are not downloaded again")

    def closed(self, reason):
        if self.stats_path:
            stats = {k: (v if isinstance(v, (int, float, str)) else str(v))
                     for k, v in self.crawler.stats.get_stats().items()}
            stats.update(close_reason=reason, apps_crawled=self.crawled, apps_scheduled=len(self.scheduled),
                         run_seconds=round(time.time() - self.started_at))
            Path(self.stats_path).write_text(json.dumps(stats, indent=1, sort_keys=True))
