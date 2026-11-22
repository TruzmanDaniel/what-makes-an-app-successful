# Open-source scrapers: Google Play and App Store

*What makes an app successful?* · Team 6 · Rohan · tested 17-11-2026 from Spain, `country=es`, `lang=en`

Script: [`test_scrapers.py`](test_scrapers.py) (+ [`test_scrapers_node.mjs`](test_scrapers_node.mjs) for the two Node libraries). `python3 01_data_collection/GooglePlay/existing_sources/test_scrapers.py setup` installs every library into `01_data_collection/GooglePlay/existing_sources/_raw/` (one venv per Python library, because their pinned dependencies conflict). `python3 01_data_collection/GooglePlay/existing_sources/test_scrapers.py all` runs the tests and writes raw outputs plus `_raw/field_matrix.csv`. All of `_raw/` is gitignored.

**Test sample** (picked for contrast):

| App | Play id | iOS id | Profile |
|---|---|---|---|
| Spotify | com.spotify.music | 324684580 | free, IAP, ads (Play) |
| Duolingo | com.duolingo | 570060128 | free, IAP, ads |
| Minecraft | com.mojang.minecraftpe | 479516143 | **paid** (6.99 €) + IAP, game |
| Wikipedia | org.wikipedia | 324715238 | free, no IAP, no ads; only 372 ratings on iOS ES |
| Clash Royale | com.supercell.clashroyale | 1053012308 | game, top-grossing IAP, numeric developer id |
| Anki | com.ichi2.anki (free, open source, no IAP) | 373493387 AnkiMobile (paid 29.99 €, 111 ratings) | small / niche |

**Rules applied.** We never called search or suggest. ≥ 3 s between requests to Play and iTunes, 5 s before apps.apple.com pages. Reviewer names, avatars and profile URLs are dropped before saving.

**robots.txt.** Functions that hit a robots-disallowed endpoint got **one minimal call on one app** (marked 🚫 below), only so we know if they work. The disallowed endpoints:

- Play: `Disallow: /_` covers `/_/PlayStoreUi/data/batchexecute` (reviews, permissions, top-chart lists). `Disallow: /store/apps/datasafety*` covers the data-safety page.
- Apple, itunes.apple.com: `Disallow: /*/rss/*` covers the **customer-reviews RSS** (`/es/rss/customerreviews/…`). Note that our App Store scraper on `main` uses that feed. `Disallow: /*/lookup?` covers the country-prefixed form only; `/lookup?id=…&country=es` (the documented iTunes Search API) is fine.
- Apple, apps.apple.com: `/api/*` and `/v1/*` are disallowed. `amp-api.apps.apple.com/v1/…` serves no robots.txt, but it's the same private API behind a scraped bearer token, so we treat it as disallowed too.

## 1. Libraries surveyed

