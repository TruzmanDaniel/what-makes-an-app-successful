# Google Play crawler

*What makes an app successful?* · Team 6

This folder collects the Google Play data for the project, in the Spanish store (`hl=en&gl=es`). There are two samples:

- **Network sample:** starts from category pages and follows the "Similar apps" links.
- **Random sample:** apps drawn from Play's sitemaps, with design weights, using the same design as the App Store notebook.

Both samples are written in **the App Store table layout** (`AppStore-DB-Map_es.html`), so the two stores' tables line up.

| File | What it does |
|---|---|
| `parse.py` | Turns a Play page into flat records (pure functions; the index paths come from Sergio's inventory) |
| `spider.py` | The Scrapy spider: category seeds → app pages → "Similar apps", breadth first; or a fixed list of app ids |
| `match_apple.py` | **Main sample.** Looks up César's App Store apps on Play (bundleId → package name), in priority order, and scores each match |
| `sitemap_sample.py` | Draws the random sample from Play's sitemaps and writes its frame and weights |
| `run_crawl.py` | Runs the spider into `01_data_collection/GooglePlay/output/crawl_<snapshot>/` (or `crawl_<snapshot>_sitemap/`) |
| `build_tables.py` | Builds the App Store-layout tables from one or more crawls, plus a data dictionary and `crawl_report.md` |
| `tests/` | Unit tests: parser, sitemap sampler, and the table schema checked against César's map |

## Setup

```bash
python3 -m venv 01_data_collection/GooglePlay/.venv
01_data_collection/GooglePlay/.venv/bin/pip install -r 01_data_collection/GooglePlay/requirements.txt
01_data_collection/GooglePlay/.venv/bin/pytest 01_data_collection/GooglePlay/crawler/tests
```

## Run

From the repo root.

**Main dataset: the App Store apps on Play.** This is the team's agreed design: Apple's sample is the base, so both stores cover the same apps.

```bash
# 1. list César's apps in priority order (charts/stratified, then search/developer/similar, then random), reusing pages we already have
01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/match_apple.py --apple-dir data/apple_app_store --snapshot 2026-11-22
# 2. crawl them (~45k apps, ~10 h at --concurrency 4; resumable: rerun the same command)
caffeinate -i 01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py --snapshot 2026-11-22 --label apple \
    --ids-file 01_data_collection/GooglePlay/output/crawl_2026-11-22_apple/apple_ids.txt --concurrency 4
# 3. tables, then the developer-title fallback list and its (small) crawl
01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/build_tables.py \
    01_data_collection/GooglePlay/output/crawl_2026-11-22_apple --apple-dir data/apple_app_store
01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/match_apple.py --apple-dir data/apple_app_store \
    --snapshot 2026-11-22 --developer-fallback
caffeinate -i 01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py --snapshot 2026-11-22 --label apple_dev \
    --ids-file 01_data_collection/GooglePlay/output/crawl_2026-11-22_apple_dev/developer_ids.txt --concurrency 4
# 4. final tables from both crawls, including the apple_matches crosswalk (Apple trackId <-> Play package, verified flag)
01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/build_tables.py \
    01_data_collection/GooglePlay/output/crawl_2026-11-22_apple 01_data_collection/GooglePlay/output/crawl_2026-11-22_apple_dev \
    --apple-dir data/apple_app_store
```
On macOS, if a wrapper script launches Python as Intel (Rosetta) and numpy fails to import, prefix the command with `arch -arm64`.

**How the matching works** (`match_method` in `apple_matches`)
- `bundle_id`: the `bundleId` is tried as the Play package name.
- `bundle_id_lowercase` / `bundle_id_rewrite`: after each 404 the spider tries the next candidate from [package_names.py](package_names.py). The candidates are the lowercase form, `iphone`/`ios`/`ipad` → `android`, dropping an `.ios` segment or an `iOS` suffix, and hyphens removed or turned into `_`. Hyphenated ids, which are invalid on Android, start directly with a rewrite. Only the 244 ids with no valid candidate are skipped.
- `developer_title`: after the crawl, an unmatched Apple app is paired with a Play app from the same developer, at title similarity ≥ 0.9 with the same numbers in the title. The Apple `artistId` is mapped to the Play developer through verified matches, and the candidate apps come from "More by" cards and crawled pages. These are fetched in a second crawl (`crawl_<snapshot>_apple_dev`).
- Every page found is scored against the Apple record: title and developer similarity, and the website domain. `verified` = same domain, or a similarity of at least 0.8. One row per Apple app is kept, preferring a verified match and then the most direct method. **Filter on `apple_matches.verified` before comparing stores.**
- Play search is disallowed, so apps from developers with no match at all can only be found via `bundleId` rewrites.

**Pilot, 200 tier-1 apps:** 36 % were found on Play, and 71 of 72 matches verified. There were no errors other than 404s, and no 429s.

**Other samples.** These are optional, from the first phase. Their pages also feed the cache above.

```bash
# pilot: 10 seeds per category, ~200 apps (~15 min)
caffeinate -i 01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py --snapshot pilot --max-apps 200 --seeds-per-category 10

# full: 150 seeds per category, 5,000 apps (~4-5 h)
caffeinate -i 01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py --max-apps 5000

# random sample: draw ids from the sitemaps (~200 leaf downloads), then crawl them (~4,500 pages, ~4 h)
01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/sitemap_sample.py --snapshot 2026-11-22 --k 200 --n-screen 4000
caffeinate -i 01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/run_crawl.py --snapshot 2026-11-22 \
    --ids-file 01_data_collection/GooglePlay/output/crawl_2026-11-22_sitemap/sitemap/screen_ids.txt

# tables for one crawl (-> <crawl>/tables/), or both samples in one database
01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/build_tables.py 01_data_collection/GooglePlay/output/crawl_2026-11-21
01_data_collection/GooglePlay/.venv/bin/python 01_data_collection/GooglePlay/crawler/build_tables.py 01_data_collection/GooglePlay/output/crawl_2026-11-21 \
    01_data_collection/GooglePlay/output/crawl_2026-11-22_sitemap --out 01_data_collection/GooglePlay/output/db_2026-11-22
```

- **Resume:** run the same command with the same `--snapshot`. Pages already downloaded are read from the cache, so only the missing ones are fetched.
- **Sleep:** `caffeinate -i` keeps macOS awake while the crawl runs. Closing the lid still puts the machine to sleep, and the crawl just pauses until it wakes.
- **Overshoot:** the crawl can stop one app above `--max-apps`, because the page already being downloaded is finished.
- **Rebuilding tables needs no network:** `build_tables.py` re-parses the app pages stored in `httpcache/`, so new parser fields also fill older crawls. It takes about 20 s for 4,600 apps.

## How the sample is built

1. **Seeds.** For each of the 13 categories below, the spider reads the category page and the "see more" list of each section (up to 50 apps per section). It then takes `--seeds-per-category` apps round-robin across sections. An app already taken by an earlier category is skipped.
2. **Expansion.** The spider follows the **visible "Similar apps"** (or "Similar games"), about 6 per app, breadth first:
   - depth 0 = seeds, depth 1 = their similar apps, depth 2 = the next level (`--max-depth`).
   - Categories are interleaved at each depth, so when `--max-apps` is reached, every category has had its share of neighbours.
3. **Edges.** Every crawled app records its "Similar apps" and "More by …" edges. Neighbours that are never crawled still get a card row: title, developer, score, installs bucket, category and price.

The sections are picked **by their title**, never by position. Some libraries take "the first cluster" and sometimes get "More by" instead (see `existing_sources/scrapers.md`).

**Bias to keep in mind.** Category pages and "Similar apps" both favour popular apps, so this sample is not a random sample of Play. The `sample` and `depth` columns in `app_samples` keep this visible. The random sample below is the counterweight.

### Random sample (sitemaps)

This follows section 6.0 of the App Store notebook, so the weights mean the same thing in both stores.

1. robots.txt lists 2 sitemap index files, which name about 88,500 leaf files. Each leaf holds about 47 apps, mixed with books and authors, which are skipped.
2. The leaves are sorted by number and cut into `k` contiguous groups. One random leaf is drawn per group (seed 42).
3. From each chosen leaf, `m_target` ids are drawn, with `weight_screen = group_size × ids in leaf / ids drawn`. The weights add up to the estimated number of apps in the sitemaps, about 4.2M.
4. Each drawn id's Spanish page is crawled. A 404 sets `available_es = False` in `sitemap_frame`.

**Difference from Apple:** Apple has a cheap batch `/lookup` (200 ids per call) for screening. Play has nothing equivalent that robots.txt allows, since `/_/batchexecute` is disallowed. So screening an app means fetching its full page. That means every screened app already has full data, and there is no separate stratified step. Each random app still gets César's `rating_stratum` (E0–E5) and `weight_screen`.

| Play category | iOS genre (César's notebook) |
|---|---|
| BUSINESS | 6000 Business |
| TRAVEL_AND_LOCAL | 6003 Travel |
| SOCIAL | 6005 Social Networking |
| PRODUCTIVITY | 6007 Productivity |
| PHOTOGRAPHY, VIDEO_PLAYERS | 6008 Photo & Video |
| MUSIC_AND_AUDIO | 6011 Music |
| HEALTH_AND_FITNESS | 6013 Health & Fitness |
| GAME | 6014 Games |
| FINANCE | 6015 Finance |
| ENTERTAINMENT | 6016 Entertainment |
| EDUCATION | 6017 Education |
| SHOPPING | 6024 Shopping |

## Where the data goes

Everything lands under `01_data_collection/GooglePlay/output/`, which git ignores:

```
01_data_collection/GooglePlay/output/crawl_<snapshot>/            (network sample; the sitemap sample is crawl_<snapshot>_sitemap/)
  httpcache/        raw HTML of every page, gzipped: the original snapshot and the resume cache
  items.jsonl       everything the spider parsed (types: app, edge, card, seed, review, error)
  logs/scrapy.log   the crawl log
  stats.json        request counts, cache hits, close reason
  sitemap/          (sitemap sample only) sitemap_leaves.csv, sitemap_frame.csv.gz, screen_ids.txt, cache/
  tables/           the tables below + data_dictionary.csv, field_completeness.csv, crawl_report.md
```

**Tables.** These are César's tables, with his column names wherever a Play column means the same thing.
- `trackId` holds the package name, so it is a string on Play.
- App Store columns that Play cannot fill are left out.
- Play-only columns keep their own names. They are listed in `PLAY_ONLY` in `build_tables.py`.
- `tests/test_tables.py` checks every column against `AppStore-DB-Map_es.html`.

| Table | Notes for Play |
|---|---|
| apps_metadata, apps_storefront_metrics | `country = es` only (no `_us` columns). Play adds installs (`installs_exact` is the main success measure), SDK levels, permissions and data safety. |
| app_samples | `sample` is `category_page`, `similar_app` or `random_screen`. `weight` and `rating_stratum` are filled for random apps only. |
| sitemap_leaves, sitemap_frame | Random sample frame and weights. |
| apps_text, apps_genres, apps_media | One category per app on Play. |
| chart_ranks | Only the chart shown on the app page (about 6% of apps). |
| apps_reviews | About 20 on-page reviews per app. The review id is sha256-hashed, and no author is stored. |
| developers | `n_apps_portfolio` is left out: only about 6 "More by" apps are visible. |
| apps_page_features, featured_stories | `is_featured` = the page links a "From the editors" story. That's rare (about 0.2%). |
| similar_apps, analysis_apps | |
| more_by_apps, app_cards, crawl_errors | Play-only. |
| **not built** | `apps_iap` (Play shows only a price range) and `version_history` (Play shows only the current version). |

Share `tables/` through the team drive, never through GitHub. The raw `httpcache/` stays with whoever ran the crawl.

## Rules this code follows

- **robots.txt is obeyed** (Scrapy `ROBOTSTXT_OBEY`). The spider only requests app pages, category pages and `/store/apps/collection/cluster`. It never requests search, `/_/…batchexecute` (reviews, permissions, lists) or `/store/apps/datasafety`.
- **3 s between requests by default** (one at a time). `--concurrency N` splits that delay over N parallel requests; 4 (one every 0.75 s) ran a 30-minute trial with no 429s, and the team chose it for the Apple-match run. AutoThrottle slows down further if Play gets slower (capped at 10 s).
- **Stopping and retries:**
  - 3 retries on errors.
  - The spider stops after 5 consecutive failures (for example 429s).
  - Error responses are never cached, so they are retried on resume.
- **No personal data:**
  - Reviews are the ~20 embedded in the page, kept **without** reviewer name or avatar.
  - Developer e-mail, phone, legal name and street address are not stored. Only the developer's country and the website domain are kept.
- **Honest User-Agent** naming the course project.

## Known limits

- **Variables:** Play shows no size, revenue, active users or per-country installs. The "Similar apps" list changes order between visits, so one snapshot is a single draw.
- **Fragile paths:** the index paths can move when Google changes the page. Parsers return empty values instead of failing, and `crawl_report.md` flags core fields below 95 %. Check it after every crawl.
- **Reading `target_sdk`:** some pages omit the target SDK, and then the minimum moves into its place. `parse.android_versions` reads the entries by shape, not by position.
- **No version history or Editors' Choice:** Play shows only the current version, so growth over time needs repeated snapshots. Today's pages carry no Editors' Choice badge; "Editors' Choice" only appears in some developers' own descriptions.
- **Ratings are per country:** about 10% of network apps (mostly Indian, Chinese and Korean) show no rating in the Spanish store. Their `averageUserRating` is empty, not 0.
