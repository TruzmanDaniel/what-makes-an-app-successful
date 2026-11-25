# Google Play: data schema

*What makes an app successful?* · Team 6 · Sergio · updated 25-11-2026

The Google Play side of the App Store sample. For each app in César's App Store sample (`data/apple_app_store/`, 45,220 apps) we look for the same app on Google Play and save its US store page. Column names and units follow the App Store tables; Play-only fields are added as extra columns.

- **Script:** [`google_play_collect.py`](google_play_collect.py). Field paths inside the page: [`variables_google_play.md`](variables_google_play.md).
- **Output:** `data/google_play/gp_*.csv`. `data/` is ignored by git, so the tables are shared as a zip outside the repo.
- **Storefront:** `hl=en&gl=us` (United States, English, prices in USD) for every page, so all apps are comparable with Apple's `us` tables.
- **Dates:** pages collected 23–25 Nov 2026. `snapshot_date` is the day each page was downloaded.
- **Rules followed:** only app detail and developer pages (no search pages, robots.txt), 2–3 s between Play requests, no reviewer usernames.

## 1. Coverage

16,937 of the 45,220 App Store apps (37%) have a Play page.

| `priority_group` | Apple apps | On Play | % |
|---|---|---|---|
| charts | 2,553 | 1,705 | 67% |
| page_sample | 2,300 | 1,047 | 46% |
| random_screen | 23,081 | 7,922 | 34% |
| other | 17,282 | 6,262 | 36% |
| random_stratified | 4 | 1 | 25% |

Many App Store apps have no Android version, so a low share in the random groups is expected.

## 2. How Apple apps were matched to Play

Two sources, both downloaded from the US store:

1. **Our search** (`searched_by = sergio`, about 8,600 apps: page_sample, charts, part of random_screen). In this order:
   1. `bundleId` as the Play package (`bundleId`);
   2. the developer's Play page, closest title (`developer_title`);
   3. Play links on the developer's website (`seller_url`);
   4. variants of the bundleId (`package_variant`);
   5. known packages for a few big apps (`manual_package`).
2. **Rohan's crosswalk** (`searched_by = rohan`, about 36,600 apps). Rohan matched the rest of the sample in the Spanish store. We opened each package he found in the **US** store (`match_method = rohan_<his method>`). Matches he had not verified are kept only if the US title is close to the Apple title.

Then two checks:
- **One Play app per App Store app.** If two Apple apps point to the same package, the bundleId match wins, otherwise the closest title. Example: Uber Driver ≠ Uber.
- **Manual review.** A short list of wrong matches found by hand.

Rejected matches stay in `gp_app_match` as `not_found` with the reason in `rejected`.

| `match_method` | Apps |
|---|---|
| rohan_bundle_id | 11,085 |
| bundleId | 2,632 |
| developer_title | 1,044 |
| rohan_bundle_id_rewrite | 867 |
| rohan_bundle_id_lowercase | 448 |
| seller_url | 419 |
| rohan_developer_title | 391 |
| package_variant | 33 |
| manual_package | 18 |
| not_found | 28,283 |

## 3. Tables

```mermaid
erDiagram
    gp_app_match ||--o| gp_apps_metadata : "found on Play"
    gp_apps_metadata ||--|| gp_storefront_metrics : ""
    gp_apps_metadata ||--|| gp_page_features : ""
    gp_apps_metadata ||--|| gp_apps_text : ""
    gp_apps_metadata ||--o{ gp_similar_apps : "recommends"
    gp_apps_metadata ||--o{ gp_more_by_developer : "same developer"
    gp_apps_metadata ||--o{ gp_reviews : "has"
    gp_similar_apps }o--o| gp_app_cards : "target app"
    gp_more_by_developer }o--o| gp_app_cards : "target app"
```

**Keys:**
- `trackId` is the App Store id, so every table joins with César's tables on `trackId`.
- `package_name` is the Play id.
- `target_trackId` is set when a linked app is also in our sample.

| Table | Rows | One row per |
|---|---|---|
| `gp_app_match` | 45,220 | App Store app in the sample, found or not |
| `gp_apps_metadata` | 16,937 | App found on Play |
| `gp_storefront_metrics` | 16,937 | App found on Play |
| `gp_page_features` | 16,937 | App found on Play |
| `gp_apps_text` | 16,937 | App found on Play |
| `gp_similar_apps` | 45,940 | Link from an app to an app in its "Similar apps" section |
| `gp_more_by_developer` | 46,975 | Link from an app to an app in its "More by" section |
| `gp_reviews` | 161,035 | Review shown on the app page (up to 20 per app) |
| `gp_app_cards` | 37,358 | App seen in a "Similar apps" or "More by" section (graph node) |

### `gp_app_match`

| Column | Meaning |
|---|---|
| `trackId`, `bundleId`, `apple_trackName`, `apple_artistName` | The App Store app |
| `package_name`, `play_trackName`, `play_artistName` | The Play app (empty if not found) |
| `match_method` | How it was found (section 2) or `not_found` |
| `match_score` | Title similarity 0–1 (1 for bundleId) |
| `found_on_play` | True if there is a Play page |
| `best_candidate` | Package that was tried and rejected, if any |
| `rejected` | Why that package was rejected: `package_already_matched`, `manual_check`, `rohan_unverified` (US title too different), `not_in_us_store` |
| `rejected_method` | The method of the rejected match |
| `searched_by` | `sergio` (our search) or `rohan` (his crosswalk) |
| `rohan_verified` | Rohan's own `verified` flag for his match |
| `priority_group` | Group of the App Store sample |
| `n_requests` | Play requests used for this app |
| `snapshot_date`, `collected_at` | When it was collected (UTC) |

