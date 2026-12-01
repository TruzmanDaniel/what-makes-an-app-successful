# Dashboard charts: every chart we have

**For Rohan.** César's template (`04_dashboard`: Overview · Drivers · Market · Simulator) is done. The job is to go
through **every chart below**, decide which ones go into the dashboard, and make those Streamlit-ready so César can
swap them for the synthetic ones in `core/demo.py`. **You decide**: fill in the last column (✅ in · ❌ out · page ·
static or with which filter).

**How the dashboard reads a chart** (see `04_dashboard/README.md`):
- **Static** → a plotly figure saved as `.json` in the analysis' `output/` folder (`data.load_figure(source, file)`).
- **Interactive** (a filter changes it) → the aggregated `.csv` + a chart function in the analysis' `functions_*.py`
  (`data.load_csv(...)` + `data.import_from(...)`).
- A PNG or a chart that only lives inside a notebook has to be turned into one of those first.

**Format column:** `json` = plotly figure saved, ready to load · `html` = interactive file, but not loadable as is ·
`png` = static image · `notebook only` = drawn in the notebook, not saved anywhere.

**Review note** = what we found when we checked the analyses (numbers re-checked in the notebooks' outputs). It is
context, not a decision.


## Rohan's selection: 17 charts

| Page | Charts (template slot ← chart #) | Status |
|---|---|---|
| **Overview** | reach vs quality ← #73 · concentration ← #1 · winners vs typical ← #6 · truly successful by genre ← 2.2 §9.5 label (new chart, see below) | #73 ready · the rest in staging |
| **Drivers** | what predicts (Reach / Quality / Truly successful lens) ← #7 / #8 / §9.5 · updates ← #17 · neglect ← #22 · "store-page text" placeholder ← #21 · what hurts the rating ← #15 | all in staging |
| **Market** | opportunity map ← #31 · earn vs download ← #61 · iOS or Android first ← #63 · network ← #78 · "genre ranking" placeholder ← #29 | #61, #78 ready · #31, #63, #29 in staging |
| **Simulator** | better on iOS or Android ← look-up on #66–67 · two ways to earn with your app ← #45 · chance-of-success gauge | look-up in staging · #45 for Dani to wire (his 2.9.1 module) · **gauge pending the team's decision** |

- **"In staging":** a Streamlit-ready version built in `04_dashboard_staging/`, which reads the analyses' outputs and never edits a notebook or `04_dashboard/`. **Its README has the exact swap for every slot**, validated on a copy of the dashboard (150 filter combinations, 0 errors).
- **The Overview slot "Truly successful by genre" (source 2.2 §9.5) is a new chart** that wasn't in this catalogue: the weighted share of truly successful apps by genre (10.8 % App Store, 9.7 % Play overall, ≥ 10 ratings). #29 (2.8's chance of success) moves to the Market page, where its filters already exist.
- **Before swapping:** one line in `core/data.py` is needed for every saved Plotly JSON (`skip_invalid=True`). See the staging README.
- **Mentioned instead of charted:** #11 (same drivers in both stores, ρ 0.98), #13 (Play rates the same app ~0.2★ lower in every genre), #69 ("Android" partly means "outside the US").

---

## 2.2 · Success drivers (Sergio) · `02_exploratory_analysis/2.2_success_drivers.ipynb`

No `output/` folder: all its charts are **notebook only** (matplotlib; `core/paths.py` already points to a future
`02_exploratory_analysis/output/`).

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 1 | Distribution of ratings / installs: success is extremely concentrated | cell 8 (§7.2) | notebook only | Top 1 % = 95 % of US ratings (Apple), 86 % of installs (Play). Strong "hit-driven market" message | ✅ **Overview** · "Ratings are concentrated" · filter: store · Lorenz curve, built in `04_dashboard_staging/` |
| 2 | Ratings grow with installs (Play) | cell 10 (§7.3) | notebook only | ρ 0.93: ratings are a valid reach proxy. Method, not a finding | ❌ method (ρ 0.93 can go in a caption) |
| 3 | One-at-a-time association with reach | cell 20 (§8.2) | notebook only | Superseded by §9 (e.g. "ads = 8× installs" disappears with controls) | ❌ superseded by #7 (effects vanish with controls) |
| 4 | Shape of the main associations (deciles) | cell 24 (§8.4) | notebook only | Only age shows a clear pattern | ❌ only age shows a pattern; #17 carries the updates message |
| 5 | Mean reach by genre | cell 26 (§8.5) | notebook only | | ❌ #29 covers genres, with CIs |
| 6 | Winners vs catalogue | cell 30 (§8.7) | notebook only | Games 2–3× over-represented among winners; Business, Lifestyle, Utilities ≈ 0.45× | ✅ **Overview** · "Winners vs the typical app" · filter: store · genre mix of winners vs catalogue (dumbbell), built in `04_dashboard_staging/` |
| 7 | Reach models: linear effects + permutation importance | cell 35 (§9.1), 2 panels | notebook only | Age dominates; the "reach per year" version (§9.2, age removed) is only a table | ✅ **Drivers** · "What predicts…", *Reach* lens · filters: store, lens · the §9.2 version **without app age** (age is not actionable), built in `04_dashboard_staging/`. The *Truly successful* lens (§9.5 label, AUC 0.83 / 0.79) is built too |
| 8 | Rating models: linear effects | cell 39 (§9.3) | notebook only | Explains almost nothing (R² 0.08 Apple, ≈ 0 Play) | ✅ **Drivers** · same chart, *Quality* lens · filter: store · permutation importance; the Play model is worse than the average (R² < 0), so it's hidden with a note, built in `04_dashboard_staging/` |
| 9 | "Truly successful": odds ratios | cell 44 (§9.5) | notebook only | Same label as 3.1 (same code) | ❌ same label as #73 |
| 10 | Same app, reach percentile in both stores | cell 51 (§10.1) | notebook only | Hard to read | ❌ hard to read |
| 11 | Permutation importance, same apps, both stores | cell 53 (§10.2) | notebook only | Rankings agree ρ 0.98 | ❌ mention in the Drivers caption: rankings agree across stores (ρ 0.98) |
| 12 | Genre: reach percentile, Play minus Apple | cell 57 (§10.4) | notebook only | Small differences | ❌ small differences |
| 13 | Rating gap Play − Apple by genre | cell 59 (§10.5) | notebook only | Median −0.17★, negative in every genre | ❌ mention in the #22 caption: Play rates the same app ~0.2★ lower, in every genre |

## 2.3 · Reviews and quality (Rohan) · `02_extended_analysis/2.3_reviews_quality.ipynb`

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 14 | Mean stars by review topic | `02_extended_analysis/output/2.3_topics_stars.png` | png | | ❌ #15 chosen (same topics, sharper message) |
| 15 | Which complaints separate low- from high-rated apps | `output/2.3_topic_gap.png` | png | "Broken after update" −0.36★, "doesn't work"; ads not significant. `2.3_topics.csv` lacks the low/high split | ✅ **Drivers** · "What hurts the rating" · static (Play only) · low- vs high-rated split exported, built in `04_dashboard_staging/` |
| 16 | Reply share vs rating | `output/2.3_reply_share_rating.png` | png | Null result (p = 0.92) | ❌ null result (p = 0.92); one line of text if needed |

## 2.4 · Update cadence (Rohan) · `02_extended_analysis/2.4_update_cadence.ipynb`

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 17 | Cadence by success stratum (3 panels) | `output/2.4_cadence_by_stratum.png` | png | Top stratum updates 12×/year vs 0.5–1.5 | ✅ **Drivers** · "Recently updated apps do better" · static (App Store only) · built in `04_dashboard_staging/` |
| 18 | Rating by update frequency | `output/2.4_rating_by_frequency.png` | png | Flat 4.31–4.34★ from 1 to 12 updates/year; the jump (4.67★) is only in > 12, where the big apps are | ❌ confounded by big apps (flat until > 12 updates/year) |

## 2.5 · Description text (Rohan) · `02_extended_analysis/2.5_description_nlp.ipynb`

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 19 | Text features importance | `output/2.5_text_importance.png` | png | +0.03 R²; top variable is the language of the text | ❌ weak (+0.03 R²); top feature is a market proxy |
| 20 | Tailoring the text per store vs reach | `output/2.5_tailoring_reach.png` | png | No clear association | ❌ no association |

## 2.7 · Platform neglect (Rohan) · `02_platform_neglect/2.7_platform_neglect.ipynb`

Figures built by `02_platform_neglect/charts.py`; data in `output/*.json` / `*.csv`.

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 21 | Gap by maintenance group | `output/preview/gap_by_group.html` (cell 7) | html + data json | Android neglected > 6 m: −0.19★ (CI −0.32 to −0.07) | ✅ **Drivers** · the "store-page text" placeholder (2.5 is out) · filters: genre, threshold · gap with 95 % CI, built in `04_dashboard_staging/` |
| 22 | Slopegraph iOS vs Android rating, all genres | `output/preview/slopegraph.html` (cell 7) | html + data json | The neglected store's rating is the one that falls | ✅ **Drivers** · "Neglecting a store costs rating" · filters: genre, threshold · restyled, built in `04_dashboard_staging/` |
| 23 | Slopegraph, Games | `output/preview/slopegraph_games.html` (cell 8) | html | Same direction, not significant (25 apps) | ❌ n.s. (25 apps); reachable through #22's genre filter |
| 24 | Gap across the update lag | `output/preview/lag_curve.html` (cell 13) | html + `lag_curve.json` | Only the > 1 year bin is clear (−0.22) | ❌ supporting; only the > 1 year bin is clear |
| 25 | By genre | cell 20, data `output/genre_counts.json` | notebook + data json | | ❌ reachable through #22's genre filter |

## 2.8 · Genre map (César) · `02_extended_analysis/2.8_map_by_genres.ipynb`

Data: `output/2.8_genre_map.csv`, `2.8_genre_launches.csv`, `2.8_genre_propensity.csv`.

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 26 | Correction factor by genre (users vs popularity lens) | cell 6 | notebook only | Technical | ❌ technical |
| 27 | Supply and abandonment | cell 10 | notebook only | | ❌ not selected |
| 28 | Open vs total demand per active app | cell 12 | notebook only | Shows a few giants make some genres look open | ❌ narrower than #31 |
| 29 | Chance of success by genre | cell 16 | notebook only (data in `2.8_genre_map.csv`) | Games 12.8 % (CI 10.5–15.5) vs ≤ 5 % elsewhere | ✅ **Market** · the "genre ranking" placeholder · filters: genre (highlight) + the page's 2.8 lens / cohort / threshold · chance of success with 95 % CI, built in `04_dashboard_staging/` |
| 30 | Quality bar and concentration | cell 18 | notebook only | Quality bar only varies 4.35–4.84★ | ❌ small variation (4.35–4.84★) |
| 31 | Genre opportunity map | `output/2.8_opportunity_map.html` / `.png` (cell 20) | html + png | Dense (5 encodings); Navigation 2nd and Book 3rd on ~65 apps; Medical "blue ocean" with 99 % concentration | ✅ **Market** · "Genre opportunity map" · filters: genre (highlight) + the page's 2.8 lens / cohort / threshold · simplified (quality bar, concentration and CI in the hover; < 100 launches hollow), built in `04_dashboard_staging/` |
| 32 | Launches vs successes per year | no chart, only `output/2.8_genre_launches.csv` | data only | Launches 71k → 217k, successes ~5–7k a year | ❌ good presentation stat (launches 71k → 217k, successes ~5–7k a year) |

## 2.9 · Revenue drivers (Dani) · `02_extended_analysis/2.9_revenue_drivers/`

Notebook `2.9_revenue_drivers.ipynb`, all charts saved as plotly json in `2.9_revenue_drivers/output/`.

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 33 | Overlap of grossing and free charts by genre | `output/2.9_overlap_by_genre.json` | json | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 34 | How each group makes money | `output/2.9_model_by_group.json` | json | IAP 95 % (only earn) vs 21 % (only download) | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 35 | Ads by genre, A vs C | `output/2.9_ads_by_genre.json` | json | Games: 40 % of earners vs 80 % of downloaded have ads | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 36 | In-app purchases by genre, A vs C | `output/2.9_iap_by_genre.json` | json | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 37 | Price ladder of in-app purchases | `output/2.9_iap_prices.json` | json | Top purchase $110 vs $87 | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 38 | Grossing rank vs ratings | `output/2.9_rank_vs_ratings.json` | json | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 39 | What separates the groups inside each genre | `output/2.9_profile_gaps.json` | json | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 40 | Are earning apps recommended as much? | `output/2.9_network_gaps.json` | json | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 41 | Who recommends whom (mixing) | `output/2.9_mixing.json` | json | Row A rests on 46 pages | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 42 | Recommendation network | `output/2.9_chart_network.json` | json | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 43 | Developers with several earning apps | `output/2.9_top_developers.json` | json | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 44 | Money by genre (bubble map) | `output/2.9_genre_money_map.json` | json | Overlaps the 2.8 map | ❌ overlaps the 2.8 map (#31) |

**2.9.1 dashboard** (`2.9.1_dashboard/functions_dashboard.py`, interactive functions, already Streamlit-ready):

| # | Chart | Function | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 45 | ★ Two ways to earn, with the user's app | `fig_two_ways`, `block_main` | function | Main chart of 2.9 | ✅ **Simulator** · two ways to earn, with the user's app · function (form inputs) · as is |
| 46 | Grossing ladder of a genre (ratings per rank band) | `fig_ladder` | function | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 47 | Money map of all genres | `fig_genre_map` | function | Same as #44 | ❌ same as #44 |
| 48 | How the app charges vs its genre | `fig_models` | function | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 49 | Purchase prices vs the earners | `block_prices` | function | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 50 | Store page vs the earners | `fig_listing` | function | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |
| 51 | Investor tables (rivals, app factories) | `inv_peers`, `inv_factories` | function (tables) | | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |

**2.9.2 model** (`2.9.2_ml_model/output/`, json):

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 52 | Model accuracy (AUC) by feature set | `2.9.2_auc.json` | json | 0.90 with charging, 0.75 page only, 0.41 genre only | ❌ method |
| 53 | AUC by genre | `2.9.2_auc_by_genre.json` | json | | ❌ method |
| 54–56 | Permutation importance (3 models) | `2.9.2_importance_{dev_money, dev_no_money, investor}.json` | json | Technical | ❌ technical (model detail) |
| 57–59 | Effects in odds (3 models) | `2.9.2_effects_{dev_money, dev_no_money, investor}.json` | json | Technical; #61 is the client version | ❌ technical; #61 is the client version |
| 60 | Two ways to earn, Finance only | `2.9.2_two_ways_finance.json` | json | | ❌ #61 covers all genres |

**2.9.4 final** (`2.9.4_final/output/`, json):

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 61 | ★ Two ways to earn, all genres | `2.9.4_two_ways.json` | json | Earners 7× fewer ratings, 81 % vs 11 % | ✅ **Market** · "Earning vs being downloaded" · static json · as is |
| 62 | What moves an app up or down | `2.9.4_what_pushes.json` | json | IAP ×175, ads ×0.43 | ❌ 2.9 detail, not selected (the ★ charts #61 / #45 carry the message) |

## 2.10 · iOS vs Android (Sergio) · `02_extended_analysis/2.10_ios_vs_android.ipynb`

Functions in `02_extended_analysis/functions_store_fit.py`.

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 63 | Gap by genre (stronger on iOS or Android) | `output/2.10_genre.json` (cell 5) | json | With random apps only, 5 genres hold up: Health & Fitness, Food & Drink, Finance, Shopping (iOS), Games (Android) | ✅ **Market** · "iOS or Android first?" · filter: genre (highlight) · robust genres marked (all-apps CI excludes 0, random-only median same sign and ≥ 2 points): the 5 in the note **plus Sports** (−3.3), built in `04_dashboard_staging/` |
| 64 | Second chart of section 3 | cell 5 | notebook only | | ❌ not selected (#63 carries the genre message) |
| 65 | Gap by characteristic | `output/2.10_characteristics.json` (cell 7) | json | | ❌ not selected (#63 carries the genre message) |
| 66–67 | Genre × in-app purchases / × promo video heatmaps | `output/2.10_iap_heatmap.json`, `2.10_video_heatmap.json` (cell 9) | json | | ✅ data only: feeds the Simulator's "Better on iOS or Android?" (look-up of the user's genre × in-app purchases / video), built in `04_dashboard_staging/` |
| 68 | Every app on the map (iOS vs Android percentile) | cell 11 | notebook only | | ❌ not selected (#63 carries the genre message) |
| 69 | Global vs US ratings | `output/2.10_international.json` (cell 15) | json | "Android" partly means "outside the US" | ❌ mention in the #63 caption: "Android" partly means "outside the US" |
| 70 | Where is your app? | cell 20, `where_is_your_app` | function | | ❌ needs app-level data the dashboard can't read; replaced by the look-up built on #66–67 |
| 71–72 | Store-fit model | cell 23 | notebook only | AUC 0.63, genre carries most of it | ❌ needs app-level data; AUC 0.63, genre carries most. Revisit with the gauge decision |

## 3.1 · Graph analysis (Dani) · `03_graph_analysis/3.1_graph_analysis.ipynb`

Plotly figures saved twice: `output/web/*.json` (loadable) and `output/interactive/*.html`.

| # | Chart | Where | Format | Review note | Rohan: decision |
|---|---|---|---|---|---|
| 73 | Reach × quality quadrants | `output/web/Q_quadrants.json` | json | ~1 in 10 apps both widely used and well rated; 33 % popular but poorly rated | ✅ **Overview** · "Reach vs quality" · static json (`web/Q_quadrants.json`) · as is |
| 74 | Reliable rating: worked example / penalty vs ratings | `assets/quality_example.png`, `quality_penalty.png` | png | How success is measured (method) | ❌ method |
| 75 | G1 success by community (bars) | `output/web/G1_bars.json` | json | | ❌ graph detail, not selected (#73 and #78 carry the message) |
| 76 | G1 community map | `output/web/G1_map.json` | json | | ❌ graph detail, not selected (#73 and #78 carry the message) |
| 77 | G1 Apple vs Play success | `output/G1_apple_vs_play_success.png` | png | | ❌ graph detail, not selected (#73 and #78 carry the message) |
| 78 | G3 recommended apps vs installs | `output/web/G3_recommended.json` | json | Stores push popularity (homophily 0.58) more than quality (0.12) | ✅ **Market** · "Recommendation network" slot · static json (`web/G3_recommended.json`) · as is: stores push popularity, not quality |
| 79 | G3 network core | `output/web/G3_core.json` | json | | ❌ graph detail, not selected (#73 and #78 carry the message) |
| 80 | G3 community map | `output/web/G3_map.json` | json | | ❌ graph detail, not selected (#73 and #78 carry the message) |
| 81 | G3 top-15 PageRank | `output/web/G3_top15.json` | json | | ❌ graph detail, not selected (#73 and #78 carry the message) |
| 82 | G4 ego networks | `output/web/G4_egos.json` | json | 295 random apps | ❌ graph detail, not selected (#73 and #78 carry the message) |
| 83 | G4 homophily | `output/web/G4_homophily.json` | json | | ❌ graph detail, not selected (#73 and #78 carry the message) |
| 84 | G5 Apple vs Play recommendations | `output/web/G5_compare.json` | json | Lists overlap 5.5 % | ❌ graph detail, not selected (#73 and #78 carry the message) |
| 85 | G6 what goes with being recommended (odds) | `output/web/G6_odds.json` | json | No AUC computed | ❌ graph detail, not selected (#73 and #78 carry the message) |
| 86 | Old PNGs: `G1_cross_knn_communities`, `G3_pagerank_vs_installs`, `G3_play_central_apps`, `G3_play_network_communities`, `G4_apple_ego_networks`, `G5_apple_vs_play` | `output/*.png` | png | Older static versions of the above | ❌ old versions |
| 87 | Old interactive files: `G1_communities_interactive`, `G3_central_apps_interactive`, `G3_communities_interactive`, `G4_ego_networks_interactive` | `output/*.html` | html | No notebook writes them anymore | ❌ old versions |

## Process figures (for the presentation, listed for completeness)

| # | Figure | Where |
|---|---|---|
| 88 | App Store: key numbers, how the sample was built, sources, strata, scraped pages | `01_data_collection/assets/appstore/{kpis, flow, sources, strata, pages}.svg` |
| 89 | Google Play: key numbers, collection flow, matching methods | `01_data_collection/assets/googleplay/{kpis, flow, methods}.svg` |
| 90 | From the database to the analysis tables | `02_exploratory_analysis/assets/tables.svg` |

## The synthetic charts in the template (to be replaced)

`04_dashboard/core/demo.py`: `concentration_curve`, `reach_quality_quadrants`, `success_by_genre`, `winners_vs_typical`
(Overview) · `importance_bars`, `binned_means`, `neglect_bars`, `topic_bars` (Drivers) · `opportunity_scatter`,
`earn_vs_download`, `store_gap_bars`, `network_placeholder` (Market) · `gauge`, `store_fit_indicator` (Simulator).
