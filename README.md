# What makes an app successful?

Team 6 · Web Analytics (UC3M) · Daniel Truzman Ohayón · César Álvarez-Cascos Hervías · Sergio Yijian Du Liu · Rohan Ved Nihalani

We built our own database of **45,220 apps** from the App Store and Google Play, and used it to find which public signals go with app success. The result is a **dashboard** for anyone who wants to launch, run or buy an app: which genre to compete in, what drives reach and quality, how apps earn money, and which store to start with.

- **A random, weighted sample of Apple's full catalogue**, not only the top charts, so we also see the apps that fail.
- **The same app on both stores** (16,937 matched apps), so each app is compared with itself.
- **Success is not one number:** reach, quality and money are measured apart. Every result is an association, not a cause.

<p align="center"><img src="assets/phases.svg" alt="How the project was built, in five phases: 1 Collect, App Store and Google Play store pages; 2 Clean and join, the same app on both stores in one table; 3 Analyse, success from three perspectives: reach, quality and money; 4 Graphs, how apps relate and get recommended; 5 Dashboard, answers to launch, run or buy an app" width="100%"></p>

## Repository by phase

Each phase has its own README. The HTML pages are self-contained: open them in a browser after cloning (GitHub shows them as code).

| Phase | Folder | Start here | Interactive pages |
|---|---|---|---|
| **1 · Collect** | [`01_data_collection/`](01_data_collection/) | [README](01_data_collection/README.md) · [App Store data](01_data_collection/AppStore/README.md) · [Google Play data](01_data_collection/GooglePlay/README.md) | DB maps: [App Store](01_data_collection/AppStore-DB-Map_en.html) ([ES](01_data_collection/AppStore-DB-Map_es.html)) · [Google Play](01_data_collection/GooglePlay-DB-Map_en.html) ([ES](01_data_collection/GooglePlay-DB-Map_es.html)) |
| **2 · Clean & join** | [`02_exploratory_analysis/`](02_exploratory_analysis/) | [README](02_exploratory_analysis/README.md): analysis tables, what success is, drivers of reach (2.1, 2.2) | |
| **3 · Analyse** | [`02_extended_analysis/`](02_extended_analysis/) | [README](02_extended_analysis/README.md): reviews, updates, descriptions, genre map, money, iOS vs Android (2.3–2.10) | [How apps earn money](02_extended_analysis/2.9_revenue_drivers/2.9_revenue_results_en.html) ([ES](02_extended_analysis/2.9_revenue_drivers/2.9_revenue_results_es.html)) · [Two ways to earn](02_extended_analysis/2.9_revenue_drivers/2.9.4_final/preview.html) · [Genre map](02_extended_analysis/output/2.8_opportunity_map.html) |
| | [`02_platform_neglect/`](02_platform_neglect/) | [README](02_platform_neglect/README.md): what neglecting one store costs (2.7) | [Rating gap](02_platform_neglect/output/preview/gap_by_group.html) · [Update lag](02_platform_neglect/output/preview/lag_curve.html) |
| **4 · Graphs** | [`03_graph_analysis/`](03_graph_analysis/) | [README](03_graph_analysis/README.md): reliable rating, look-alike apps, "similar apps" networks (3.1) | [Graph results](03_graph_analysis/index.html) |
| **5 · Dashboard** | [`04_dashboard/`](04_dashboard/) | [README](04_dashboard/README.md): how to run it and how it reads each analysis | [Charts gallery](charts_gallery.html) |
| | [`04_dashboard_staging/`](04_dashboard_staging/) | [README](04_dashboard_staging/README.md): dashboard-ready tables, checked against the notebooks | |

## The dashboard

Three pages: **Overview** (what success looks like), **Drivers** (what goes with it) and **Market** (where to compete, how to earn, which store). Screenshots of every page are in the [dashboard README](04_dashboard/README.md#the-pages).

<p align="center"><img src="04_dashboard/assets/screenshots/market.png" alt="Market page of the dashboard: genre opportunity map, genre ranking, iOS or Android first, earning vs being downloaded and how stores pick similar apps" width="40%"></p>

To run it, from the repo root (the analysis outputs it reads are in git):

```bash
pip install -r 04_dashboard/requirements.txt
streamlit run 04_dashboard/app.py
```

## Data

- `data/` is **gitignored**: we do not republish the raw store dataset (Apple and Google terms). The repo shares code, aggregated results and a few small derived tables that the charts need: about 2,000 US chart apps (public listing facts and our own score) and the network of "Similar apps" on Google Play (app identifiers only).
- To rebuild it, run the collection notebook and script of phase 1, or get the folder from the team and place it at the repo root (`data/apple_app_store/…`, `data/google_play/…`).
- Every table and variable is described in the DB maps of phase 1. To open the CSVs as one Excel workbook, use [`csv_to_excel.py`](01_data_collection/csv_to_excel.py).
