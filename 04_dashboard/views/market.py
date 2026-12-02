import streamlit as st

from core import components as ui, data, filters, theme

fx = data.import_from("extended", "functions_extended")
sc = data.import_from("staging", "staging_charts")
fdb = data.import_from("revenue", "functions_dashboard")
f = filters.get()
ui.page_header("Market", "Where to compete, how to earn, which store")

LENS = {"Users": "users", "Popularity": "popularity"}
COHORT = {"Launched 2022–2025": "2022-2025", "Launched 2016–2019": "2016-2019", "All apps": "all"}
THRESHOLD = {"Top 5 %": "top5", "Top 10 %": "top10", "Top 1 %": "top1"}

opts = filters.page_filters("market", [
    dict(key="lens", label="Lens", options=list(LENS), help=(
        "**Users:** reach in estimated users. Each genre's ratings are scaled by its ratings per install "
        "(from Google Play). Users rate more in some genres than in others, so the same number of ratings "
        "is not the same success: where people rarely rate, fewer ratings are needed.\n\n"
        "**Popularity:** reach in raw US ratings, with one bar for the whole store whatever the genre."
    )),
    dict(key="cohort", label="Cohort", options=list(COHORT), kind="select"),
    dict(key="threshold", label="Success threshold", options=list(THRESHOLD)),
])

gm = data.load_csv("extended", "2.8_genre_map.csv")
view = gm[(gm["mode"] == LENS[opts["lens"]]) & (gm["cohort"] == COHORT[opts["cohort"]])
          & (gm["threshold"] == THRESHOLD[opts["threshold"]])]

fig = fx.opportunity_figure(view, highlight=f["genre"])
# quadrant names left out: genres resting on few apps land in "blue ocean" (see presentation_plan.md)
names = {n.upper() for n in fx.QUADRANT_NAMES.values()}
fig.layout.annotations = [a for a in fig.layout.annotations if a.text not in names]
fig.update_layout(margin=dict(b=90))
ui.chart_card("Genre opportunity map", fig, source="2.8", height=ui.H_HERO,
              caption=f"Success = reaching the {opts['threshold'].lower()} of the store in reach "
                      f"({'estimated users' if opts['lens'] == 'Users' else 'US ratings'}) "
                      f"· {opts['cohort']} · {opts['lens']} lens")

rank = view.sort_values("success_rate", ascending=False)
table = rank.assign(**{
    "Chance of success": rank["success_rate"] * 100,
    "95 % range": [f"{lo * 100:.1f}–{hi * 100:.1f} %" for lo, hi in zip(rank["success_lo"], rank["success_hi"])],
    "Top-1 % share": rank["concentration"] * 100,
})[["genre", "Chance of success", "95 % range", "supply_active", "demand_open_per_active_app",
    "Top-1 % share", "quality_bar", "n_cohort"]]
table.columns = ["Genre", "Chance of success", "95 % range", "Active apps", "Open demand / app",
                 "Top-1 % share", "Quality bar", "Apps in sample"]
table["Open demand / app"] = table["Open demand / app"].round().astype("Int64")
table["Active apps"] = table["Active apps"].round().astype("Int64")
config = {
    "Apps in sample": st.column_config.NumberColumn(format="localized"),
    "Active apps": st.column_config.NumberColumn(format="localized"),
    "Open demand / app": st.column_config.NumberColumn(format="localized"),
    "Chance of success": st.column_config.NumberColumn(format="%.1f %%"),
    "Quality bar": st.column_config.NumberColumn(format="%.2f ★"),
    "Top-1 % share": st.column_config.NumberColumn(format="%.0f %%", alignment="left"),
}

a, b = st.columns(2, gap="medium")
with a:
    ui.table_card("Genre ranking", table, source="2.8", height=ui.H_FULL, variant="open",
                  caption="Sorted by chance of success · follows the map filters · fewer than ~100 apps "
                          "in sample = wide range, read with care", column_config=config,
                  highlight_col="Genre", highlight_value=f["genre"])
gap = sc.store_gap_by_genre(data.load_csv("staging", "store_gap_random.csv"), f["genre"], only_robust=True,
                             top_android=3)
# half-width card: wrap the footnote and move it below the (long) axis title
gap.update_layout(margin=dict(b=120))
gap.layout.annotations[-1].update(
    y=-0.2, text="Faded = difference not confirmed, don't base decisions on it<br>Solid = confirmed on unbiased random apps"
                 "<br>“Android” partly means “outside the US”")
with b:
    ui.chart_card("iOS or Android first?", gap,
                  source="2.10", height=ui.H_FULL, variant="open",
                  caption="Median gap in reach percentile (Android − iOS) of the same apps in both stores: "
                          "the store where apps of each genre do better")

# two ways to earn (2.9.4): rebuilt here so it follows the genre filter; its own colours, since blue / green
# mean the stores everywhere else in the dashboard
pts = data.load_csv("revenue_final", "2.9.4_two_ways.csv")
money = data.load_csv("revenue", "dashboard_genres.csv").set_index("genre")
chart_genre = f["genre"] if f["genre"] in money.index else None
if chart_genre:
    pts = pts[pts["genre"] == chart_genre]
two_ways = fdb.fig_two_ways(
    [[r.trackName, r.group, max(float(r.userRatingCount_us), 1.0), float(r.score)] for r in pts.itertuples()],
    "en", entry=money.loc[chart_genre, "entry_ratings"] if chart_genre else None, height=ui.H_FULL,
    colors={"A": "#bf5af2", "B": "#c98500", "C": theme.MUTED}, label_bg="rgba(22,27,34,0.85)")
two_ways.update_layout(margin=dict(l=60, b=110), legend=dict(orientation="h", x=0, y=-0.3, font_size=11))
two_ways.update_yaxes(title_standoff=8)
money_note = (f"{chart_genre} · " if chart_genre else
              ("All 12 chart genres (no US grossing chart for " + f["genre"] + ") · "
               if f["genre"] != filters.ALL_GENRES else "All 12 chart genres · "))

g5 = data.load_figure_bare("graph", "web/G5_compare.json")
G5_LABELS = ["Same genre<br>(% of recommendations)", "Big apps shown<br>next to big apps",
             "Well-rated apps shown<br>next to well-rated apps"]          # client words for the 3 bars, same order
for t in g5.data:
    t.marker.color = {"Apple": theme.APPLE, "Google Play": theme.GOOGLE}.get(t.name, t.marker.color)
    t.x = G5_LABELS[:len(t.x)]
g5.update_layout(margin=dict(b=130))
g5.add_annotation(text="Right two bars: correlation (×100) of size / rating<br>between an app and the apps "
                       "recommended next to it, not a %", xref="paper", yref="paper", x=0, y=-0.25,
                  xanchor="left", yanchor="top", showarrow=False, font=dict(size=11, color=theme.MUTED))

c, d = st.columns(2, gap="medium")
with c:
    ui.chart_card("Earning vs being downloaded", two_ways,
                  source="2.9", height=ui.H_FULL, variant="panel",
                  caption=money_note + "US top-grossing vs top-free apps · height = how much it charges like "
                                       "the apps that earn")
with d:
    ui.chart_card("How stores pick 'similar apps'", g5,
                  source="3.1", height=ui.H_FULL, variant="panel",
                  caption="By genre and popularity, not by quality · App Store vs Google Play")
