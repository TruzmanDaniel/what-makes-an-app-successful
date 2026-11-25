# Apple App Store: what we collected

Snapshot of **22 Nov 2026** · storefronts **us** (reference) and **es** · produced by [`apple_app_store_exploration.ipynb`](apple_app_store_exploration.ipynb) (functions in `functions_api.py` and `functions_page_scraper.py`). Every table and variable is explained in the [DB map](../AppStore-DB-Map_en.html).

<p align="center"><img src="../assets/appstore/kpis.svg" alt="45,220 apps · 36,567 developers · 2,300 app pages scraped · 1.85 M apps estimated in the whole catalogue" width="100%"></p>

## How the sample was built

<p align="center"><img src="../assets/appstore/flow.svg" alt="Sitemaps (1.85 M IDs) -> 28,306 screened -> 25,131 random apps with weights; charts, search, developers and similar apps -> winner samples without weights; both -> 45,220 apps -> 2,300 app pages" width="100%"></p>

**Storefronts:**
- **us + es:** charts, keyword and genre searches, random screening and metrics. Every app is looked up in both, so it has `_us` and `_es` columns. An app is kept if it is sold in us *or* es; 687 are only in es (`reference_country = es`).
- **us only:** developer portfolios, app pages, reviews, the top-grossing chart and similar-app metadata.
- **gb, de, fr, jp, br, mx:** only a small cross-storefront comparison (~400 apps: the 300 stratified + up to 100 us top apps). Rows in `apps_storefront_metrics`; not a sample of their own.

## Where the apps come from

An app can come from several sources (e.g. random and also in a chart). Here each app is counted once, in the first source of this order: random > charts > search > developer > similar apps. The full detail is in `app_samples.csv`.

<p align="center"><img src="../assets/appstore/sources.svg" alt="45,220 apps by source: random 25,131 (56 %), search 10,265 (23 %), similar apps 6,000 (13 %), top charts 2,807 (6 %), developer portfolios 1,017 (2 %)" width="100%"></p>

| Source | Apps | Share | Use |
|---|---:|---:|---|
| Random (sitemap) | 25,131 | 56 % | The only sample that represents the whole catalogue. Use `weight_screen` / `weight_stratified` |
| Keyword / genre search | 10,265 | 23 % | Top ~200 by relevance: popular apps of a topic |
| Similar apps | 6,000 | 13 % | Neighbours in Apple's recommendation network |
| Top charts | 2,807 | 6 % | Already successful apps: 326 in the overall top free / paid, 2,662 in per-genre charts |
| Developer portfolios | 1,017 | 2 % | Other apps of 100 sampled developers |

## The random sample: most apps are not successful

Success stratum by number of ratings (us, else es). Half of the catalogue has **no rating at all**; only 1 % has 10k+.

<p align="center"><img src="../assets/appstore/strata.svg" alt="25,131 random apps by number of ratings: E0 13,141; E1 7,138; E2 2,831; E3 1,229; E4 545; E5 247" width="100%"></p>

## Weights: from our sample to the whole catalogue

Each random app stands for many real apps. The weight says how many.

- **`weight_screen` (~63 per app):** we screened 1 app out of every ~63 in the catalogue (33-118, depending on the sitemap leaf).
  - *Example:* 7,138 screened apps fell in E1. That is a big enough sample to estimate the share of the catalogue in E1, so the catalogue has ~7,138 × 63 ≈ **462k E1 apps**.
  - Summed over all random apps: ~1.64 M active apps.
- **`weight_stratified` (only the 300 apps of the stratified subsample):** for the expensive steps (app pages, reviews, extra storefronts) we took **50 apps per stratum** (`N_PER_STRATUM`). Equal numbers keep the rare successful apps (E4-E5) from being lost among the E0 ones.
  - Each of those 50 apps stands for its whole stratum: in E1, 462k / 50 ≈ **9,240 real apps** per app.
  - In E5 it is only 13,954 / 50 ≈ 279, because successful apps are rare.

| Stratum | Apps in the catalogue (est.) | `weight_stratified` (each of the 50 apps =) |
|---|---:|---:|
| E0 · 0 ratings | 882,826 | 17,657 |
| E1 · 1-9 | 462,012 | 9,240 |
| E2 · 10-99 | 177,222 | 3,544 |
| E3 · 100-999 | 73,139 | 1,463 |
| E4 · 1k-9.9k | 31,633 | 633 |
| E5 · 10k+ | 13,954 | 279 |

**Use them** for statements about the catalogue (weighted means, shares, regressions: "x % of all apps have in-app purchases"). **Don't use them** to compare strata with each other, or with the winner samples, which have no weights.

## App pages (2,300)

Variables the API does not give (in-app purchases, star histogram, featured / Editors' Choice, privacy labels, last ~25 versions) come from the app page, for a subsample only (`page_sample`):

<p align="center"><img src="../assets/appstore/pages.svg" alt="2,300 app pages: random fill 1,705 (74 %), chart winners 299 (13 %), stratified 296 (13 %)" width="100%"></p>

## Other tables

| Table | Rows | Content |
|---|---:|---|
| `apps_storefront_metrics` | 86,368 | Rating, rating count, price… per app and storefront |
| `chart_ranks` | 3,997 | Positions in the top charts on the collection day |
| `similar_apps` | 21,511 | "You might also like" edges (recommendation network) |
| `version_history` | 28,107 | Release dates and notes of recent versions |
| `apps_iap` | 5,246 | In-app purchase items and prices |
| `apps_reviews` | 454 | Newest reviews of 50 apps (no author data) |
