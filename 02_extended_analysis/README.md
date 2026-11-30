# Phase 2 · Extended analysis

Deeper looks at success, using data that 2.2 did not use: Play reviews, Apple version history, description texts and (2.9) the top-grossing charts. They run on the clean tables of [2.1](../02_exploratory_analysis/), reuse its helpers (`functions_data`, `functions_analysis`) and follow 2.2's rules:
- weighted `catalogue` frame;
- rating only with ≥ 10 ratings;
- no outcome used as a predictor;
- **associations, not effects**.

| Notebook | Question | Data |
|---|---|---|
| [`2.3_reviews_quality.ipynb`](2.3_reviews_quality.ipynb) | What do users complain about, and does it explain the rating? Does replying to reviews help? | `gp_reviews` (161k reviews, Play only) |
| [`2.4_update_cadence.ipynb`](2.4_update_cadence.ipynb) | Is it how often, how regularly or what an update says that goes with success? | `version_history` (28k versions, 2,059 App Store apps) |
| [`2.5_description_nlp.ipynb`](2.5_description_nlp.ipynb) | Does what the description says matter beyond its length? Do apps tailor their text per store? | `apps_text`, `gp_apps_text` |
| [`2.6_developers_portfolio.ipynb`](2.6_developers_portfolio.ipynb) | *Planned.* Does the developer (experience, previous hit, focus, number of apps) go with the app's success? | full portfolio by `artistId` (App Store lookup, ~2,700 developers) |
| [`2.8_map_by_genres.ipynb`](2.8_map_by_genres.ipynb) | Where should a new app compete? Genre opportunity map: supply, demand, chance of success for recent launches, quality bar, concentration | Apple catalogue (weighted) + Play installs for the rating propensity |
| [`2.9_revenue_drivers.ipynb`](2.9_revenue_drivers/2.9_revenue_drivers.ipynb) | What separates the apps that **earn** from the ones that only get **downloaded**, and how do they make the money? | `chart_ranks` (US top-grossing 1,200 + top-free 1,199, 12 genres), Play listing of the same apps, `similar_apps` (21.5k links) |
| [`2.9.1_dashboard/`](2.9_revenue_drivers/2.9.1_dashboard/README.md) | Dashboard of 2.9 (Streamlit-ready + HTML preview). **Developer** tab: does my app look like the apps that earn in my genre? **Investor** tab: what does the data of an app I want to buy say? | the 2.9 chart apps (`dashboard_apps.csv`) |
| [`2.9.2_ml_model/`](2.9_revenue_drivers/2.9.2_ml_model/README.md) | Model A vs C (logistic regression + gradient boosting, CV grouped by developer). Developer model (page + how it charges, AUC 0.90; page only 0.75) and investor model (+ ratings, age, upkeep, AUC 0.93); what weighs, in which direction, by genre; exported for the dashboard score. | A + C chart apps (1,593) |
| [`2.9.4_final/`](2.9_revenue_drivers/2.9.4_final/README.md) | **Final version of 2.9: one analysis, one main chart.** Two ways to earn: audience vs how much an app looks like the earners (A 81 %, B 77 %, C 11 %); what moves it (in-app purchases ×175, ads ×0.43); use it on any app. Notebook + Streamlit page + HTML preview + `final_results.json` | 2.9.2 outputs |
| [`2.10_ios_vs_android.ipynb`](2.10_ios_vs_android.ipynb) | iOS or Android first? In which genres and with which characteristics do apps do better on each store? Where does *your* app fall, and which store does it fit better (model)? | `cross_store_apps` (7,065 apps with ≥ 10 ratings in both stores) |
| [`functions_extended.py`](functions_extended.py) | Feature builders: review aggregation, topic naming, release-note classifier, cadence rates, description features, cross-store text similarity | |
| [`functions_store_fit.py`](functions_store_fit.py) | 2.10 for the dashboard: gap table, plotly charts, `where_is_your_app(profile, d)`, `fit_store_model` / `predict_store_fit` (input: the app's characteristics) | |
| [`2.9_revenue_results_en.html`](2.9_revenue_drivers/2.9_revenue_results_en.html) · [`_es`](2.9_revenue_drivers/2.9_revenue_results_es.html) | 2.9 results page (English / Spanish), self-contained, opens in any browser | |
| [`functions_revenue.py`](2.9_revenue_drivers/functions_revenue.py) | 2.9 helpers: revenue groups, monetisation model, within-genre gaps, network measures and mixing test, money by genre, plotly export | |

## Results

| | Finding |
|---|---|
| **Quality is reliability** (2.3) | Review topics explain the Play rating **2.5× better than listing variables** (R² 0.40 vs 0.16, same apps). What separates low- from high-rated apps is **"Broken after update / won't open"** (−0.36★ per SD) and **"Doesn't work"** (−0.21★). Paywalls matter a little (−0.10★); **ads do not**. |
| **Replying to reviews ≠ better rating** (2.3) | Developers reply to 34 % of reviews, mostly negative ones (57 % vs 42 % of positive), with a median delay of 2 days. Replies go with **bigger apps** (6× the installs), but have **no association with rating** after controls (p = 0.92). |
| **The top updates monthly** (2.4) | Median updates per year: 0.5–1.5 in strata E0–E2, **12 in E5**. Frequency goes with **rating** (+0.14★ per SD, p = 0.016). Regularity and boilerplate notes ("bug fixes and performance improvements") show no association. Cadence adds nothing to reach beyond 2.2's variables. |
| **Text adds a little, on Apple only** (2.5) | App Store reach R² 0.394 → 0.422 from writing signals: simpler words, contact details, subscription transparency, repeating the title's keywords. On Play: 0.523 → 0.530. ⚠️ The language of the text (`non_ascii_share`) looks like a driver of *US* reach but is a **market effect**, so it is reported separately. |
| **Games is the only clear outlier** (2.8) | **12.8 %** of the games launched in 2022–25 reach the top 5 % of the store (next: Photo & Video, 5.0 %), but Games is also the most crowded and most abandoned genre. Food & Drink (0.2 %) and Business (0.8 %) are the hardest. Dashboard tables in `output/2.8_*.csv`. |
| **Most apps copy their description** (2.5) | 58 % of the apps on both stores use the same text; tailoring shows **no association with reach**. |
| **iOS or Android depends on the genre** (2.10) | Gap = the app's percentile by ratings on Android − on iOS, same apps. **iOS:** Health & Fitness (−10 points), Medical, Food & Drink, Shopping, Finance, Business, Sports. **Android:** Games (+4). A promo video leans to Android in most genres; IAP only looks Android-leaning because games have it. The propensity correction changes nothing (same factor in both stores). ⚠️ "Android" partly means "outside the US" (Play ratings are global): ρ 0.42 with the share of Spanish Apple ratings. The model is a hint: **AUC 0.63**, driven by genre. |

**Together.** Reach follows the listing (2.2). **Quality follows whether the app works**: reliability complaints, frequent updates. The store page cannot show that, which is why 2.2 could not predict rating.

Headline numbers of every notebook are in [`output/results.json`](output/results.json); figures are in [`output/`](output/).

## 2.9 · What makes an app earn money

**Commercial success** = being in the **US top-grossing top 100 of your genre** (Apple, 2026-11-22, 12 genres). It counts only money **paid through the App Store** (in-app purchases, subscriptions, price): Walmart's sales or PayPal's fees never reach the chart. It is a rank, not dollars, and one day.

**Groups**, always compared inside the same genre:

| Group | What it is | Apps |
|---|---|---|
| **A · Only earn** | top-grossing, not top-free | 797 |
| **B · Earn and download** | in both charts | 403 |
| **C · Only download** | top-free, not top-grossing | 796 |
| **D · Catalogue** | weighted random sample of the same genres (the typical app) | 16,422 |

**How the groups and the overlap are computed** (`fr.revenue_groups`):
1. From `chart_ranks` (Apple, 2026-11-22) keep the **US** legacy charts: `legacy_top_grossing` (100 apps × 12 genres = 1,200 rows) and `legacy_top_free` (1,199 rows: Productivity has 99).
2. **Outer join on `trackId`** (Apple's unique app id, not the name), so every app in at least one chart is kept, with `rank_grossing` and `rank_free` (empty when the app is not in that chart).
3. **Group:** in grossing only → A; in both → B; in free only → C.
4. **Overlap per genre** = B / (A + B) = B / 100: of the 100 top-grossing apps, the share that is also top-free. Example: Shopping, B = 3 → 3 %.

Checks: the chart genre equals the app's primary genre for 100 % of the apps, so each app is compared inside one genre. As a result, in every genre **A = C = 100 − B** (Productivity: C = 49, because of the missing free app).

**Reading the overlap.** More overlap = in that genre the most downloaded apps also earn inside the app (freemium and subscriptions through the store), so earning means competing on size and the entry bar is higher (Photo & Video: 54 % overlap, ≈ 36,790 ratings at grossing ranks 76–100). Low overlap = two separate markets: the big apps earn outside the store and small apps that charge fill the grossing chart (Shopping: 3 %, ≈ 74 ratings). Games is the exception (36 % but the highest bar, ≈ 62,187). The overlap reflects the genre's business model, not app quality, and it compares only the two top 100s.

**How we measure money (and what we cannot).** We do **not** measure revenue in dollars: neither store publishes it.

| Data | Source | Apps | What it says |
|---|---|---|---|
| Top-grossing rank | Apple legacy RSS feed | 1,200 | The only measure of money **actually paid**: rank 1 earns more than rank 50; not how many dollars. |
| Has in-app purchases | Play listing of the same app | ~70 % of chart apps | Whether the app **can** charge inside; not whether anyone buys. |
| In-app price range | Play listing | apps with in-app purchases | Cheapest and most expensive item: the price list, not what is paid. |
| Named in-app purchases | App Store page | scraped pages only | What is sold and whether it is a subscription. |

| | Finding |
|---|---|
| **Charging in the app is almost a requirement** (§5) | 94–96 % of A and B have in-app purchases on Play, against 21 % of C and 24 % of the catalogue (χ² = 640). Paid downloads are ≈ 1 %. Two thirds of C have neither in-app purchases nor ads: they earn outside the store or not at all. |
| **Ads separate only in Games** (§5) | Overall 25 % (A) vs 24 % (C), but 80 % of the downloaded games show ads against 40 % of the earning ones: games that earn sell items. |
| **Earning apps sell a higher price ladder** (§5) | Median most expensive purchase $110 (A) and $130 (B) vs $87 (C); A starts at $2.99 vs $0.99–1.99. |
| **You do not need to be the biggest to earn** (§6) | A has clearly fewer ratings than C in the same genre (d = −0.65). Inside the grossing chart, bigger still earns more (rank vs ratings ρ −0.56), so earning and reach are related, but charging is what opens the door. |
| **Two ways to earn** (§6) | **B, the leaders:** more ratings, bigger, older, better rated (d = 0.41) than C. **A, the specialists:** smaller apps with longer, keyword-rich titles and descriptions (d ≈ 0.5), same rating as C. |
| **The store recommends earning apps beyond their size** (§7) | A is recommended as often as C (in-degree d = 0.00) despite far fewer ratings. |
| **Two neighbourhoods: paying and free** (§7) | Inside each genre, pages of B recommend A 2.9× and B 3.8× more than chance; pages of C recommend A only 0.18× (labels shuffled within genre, p = 0.001). |
| **Portfolio developers** (§7) | 19 % of A and 32 % of B come from a developer with another top-grossing app, against 8 % of C: big brands and "app factories" (Mosaic, MWM, Deep Flow, Municorn, Next Vision). |
| **Money by genre** (§8) | Games is the hardest (188k apps, 69 % charge, ≈ 62k ratings to enter, top 5 developers hold 21 %). Shopping and Travel have the lowest entry bar (74 and 128 ratings) because their big apps earn outside the store. Finance and Business: few apps charge, entry at 5–7k ratings. Table in `2.9_revenue_drivers/output/2.9_genre_money.csv` for the opportunity map. |

**Results pages.** [`2.9_revenue_results_en.html`](2.9_revenue_drivers/2.9_revenue_results_en.html) and [`2.9_revenue_results_es.html`](2.9_revenue_drivers/2.9_revenue_results_es.html) (Spanish) show every chart with a "how to read it" guide and plain-language takeaways. Typical app (median): A has 11,784 US ratings vs 86,166 for C and 163,212 for B; title 27 vs 23 characters; description 2,468 vs 1,835 characters; rating ≈ 4.7 in all three groups.

**For the dashboard.** Every chart is saved as plotly JSON (`2.9_revenue_drivers/output/2.9_*.json`, load with `plotly.io.read_json`) next to the table behind it (`2.9_revenue_drivers/output/2.9_*.csv`). The dashboard itself is in [`2.9_revenue_drivers/2.9.1_dashboard/`](2.9_revenue_drivers/2.9.1_dashboard/README.md) (developer and investor tabs). The A vs C classifier is in [`2.9_revenue_drivers/2.9.2_ml_model/`](2.9_revenue_drivers/2.9.2_ml_model/README.md).

## Caveats

- **Reviews:** Play's ~20 "most relevant" per app, not a random sample. Review stars feed the average rating, so the topics *describe* a low rating rather than cause it. The App Store has only 703 reviews, so 2.3 is Play-only.
- **Release-note classifier:** keyword rules, **82 % accurate** on a held-out, hand-checked sample. Non-English notes are left out.
- **Version history:** Apple lists at most 25 versions, so cadence is measured as a rate over each app's observed window. The rating model in 2.4 uses all 800 rated page apps, unweighted, chart winners included, so it does not describe the catalogue.
- **Description texts:** stored without emojis (App Store) and without line breaks (Play), so emojis are Play-only and lists App Store-only.
- **Grossing chart (2.9):** US and App Store only, one day, ranks not revenue. A rank in Shopping can mean much less money than the same rank in Games.
- **Monetisation (2.9)** is read from the **Play listing** of the same app (found for ~70 % of chart apps); the iOS version may differ. Subscriptions are only visible on scraped App Store pages (44 A, 143 B, 18 C apps), so they stay descriptive.
- **Network (2.9):** only the recommendations of the 2,210 scraped pages, with chart apps over-represented; `indeg_random` keeps only random pages. A recommendation can be a consequence of success as well as a cause.

## Running it

From the repo root, with the analysis environment (`.venv`: pandas, scikit-learn, statsmodels, shap, matplotlib, nbconvert) and the clean tables of 2.1 in `data/`:

```bash
.venv/bin/python -m pytest 02_extended_analysis/tests        # feature functions
cd 02_extended_analysis && ../.venv/bin/jupyter nbconvert --to notebook --execute --inplace \
    --ExecutePreprocessor.kernel_name=python3 2.3_reviews_quality.ipynb   # ~1 min; 2.4 ~30 s; 2.5 ~2 min
```

Seeds are fixed, so a rerun gives the same `results.json`. In 2.3, `SHOW_EXAMPLES = True` prints sample reviews per topic. It is off so that no review text is saved in git.
