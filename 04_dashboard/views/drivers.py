import streamlit as st

from core import components as ui, data, filters, theme

sc = data.import_from("staging", "staging_charts")
f = filters.get()
ui.page_header("Drivers", "What goes with reach, quality and real success")

opts = filters.page_filters("drivers", [
    dict(key="lens", label="Outcome", options=["Reach", "Truly successful"]),
])
reach = opts["lens"] == "Reach"

a, b = st.columns([5, 4], gap="medium")
with a:
    ui.chart_card("What goes with reach" if reach else "What goes with real success",
                  sc.importance_bars(data.load_csv("staging", "importance.csv"), opts["lens"], f["store"]),
                  source="2.2 §9", height=ui.H_HERO,
                  caption="Reach per year, app age left out · associations, not causes" if reach
                  else "Top half in reach and reliable rating · associations, not causes")
with b:
    cad = theme.compact(sc.update_cadence(data.load_csv("staging", "cadence_by_stratum.csv"), f["store"]))
    cad.update_xaxes(title=None)
    cad.update_yaxes(title=None)
    ui.chart_card("Successful apps update every month", cad, source="2.4", height=ui.H_STACK,
                  caption="Median updates per year · E0 < 10 ratings … E5 > 10k · App Store")
    neg = theme.compact(sc.neglect_gap(data.load_csv("neglect", "groups.csv"), f["genre"], "> 6 months"))
    neg.update_xaxes(title=None, tickangle=0)
    neg.update_yaxes(title=None)
    ui.chart_card("Neglecting a store costs rating", neg, source="2.7", height=ui.H_STACK,
                  variant="open", caption="Play − iOS rating (★), same apps · one store not updated 6+ months")
ui.chart_card("What hurts the rating",
              sc.rating_complaints(data.load_csv("staging", "rating_complaints.csv")),
              source="2.3", height=ui.H_2COL, variant="open",
              caption="Google Play reviews · reliability complaints matter most")
