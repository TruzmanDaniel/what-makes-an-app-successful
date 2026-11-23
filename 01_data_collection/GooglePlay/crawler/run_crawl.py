"""Run the Google Play crawl into 01_data_collection/GooglePlay/output/crawl_<snapshot>/ (gitignored).

Usage, from the repo root:
    01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py --max-apps 200            # pilot
    01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py --max-apps 5000           # full
    01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py --snapshot 2026-11-21     # resume that snapshot
    01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py --snapshot 2026-11-22 \
        --ids-file 01_data_collection/GooglePlay/output/crawl_2026-11-22_sitemap/sitemap/screen_ids.txt     # sitemap sample

Rerunning the same snapshot re-parses every page from the cache (no download) and only fetches the
pages still missing, so an interrupted crawl is resumed by running the same command again.
The crawl can end one app above --max-apps: the page already being downloaded is finished.
On macOS, prefix long runs with `caffeinate -i` so the machine does not sleep mid-crawl.
"""
import argparse
import sys
from datetime import date
from pathlib import Path

from scrapy.crawler import CrawlerProcess

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spider import CATEGORY_TO_IOS_GENRE, GooglePlaySpider  # noqa: E402

OUTPUT = Path(__file__).resolve().parents[1] / "output"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-apps", type=int, default=5000)
    parser.add_argument("--seeds-per-category", type=int, default=150)
    parser.add_argument("--max-depth", type=int, default=2, help="levels of 'Similar apps' after the seeds")
    parser.add_argument("--categories", default=",".join(CATEGORY_TO_IOS_GENRE))
    parser.add_argument("--snapshot", default=date.today().isoformat(), help="YYYY-MM-DD; reuse it to resume")
    parser.add_argument("--ids-file", help="apple_ids.txt (match_apple.py) or screen_ids.txt (sitemap_sample.py): "
                                           "crawl only these apps")
    parser.add_argument("--label", default="sitemap", help="with --ids-file: folder suffix, e.g. apple or sitemap")
    parser.add_argument("--concurrency", type=int, default=1,
                        help="parallel requests; the 3 s delay is split between them (4 -> one request every 0.75 s)")
    args = parser.parse_args()
    if args.concurrency > 1:  # Scrapy's delay is per domain, so concurrency alone would not go faster
        n = args.concurrency
        GooglePlaySpider.custom_settings = {**GooglePlaySpider.custom_settings,
                                            "CONCURRENT_REQUESTS": n, "CONCURRENT_REQUESTS_PER_DOMAIN": n,
                                            "DOWNLOAD_DELAY": 3 / n, "AUTOTHROTTLE_START_DELAY": 3 / n,
                                            "AUTOTHROTTLE_TARGET_CONCURRENCY": float(n),
                                            "RESPONSE_MAX_ACTIVE_SIZE": 4_000_000 * n}  # pages are ~1.3 MB each

    # an id list gets its own folder: items.jsonl is rewritten on every run
    crawl_dir = OUTPUT / (f"crawl_{args.snapshot}_{args.label}" if args.ids_file else f"crawl_{args.snapshot}")
    max_apps = 10**9 if args.ids_file else args.max_apps  # every drawn id is requested
    (crawl_dir / "logs").mkdir(parents=True, exist_ok=True)
    process = CrawlerProcess(settings={
        "FEEDS": {str(crawl_dir / "items.jsonl"): {"format": "jsonlines", "mode": "overwrite"}},
        "HTTPCACHE_DIR": str(crawl_dir / "httpcache"),
        "LOG_FILE": str(crawl_dir / "logs" / "scrapy.log"),
        "LOG_LEVEL": "INFO",
    })
    process.crawl(GooglePlaySpider, max_apps=max_apps, seeds_per_category=args.seeds_per_category,
                  max_depth=args.max_depth, categories=args.categories, snapshot=args.snapshot,
                  stats_path=str(crawl_dir / "stats.json"),
                  ids_file=str(Path(args.ids_file).resolve()) if args.ids_file else None)
    process.start()
    print(f"done: {crawl_dir}  (log: logs/scrapy.log, stats: stats.json)")


if __name__ == "__main__":
    main()
