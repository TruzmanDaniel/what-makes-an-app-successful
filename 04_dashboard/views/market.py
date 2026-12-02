import streamlit as st

from core import components as ui, data, filters

fx = data.import_from("extended", "functions_extended")
sc = data.import_from("staging", "staging_charts")
f = filters.get()
ui.page_header("Market", "Where to compete, how to earn, which store")

LENS = {"Users": "users", "Popularity": "popularity"}
COHORT = {"Launched 2022–2025": "2022-2025", "Launched 2016–2019": "2016-2019", "All apps": "all"}
THRESHOLD = {"Top 5 %": "top5", "Top 10 %": "top10", "Top 1 %": "top1"}

opts = filters.page_filters("market", [
    dict(key="lens", label="Lens", options=list(LENS)),
    dict(key="cohort", label="Cohort", options=list(COHORT), kind="select"),
    dict(key="threshold", label="Success threshold", options=list(THRESHOLD)),
])

gm = data.load_csv("extended", "2.8_genre_map.csv")
view = gm[(gm["mode"] == LENS[opts["lens"]]) & (gm["cohort"] == COHORT[opts["cohort"]])
          & (gm["threshold"] == THRESHOLD[opts["threshold"]])]

fig = fx.opportunity_figure(view, highlight=f["genre"])
fig.update_layout(margin=dict(b=90))
ui.chart_card("Genre opportunity map", fig, source="2.8", height=ui.H_HERO,
              caption=f"Success = reaching the {opts['threshold'].lower()} of the store "
                      f"· {opts['cohort']} · {opts['lens']} lens")

rank = view.sort_values("opportunity_score", ascending=False)
table = rank.assign(**{
    "Chance of success": rank["success_rate"] * 100,
    "Top-1 % share": rank["concentration"] * 100,
})[["genre", "quadrant", "opportunity_score", "supply_active", "demand_open_per_active_app",
    "Chance of success", "quality_bar", "Top-1 % share"]]
table.columns = ["Genre", "Quadrant", "Score", "Active apps", "Open demand / app",
                 "Chance of success", "Quality bar", "Top-1 % share"]
table["Open demand / app"] = table["Open demand / app"].round().astype("Int64")
table["Active apps"] = table["Active apps"].round().astype("Int64")
config = {
    "Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=1, format="%.2f"),
    "Active apps": st.column_config.NumberColumn(format="localized"),
    "Open demand / app": st.column_config.NumberColumn(format="localized"),
    "Chance of success": st.column_config.NumberColumn(format="%.1f %%"),
    "Quality bar": st.column_config.NumberColumn(format="%.2f ★"),
    "Top-1 % share": st.column_config.NumberColumn(format="%.0f %%"),
}

a, b = st.columns(2, gap="medium")
with a:
    ui.table_card("Genre ranking", table, source="2.8", height=ui.H_FULL, variant="open",
                  caption="Sorted by opportunity score · follows the map filters", column_config=config,
                  highlight_col="Genre", highlight_value=f["genre"])
gap = sc.store_gap_by_genre(data.load_csv("staging", "store_gap_random.csv"), f["genre"])
# half-width card: wrap the footnote and move it below the (long) axis title
gap.update_layout(margin=dict(b=120))
gap.layout.annotations[-1].update(
    y=-0.2, text="Faded = does not hold with random apps only<br>“Android” partly means “outside the US”")
with b:
    ui.chart_card("iOS or Android first?", gap,
                  source="2.10", height=ui.H_FULL, variant="open",
                  caption="Same apps · percentile gap · faded = not robust")

# saved figure: legend sat on top of the axis title and the corner labels at half width
two_ways = data.load_figure_bare("revenue_final", "2.9.4_two_ways.json")
two_ways.update_layout(margin=dict(l=60, b=130), legend=dict(orientation="h", x=0, y=-0.4, font_size=11))
two_ways.update_annotations(font_size=10)
two_ways.update_yaxes(title_standoff=8)
for an in two_ways.layout.annotations:   # corner label too long for half width: shorten, lift off the ticks
    if an.text.startswith("<b>BIG AUDIENCE"):
        an.update(text="<b>BIG AUDIENCE, DOES NOT CHARGE</b>", yshift=14)
    elif an.text.endswith("NEITHER</b>"):
        an.update(yshift=14)

c, d = st.columns(2, gap="medium")
with c:
    ui.chart_card("Earning vs being downloaded", two_ways,
                  source="2.9", height=ui.H_FULL, variant="panel",
                  caption="US top-grossing vs top-free charts · App Store")
with d:
    ui.chart_card("Being recommended goes with more installs",
                  data.load_figure_bare("graph", "web/G3_recommended.json"),
                  source="3.1", height=ui.H_FULL, variant="panel",
                  caption="Google Play “Similar apps” network")
