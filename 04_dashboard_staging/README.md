# 04 · Dashboard staging

**Streamlit-ready versions of the charts selected in [`dashboard_charts.md`](../dashboard_charts.md)**, for César to swap into `04_dashboard`'s demo slots.

**Nothing here edits an analysis or `04_dashboard/`:**
- the tables are recomputed by *calling* each analysis' own helpers, and every number is checked against the notebook it comes from;
- the dashboard reads only the small aggregated CSVs in `output/`, never `data/`.

| File | What it is |
|---|---|
| `staging_charts.py` | Chart builders (named so it never clashes with 2.7's `charts.py` when both are imported). Each takes its table(s) and the filter values and returns a Plotly figure. They use the dashboard's palette, and a test keeps it in sync with `core/theme.py` |
| `tables.py` | Builds the tables no analysis saves yet (2.2, 2.3 and 2.4 charts that only live inside notebooks) |
| `build.py` | Runs `tables.py` on the local `data/` and writes `output/`. **Fails if any number differs from its notebook** (19 checks, see `output/checks.json`) |
| `output/*.csv` | The aggregated tables (no app-level rows) |
| `tests/` | Palette and 2.8-view sync, the robust-genre rule, and every chart built on the real tables for every filter value |

## How to plug it in (validated)

The steps below were applied to a throwaway copy of `04_dashboard` and every page was run headlessly under **150 filter combinations** (3 stores × 5 genres, all Drivers lenses, all Market views): **0 errors**, and no demo chart left on Overview, Drivers or Market.

**1. `core/paths.py`:** add two sources and one code folder:
```python
SOURCES = { ...,
    "revenue_final": REPO_ROOT / "02_extended_analysis" / "2.9_revenue_drivers" / "2.9.4_final" / "output",
    "staging": REPO_ROOT / "04_dashboard_staging" / "output",
}
CODE_DIRS = { ..., "staging": REPO_ROOT / "04_dashboard_staging" }
```

**2. `core/data.py` (needed for every saved Plotly JSON, not only these):** in `load_figure`, use `pio.from_json(..., skip_invalid=True)`.
- **Why:** the team's figure JSONs were saved with an older Plotly whose template contains `heatmapgl`, which Plotly ≥ 6 removed. With a current Plotly (`requirements.txt` allows any ≥ 5.20), loading #73, #78 or #61 crashes.
- **Why it's safe:** `theme.style()` re-applies the template anyway. Alternative: pin `plotly<6`.

**3. In each view:** import the builders once, `sc = data.import_from("staging", "staging_charts")` (and `theme` where a saved JSON is loaded), then replace the demo calls:

| Page · slot | Replace | With |
|---|---|---|
| Overview · Reach vs quality (#73) | `demo.reach_quality_quadrants(f["store"])` | `theme.style(data.load_figure("graph", "web/Q_quadrants.json"))` |
| Overview · Ratings are concentrated (#1) | `demo.concentration_curve(f["store"])` | `sc.concentration_curve(data.load_csv("staging", "concentration.csv"), f["store"])` |
| Overview · A few apps take almost everything (#1b, used) | — | `sc.top_share_curve(data.load_csv("staging", "top_share.csv"), f["store"])` (exact top 0.1–100 % shares, log axis) |
| Overview · KPI "Top 1 % starts at" | — | `entry_thresholds.csv`: minimum US ratings / installs for the top 50 / 10 / 1 % |
| Overview · Winners vs the typical app (#6) | `demo.winners_vs_typical(f["store"])` | `sc.winners_vs_typical(data.load_csv("staging", "winners_by_genre.csv"), f["store"])` |
| Overview · Chance of success by genre (#29) | `demo.success_by_genre(f["store"], f["genre"])` | `sc.success_by_genre(data.load_csv("extended", "2.8_genre_map.csv"), f["store"], f["genre"])`. Not `truly_by_genre`: that label ranks apps within their own genre, so genres look alike by construction |
| Drivers · What predicts… (#7 / #8, 3 lenses) | `demo.importance_bars(opts["lens"])` | `sc.importance_bars(data.load_csv("staging", "importance.csv"), opts["lens"], f["store"])` |
| Drivers · Recently updated apps do better (#17) | `demo.binned_means(f["store"])` | `sc.update_cadence(data.load_csv("staging", "cadence_by_stratum.csv"), f["store"])` |
| Drivers · Neglecting a store costs rating (#22) | `demo.neglect_bars()` | `sc.neglect_slopegraph(data.load_csv("neglect", "groups.csv"), f["genre"])` |
| Drivers · What hurts the rating (#15) | `demo.topic_bars()` | `sc.rating_complaints(data.load_csv("staging", "rating_complaints.csv"))` |
| Market · Genre opportunity map (#31) | `demo.opportunity_scatter(f["genre"])` | `sc.opportunity_map(data.load_csv("extended", "2.8_genre_map.csv"), f["genre"], sc.view_from_filters(opts["lens"], opts["cohort"], opts["threshold"]))` |
| Market · Earning vs being downloaded (#61) | `demo.earn_vs_download(f["genre"])` | `theme.style(data.load_figure("revenue_final", "2.9.4_two_ways.json"))` |
| Market · iOS or Android first? (#63) | `demo.store_gap_bars(f["genre"])` | `sc.store_gap_by_genre(data.load_csv("staging", "store_gap_random.csv"), f["genre"])` |
| Market · Recommendation network (#78) | `demo.network_placeholder()` | `theme.style(data.load_figure("graph", "web/G3_recommended.json"))` |
| Simulator · Better on iOS or Android? | `demo.store_fit_indicator(genre)` | `sc.store_fit(data.load_csv("staging", "store_gap_random.csv"), data.load_csv("extended", "2.10_genre_x_has_iap.csv"), data.load_csv("extended", "2.10_genre_x_has_video.csv"), genre, iap, video)` |

Then remove `demo=True` from those cards and delete the unused functions from `core/demo.py`.

**Two free slots, suggested fillers:**
- **Drivers · "Store-page text" placeholder (2.5 is out):** `sc.neglect_gap(data.load_csv("neglect", "groups.csv"), f["genre"])` (#21, the neglect gap with CIs).
- **Market · "Genre ranking table" placeholder:** `sc.success_by_genre(data.load_csv("extended", "2.8_genre_map.csv"), f["store"], f["genre"], sc.view_from_filters(opts["lens"], opts["cohort"], opts["threshold"]))` (#29, chance of success by genre with CIs; it follows the page's 2.8 filters).

**Not covered here:**
- **Simulator · Two ways to earn, with your app (#45):** this is Dani's 2.9.1 module (`fig_two_ways` / `block_main`, with its own data loader), so it's best wired by Dani.
- **Simulator · Chance-of-success gauge, "What moves your chance" and the three KPI tiles:** pending the team's decision (genre base rate vs a model).

## What each chart shows (and its limits)

| Chart | Table (how it was made) | Notes |
|---|---|---|
| Concentration (#1) | weighted Lorenz curve of US ratings / installs, catalogue frames | Top 1 % hold **95 %** of ratings (App Store) and **86 %** of installs (Play), as in 2.2 |
| Winners vs typical (#6) | `fa.genre_table`, winners vs catalogue | Games **1.95×** (App Store) / **2.98×** (Play) over-represented among winners |
| Truly successful by genre | `fa.truly_successful`, ≥ 10 ratings, weighted | **10.8 %** App Store / **9.7 %** Play overall (2.2 README); genres with ≥ 100 apps |
| What predicts… (#7 / #8) | `fa.boosting_importance`, permutation | Reach = reach per year **without app age** (R² 0.26 / 0.31). Quality = rating (R² 0.08 App Store; the Play model is worse than the average, so it's hidden with a note). Truly successful = §9.5 label (AUC 0.83 / 0.79) |
| Update cadence (#17) | `fx.update_features`, stratified pages | Median updates per year: 1.5 (E0) → **12 (E5)**. App Store only |
| Neglect (#22, #21) | 2.7's `groups.csv`, read in place | Genres without enough apps fall back to all genres, with a note |
| What hurts the rating (#15) | 2.3's NMF (same settings), weighted | "Broken after update": 20.5 % of reviews of low-rated apps vs 9.4 % of high-rated ones |
| Opportunity map (#31) | 2.8's `2.8_genre_map.csv`, read in place | Simplified: quality bar, concentration and CI moved to the hover. Hollow = < 100 launches in the cohort |
| iOS or Android first (#63) | 2.10's gap by genre + random-only check | **Robust** = all-apps CI excludes 0 and the random-only median has the same sign and is ≥ 2 points (2.10's minimum effect): Health & Fitness, Food & Drink, Finance, Shopping, **Sports** (iOS) and Games (Android). The chart review listed the same minus Sports (−3.3 on random apps) |
| Store fit (Simulator) | 2.10's genre and genre × feature tables | A look-up, not a model: the genre's median gap and that of its apps with the same in-app purchase / video choice |

## Rebuilding

```bash
.venv/bin/python 04_dashboard_staging/build.py       # ~1 min, needs data/ and the clean tables of 2.1
.venv/bin/python -m pytest 04_dashboard_staging/tests
```

## Client-facing revision (Dani, 2 Dec)

After reviewing Drivers and Market as a client would read them:

| Page · card | Change |
|---|---|
| Drivers · What goes with reach / real success | `importance_bars`: scale "how important (most important = 100)" instead of R² / AUC lost, and an ↑ / ↓ / – arrow per bar from 2.2's SHAP sign (hover: "more X goes with more reach") |
| Drivers · Successful apps update every month | `update_cadence`: strata in words (none, 1–9, 10–99, 100–999, 1k–10k, 10k+), top label no longer clipped |
| Drivers · Neglecting a store costs rating | new `neglect_cost`: rating lost by the neglected store vs keeping both up to date (Google Play −0.19★, App Store −0.13★, 95 % range), coloured by store |
| Drivers · How the app is built goes with success (new) | 3.1 `web/G1_bars.json`, repainted with the store colours |
| Market · Genre ranking | sorted by chance of success |
| Market · iOS or Android first? | `store_gap_by_genre(..., only_robust=True)`: the 6 robust genres + the filtered one |
| Market · Earning vs being downloaded | rebuilt with 2.9.1's `fig_two_ways` so it follows the genre filter (12 chart genres; others fall back to all), purple / amber / grey so blue and green keep meaning the stores |
| Market · How stores pick 'similar apps' (replaces G3) | 3.1 `web/G5_compare.json`, store colours, plain bar labels |