| Library | Repo | Lang | Version tested · last commit | License | Stars · open issues | Open issues about breakage (title, date) | Functions |
|---|---|---|---|---|---|---|---|
| **google-play-scraper** (JoMingyu) | [GitHub](https://github.com/JoMingyu/google-play-scraper) | Python | 1.2.7 · **07-06-2024** (2.5 years idle) | MIT | 1,025 · 73 | "network failures look like feed exhaustion, no timeout option" (10-2026); "'updated': None in some apps" (10-2025); "App not found, status 429" (12-2025); "About respecting robots.txt" (07-2026) | `app`, `reviews`, `reviews_all`, `permissions`, `search`. **No** similar, developer, list, categories or data safety |
| **google-play-scraper** (facundoolano) | [GitHub](https://github.com/facundoolano/google-play-scraper) | Node (ESM) | 10.1.4 · **17-10-2026** | MIT | 3,006 · 8 | **"similar() returns the 'More by developer' cluster instead of 'Similar apps' (filter is a no-op)" (22-10-2026)**; "App version returns VARY for App Bundles" (10-2025) | `app`, `similar`, `developer`, `list`, `categories`, `reviews`, `permissions`, `datasafety`, `search`, `suggest` |
| **gplay-scraper** (Mohammedcha) | [GitHub](https://github.com/Mohammedcha/gplay-scraper) | Python | 1.0.6 · 16-11-2025 | MIT | 315 · 4 | "Developer methods do not return data by developer name" (07-2026); "Some apps return 'Varies with device'" (07-2026) | `app_*`, `similar_*`, `developer_*`, `list_*`, `reviews_*`, `search_*`, `suggest_*` (each as analyze / get_field / print) |
| **app-store-scraper** (facundoolano) | [GitHub](https://github.com/facundoolano/app-store-scraper) | Node (CJS) | 0.18.0 · 27-07-2025 | MIT | 1,448 · 73 | "Privacy broken" (02-2026); "401 unauthorized on store.privacy" (07-2025); "versionHistory does not work" (05-2025); **"Ratings truncated due to comma in number format" (04-2025)**; "403 when trying to find reviews" (11-2025); "Empty results" (04-2026) | `app`, `developer`, `similar`, `ratings`, `list`, `reviews`, `privacy`, `search`, `suggest` (versionHistory in docs, not exported in 0.18.0) |
| **app-store-scraper** (cowboy-bebug) | [GitHub](https://github.com/cowboy-bebug/app-store-scraper) | Python | 0.3.5 · 12-11-2020 · **archived** | MIT | 102 · 7 | repo archived; pins `requests==2.23.0` | `AppStore(...).review()` (reviews only, via amp-api); `Podcast` |
| **app-store-web-scraper** (futurice) | [GitHub](https://github.com/futurice/app-store-web-scraper) | Python | 0.2.0 · 23-06-2024 | Apache-2.0 | 11 · 1 | "I can only receive a maximum of 2 reviews" (08-2025) | `AppStoreEntry(app_id, country).reviews(limit)` (reviews only, via customer-reviews RSS) |
| **itunes-app-scraper-dmi** (Digital Methods Initiative) | [GitHub](https://github.com/digitalmethodsinitiative/itunes-app-scraper) | Python | 0.9.6 · 05-09-2025 | MIT | 57 · 1 | none about breakage | `get_app_details`, `get_multiple_app_details`, `get_similar_app_ids_for_app`, `get_app_ids_for_developer`, `get_app_ratings`, `get_app_ids_for_collection`, `get_app_ids_for_query` (search) |

**Others found, not tested:**
- **MrAdex77/google-play-scraper** (TypeScript, MIT, pushed 16-11-2026): describes itself as "a modern replacement for the unmaintained google-play-scraper" (app, search, charts, reviews, permissions, data safety). It's very new, so watch it, but there's no track record yet.
- **Ne-Lexa/google-play-scraper** (PHP, MIT, 11-2025) and **n0madic/google-play-scraper** (Go, LGPL-3.0, last push 10-2023, so likely stale): other languages, not relevant to our Python stack.
- **facundoolano/google-play-api**: a REST wrapper around the Node library.
- **oxylabs/google-play-scraper**: a tutorial for a paid proxy service.
- Apify actors: commercial, out of scope.

## 2. Does it work today? (test results, 17-11-2026)

✅ works · ⚠️ works with problems · ❌ broken · 🚫 robots-disallowed endpoint (single call)

### Google Play

| Library | Function | Result | Notes |
|---|---|---|---|
| google-play-scraper (Py) | `app` ×6 | ✅ | 45 fields, ~1 s each. `developerAddress` is **always None** (stale index path `[69,2,0]`; the address is at `[69,4,2,0]`, as Sergio found). `comments` is always []. `released` is None for AnkiDroid (the page has no release date for it either). `version` = "Varies with device" for bundle apps (the page shows that too) |
| | `reviews(count=3)` 🚫 | ✅ | 9 fields; `reviewCreatedVersion` / `appVersion` empty on these 3 |
| | `permissions` 🚫 | ✅ | dict of 12 groups |
| google-play-scraper (Node) | `app` ×6 | ✅ | 57 fields, the richest Play output. `maxInstalls` = exact install count. `developerLegalAddress` / `developerLegalName` / `developerLegalPhoneNumber` work (`developerAddress` is empty: superseded by the legal fields). Also `isAvailableInPlayPass`, `preregister`, `earlyAccessEnabled`, `developerInternalID` |
| | `similar` ×2 | ⚠️ **unreliable** | It takes the *first* cluster on the page. 1st run: Spotify → 147 genuinely similar apps (TikTok, YouTube Music, Audiomack…). 2nd run, same app: **4 Spotify-owned apps** ("More by Spotify"). AnkiDroid → 85–115 apps in both runs. This is the open issue from 22-10-2026 |
| | `developer(num=10)` | ✅ | works with the **decoded** name (`"Spotify AB"`) and with a numeric id (`6715068722362591614` = Supercell). Passing the library's own `developerId` `"Spotify+AB"` gives **404** (it's URL-encoded) |
| | `categories` | ❌ | returns `['APPLICATION']` only |
| | `reviews(num=3)` 🚫 | ✅ | 12 fields incl. developer reply text/date |
| | `permissions` 🚫 | ✅ | 28 rows `{permission, type}` |
| | `datasafety` 🚫 | ✅ | `sharedData`, `collectedData` (each: data, purpose, type, optional), `securityPractices`, `privacyPolicyUrl` |
| | `list(TOP_FREE, num=5)` 🚫 | ✅ | 11 fields per app (no installs) |
| gplay-scraper (Py) | `app_analyze` ×6 | ✅ | 57 fields, **all from the details page**, including `permissions` (`ds:5…[74]`), a `dataSafety` summary (headings only, `[136]`) and `developerAddress` (works) + `publisherCountry` (derived from address/phone). ⚠️ `dailyInstalls`, `monthlyInstalls`, `appAgeDays` and their `min`/`real` variants are **the library's own estimates** (installs ÷ app age), not store data. They're 0 when `released` is missing (AnkiDroid) |
| | `similar_analyze(count=10)` ×2 | ✅ (same risk) | Spotify → TikTok, YouTube Music, Netflix…; AnkiDroid → the same 10 as Node. It also takes the first cluster URL found by regex, so it may flip to "More by" like the Node one |
| | `developer_analyze(count=10)` | ⚠️ | numeric id ✅ (7 Supercell apps); **by name → empty list** (open issue) |
| | `reviews_analyze(count=3)` 🚫 | ✅ | 6 fields |
| | `list_analyze(TOP_FREE, 5)` 🚫 | ✅ | 14 fields incl. `installs` bucket |

### App Store

| Library | Function | Result | Notes |
|---|---|---|---|
| app-store-scraper (Node) | `app(ratings=true)` ×6 | ⚠️ | 35 fields from iTunes Lookup + histogram from the customer-reviews page. **Bug: `ratings` is truncated at the thousands separator**: Spotify 3 (real 3,427,409), Minecraft 10 (real 10,445), AnkiMobile 111 (correct, < 1,000). Use `reviews` (= `userRatingCount`) instead. Histogram correct |
| | `ratings` | ⚠️ | same bug (`ratings: 3`); histogram ✅ |
| | `similar` ×2 | ❌ | returns **[]** for both apps |
| | `developer` | ✅ | 3 Spotify apps, full app objects |
| | `list(TOP_FREE_IOS, 5)` | ✅ | 15 fields (legacy `ax.itunes.apple.com` RSS) |
| | `reviews(page=1)` 🚫 | ✅ | 7 fields (id, version, score, title, text, url, updated) |
| | `privacy` 🚫 | ❌ | `TypeError: Cannot read properties of null` (token regex no longer matches; open issue) |
| app-store-scraper (Py, archived) | `review(how_many=3)` 🚫 | ❌ | no exception, but returns **0 reviews** |
| app-store-web-scraper (Py) | `reviews(limit=3)` 🚫 | ✅ | 6 fields (id, date, title, content, rating, app_version) |
| itunes-app-scraper-dmi (Py) | `get_app_details` ×6 | ⚠️ | 44 raw iTunes Lookup fields (no renaming). **Ignores `lang`**: the URL has no `lang=` parameter, so text fields (`releaseNotes`, `advisories`, `description`) come back in the storefront language (Spanish for `es`). Default `flatten=True` turns lists (`screenshotUrls`, `languageCodesISO2A`, `supportedDevices`) into comma-joined strings. `advisories` empty for 2/6, `appletvScreenshotUrls` empty for all, `sellerUrl` missing for 1 |
| | `get_similar_app_ids_for_app` ×2 | ✅ | **14 ids each** (Spotify, AnkiMobile). The only working iOS similar-apps function. Ids only; details need a lookup |
| | `get_app_ids_for_developer` | ✅ | 3 ids |
| | `get_app_ratings` | ✅ | histogram 1–5 for ES (correct, matches Node) |
| | `get_app_ids_for_collection(topfreeapplications, 5)` | ✅ | 5 ids (legacy RSS) |

## 3. Fields returned (all functions)

Full per-field results (non-empty count over the sample, type, example) are in `_raw/field_matrix.csv`. The merged list per store is [`field_checklist.csv`](field_checklist.csv).

**Play `app` / `app_analyze`**
- **Python (JoMingyu):**
  - title, description, descriptionHTML, summary, installs, minInstalls, realInstalls, score, ratings, reviews, histogram
  - price, free, currency, sale, saleTime, originalPrice, saleText, offersIAP, inAppProductPrice
  - developer, developerId, developerEmail, developerWebsite, developerAddress, privacyPolicy
  - genre, genreId, categories, icon, headerImage, screenshots, video, videoImage, contentRating, contentRatingDescription
  - adSupported, containsAds, released, lastUpdatedOn, updated, version, comments, appId, url
- **Node (facundoolano):**
  - title, description, descriptionHTML, summary, installs, minInstalls, maxInstalls, score, scoreText, ratings, reviews, histogram
  - price, originalPrice, discountEndDate, free, currency, priceText, available, offersIAP, IAPRange
  - androidVersion, androidVersionText, androidMaxVersion
  - developer, developerId, developerEmail, developerWebsite, developerAddress, developerLegalName, developerLegalEmail, developerLegalAddress, developerLegalPhoneNumber, privacyPolicy, developerInternalID
  - genre, genreId, categories, icon, headerImage, screenshots, video, videoImage, previewVideo, contentRating, contentRatingDescription
  - adSupported, released, updated, version, recentChanges, comments, preregister, earlyAccessEnabled, isAvailableInPlayPass, appId, url
- **gplay-scraper:**
  - appId, title, summary, description, genre, genreId, categories, available, released, appAgeDays\*, lastUpdated
  - icon, headerImage, screenshots, video, videoImage
  - installs, minInstalls, realInstalls, dailyInstalls\*, minDailyInstalls\*, realDailyInstalls\*, monthlyInstalls\*, minMonthlyInstalls\*, realMonthlyInstalls\*
  - score, ratings, reviews, histogram, adSupported, containsAds, version, androidVersion, maxAndroidApi, minAndroidApi, appBundle
  - contentRating, contentRatingDescription, whatsNew, permissions, dataSafety
  - price, currency, free, offersIAP, inAppProductPrice, sale, originalPrice
  - developer, developerId, developerEmail, developerWebsite, developerAddress, developerPhone, publisherCountry\*, privacyPolicy, appUrl

  (\* derived by the library)

**Play lists** (`similar`, `developer`, `list`): appId, title, url, icon, developer, currency, price, free, summary/description, score, scoreText (+ installs and screenshots in gplay `list`).

**Play reviews:**
- JoMingyu: reviewId, content, score, thumbsUpCount, reviewCreatedVersion, at, replyContent, repliedAt, appVersion (+ userName, userImage, which we drop)
- Node: id, date, score, scoreText, url, title, text, replyDate, replyText, version, thumbsUp, criterias (+ userName, userImage)
- gplay: reviewId, score, content, thumbsUpCount, appVersion, at

**Play permissions / data safety:**
- permissions: groups → list of permission strings (Python), or `{permission, type}` rows (Node)
- datasafety (Node): sharedData, collectedData, securityPractices, privacyPolicyUrl

**iOS `app`:**
- **Node:** id, appId (bundle), title, url, description, icon, genres, genreIds, primaryGenre, primaryGenreId, contentRating, languages, size, requiredOsVersion, released, updated, releaseNotes, version, price, currency, free, developerId, developer, developerUrl, developerWebsite, score, reviews (= rating count), currentVersionScore, currentVersionReviews, screenshots, ipadScreenshots, appletvScreenshots, supportedDevices, + ratings / histogram with `ratings: true`
- **itunes-dmi:** the raw Lookup fields: trackId, trackName, trackCensoredName, bundleId, trackViewUrl, artistId, artistName, artistViewUrl, sellerName, sellerUrl, price, formattedPrice, currency, primaryGenreName, primaryGenreId, genres, genreIds, releaseDate, currentVersionReleaseDate, version, releaseNotes, description, averageUserRating, userRatingCount, averageUserRatingForCurrentVersion, userRatingCountForCurrentVersion, contentAdvisoryRating, trackContentRating, advisories, minimumOsVersion, fileSizeBytes, languageCodesISO2A, supportedDevices, features, isGameCenterEnabled, isVppDeviceBasedLicensingEnabled, kind, wrapperType, screenshotUrls, ipadScreenshotUrls, appletvScreenshotUrls, artworkUrl60/100/512

**iOS reviews:**
- Node: id, version, score, title, text, url, updated (+ userName, userUrl)
- futurice: id, date, title, content, rating, app_version (+ user_name)

**iOS privacy** (Node, broken today). Our page parser on `main` already reads the privacy types from `shelfMapping.privacyTypes`.

**What no library gives us** (Sergio's page parser and the App Store page parser do):
- Play: chart rank, score by device, target SDK as a clean number, the numeric developer id when the app links a name-based developer page, `written_review_count` vs `ratings` (libraries call it `reviews`), events & offers.
- iOS: the "in-app purchases" list with prices, has external purchases, editorial / featured stories, privacy labels (Node `privacy` is broken), the "You Might Also Like" list in display order (only itunes-dmi returns similar ids). The App Store page parser on `main` already gets all of these.

## 4. Recommendations

**Short version: use our own parsers as the backbone. Use libraries only for single, well-defined jobs, behind a thin wrapper that pins the version and checks the output.**

1. **Play app details → our parser (Sergio's `ds:5` paths). Keep google-play-scraper (Node) or gplay-scraper as a cross-check, not as the source.**
   - Every library reads the same `AF_initDataCallback` index paths we already parse. They break the same way when Google moves an index (JoMingyu's `developerAddress` already has).
   - Our parser also gets chart rank, score by device and target SDK, which none of them return.
   - Cheap validation: run gplay-scraper on 50 random apps from our crawl and diff installs / score / ratings.

2. **Similar apps (the network) → our parser on `ds:8`, selecting the cluster *by its title* ("Similar apps" / "Similar games"), never "first cluster".**
   - We saw the Node library return "More by Spotify" instead of similar apps on the second of two identical calls. gplay-scraper uses the same "first match" logic.
   - In a crawler, this silently adds developer-portfolio edges to the recommendation graph and would bias every centrality result.
   - If we use a library anyway, assert that the share of same-developer edges per seed app is below a threshold.

3. **iOS similar apps → our App Store page parser on `main` (`shelfMapping.similarItems`), with itunes-app-scraper-dmi `get_similar_app_ids_for_app` as a cross-check.**
   - The page parser already reads "You Might Also Like", in order, from the same request that gives IAP, privacy and featured data.
   - itunes-dmi is the only *library* that works for this today (14 ids per app); Node `similar` is broken. It's small and MIT, so it's easy to vendor if we want a second source.

4. **iOS metadata → iTunes Lookup API directly (César's part). No library needed.**
   - itunes-dmi `get_app_details` is just the raw Lookup JSON (minus `lang`, plus list flattening); Node `app` renames it and adds a bug (`ratings`).
   - Call Lookup with `&lang=en` (what Node does; tested, it returns English) if we want English text from the ES storefront. Note that `userRatingCountForCurrentVersion` equalled the overall count for all 6 apps, so it adds nothing.
   - The rating histogram comes from `itunes.apple.com/{cc}/customer-reviews/id…?displayable-kind=11`, which is allowed by robots and works through itunes-dmi `get_app_ratings`.

5. **Reviews: decide as a team, because every option hits a robots-disallowed endpoint.**
   - Play: `batchexecute` (all libraries). Apple: customer-reviews RSS (futurice, Node, and **our own App Store scraper on `main`**) or amp-api (cowboy-bebug, broken anyway).
   - Allowed alternative: the ~20 reviews embedded in the Play details page (`ds:10`, already in Sergio's inventory) and the handful of reviews inside the apps.apple.com `serialized-server-data` JSON (the Clash Royale page saved on `main` has 16 `reviewerName` entries). That's enough for rough sentiment features per app, though not for large review corpora.
   - If we decide the disallowed endpoints are acceptable for a small academic sample, the most reliable picks are JoMingyu `reviews()` for Play and futurice `app-store-web-scraper` for iOS (both worked). Keep the 3 s / 5 s delays and drop usernames on ingest.

6. **Permissions / data safety (optional explanatory variables) → gplay-scraper `app_analyze`, or the same paths in our parser.**
   - They come from the details page, so we don't need the disallowed `/store/apps/datasafety` page or `batchexecute`.
   - The data-safety summary is coarse (headings only). The full breakdown needs the disallowed page.

7. **Top charts (sampling frame) → Apple's RSS charts (César) and Play category pages.** Library `list()` on Play uses `batchexecute` (disallowed). For a broader-than-charts frame, see AppGoblin in [`datasets.md`](datasets.md).

**Risks if we depend on a library**

| Risk | Evidence from the tests / repos | Mitigation |
|---|---|---|
| Silent wrong data (worse than a crash) | Node `similar` flips cluster; Node iOS `ratings` = 3 for 3.4 M; gplay `dailyInstalls` are estimates, not store data | Assertions in our pipeline: install/rating sanity ranges, same-developer edge share, cross-check against a second source |
| Breakage after a store HTML change | JoMingyu idle since 06-2024 with a stale index; Node app-store `privacy` / `similar` broken; cowboy-bebug archived and returns nothing | Pin exact versions in `requirements.txt` / `package-lock.json`; run `test_scrapers.py` before each crawl |
| robots.txt and ToS | reviews, permissions, data safety, lists all go through disallowed endpoints; the libraries don't check robots.txt (JoMingyu has an open issue on exactly that) | Use only details pages + Lookup API for the main crawl; document any exception in the report |
| Rate limiting / blocking | JoMingyu issue "status 429"; libraries have no built-in delay | Our own pacing (3 s / 5 s) + backoff; don't parallelise |
| Dependency conflicts | cowboy-bebug pins `requests==2.23.0`; can't share a venv with gplay-scraper | Avoid that library; isolate others |
| Identifier quirks | Play `developerId` is either numeric or a URL-encoded name (`Spotify+AB`), and the library's own `developer()` rejects the encoded form | Store both the raw and decoded id; key developers on Sergio's internal developer id |
