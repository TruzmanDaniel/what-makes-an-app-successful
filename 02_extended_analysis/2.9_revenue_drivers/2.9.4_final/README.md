# 2.9.4 · What makes an app earn money? (final version)

**One analysis, four steps, one main chart.** Notebook 2.9 and its model (2.9.2) found many things; this is the part
that matters. Everything else stays in 2.9 / 2.9.1 as detail ("beta").

| Step | Question | Answer |
|---|---|---|
| 1 · The question | What separates the apps that **earn** (US top-grossing) from the ones that are only **downloaded** (top-free)? | Groups A (only earn, 797), B (both, 403), C (only download, 796) |
| 2 · ★ Two ways to earn | Where does every app sit, by audience and by how much it looks like the earners? | A: 11,784 ratings, **81 %**; B: 163,212, **77 %**; C: 86,166, **11 %**. What sets the earners apart is the **height, not the size** |
| 3 · Behind the height | What does the model look at? | In-app purchases odds **×175**; most expensive purchase ×1.45 per doubling; description ×1.42 per doubling; title ×1.37 per 10 characters; size ×0.74 per doubling; **ads ×0.43**. Right in 9 of 10 pairs (AUC 0.90); store page alone 0.75; genre alone 0.41 |
| 4 · Use it | Where does *your* app fall? | Example before launch: Finance app with purchases $4.99–$59.99 → 91 %. Example to buy: Finance budget app, 20,000 ratings, ads only → 4 %, "monetisation to unlock" |

Associations, not effects; one day of US charts (22 Nov 2026), 12 genres, apps already in a top 100; positions, not
dollars; how an app charges comes from its Google Play listing (~70 % of the apps).

## Files

| File | What it is |
|---|---|
| [`2.9.4_final_notebook.ipynb`](2.9.4_final_notebook.ipynb) | the four steps (English), executed |
| [`functions_final.py`](functions_final.py) | texts (es/en), `load`, `headline_numbers`, the three charts (`fig_main`, `fig_pushes`, examples), `save_outputs` |
| [`app_streamlit.py`](app_streamlit.py) | the Streamlit page (step 4 from the sidebar inputs) |
| `build_preview.py` → [`preview.html`](preview.html) | the same page as one HTML file, Streamlit look, Spanish / English, fixed examples in step 4 |
| `output/2.9.4_two_ways.json` / `.csv` | the main chart and its points |
| `output/2.9.4_what_pushes.json` | what moves an app up or down |
| `output/2.9.4_final_results.json` | the headline numbers (for the team dashboard `04_dashboard` and the slides) |

## How to run

Nothing heavy is recomputed here: it reads the outputs of 2.9.2 and reuses `fig_two_ways`, `block_main` and the
scoring of `../2.9.1_dashboard/functions_dashboard.py`. Order:

```bash
# 1. ../2.9.2_ml_model/2.9.2_ml_model.ipynb      (scores and model)
# 2. python ../2.9.1_dashboard/build_dashboard_data.py
# 3. this notebook, then:
python build_preview.py          # preview.html (needs internet for plotly.js)
streamlit run app_streamlit.py   # needs: pip install streamlit
```
