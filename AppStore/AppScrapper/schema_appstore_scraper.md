# Data schema: App Store page scraper

*What makes an app successful?* · Team 6 · Dani · status on 18-11-2026

Code: `AppStore/AppScrapper/main.py` + `functions.py`. Data files stay local (git-ignored).

## 1. What this source is

- **Method:** `requests` + BeautifulSoup on the public app page `https://apps.apple.com/us/app/id{id}`. Every variable comes from the JSON that Apple embeds in the page, `<script id="serialized-server-data">` → `data[0].data`. No Selenium, no `/api` or `/v1` (robots.txt allows the app pages).
- **Purpose:** the variables the **iTunes API does not give** (César's notebook covers the rest). Both datasets join on the app id (`id` here = `trackId` in César's tables).
- **App list:** ids taken from the US **"Today"** page (`apps.apple.com/us/iphone/today`).
- **Storefront:** `us` only. Prices are in USD.
- **Politeness:** 1 request per app, 5 s pause, each page cached in `html/app_{id}.html` (re-runs make no new requests), stops on HTTP 429, User-Agent `WebAnalyticsCourseProject/1.0`.

## 2. Files

| File | What it holds | Format |
|---|---|---|
| `apps_today.json` | App list from the Today page: `{id: {id, name, url}}` | JSON object keyed by id |
| `appstore_apps_{YYYY-MM-DD}.json` | One entry per app with all the scraped variables (tree below) | JSON object keyed by id, nested |
| `html/app_{id}.html` | Raw page of each app (cache, also lets us re-extract new variables offline) | HTML |

## 3. Structure (one app entry)

```
appstore_apps_{date}.json
└── "{id}"                                   one entry per app (key = App Store id)
    ├── id                    str            "1543207097"
    ├── name                  str
    ├── url                   str
    ├── store                 str            always "app_store"
    ├── country               str            always "us"
    ├── snapshot_date         str (ISO date) "2026-11-17"
    ├── monetization
    │   ├── has_in_app_purchases    bool
    │   ├── has_external_purchases  bool
    │   └── in_app_purchases        list (max 11 shown by Apple)
    │       └── { name: str, price: str "$4.99" }
    ├── ratings_histogram
    │   └── ratings_5 … ratings_1   int   (count of ratings per star)
    ├── network
    │   └── similar_apps            list[str]  (ids of "You Might Also Like", ~10)
    ├── featured
    │   ├── is_featured             bool
    │   ├── n_featured              int
    │   └── featured_titles         list[str]
    ├── editorial
    │   ├── editors_choice          bool
    │   └── editors_notes           str | null
    ├── privacy
    │   ├── privacy_track           int | null   (nº data categories)
    │   ├── privacy_linked          int | null
    │   ├── privacy_not_linked      int | null
    │   └── privacy_other           dict { type: int }  (unexpected types)
    └── reviews_page
        ├── count                   int
        └── items                   list (max ~8)
            └── { review_id: str, rating: int 1-5, title: str,
                  text: str, date: str ISO datetime }
```

Apps that were listed but not processed only have `id`, `name`, `url`. If a page fails, the entry gets an `error` field (HTTP status or `"no_server_data"`).

## 4. Variables

| Variable | Type | Meaning | Where in the page JSON | Example |
|---|---|---|---|---|
| **Identification** | | | | |
| `id` | str (digits) | App Store app id. **Join key** with César (`trackId`, int) | URL `/id(\d+)` | `"1543207097"` |
| `name` | str | App name as shown on the Today card | Today page HTML | `Clash Royale` |
| `url` | str | Link found on the Today page | Today page HTML | |
| `store`, `country`, `snapshot_date` | str | Store, storefront and collection date | set by the script | `app_store`, `us`, `2026-11-17` |
| **Monetisation** | | | | |
| `has_in_app_purchases` | bool | The app sells in-app purchases | `titleOfferDisplayProperties.hasInAppPurchases` | `true` |
| `has_external_purchases` | bool | Purchases outside Apple's system | `titleOfferDisplayProperties.hasExternalPurchases` | `false` |
| `in_app_purchases[]` | list of {name, price} | Products and prices listed by Apple (top ~11) | `shelfMapping.information` → "In-App Purchases" | `Pouch of Gems`, `$4.99` |
| **Ratings** | | | | |
| `ratings_5` … `ratings_1` | int | Number of ratings with 5…1 stars (**polarisation**; API only gives mean + total) | `shelfMapping.productRatings.items[0].ratingCounts` (rounded: Apple sends floats like 722684.9999) | `ratings_1 = 1396337` |
| **Network** | | | | |
| `similar_apps` | list[str] | Ids of "You Might Also Like" apps, in display order → **edges** of the recommendation network | `shelfMapping.similarItems[].adamId` | `["1542727626", …]` |
| **Visibility** | | | | |
| `is_featured`, `n_featured`, `featured_titles` | bool, int, list[str] | Apple editorial stories that feature the app | `shelfMapping.featuredIn` | `1`, `"Why We Keep Dropping Into PUBG Mobile"` |
| `editors_choice` | bool | Editors' Choice badge | `allProductReviews` item with `sourceType = editorsChoice` → `showsBadge` | `true` |
| `editors_notes` | str/null | Editors' text when there is one | same item → `notes` | |
| **Privacy (App Privacy labels)** | | | | |
| `privacy_track` | int/null | Nº of data categories **used to track you** | `shelfMapping.privacyTypes` (`DATA_USED_TO_TRACK_YOU`) | `1` |
| `privacy_linked` | int/null | Nº of categories **linked to you** | `DATA_LINKED_TO_YOU` | `8` |
| `privacy_not_linked` | int/null | Nº of categories **not linked to you** | `DATA_NOT_LINKED_TO_YOU` | `0` |
| `privacy_other` | dict | Any other privacy type found (so far always empty) | other identifiers | `{}` |
| **Reviews shown on the page** | | | | |
| `count` | int | Nº of reviews on the page | | `8` |
| `review_id`, `rating`, `title`, `text`, `date` | str, int, str, str, str | Each review. **Reviewer name is not stored** (GDPR) | `shelfMapping.allProductReviews` (`sourceType = user`) | `5`, `2020-11-13T07:01:03Z` |

