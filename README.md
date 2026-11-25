# What makes an app successful?

Team 6 · Web Analytics (UC3M). We study which public signals go together with app success on Google Play and the Apple App Store.

## Repository

| Folder | Phase |
|---|---|
| [`01_data_collection/`](01_data_collection/) | Phase 1: collecting and scraping app data from both stores (in progress) |
| `data/` | The collected CSV tables. Not in git (see below) |

## Data

- The database schema of `data/` (tables, keys and the meaning of every variable) is in the phase 1 folder: [AppStore DB map (EN)](01_data_collection/AppStore-DB-Map_en.html) · [(ES)](01_data_collection/AppStore-DB-Map_es.html) and [Google Play DB map (EN)](01_data_collection/GooglePlay-DB-Map_en.html) · [(ES)](01_data_collection/GooglePlay-DB-Map_es.html).
- To open the CSVs as one formatted Excel workbook (one sheet per table), use [`csv_to_excel.py`](01_data_collection/csv_to_excel.py). Usage is in the [phase 1 README](01_data_collection/README.md).
- `data/` is gitignored: we do not republish raw store data. Generate it with the collection notebooks, or get the folder from the team and place it at the repo root (`data/apple_app_store/…`, `data/google_play/…`).
