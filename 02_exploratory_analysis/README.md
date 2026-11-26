# Phase 2 · Exploratory analysis

> **Draft.** This README grows with the phase.

**Idea.** Define success, find the variables most associated with it and show it with charts. Reusable functions are in [`functions_data.py`](functions_data.py).

| File | Content |
|---|---|
| [`2.1_preprocessing_store_datasets.ipynb`](2.1_preprocessing_store_datasets.ipynb) | Outcomes vs predictors, preprocessing of each store, harmonised columns, analysis frames, cross-store tables |
| [`functions_data.py`](functions_data.py) | Loading, cleaning, analysis frames and weighted statistics |
| [`2.2_success_drivers.ipynb`](2.2_success_drivers.ipynb) | Sections 7–10 of the 2.1 roadmap: outcomes (what success is), predictors one by one, importance (weighted regression + boosting with permutation and SHAP), the combined "truly successful" label, cross-store comparison and rating gap. See [Success drivers](#success-drivers-22) |
| [`functions_analysis.py`](functions_analysis.py) | Weighted correlations and quantiles, association tables, predictor sets, models and charts used by 2.2 |

<p align="center"><img src="assets/tables.svg" alt="The relational database (App Store 19 tables, Google Play 9 tables, each with its own granularity) goes through the 2.1 notebook (clean, harmonise, join) into flat analysis tables in data/: per store, apple_apps_clean.csv (45,217 apps × 70 columns) and google_apps_clean.csv (16,937 matched apps × 85 columns); joined on trackId, cross_store_apps.csv (16,937 apps × 137, _apple/_google suffixes) and cross_store_long.csv (33,874 rows, one per app × store). Reviews, network, IAP items and version history stay as separate tables" width="100%"></p>

## Database vs analysis tables

- **The relational tables are the database.** They are listed in the [App Store](../01_data_collection/AppStore-DB-Map_en.html) and [Google Play](../01_data_collection/GooglePlay-DB-Map_en.html) DB maps. Each has its own **granularity**: one row per app, per app × country, per review, per developer, per similar-app link…
  - They are the **single source of truth**, kept exactly as collected. A new table can be added without breaking the others.
- **The analysis tables are derived from them.** Models, charts and weights need **one row per app with all its variables**. So only the **one-row-per-app data is joined**: metadata, storefront metrics and page features.
  - Reviews, the recommendation network, IAP items and version history keep their own granularity and stay as **separate tables**, joined on `trackId` when an analysis needs them.

## Tables created in this phase

Saved in `data/` at the repo root (gitignored, like all collected data).

| Table | Size | What it contains / what the preprocessing does |
|---|---|---|
| `apple_apps_clean.csv` | 45,217 apps × 70 columns | Restores types; drops Mac apps and flags pre-orders; marks "no rating" and unreliable values as missing (never 0); nothing imputed; adds predictors from `apps_metadata` and the `on_google_play` flag |
| `google_apps_clean.csv` | 16,937 matched apps × 85 columns | Joins the Play app tables into one row per app; puts the scope in the names (`_us`, `_global`); data-safety and IAP fixes; sample design and weights come from Apple |
| `cross_store_apps.csv` | 16,937 matched apps × 137 columns | One row per app with both stores side by side (`_apple` / `_google`) plus ready-made comparison columns |
| `cross_store_long.csv` | 33,874 rows (app × store) × 34 columns | Only the shared concepts, same names, with a `store` column |

Every rule, with the number of rows affected, is in the notebook (sections 3–4 and 6).  
How the two cross-store tables differ: [Cross-store tables](#cross-store-tables).

### How to load them

```python
import functions_data as fd
apps = fd.load_clean("apple")        # App Store, one row per app
gp_apps = fd.load_clean("google")    # Google Play, matched apps only
frames = fd.play_frames(gp_apps)     # catalogue / page_catalogue / page_strata / winners
cross = fd.load_clean("cross")       # both stores side by side, one row per matched app
long = fd.load_clean("cross_long")   # one row per app × store
```

Use `load_clean` and not `pd.read_csv`, because a CSV loses the types: dates, integers with gaps (`Int64`) and true/false/missing (`boolean`) come back as text or floats. `load_clean` restores them, so every notebook works on exactly the same table.

**`play_frames` (and `analysis_frames` for Apple)** split the table by sample, because each sample answers a different question. It keeps only US apps without pre-orders and returns a dict of four tables, each with its weight:

| Frame | Apps | Weight | Use |
|---|---|---|---|
| `catalogue` | Random sitemap sample | `weight_screen` | Estimates for the whole catalogue |
| `page_catalogue` | Random apps with a scraped page | `weight_screen` | Same, for page-only variables (IAP, histogram…) |
| `page_strata` | 50 pages per rating stratum E0–E5 | `weight_stratified` | Comparing strata |
| `winners` | Charts, search, developer, similar (not random) | none | Successful apps vs the catalogue |

For Play, the frames contain only the matched apps, and the weights come from Apple, so they describe *Apple catalogue apps that are also on Play*, not the whole Play store.

## Harmonised between stores

Two columns have the **same name and scale in both tables** (the original columns are kept), ready for the cross-store table:

- **`genre_common`**: Apple's 26 genres are the common taxonomy. Each Play category is mapped by name (all `GAME_*` → Games), and each mapping was checked against the Apple genre of the same apps.
  - *Open question:* 13 categories agree less than 70 % with Apple (e.g. TOOLS, PRODUCTIVITY, BOOKS_AND_REFERENCE). They keep their mapping by name and are flagged in `genre_common_approx` (2,935 apps). The cross-store table keeps both genres plus `genre_agree` (82 % of the apps); which one to use in each analysis is still to decide.
- **`age_rating`**: Play's label goes to Apple's scale (Everyone → 4, Everyone 10+ → 9, Teen → 12, Mature 17+ → 17, Adults only → 18). The two agree for 70 % of the apps, because Play gives 4+ more often, so compare it across stores with care.

## Cross-store tables

The matched apps (16,937) with their data from both stores, built in section 6 of the notebook. Two shapes, because analyses need both:

| Table | Shape | Use |
|---|---|---|
| `cross_store_apps` | **Wide:** one row per app, `x_apple` / `x_google` pairs | Comparing the same app across stores |
| `cross_store_long` | **Long:** one row per app × store, column `store` | Pooled models with store interactions, side-by-side plots (`hue="store"`) |

The long table adds **no new data**: it has only the shared concepts of the wide table (no store-only variables, no comparison columns), reshaped. The suffix becomes the value of `store`:

| trackId | store | averageUserRating | price | genre_common |
|---|---|---|---|---|
| 123 | apple | 4.7 | 0 | Games |
| 123 | google | 4.4 | 0 | Games |

In the wide table the same app is one row: `averageUserRating_apple = 4.7`, `averageUserRating_google = 4.4`. The long shape is what plots and models that compare stores need: one value column plus `store`, e.g. `sns.boxplot(x="store", y="averageUserRating")`.

- **Sample design only once**, taken from Apple and without suffix, so `fd.analysis_frames(cross)` works as for the per-store tables.
- **Every other column has a suffix**, so its origin is always visible. `_es` columns and constants stay only in the per-store tables.
- **Comparison columns already computed:** `genre_agree`, `age_agree`, `rating_diff`, `price_diff`, `free_agree`, `iap_agree`, and reach on a common scale (`reach_pct_apple` / `_google` / `_gap`: percentile within each store, because Apple-us and Play-global counts are not comparable in level) and `log_reach_ratio` (global vs US reach).
- **Selection bias:** matched apps are not a random subsample from Google Play catalog; compare found vs not found with `on_google_play` (Apple table).

## Success drivers (2.2)

Runs on the clean tables of 2.1 in about 2 minutes. Needs `scikit-learn`, `statsmodels` and `shap` besides pandas, matplotlib and seaborn (`pip install scikit-learn statsmodels shap`). All estimates use the `catalogue` frame with `weight_screen`.

- **Success:**
  - **Reach** is the main outcome: log ratings (us) on Apple and log installs on Play. Ratings are a valid proxy for installs (ρ 0.93 on Play).
  - **Average rating** (only with ≥ 10 ratings) measures quality. It is almost unrelated to reach.
  - **Winners** describe the top end of each store.
  - **"Truly successful"** (the graph analysis label: top half of its genre in age-corrected reach **and** in reliable rating) is modelled as an extra outcome in 9.5, reusing `functions_graphs.py`. It covers 24 % of the App Store catalogue and 10 % on Play; with quality only from ≥ 10 ratings, 10.8 % and 9.7 %, so a common minimum makes the stores comparable.
- **Drivers of reach:**
  - Most important: app age, genre (Games first), active maintenance (recent updates) and listing effort (size, description, screenshots).
  - On Play, also ads and in-app purchases.
  - Rating is barely predictable from these variables.
  - The combined label is predicted well (AUC 0.74 Apple, 0.78 Play) and its drivers are close to those of reach. App age still leads because apps without ratings can never qualify.
- **Across stores:** with the same apps, the drivers rank almost identically (ρ 0.98).
  - App age weighs more on Play.
  - Apple rates the same apps higher, by a median of 0.17★, in every genre.
- **Predictors left out (leakage):** reviews on the page, the "Similar apps" section, chart positions and star shares. The page shows them *because* the app is successful.
