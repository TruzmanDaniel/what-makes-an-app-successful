# Google Play: what we collected

Snapshot of **23-25 Nov 2026** · US store (`gl=us`), the same reference storefront as the App Store · produced by [`google_play_collect.py`](google_play_collect.py) (HTTP client and page reader in `functions_page_scraper.py`). The tables (`gp_*.csv`) are in `data/google_play/` (gitignored) and join with the App Store tables on `trackId`. Every table and variable is explained in the [DB map](../GooglePlay-DB-Map_en.html).

<p align="center"><img src="../assets/googleplay/kpis.svg" alt="45,220 App Store apps looked up · 16,937 found on Google Play (37 %) · 161,035 reviews · 45,940 similar-app links" width="100%"></p>

## How it was collected

The App Store collection came first and already chose **which apps** to study (random sitemap sample, strata, charts, search…). Google Play has no public API, so each page is scraped (3 s between requests, robots.txt respected), and only for those same App Store apps, never for apps picked on Play.

<p align="center"><img src="../assets/googleplay/flow.svg" alt="45,220 App Store apps. 1: 8,605 priority apps (app pages, charts, stratified, first random apps) searched by us in the US store: bundleId, then developer page + title, then developer website; 4,146 found. 2: the other 36,615 apps taken from an earlier es-store pipeline, each page re-read in the US store; 12,791 found. Together 16,937 apps, one Play app per Apple app, 223 wrong matches dropped" width="100%"></p>

1. **Priority apps, own search (8,605 apps):** app-page sample, charts, the stratified apps and the first ~3,750 random apps. For each one, in order: the `bundleId` as the Android package → the developer's Play page + the app title → Play links on the developer's website → usual bundleId renamings and a few known packages.
2. **The other apps, second attempt (36,615 apps):** an earlier pipeline (the first attempt, now superseded) had matched the sample in the **es** store. Its matches are reused to cover the rest, but every page is downloaded again in the **US** store, and unverified matches are kept only if the titles agree.
3. **Build:** one Play app per App Store app (the bundleId match wins, else the closest title); 223 wrong matches are dropped and kept as `not_found` with the reason in `rejected`.

## Why most App Store apps are missing

Only 37 % of the App Store apps were found. Many have **no Android version**, and others have one with **different identifiers** (package name ≠ bundleId, another developer name or title), which cannot be found without Play's search pages, disallowed by robots.txt. Successful apps are far more often on both stores (67 % of chart apps vs 34 % of random ones), so the matched set is not a random sample of the App Store.

<p align="center"><img src="../assets/googleplay/methods.svg" alt="16,937 matches by method: bundleId as the Android package 15,032 (89 %), developer + title 1,435 (8 %), developer website 419 (2 %), renamings / known packages 51. Own search 4,146, earlier es-store matches re-read in the US store 12,791" width="100%"></p>

## What Play adds over the App Store

Variables that **only Google Play has**:

| Area | Variables | Why it matters |
|---|---|---|
| **Reach** | `installs_exact` / `log_installs` (no gaps), `installs_label`, `written_review_count` | Real installs: a **second reach proxy** to validate the number of ratings (Spearman 0.96) |
| **Monetisation** | `contains_ads` | Ads, unknown on iOS |
| **Privacy** | `data_shared`, `data_collected`, `data_encrypted`, `data_deletable` (+ data types) | Data-safety labels |
| **Technical** | `min_android`, `target_sdk`, permission groups, `developer_country` | Developer country is not on the App Store |
| **Visibility** | `chart_rank` / `chart_name` | Chart position shown on the page (not a full chart table like Apple's `chart_ranks`) |
| **Other** | `content_descriptors`, `summary`, `has_dev_reply` (reviews), `score_by_device` | Developer replies to reviews, rating per device |
| **Graph** | `gp_similar_apps`, `gp_more_by_developer`, `gp_app_cards` (`times_seen` ≈ in-degree) | Recommendation network for every matched app (RQ5); on iOS only for the 2,300 app pages |

## Reading the tables

- **Country:** installs, number of ratings, category, developer, ads and permissions are the same in every store. The average rating, histogram, age rating (ESRB in the US), prices, "Similar apps" and the reviews shown change with the country, so use these tables with Apple's `us` ones.
- **Limits:** only the ~20 "most relevant" reviews per app (more would need an endpoint robots.txt disallows); one snapshot, no version history; `score_by_device` codes other than 2 (phone) are not confirmed.

| Table | Rows | Content |
|---|---:|---|
| `gp_app_match` | 45,220 | Every App Store app: Play package found or not, and how it was matched |
| `gp_apps_metadata` | 16,937 | Name, developer, category, age rating, release date, Android requirements, permissions |
| `gp_storefront_metrics` | 16,937 | Rating, number of ratings, installs, price, version, days since update |
| `gp_page_features` | 16,937 | In-app purchases, ads, star histogram, data safety, video, events |
| `gp_apps_text` | 16,937 | Description and "What's new" |
| `gp_reviews` | 161,035 | Most relevant reviews (no reviewer names; review id hashed) |
| `gp_similar_apps` | 45,940 | "Similar apps" links (recommendation network) |
| `gp_more_by_developer` | 46,975 | Other apps of the same developer shown on the page |
| `gp_app_cards` | 37,358 | Basic data of the apps linked above (graph nodes) |

## Running it

The run steps are at the top of the script. Every page read is cached in `data/google_play/raw/collected.jsonl`, so a rerun only requests what is missing and `--build` rebuilds the tables without new requests. After the tables change, rebuild the DB map with `python 01_data_collection/google_play_db_map.py`.
