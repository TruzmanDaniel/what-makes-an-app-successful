# Google Play: variable inventory

*What makes an app successful?* · Team 6 · Sergio · tested on 15-11-2026 from Spain

All the variables below come from **one request per app page** (`/store/apps/details?id=...&hl=en&gl=es`), with plain `requests` + BeautifulSoup. **No Selenium is needed**: the page carries everything in its HTML, inside three places:

- **JSON-LD:** one `<script type="application/ld+json">` with name, category, rating, rating count, price and content rating. Stable, but short.
- **Data blocks:** `<script>` tags calling `AF_initDataCallback({key: 'ds:N', data: [...]})`. They are nested JSON lists **without field names**, so each variable is a path of indices (e.g. exact installs = `ds:5[1][2][13][2]`). This is where most variables are. Google can change the indices without notice, so the script checks each one.
  - `ds:5`: the app itself · `ds:8`: "Similar apps" and "More by" · `ds:10`: 20 reviews · `ds:6`: events & offers.
- **Visible text:** the same values as rendered text ("500M+ Downloads", "Updated on Nov 9, 2026").

Test apps, chosen to contrast: Duolingo (ads + in-app purchases), Minecraft (paid), WhatsApp (no ads), Clash Royale (game, top grossing), Wikipedia (no ads, no purchases), AnkiDroid (small, open source). **Works?** = in how many of the 6 the field had a value.

Script: [`google_play_inventory.py`](google_play_inventory.py). It writes the table as CSV plus the raw values per app to `GooglePlay/output/`, which git ignores.

## App page

`D5` = `ds:5[1][2]`, the block with the app's data.

