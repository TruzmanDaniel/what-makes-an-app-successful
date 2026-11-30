import streamlit as st

from core import components as ui, demo, filters

f = filters.get()
ui.page_header("Drivers", "What goes with reach, quality and real success")

opts = filters.page_filters("drivers", [
    dict(key="lens", label="Outcome", options=["Reach", "Quality", "Truly successful"]),
])

a, b = st.columns([5, 4], gap="medium")
with a:
    ui.chart_card(f"What predicts {opts['lens'].lower()}", demo.importance_bars(opts["lens"]),
                  source="2.2 §9", demo=True, height=ui.H_HERO)
with b:
    ui.chart_card("Recently updated apps do better", demo.binned_means(f["store"]),
                  source="2.4", demo=True, height=ui.H_STACK)
    ui.chart_card("Neglecting a store costs rating", demo.neglect_bars(), source="2.7",
                  demo=True, height=ui.H_STACK, variant="open")
c, d = st.columns(2, gap="medium")
with c:
    ui.chart_card("What hurts the rating", demo.topic_bars(), source="2.3", demo=True,
                  height=ui.H_2COL, caption="Reliability complaints matter most", variant="open")
with d:
    ui.placeholder_card("Store-page text: small boost", "2.5", "Text and listing effects",
                        height=ui.H_2COL, variant="open")
