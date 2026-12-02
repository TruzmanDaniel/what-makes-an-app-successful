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
                  caption="Reach per year, app age left out · ↑ / ↓ = direction · associations, not causes" if reach
                  else "Top half in reach and reliable rating · ↑ / ↓ = direction · associations, not causes")
with b:
    cad = theme.compact(sc.update_cadence(data.load_csv("staging", "cadence_by_stratum.csv"), f["store"]))
    cad.update_yaxes(title=None)
    ui.chart_card("The most-rated apps update about monthly", cad, source="2.4", height=ui.H_STACK,
                  caption="Median updates per year, by the app's US ratings · App Store")
    neg = theme.compact(sc.neglect_cost(data.load_csv("neglect", "groups.csv"), filters.ALL_GENRES, "> 6 months"))
    neg.update_xaxes(title=None, tickangle=0)
    neg.update_yaxes(title=None)
    ui.chart_card("Neglecting a store costs rating", neg, source="2.7", height=ui.H_STACK,
                  variant="open", caption="How much lower the store left 6+ months without updates rates the "
                                          "app, relative to its other store, vs apps kept up to date on both")
# G1 network (3.1): communities of apps built alike, clockwise from most to least successful; repainted for the
# dark theme (the saved figure was drawn on white)
g1 = data.load_figure_bare("graph", "web/G1_map.json")
for t in g1.data:
    if t.mode == "lines":
        t.line.color = "rgba(183,190,200,0.28)"
    elif t.mode == "markers" and isinstance(t.marker.color, str):
        t.marker.color = "rgba(183,190,200,0.18)"  # invisible midpoints that carry the link hover
    elif t.mode == "markers":
        t.marker.line.color = [theme.TEXT if c == "black" else theme.BG for c in t.marker.line.color]
        t.marker.colorbar.update(title=dict(text="% truly<br>successful", font=dict(size=11)),
                                 tickfont=dict(size=10), ticksuffix=" %", outlinewidth=0)
    elif t.mode == "text":
        t.textfont.update(color=theme.TEXT_2, size=11)
g1.update_layout(margin=dict(l=0, r=0, t=10, b=10), hovermode="closest")
ui.chart_card("How the app is built goes with success", g1, source="3.1", height=ui.H_HERO, variant="open",
              caption="Each circle = a community of apps built alike (similar features) · colour and order = % truly "
                      "successful, clockwise from the top · line = neighbouring profiles, thicker = more similar · "
                      "hover for details")

ui.chart_card("What hurts the rating",
              sc.rating_complaints(data.load_csv("staging", "rating_complaints.csv")),
              source="2.3", height=ui.H_2COL, variant="open",
              caption="Google Play reviews · reliability complaints matter most")