| Variable | Store | Source | Where it is | Example | Works? | Useful? + why |
|---|---|---|---|---|---|---|
| **Success** | | | | | | |
| installs_exact | Google Play | HTML | `D5[13][2]` (not shown on the page) | 996,539,732 | 6/6 | **Yes**: main success measure, the exact count |
| installs_label | Google Play | HTML | visible "Downloads" / `D5[13][0]` | 500,000,000+ | 6/6 | Yes: same as above in buckets (what Kaggle has) |
| score | Google Play | HTML | JSON-LD `ratingValue` / `D5[51][0][1]` | 4.71 | 6/6 | **Yes**: success measure |
| rating_count | Google Play | HTML | JSON-LD `ratingCount` / `D5[51][2][1]` | 51,919,105 | 6/6 | **Yes**: success measure, comparable with Apple. The page labels it "reviews", but it counts ratings |
| written_review_count | Google Play | HTML | `D5[51][3][1]` (not shown) | 296,427 | 6/6 | Maybe: ratings with text, i.e. engagement |
| histogram_1_to_5 | Google Play | HTML | `D5[51][1][1..5][1]` | [689,970 … 41,286,131] | 6/6 | Yes: polarisation, not just the mean |
| score_by_device | Google Play | HTML | `D5[150][1]` (device code, score) | {2: 4.71, 3: 4.78, 5: 4.68} | 6/6 | Maybe: 2 = phone (same as the main score); the other codes still need mapping |
| chart_rank | Google Play | HTML | visible "#1 top for €0 education" / `D5[58]` | #6 top grossing strategy | 5/6 | **Yes**: rank + chart (free, paid, grossing) + category; only for apps in a chart |
| **Monetisation** | | | | | | |
| price | Google Play | HTML | JSON-LD `offers.price` / `D5[57][0][0][0][0][1][0][0]` ÷ 10⁶ | 6.99 (Minecraft) | 6/6 (1 paid) | **Yes**: free vs paid |
| contains_ads | Google Play | HTML | visible "Contains ads" / `D5[48]` | true | 6/6 (1 yes) | **Yes**: monetisation driver |
| in_app_purchases | Google Play | HTML | visible "In-app purchases" / `D5[19]` | true | 6/6 (4 yes) | **Yes**: monetisation driver |
| in_app_price_range | Google Play | HTML | `D5[19][0]` | €0.99 – €239.99 | 4/4 with purchases | Yes: how much users can spend |
| currency | Google Play | HTML | JSON-LD `offers.priceCurrency` | EUR | 6/6 | No: always EUR with `gl=es` |
| **Identity and developer** | | | | | | |
| app_id | Google Play | HTML | URL `?id=` / `D5[77][0]` | com.duolingo | 6/6 | **Yes**: key to join pages, lists and the network |
| title | Google Play | HTML | JSON-LD `name` / `D5[0][0]` | Duolingo: Learn Languages | 6/6 | Yes: matching with the App Store |
| category | Google Play | HTML | JSON-LD `applicationCategory` / `D5[79][0][0][2]` | EDUCATION | 6/6 | **Yes**: main control and driver |
| developer | Google Play | HTML | JSON-LD `author.name` / `D5[68][0]` | Duolingo | 6/6 | Yes: matching across stores |
| developer_id | Google Play | HTML | `D5[68][2]` | 6957685454452609502 | 6/6 | Yes: groups apps by developer (portfolio size) |
| developer_legal_name | Google Play | HTML | "App support" / `D5[69][4][0]` | Duolingo, Inc. | 6/6 | Maybe: company vs individual |
| developer_country | Google Play | HTML | last line of `D5[69][4][2][0]` (address) | Finland (Supercell) | 6/6 | Maybe: developer's country |
| developer_email, website | Google Play | HTML | `D5[69][1][0]`, `D5[69][0][5][2]` | super-support@duolingo.com | 6/6 | No: contact only |
| privacy_policy_url | Google Play | HTML | `D5[99][0][5][2]` | duolingo.com/privacy | 6/6 | No: almost every app has one |
| **Listing** | | | | | | |
| summary | Google Play | HTML | `D5[73][0][1]` | "Make language learning fun…" | 6/6 | Maybe: text features |
| description | Google Play | HTML | `D5[72][0][1]` (HTML) | "Learn a new language…" | 6/6 | Maybe: length, keywords |
| screenshot_count | Google Play | HTML | length of `D5[78][0]` | 24 | 6/6 | Maybe: effort put into the listing |
| has_video | Google Play | HTML | `D5[100][0][0][3][2]` | true | 3/6 | Maybe: effort put into the listing |
| icon_url | Google Play | HTML | JSON-LD `image` / `D5[95][0][3][2]` | play-lh.googleusercontent.com/… | 6/6 | No: only for the dashboard |
| **Age, updates and content** | | | | | | |
| released | Google Play | HTML | `D5[10][0]` (timestamp in `[10][1][0]`) | May 29, 2013 | 5/6 | **Yes**: app age; missing for AnkiDroid |
| last_updated | Google Play | HTML | visible "Updated on" / `D5[145][0][0]` | Nov 9, 2026 | 6/6 | **Yes**: maintenance, recency |
| whats_new | Google Play | HTML | visible "What's new" / `D5[144][1][1]` | "Our mascot owl, Duo…" | 6/6 | Maybe: text of the last update |
| target_sdk | Google Play | HTML | `D5[140][1][0][0][0]` | 35 | 6/6 | Maybe: how up to date the app is |
| min_android | Google Play | HTML | `D5[140][1][1][0][0][1]` | 8.0 | 3/6 | Maybe: often "varies with device" |
| version | Google Play | HTML | `D5[140][0][0][0]` | 1.26.62.1 | 3/6 | No: often "varies with device" |
| content_rating | Google Play | HTML | JSON-LD `contentRating` / `D5[9][0]` | PEGI 3 | 6/6 | **Yes**: audience driver |
| content_descriptors | Google Play | HTML | `D5[9][3][1]` | Users Interact, In-App Purchases | 5/6 | Maybe |
| permission_groups | Google Play | HTML | `D5[74][2][0]` (groups with their permissions) | Identity, Calendar, Contacts… | 6/6 | Maybe: how intrusive the app is |
| data_safety | Google Play | HTML | visible "Data safety" / `D5[136][1]` | "No data shared with third parties" | 6/6 | Maybe: privacy (shared, collected, encrypted, deletable) |
| events_offers | Google Play | HTML | visible "Events & offers" / `ds:6` | 1 event | 3/6 | Maybe: live operations, an active app |
| **Network** | | | | | | |
| similar_apps | Google Play | HTML | visible "Similar apps" (games: "Similar games") / `ds:8[1][1][k][21][0]` | spotify, whatsapp, chatgpt… | 6/6 | **Yes**: edges of the recommendation network. 6 apps per page |
| more_by_developer | Google Play | HTML | visible "More by …" / same block | duolingo.literacy, … | 4/6 | Yes: developer portfolio, second network. Missing when the developer has a single app |
| **Extras** | | | | | | |
| reviews_on_page | Google Play | HTML | `ds:10[0]`: stars `[2]`, text `[4]`, date `[5][0]`, thumbs up `[6]`, app version `[10]`, developer reply `[7]` | 20 reviews | 6/6 | Extra: sentiment. Usernames are at `[1]` and `[9]`: **do not keep them** |

