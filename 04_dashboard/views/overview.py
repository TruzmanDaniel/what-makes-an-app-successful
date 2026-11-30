import streamlit as st

from core import components as ui, demo, filters

f = filters.get()
ui.page_header("Overview", "How success is distributed across 60k apps")

ui.kpi_row([
    dict(label="Apps analysed", value="45,217", sub="App Store + 16,937 matched on Play"),
    dict(label="Top 1 % share of ratings", value="72 %", sub="Demo value", demo=True),
    dict(label="Apps with no ratings", value="38 %", sub="Demo value", demo=True),
    dict(label="Truly successful", value="~1 in 10", sub="Demo value", demo=True),
])
st.write("")

a, b = st.columns([7, 5], gap="medium")
with a:
    ui.chart_card("Reach vs quality", demo.reach_quality_quadrants(f["store"]),
                  source="3.1 · 2.2 §7.3", demo=True, height=ui.H_HERO)
with b:
    ui.chart_card("Ratings are concentrated in few apps", demo.concentration_curve(f["store"]),
                  source="2.2 §7.2", demo=True, height=ui.H_STACK)
    ui.chart_card("Winners vs the typical app", demo.winners_vs_typical(f["store"]),
                  source="2.2 §7.5", demo=True, height=ui.H_STACK, variant="open")
ui.chart_card("Truly successful by genre", demo.success_by_genre(f["store"], f["genre"]),
              source="2.2 §9.5", demo=True, height=ui.H_FULL, variant="open")

ui.section("Takeaways")
ui.insight_row(["A few apps capture most ratings", "Most apps are never rated",
                "Reach and quality are different things"])
