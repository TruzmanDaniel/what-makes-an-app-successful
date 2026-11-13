"""Scrapy spider for Google Play: app pages + 'Similar apps' links.

Run from the repository root:
    scrapy runspider src/googleplay/spider.py -a categories=HEALTH_AND_FITNESS,EDUCATION -o data/raw/googleplay.jsonl

Each output line is either {"type": "app", ...} or {"type": "link", "source": ..., "target": ...}.
"""
import sys
from datetime import date
from pathlib import Path

import scrapy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse import parse_app, parse_app_ids, parse_similar  # noqa: E402

BASE = "https://play.google.com"
LOCALE = "hl=en&gl=es"


class GooglePlaySpider(scrapy.Spider):
    name = "googleplay"
    custom_settings = {
        "ROBOTSTXT_OBEY": True,          # /store/search and /store/getreviews are disallowed
        "DOWNLOAD_DELAY": 2,
        "AUTOTHROTTLE_ENABLED": True,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 1,
        "DEPTH_LIMIT": 2,                # category page -> app -> similar app
        "HTTPCACHE_ENABLED": True,       # an interrupted crawl does not download again
        "DEFAULT_REQUEST_HEADERS": {"Accept-Language": "en-US,en;q=0.9"},
        "FEED_EXPORT_ENCODING": "utf-8",
    }

    def __init__(self, categories="HEALTH_AND_FITNESS", max_apps=500, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.categories = categories.split(",")
        self.max_apps = int(max_apps)
        self.seen = set()
        self.snapshot = date.today().isoformat()

    def start_requests(self):
        for cat in self.categories:
            yield scrapy.Request(f"{BASE}/store/apps/category/{cat}?{LOCALE}", cb_kwargs={"category": cat})

    def parse(self, response, category):
        # The initial HTML of a category page holds about 50 apps.
        for app_id in parse_app_ids(response.text):
            yield from self.follow_app(response, app_id)

    def follow_app(self, response, app_id):
        if app_id in self.seen or len(self.seen) >= self.max_apps:
            return
        self.seen.add(app_id)
        yield response.follow(f"{BASE}/store/apps/details?id={app_id}&{LOCALE}", self.parse_app, cb_kwargs={"app_id": app_id})

    def parse_app(self, response, app_id):
        yield {"type": "app", "snapshot": self.snapshot, **parse_app(response.text, app_id)}
        similar, cluster = parse_similar(response.text)
        for pos, target in enumerate(similar):
            yield {"type": "link", "snapshot": self.snapshot, "store": "google_play", "source": app_id, "target": target, "position": pos}
        if cluster:
            # The full 'Similar apps' list (~50) only answers when hl/gl are added.
            yield response.follow(f"{BASE}{cluster}&{LOCALE}", self.parse_cluster, cb_kwargs={"app_id": app_id})
        for target in similar:
            yield from self.follow_app(response, target)

    def parse_cluster(self, response, app_id):
        for pos, target in enumerate(parse_app_ids(response.text)):
            yield {"type": "link", "snapshot": self.snapshot, "store": "google_play", "source": app_id, "target": target, "position": pos, "full_list": True}