## 5. Volume (18-11-2026)

| | Number |
|---|---|
| Apps listed from the Today page | 73 per run (the list changes every day) |
| Apps with all page variables | **7** (5 on 17-11, 2 on 18-11) — test runs, `MAX_APPS = 5` |
| Pages cached in `html/` | 9 |
| Reviews from the page | 43 |

The scraper works; volume is low on purpose while testing (Apple answers 429 after a few fast requests).

## 6. Scope

- **Apps:** whatever Apple shows on the US Today page that day → editorial picks and big titles (the first run was mostly games). **Not a random sample and not by category.**
- **Data types:** monetisation (IAP flag + list + external purchases), rating distribution, recommendation network, editorial visibility, privacy labels, page reviews.
- **Not included (comes from César's API tables):** rating mean and total, price, category, developer, dates, size, languages, description, screenshots, chart rank.

## 7. Limitations and known issues

1. **App list is not stable:** each run reads a new Today list and the output of the same day is overwritten, so apps processed in earlier runs disappear from the JSON (their HTML stays cached). **Fix planned:** take the app list from César's `trackId`s and merge with previous results.
2. **Page reviews are biased:** Apple chooses them. Of the 40 page reviews of 17-11, **none has 1 or 2 stars** (Roblox has 1.4 M one-star ratings). Not usable for sentiment; César's reviews RSS (newest 50) is the source for that.
3. **One storefront (`us`)**, while César collects `us` + `es` and Sergio uses `gl=es`: we have to agree on one reference country.
4. **IAP prices are text** (`"$4.99"`) and Apple only lists the top ~11 products → to be converted to `iap_min_price` / `iap_max_price` / `n_iap` (numeric) for the merge.
5. **Histogram counts** are approximate (Apple computes some of them from percentages); they add up to the total count only approximately.
6. **Privacy = null** means the section was missing on the page (unknown), not zero.
7. **`similar_apps` changes between visits** and depends on the date: keep `snapshot_date`.
8. **Undocumented structure:** Apple can change the page JSON at any time; the script returns empty / null values instead of crashing.
9. **Rate limit:** 429 after a few requests → slow collection (5 s/app plus restarts).

## 8. Proposal for the common structure

Nested JSON → flat tables keyed by `store` + `app_id` (str) + `country` + `snapshot_date`, as in César's notebook:

| Table | Rows | Columns from this source |
|---|---|---|
| `apps` (page extras) | 1 per app | `has_iap`, `has_external_purchases`, `n_iap`, `iap_min_price`, `iap_max_price`, `ratings_1…5`, `is_featured`, `n_featured`, `editors_choice`, `privacy_track/linked/not_linked` |
| `iap_items` | 1 per product | `app_id`, `position`, `name`, `price` |
| `similar_edges` | 1 per recommendation | `app_id`, `similar_app_id`, `position` |
| `featured_stories` | 1 per story | `app_id`, `title` |
| `reviews` | 1 per review | `app_id`, `review_id`, `rating`, `title`, `text`, `date`, `source = "page"` |

## 9. Ideas for the merge

### 9.1 Fill a variable missing in one store with the value from the other store

Some variables exist in only one store. Example: **ads** (`contains_ads`) is only on Google Play; Apple does not publish it. For an app that is **in both stores** (matched pair), we could assume the iOS version has the same value as the Android one.

- **Only for matched apps** (same app in both stores, matched by bundle id / name / developer / website). Never for apps in one store only.
- **Only for app-level attributes**, the ones that depend on the product, not on the store: ads, developer country, developer legal name, privacy policy. Not for store metrics (rating, rating count, chart rank, price).
- **Always flag it:** e.g. `contains_ads_source = "observed" | "imputed_from_play"`, so the analysis can be run with and without imputed values.
- **Check that the assumption holds** with a variable both stores have: `has_in_app_purchases` (iOS) vs `offers_iap` (Play) on the matched apps. If they agree in most pairs, the assumption is reasonable for ads too; if not, report it as a limitation.
- **Known risk:** the business model can differ by platform (e.g. ads removed or a subscription-only model on iOS, external purchases only allowed on some stores). Mention it as a limitation in the presentation.

Candidates (store where it is observed → store where it is imputed):

| Variable | Observed in | Imputed in |
|---|---|---|
| `contains_ads` | Google Play | App Store |
| `developer_country`, `developer_legal_name` | Google Play | App Store |
| `installs` (only as a relative size signal, never as iOS downloads) | Google Play | — (do not impute) |
| `editors_choice`, `privacy_*` labels | App Store | — (store-specific, do not impute) |

### 9.2 Possible new variables in the App Store page (not scraped yet)

Found in the cached pages, to be mapped before adding them:

- **`has_video`** (app preview video): `shelfMapping.product_media_phone_.items[].video.videoUrl` (also `shelfMapping.videos` and `uber.video` for the large video at the top). Seen in 6 of the 9 cached pages. Equivalent to Google Play's `has_video`.
- **In-app events** (`shelfMapping.appEvents`): equivalent to Google Play's `events_offers` (live operations, an active app).
