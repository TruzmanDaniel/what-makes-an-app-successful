# 04 · Dashboard (work in progress)

Overview, Drivers and Market use the real analyses; the Simulator is still a demo.

```bash
pip install -r 04_dashboard/requirements.txt
streamlit run 04_dashboard/app.py        # from the repo root
```

## The pages

Screenshots with the default filters (both stores, all genres).

**Overview · what success looks like.** How concentrated success is, reach vs quality, and the chance of success by genre.

<p align="center"><img src="assets/screenshots/overview.png" alt="Overview page: headline numbers, reach vs quality quadrants, concentration curve, winners vs the typical app and chance of success by genre" width="100%"></p>

**Drivers · what goes with it.** What goes with reach, how often top apps update, what neglecting a store costs, the profiles of successful apps and what hurts the rating.

<p align="center"><img src="assets/screenshots/drivers.png" alt="Drivers page: importance of each variable for reach, update frequency by ratings, rating cost of neglecting a store, community graph of app profiles and review topics that hurt the rating" width="100%"></p>

**Market · where to compete.** Genre opportunity map and ranking, iOS or Android first, earning vs being downloaded, and how stores pick "similar apps".

<p align="center"><img src="assets/screenshots/market.png" alt="Market page: genre opportunity map, genre ranking table, iOS or Android gap by genre, earning vs being downloaded and how stores pick similar apps" width="100%"></p>

```
04_dashboard/
├── app.py              # entry: theme, CSS, navigation, global filters
├── views/              # one file per page (not pages/, avoids auto-pages)
│   ├── overview.py     # Overview
│   ├── drivers.py      # Drivers
│   ├── market.py       # Market
│   └── simulator.py    # Simulator
├── core/
│   ├── paths.py        # output folders of each analysis
│   ├── data.py         # cached loaders + import_from for chart builders
│                       # (some tables come from 04_dashboard_staging/output)
│   ├── theme.py        # tokens, Plotly template, style() re-skin
│   ├── filters.py      # global (sidebar) and page filters
│   ├── components.py   # stat strip, panel/open chart blocks, insight row
│   ├── metrics.py      # headline KPIs (Overview)
│   └── demo.py         # synthetic demo figures (Simulator only)
├── assets/style.css    # injected once by app.py
└── .streamlit/config.toml  # dark base theme
```

| Page | Analyses it shows |
|---|---|
| Overview | 2.2, 3.1 |
| Drivers | 2.2, 2.4, 2.7, 2.3 |
| Market | 2.8, 2.10, 2.9, 3.1 |
| Simulator | template, on hold |

## What to import from each analysis

Analyses run in `02_*` / `03_*`. The dashboard only **reads their outputs**: it never recomputes them.

| Chart type | What the dashboard imports | How |
|---|---|---|
| **Static** (no filters) | The saved Plotly figure (`.json`) | `data.load_figure(source, file)` |
| **Interactive** (changes with filters) | The aggregated table (`.csv`) and the analysis' chart function | `data.load_csv(...)` + `data.import_from(...)` |
| **Simulator** (predicts from user inputs) | The analysis' prediction functions (e.g. `predict_store_fit` in 2.10) | `data.import_from(...)` |

Chart functions are imported, not rewritten, so a fix in the analysis reaches the dashboard. Computation code (cleaning, models, bootstrap) is not imported: its results are already in the CSVs.

## How to add a chart

1. Read the analysis output in place from `02_*` / `03_*` via `core/data.py` (never copy it, never touch `data/`).
2. If the analysis already has a chart function, reuse it with `data.import_from` and re-skin it with `theme.style(fig)`.
3. Replace the demo/placeholder card in `views/<page>.py` with `ui.chart_card(title, fig, source="2.x")`.
4. Keep the `source` and the row heights `H_FULL` / `H_2COL` / `H_3COL`.
5. Delete the demo function from `core/demo.py` when unused.

## Rules

- Colours only from `core/theme.py`.
- Store colours are fixed (App Store blue, Google Play green).
- One row of page filters above the charts.
- Primary charts use variant='panel', secondary ones variant='open' (hairline, no card).