### `gp_apps_metadata`

| Column | Meaning | App Store equivalent |
|---|---|---|
| `trackName`, `artistName`, `artistId` | Title, developer, developer id | same names |
| `sellerName`, `developer_country`, `sellerUrl` | Legal name, country from the address, website | `sellerName`, —, `sellerUrl` |
| `primaryGenreId`, `primaryGenreName` | Play category code and name | same names (different categories) |
| `contentAdvisoryRating`, `content_descriptors` | ESRB age rating (US), descriptors | `contentAdvisoryRating` (4+, 9+… different scale) |
| `release_date` | First release | `release_date` |
| `min_android`, `target_sdk` | Minimum Android version, API level | `minimumOsVersion`, — |
| `n_screenshots`, `has_video` | Screenshots, promo video | `n_screenshots_iphone`, video |
| `description_length`, `release_notes_length`, `title_length` | Text lengths in characters | same names |
| `n_permission_groups`, `permission_groups` | Permission groups (`\|`-separated) | — |

### `gp_storefront_metrics`

| Column | Meaning |
|---|---|
| `averageUserRating`, `userRatingCount`, `log_rating_count` | Rating 1–5 and number of ratings |
| `written_review_count` | Ratings with text |
| `installs_exact`, `log_installs`, `installs_label` | Exact installs and the bucket shown (e.g. 1,000,000+). Play only. |
| `price`, `currency`, `is_free` | Price in USD |
| `version`, `currentVersionReleaseDate`, `days_since_update`, `app_age_days` | Version and dates |
| `chart_rank`, `chart_name` | Chart position shown on the page, if any |
| `score_by_device` | **New.** JSON with the rating per device type, e.g. `{"2": 4.27, "3": 4.44}`. Code 2 = phone (equals the main rating). The others (3, 5, 8, and a few 4, 6, 7, 9) are other devices such as tablet, Chromebook, watch, TV or car; which code is which is not confirmed. Filled for 49% of apps. |
| `available` | Always True (page found) |

### `gp_page_features`

| Column | Meaning |
|---|---|
| `has_in_app_purchases`, `contains_ads` | Flags shown on the page (ads: Play only) |
| `iap_min_price`, `iap_max_price` | In-app price range, USD |
| `ratings_1` … `ratings_5`, `share_1_star`, `share_5_star` | Star histogram |
| `data_shared`, `data_collected`, `data_encrypted`, `data_deletable`, `data_shared_types`, `data_collected_types` | Data safety section |
| `n_app_events`, `has_video` | Events & offers, promo video |
| `n_similar_apps`, `n_more_by_developer`, `n_reviews_on_page` | Sizes of the sections |

### `gp_apps_text`

`description`, `summary` (short description), `releaseNotes` (notes of the last update only), as plain text.

### `gp_similar_apps` and `gp_more_by_developer`

The edges of the app graph. Each row is a link from `package_name` (an app in our sample) to `target_package`.

- `position`: order in the section.
- `target_in_sample` / `target_trackId`: whether the target is also one of our matched apps.

### `gp_reviews`

| Column | Meaning |
|---|---|
| `position` | Order on the page ("most relevant") |
| `review_id_hash` | Hash of Google's review id. **No usernames.** |
| `rating`, `content`, `updated`, `thumbs_up`, `app_version` | The review |
| `has_dev_reply` | The developer answered |
| `reply_date` | **New.** Date of the developer's reply (55,046 reviews have one) |

### `gp_app_cards` (new)

Basic data of every app that appears in a "Similar apps" or "More by" section, including the 34,187 apps outside our sample. They are the external nodes of the graph, read from the small card on the page; we did not open their own pages.

| Column | Meaning |
|---|---|
| `package_name`, `trackName`, `artistName` | The linked app |
| `averageUserRating`, `primaryGenreName`, `installs_label` | As shown on the card |
| `price`, `currency`, `contentAdvisoryRating`, `in_app_range_text` | As shown on the card |
| `seen_on` | First app page where it was seen |
| `times_seen` | Number of our app pages that link to it (a rough in-degree) |
| `in_sample`, `target_trackId` | Whether it is also one of our matched apps |

## 4. What depends on the country

All pages come from the US store. Comparing 1,720 apps that Rohan also downloaded from the Spanish store shows which fields change.

- **Same in any country:**
  - installs and number of ratings (94–97% within 2%);
  - category, developer, version;
  - ads and in-app purchase flags;
  - permissions;
  - "More by".
- **Changes with the country:**
  - average rating (mean difference 0.26) and star histogram;
  - written review count, and whether a rating is shown at all;
  - age rating (ESRB in the US, PEGI in Spain);
  - price, currency and in-app prices;
  - "Similar apps" (only about 20% overlap);
  - some titles and descriptions;
  - the reviews shown.

So use these tables together with Apple's `us` tables, not the `es` ones.

## 5. Limitations

- **Reviews:** only the ~20 "most relevant" on the page. More would need `batchexecute`, which robots.txt disallows.
- **One snapshot:** Play shows only the current version. There is no version history.
- **Missing values:**
  - `averageUserRating` is empty for apps with too few ratings;
  - `version` and `min_android` are sometimes "Varies with device";
  - one app page could not be refreshed and has no `score_by_device`, `reply_date` or cards.
- **Not found ≠ not on Android.** Some apps are on Play under a package we could not link without the search page, which is off limits.
- **Fragile:** the page data has no field names. If Google changes the indices the fields come back empty.
