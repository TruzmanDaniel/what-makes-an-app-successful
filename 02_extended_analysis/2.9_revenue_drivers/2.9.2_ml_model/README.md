# 2.9.2 · Can a model tell an earner from a download-only app?

Step 3 of notebook 2.9 (*what makes an app earn money*). Notebook 2.9 compared the apps that **only earn**
(group A: US top-grossing, not top-free) with the apps that **only get downloaded** (group C: top-free, not
top-grossing) one variable at a time. Here all the variables go into one model.

## ★ The main chart of 2.9: two ways to earn

Section 9 of the notebook, and the first chart of the 2.9 notebook and of the dashboard. Every US chart app by
**audience** (US ratings) and **how much it looks like the earners** (developer model). A: 11,784 ratings, 81 %;
B: 163,212 ratings, 77 %; C: 86,166 ratings, 11 %. **What sets the earners apart is the height, not the size.**
Chart: `output/2.9.2_two_ways.json` (all genres) and `2.9.2_two_ways_finance.json`; points: `output/2.9.2_two_ways.csv`.
The chart function is `fig_two_ways` in `../2.9.1_dashboard/functions_dashboard.py`, so notebook and dashboard show the
same one.

## Two clients, two models

| Model | Client | Variables | AUC (boosting) |
|---|---|---|---|
| Genre only | (reference) | genre | 0.41 ≈ coin toss |
| **Developer · store page only** | developer, before launch | genre + title, description, screenshots, languages, size, age rating, min iOS, store genres, Game Center | **0.75** |
| **Developer · page + how it charges** | developer, before launch | the above + download price, in-app purchases, ads, cheapest / most expensive purchase | **0.90** |
| **Investor** | buyer of an app already on the store | the above + US ratings, average stars, years on the store, days since the last update | **0.93** |

**AUC** = take one earner and one download-only app at random: how often the model scores the earner higher
(0.5 = coin toss, 1 = always right). Measured with 5-fold cross-validation **grouped by developer**, so a studio is
never in both training and test.

The developer models leave out ratings, ranks and age on purpose: they are a consequence of success, not something a
developer decides. Group B (in both charts) is not used for training, only as a check at the end.

## Main results

- **How the app charges does most of the work** (0.75 → 0.90). In-app purchases dominate: odds ×175 at the typical
  purchase prices (95 % of A have them, 21 % of C).
- **Of the store page, size and text length say most:** each doubling of the size ×0.74 (earners are lighter, 139 vs
  183 MB), each doubling of the description ×1.42, each title character ×1.03. Screenshots and age rating say nothing.
- **Ads, at the same way of charging, point towards the download-only apps** (odds ×0.43).
- **The investor gains little from ratings and age** (0.90 → 0.93). Each doubling of the US ratings ×0.75: among chart
  apps, a big audience goes with *not* earning through the store.
- **By genre:** easiest in Shopping, Travel, Finance, Business, Productivity (0.93–0.95); hardest in Photo & Video (0.68).
- **Check:** group B, never seen in training, scores 0.70 on average (A 0.78, C 0.24), as expected because B charges like A.

Associations, not effects; one day of US charts; top-100 apps only. The score compares A with C, it is **not** the
probability that any app earns money.

## Files

| File | What it is |
|---|---|
| [`2.9.2_ml_model.ipynb`](2.9.2_ml_model.ipynb) | the notebook: data, how we test, AUC, importance, direction in real units, by genre, check on B, export |
| [`functions_ml.py`](functions_ml.py) | feature sets, the two models, grouped CV, permutation importance, real-unit effects with bootstrap, export and pure-Python scoring, charts |
| `output/2.9.2_auc.csv` / `.json` | AUC per feature set and model (table + plotly chart) |
| `output/2.9.2_importance_*.csv` / `.json` | permutation importance per model |
| `output/2.9.2_effects_*.csv` / `.json` | odds ×N per variable with 90 % range |
| `output/2.9.2_auc_by_genre.csv` / `.json` | AUC inside each genre |
| `output/2.9.2_model_developer.json`, `output/2.9.2_model_investor.json` | the logistic models for the dashboard |
| `output/2.9.2_two_ways.csv` / `.json`, `2.9.2_two_ways_finance.json` | the main chart: every chart app with its ratings and score |

## How to run

From this folder, run the notebook top to bottom (about 2 minutes). It reads `../2.9.1_dashboard/dashboard_apps.csv`
and the clean Apple table through `../functions_revenue.py`. Needs pandas, scikit-learn and plotly; no SHAP, LightGBM or
XGBoost (permutation importance from scikit-learn is used instead).

## For the dashboard

The dashboard runs in the browser without scikit-learn, so it uses the **logistic regression** (0.01–0.02 less AUC than
boosting, but each variable's push can be shown). `functions_ml.score(spec, app)` returns the score and each variable's
push in plain Python; it matches scikit-learn to 1e-15. It is now the main chart of both dashboard tabs
(`block_main`): "X % like the apps that earn" and what pushes it up or down. Run order: this notebook, then
`../2.9.1_dashboard/build_dashboard_data.py` and `build_preview.py`.
