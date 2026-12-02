import streamlit as st

from core import components as ui, data, filters, theme

sc = data.import_from("staging", "staging_charts")
f = filters.get()
ui.page_header("Drivers", "What goes with reach, quality and real success")

opts = filters.page_filters("drivers", [
    dict(key="lens", label="Outcome", options=["Reach", "Truly successful"]),
])
reach = opts["lens"] == "Reach"


def store_colours(fig):
    """Saved 3.1 figures use their own grey / green: repaint them with the dashboard's store colours."""
    for t in fig.data:
        c = {"Apple": theme.APPLE, "App Store": theme.APPLE, "Google Play": theme.GOOGLE}.get(t.name)
        if c:
            t.marker.color = c
    return fig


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
ui.chart_card("What hurts the rating",
              sc.rating_complaints(data.load_csv("staging", "rating_complaints.csv")),
              source="2.3", height=ui.H_2COL, variant="open",
              caption="Google Play reviews · reliability complaints matter most")

g1 = store_colours(data.load_figure_bare("graph", "web/G1_bars.json"))
g1.update_layout(legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom"))
ui.chart_card("How the app is built goes with success", g1, source="3.1", height=ui.H_HERO, variant="open",
              caption="Groups of apps built alike (similar features) · % truly successful in each group · "
                      "dashed = average")
