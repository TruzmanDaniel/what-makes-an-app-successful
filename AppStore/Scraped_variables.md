# App Store scraping: variables we collect

*What makes an app successful?* · Team 6 · Web Analytics, UC3M · Updated 17-11-2026

This is what the App Store scraper (`AppStore/AppScrapper/`) collects for **each app**: the data that the **iTunes API does not give**. Rating, rating count, price, category, developer, dates, size and languages come from the iTunes API (César's part), so we do not scrape them.

---

## 1. Where the data comes from

- **List of apps:** links found on the App Store "Today" page (`apps.apple.com/us/iphone/today`). This is for testing only; the project sample will come from the iTunes RSS charts.
- **Data of each app:** its page `apps.apple.com/us/app/id<ID>`. Inside the HTML there is a JSON block, `<script id="serialized-server-data">`, with all the data the page shows. We read it with BeautifulSoup + `json.loads`. All paths below start at `["data"][0]["data"]`.
- **Reviews:** Apple's customer reviews feed `itunes.apple.com/us/rss/customerreviews/page=N/id=<ID>/sortby=mostrecent/json` (50 per page, up to 10 pages).

robots.txt allows app pages; it disallows `/api/*`, `/v1/*`, `/WebObjects/*`, `/includes/*` and search. The JSON block is part of the allowed page, so no extra request is made.

---

## 2. Output: one JSON, one entry per app

File: `appstore_apps_<date>.json`. The key of each entry is the app id (the same `trackId` as the iTunes API, so both datasets can be joined).

```json
"6741503079": {
  "id": "...", "name": "...", "url": "...", "store": "app_store", "country": "us", "snapshot_date": "2026-11-17",
  "monetization": {...},
  "ratings_histogram": {...},
  "network": {...},
  "featured": {...},
  "privacy": {...},
  "reviews": {"country": "us", "count": 50, "items": [...]}
}
```

---

## 3. Variables

Example values are from **Pokémon Champions** (US store, 17-11-2026).

### Identification

| Variable | Type | Description | Example |
|---|---|---|---|
| `id` | text | App id (= iTunes `trackId`) | 6741503079 |
| `name` | text | App name | Pokémon Champions |
| `url` | text | App page | apps.apple.com/us/app/id6741503079 |
| `store` | text | Always `app_store` | app_store |
| `country` | text | Store country | us |
| `snapshot_date` | date | Day the data was collected | 2026-11-17 |

### Monetization (`monetization`)

| Variable | Type | Description | Source (path) | Example |
|---|---|---|---|---|
| `has_in_app_purchases` | true/false | Whether the app sells in-app purchases | `titleOfferDisplayProperties.hasInAppPurchases` | true |
| `has_external_purchases` | true/false | Whether it offers purchases outside the App Store | `titleOfferDisplayProperties.hasExternalPurchases` | false |
| `in_app_purchases` | list of {name, price} | In-app purchases shown on the page, with prices | `shelfMapping.information.items` → "In-App Purchases" | 4 items, e.g. "Membership (1 Month)", $4.99 |

### Ratings histogram (`ratings_histogram`)

| Variable | Type | Description | Source (path) | Example |
|---|---|---|---|---|
| `ratings_5` … `ratings_1` | number | Number of ratings with 5, 4, 3, 2 and 1 stars | `shelfMapping.productRatings.items[0].ratingCounts` (ordered 5★ to 1★) | 33,425 / 1,676 / 394 / 187 / 661 |

### Recommendation network (`network`)

| Variable | Type | Description | Source (path) | Example |
|---|---|---|---|---|
| `similar_apps` | list of ids | "You Might Also Like" apps, in the order shown | `shelfMapping.similarItems.items[].adamId` | 10 ids, first: 6745524419 |

### Editorial visibility (`featured`)

| Variable | Type | Description | Source (path) | Example |
|---|---|---|---|---|
| `is_featured` | true/false | Whether Apple features the app in an editorial story | `shelfMapping.featuredIn.items` | true |
| `n_featured` | number | Number of stories it appears in | same | 1 |
| `featured_titles` | list of text | Titles of those stories | same → `title` | "Train and Battle in Pokémon Champions" |

### Privacy (`privacy`)

Number of data categories (purchases, location, contacts...) the app declares in each App Privacy type.

| Variable | Type | Description | Source (path) | Example |
|---|---|---|---|---|
| `privacy_track` | number | Data used to track you across other companies' apps and websites | `shelfMapping.privacyTypes.items` → `DATA_USED_TO_TRACK_YOU` | 5 |
| `privacy_linked` | number | Data linked to your identity | → `DATA_LINKED_TO_YOU` | 6 |
| `privacy_not_linked` | number | Data collected but not linked to you | → `DATA_NOT_LINKED_TO_YOU` | 1 |
| `privacy_other` | {type: number} | Any other type found (empty so far) | other identifiers | {} |

### Reviews (`reviews`)

`count` = number of reviews collected; `items` = list of reviews, each with:

| Variable | Type | Description |
|---|---|---|
| `review_id` | text | Review id |
| `rating` | 1–5 | Stars given by the user |
| `title` | text | Review title |
| `text` | text | Review text (for the LLM analysis) |
| `app_version` | text | App version reviewed |
| `date` | date and time | When it was written |
| `vote_count` / `vote_sum` | number | Helpfulness votes |

The author is **not** stored (personal data).

---

## 4. Known limitations

- **The JSON block is undocumented.** Apple can change it at any time; we keep the original HTML of every page (`html/`) so we can re-extract the data.
- **The histogram is approximate.** Apple returns some counts with decimals (e.g. 722,684.9999 for Roblox), so they are computed from percentages; we round them.
- **No ads information.** Apple does not say anywhere whether an app contains ads, so on iOS monetization is limited to free/paid and in-app purchases.
- **Rate limits.** The website answered `429 Too Many Requests` after a few quick requests, and the reviews feed also stopped after the first app. We wait 5 s between pages, save every page to disk so it is never downloaded twice, and stop at the first 429.
- **Only 5 apps tested so far** (Royal Kingdom, Pokémon Champions, Royal Match, Roblox, Clash Royale): all variables appeared in all of them. Apps with no in-app purchases, paid apps and less popular apps still need to be checked.

---

## 5. Already given by the iTunes API (not scraped)

Rating and rating count, price, category, developer, release and update dates, version, size, age rating, languages, minimum iOS version and supported devices. See `AppStore/APIs_recoleccion.pdf`.
