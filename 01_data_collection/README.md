# Phase 1 · Data collection

> **Draft.** This README will be completed when the phase is closed.

**Idea.** Build one cross-sectional dataset of apps from both stores, with the public signals of success (number of ratings, average rating, chart positions) and the app features that may explain them. Each store has its own sampling: a random sample of the catalogue (for population estimates) plus samples of already successful apps (charts, search) for comparison. Every source, assumption and legal basis is logged for the report.

| Folder / file | Content |
|---|---|
| [`AppStore/`](AppStore/) | Apple App Store. Main notebook: [`apple_app_store_exploration.ipynb`](AppStore/apple_app_store_exploration.ipynb). [Visual summary of the collected data](AppStore/README.md). Functions in the same folder: `functions_api.py` (HTTP client, API, feeds, sitemaps, table builders) and `functions_page_scraper.py` (app pages) |
| [`GooglePlay/`](GooglePlay/) | Google Play. Main script: [`google_play_collect.py`](GooglePlay/google_play_collect.py) (finds the App Store sample apps on Play, scrapes their US page and builds the tables). [Visual summary and collection pipeline](GooglePlay/README.md). Its HTTP client and page reader are in the same folder: `functions_page_scraper.py` |
| [`AppStore-DB-Map_en.html`](AppStore-DB-Map_en.html) · [`_es`](AppStore-DB-Map_es.html) | Interactive map of the App Store tables: relations, keys, every variable with its meaning and values. Open it in a browser. Counts and ranges refreshed from the final data with [`appstore_db_map.py`](appstore_db_map.py) |
| [`GooglePlay-DB-Map_en.html`](GooglePlay-DB-Map_en.html) · [`_es`](GooglePlay-DB-Map_es.html) | The same map for the Google Play tables, rebuilt from the data with [`google_play_db_map.py`](google_play_db_map.py) |
| [`csv_to_excel.py`](csv_to_excel.py) | Joins the CSVs into one Excel workbook, one formatted sheet per table |

## App Store data

- The notebook writes all tables to `data/apple_app_store/` at the repo root. That folder is **gitignored** to respect Apple's terms (no republishing of raw store data).
- To regenerate it, run the whole notebook in one go (**Run All**, `RUN_MODE = "full"`, about 6 h).
- How the sample was built and what is in it: [`AppStore/README.md`](AppStore/README.md).

## Google Play data

- `google_play_collect.py` writes all tables (`gp_*.csv`) to `data/google_play/` at the repo root, also **gitignored**. They join with the App Store tables on `trackId`.
- How the apps were matched, coverage and how to read the tables: [`GooglePlay/README.md`](GooglePlay/README.md).

## Raw cache (both stores)

Running a collector saves every downloaded response on your machine: `data/apple_app_store/raw/` (one JSON per request) and `data/google_play/raw/collected.jsonl` (one line per app). It is the cache: a rerun skips what is already there and only requests what is missing. Like the rest of `data/`, it is **gitignored** and never uploaded.

## Excel export

From the repo root (requires `pandas` and `openpyxl`); works for either store folder:

```bash
python 01_data_collection/csv_to_excel.py data/apple_app_store                           # -> data/apple_app_store.xlsx
python 01_data_collection/csv_to_excel.py data/google_play                               # -> data/google_play.xlsx
python 01_data_collection/csv_to_excel.py data/apple_app_store --exclude apps_media apps_text   # lighter file
```

Close the workbook in Excel before running it again.

## DB maps

After the App Store tables change, refresh its map from the repo root: `python 01_data_collection/appstore_db_map.py`. It keeps the descriptions and rewrites the row counts and the values / ranges of `AppStore-DB-Map_en.html` and `_es.html`.


After the Google Play tables change (a new run or `--build`), rebuild its map from the repo root: `python 01_data_collection/google_play_db_map.py`. It rewrites `GooglePlay-DB-Map_en.html` and `_es.html` with the new columns, types and ranges.
