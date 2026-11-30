import streamlit as st

from core import components as ui, demo, filters

f = filters.get()
ui.page_header("Market", "Where to compete")

opts = filters.page_filters("market", [
    dict(key="lens", label="Lens", options=["Users", "Popularity"]),
    dict(key="cohort", label="Cohort", options=["All apps", "Launched last 2 years"], kind="select"),
    dict(key="threshold", label="Success threshold", options=["Top 10 %", "Top 5 %"]),
])

ui.chart_card("Genre opportunity map", demo.opportunity_scatter(f["genre"]), source="2.8",
              demo=True, height=ui.H_FULL,
              caption=f"Bubble size = supply · {opts['lens']} · {opts['cohort']} · {opts['threshold']}")
a, b, c = st.columns(3, gap="medium")
with a:
    ui.chart_card("Earning vs being downloaded", demo.earn_vs_download(f["genre"]), source="2.9",
                  demo=True, height=ui.H_3COL, variant="open")
with b:
    ui.chart_card("iOS or Android first?", demo.store_gap_bars(f["genre"]), source="2.10",
                  demo=True, height=ui.H_3COL, variant="open")
with c:
    ui.chart_card("Recommendation network", demo.network_placeholder(), source="3.1",
                  demo=True, height=ui.H_3COL, variant="open")
ui.placeholder_card("Genre ranking table", "2.8", "Sortable opportunity ranking", height=200,
                    variant="open")