Each app in "Similar apps" and "More by" also carries its title, developer, score, category, installs label, price, content rating and in-app price range (index list in `list_item()` in the script), so we get a first look at the neighbours without opening their pages.

## Category page

`/store/apps/category/{CATEGORY}?hl=en&gl=es` → data block `ds:3[0][1]`: a list of sections.

| Variable | Source | Where it is | Example | Works? | Useful? + why |
|---|---|---|---|---|---|
| section title | HTML | `ds:3[0][1][k][21][1][0]` | "Learn a language" | 2/2 categories | Maybe: themes inside a category |
| apps per section | HTML | `ds:3[0][1][k][21][0]` | EDUCATION: 5 sections, 54 distinct apps; GAME_STRATEGY: 6, 65 | 2/2 | **Yes**: the starting list of app ids, with the same fields as "Similar apps" |
| "see more" link | HTML | `ds:3[0][1][k][21][1][2][4][2]` → `/store/apps/collection/cluster?gsr=…` | 29 apps vs 20 on the category page | tested on 1 | Yes: more apps per section; robots.txt allows it |

## What we cannot get, or should not

- **Downloads by country, revenue, active users:** not on the page.
- **App size:** no longer on the web page.
- **Top charts page:** the web store has none. The rank only appears on each app's page (`chart_rank`), and only for apps in a chart.
- **Reviews beyond the 20 on the page:** the page loads them from `/_/PlayStoreUi/data/batchexecute`, and **robots.txt disallows `/_`**. Selenium scrolling the reviews dialog triggers that same request, so the 20 reviews in the HTML are the allowed option. **To decide on Sunday.**
- **Data safety details page** (`/store/apps/datasafety`): disallowed. The summary on the app page is enough.
- **Search** (`/store/search`): disallowed, as the team rules say.

## Notes

- **"Similar apps" changes between visits:** loading Duolingo twice gave the same apps in a different order. We should save the date of each crawl.
- **`installs_exact` vs the label:** the exact count (996,539,732) is much better than the bucket (500,000,000+) for a regression.
- **What depends on the country (`gl`):** Wikipedia with `gl=es`, `us` and `in` gave the same installs (73,667,580) and almost the same rating count (694,601 vs 694,605), but a different score (4.45 / 4.37 / 4.38) and chart rank (#2 in Spain, none in the US, #3 in India). Prices come in EUR because of `gl=es`. **We should fix `gl=es` for everything.**
- **Rules followed:** robots.txt checked before each request (`urllib.robotparser`), 3 s between requests, no usernames kept, no data committed.
