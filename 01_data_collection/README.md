# Phase 1 · Data collection

> **Draft.** This README will be completed when the phase is closed.

**Idea.** Build one cross-sectional dataset of apps from both stores, with the public signals of success (number of ratings, average rating, chart positions) and the app features that may explain them. Each store has its own sampling: a random sample of the catalogue (for population estimates) plus samples of already successful apps (charts, search) for comparison. Every source, assumption and legal basis is logged for the report.

| Folder / file | Content |
|---|---|
| [`AppStore/`](AppStore/) | Apple App Store. [Visual summary of the collected data](AppStore/README.md). Main notebook: [`apple_app_store_exploration.ipynb`](AppStore/apple_app_store_exploration.ipynb). Its functions are in the same folder: `functions_api.py` (HTTP client, API, feeds, sitemaps, table builders) and `functions_page_scraper.py` (app pages) |
| [`GooglePlay/`](GooglePlay/) | Google Play (in progress), incl. the survey of existing datasets and scrapers (`existing_sources/`) |
| [`AppStore-DB-Map_en.html`](AppStore-DB-Map_en.html) · [`_es`](AppStore-DB-Map_es.html) | Interactive map of the App Store tables: relations, keys, every variable with its meaning and values. Open it in a browser |
| [`csv_to_excel.py`](csv_to_excel.py) | Joins the CSVs into one Excel workbook, one formatted sheet per table |

## App Store data

- The notebook writes all tables to `data/apple_app_store/` at the repo root. That folder is **gitignored** to respect Apple's terms (no republishing of raw store data).
- To regenerate it, run the whole notebook in one go (**Run All**, `RUN_MODE = "full"`, about 6 h). Every HTTP response is cached in `data/apple_app_store/raw/`, so a rerun only requests what is missing.

## Excel export

From the repo root (requires `pandas` and `openpyxl`):

```bash
python 01_data_collection/csv_to_excel.py data/apple_app_store                           # -> data/apple_app_store.xlsx
python 01_data_collection/csv_to_excel.py data/apple_app_store --exclude apps_media apps_text   # lighter file
```

Close the workbook in Excel before running it again.
