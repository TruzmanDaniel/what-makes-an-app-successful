# Phase 2 · Extended analysis

Three deeper looks at success, using data that 2.2 did not use: Play reviews, Apple version history and description texts. They run on the clean tables of [2.1](../02_exploratory_analysis/), reuse its helpers (`functions_data`, `functions_analysis`) and follow 2.2's rules:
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
| [`2.10_ios_vs_android.ipynb`](2.10_ios_vs_android.ipynb) | iOS or Android first? In which genres and with which characteristics do apps do better on each store? Where does *your* app fall, and which store does it fit better (model)? | `cross_store_apps` (7,065 apps with ≥ 10 ratings in both stores) |
| [`functions_extended.py`](functions_extended.py) | Feature builders: review aggregation, topic naming, release-note classifier, cadence rates, description features, cross-store text similarity | |
| [`functions_store_fit.py`](functions_store_fit.py) | 2.10 for the dashboard: gap table, plotly charts, `where_is_your_app(profile, d)`, `fit_store_model` / `predict_store_fit` (input: the app's characteristics) | |

## Results

| | Finding |
|---|---|
| **Quality is reliability** (2.3) | Review topics explain the Play rating **2.5× better than listing variables** (R² 0.40 vs 0.16, same apps). What separates low- from high-rated apps is **"Broken after update / won't open"** (−0.36★ per SD) and **"Doesn't work"** (−0.21★). Paywalls matter a little (−0.10★); **ads do not**. |
| **Replying to reviews ≠ better rating** (2.3) | Developers reply to 34 % of reviews, mostly negative ones (57 % vs 42 % of positive), with a median delay of 2 days. Replies go with **bigger apps** (6× the installs), but have **no association with rating** after controls (p = 0.92). |
| **The top updates monthly** (2.4) | Median updates per year: 0.5–1.5 in strata E0–E2, **12 in E5**. Frequency goes with **rating** (+0.14★ per SD, p = 0.016). Regularity and boilerplate notes ("bug fixes and performance improvements") show no association. Cadence adds nothing to reach beyond 2.2's variables. |
| **Text adds a little, on Apple only** (2.5) | App Store reach R² 0.394 → 0.422 from writing signals: simpler words, contact details, subscription transparency, repeating the title's keywords. On Play: 0.523 → 0.530. ⚠️ The language of the text (`non_ascii_share`) looks like a driver of *US* reach but is a **market effect**, so it is reported separately. |
| **Games is the only clear outlier** (2.8) | **17.7 %** of the games launched in 2020–23 reach the top 5 % of the store (next: Photo & Video, 10.1 %), but Games is also the most crowded and most abandoned genre. Business and Food & Drink are the hardest (1.5 %). Dashboard tables in `output/2.8_*.csv`. |
| **Most apps copy their description** (2.5) | 58 % of the apps on both stores use the same text; tailoring shows **no association with reach**. |
| **iOS or Android depends on the genre** (2.10) | Gap = the app's percentile by ratings on Android − on iOS, same apps. **iOS:** Health & Fitness (−10 points), Medical, Food & Drink, Shopping, Finance, Business, Sports. **Android:** Games (+4). A promo video leans to Android in most genres; IAP only looks Android-leaning because games have it. The propensity correction changes nothing (same factor in both stores). ⚠️ "Android" partly means "outside the US" (Play ratings are global): ρ 0.42 with the share of Spanish Apple ratings. The model is a hint: **AUC 0.63**, driven by genre. |

**Together.** Reach follows the listing (2.2). **Quality follows whether the app works**: reliability complaints, frequent updates. The store page cannot show that, which is why 2.2 could not predict rating.

Headline numbers of every notebook are in [`output/results.json`](output/results.json); figures are in [`output/`](output/).

## Caveats

- **Reviews:** Play's ~20 "most relevant" per app, not a random sample. Review stars feed the average rating, so the topics *describe* a low rating rather than cause it. The App Store has only 703 reviews, so 2.3 is Play-only.
- **Release-note classifier:** keyword rules, **82 % accurate** on a held-out, hand-checked sample. Non-English notes are left out.
- **Version history:** Apple lists at most 25 versions, so cadence is measured as a rate over each app's observed window. The rating model in 2.4 uses all 800 rated page apps, unweighted, chart winners included, so it does not describe the catalogue.
- **Description texts:** stored without emojis (App Store) and without line breaks (Play), so emojis are Play-only and lists App Store-only.

## Running it

From the repo root, with the analysis environment (`.venv`: pandas, scikit-learn, statsmodels, shap, matplotlib, nbconvert) and the clean tables of 2.1 in `data/`:

```bash
.venv/bin/python -m pytest 02_extended_analysis/tests        # feature functions
cd 02_extended_analysis && ../.venv/bin/jupyter nbconvert --to notebook --execute --inplace \
    --ExecutePreprocessor.kernel_name=python3 2.3_reviews_quality.ipynb   # ~1 min; 2.4 ~30 s; 2.5 ~2 min
```

Seeds are fixed, so a rerun gives the same `results.json`. In 2.3, `SHOW_EXAMPLES = True` prints sample reviews per topic. It is off so that no review text is saved in git.
