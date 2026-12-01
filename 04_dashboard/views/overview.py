import streamlit as st

from core import components as ui, data, filters, metrics, theme

sc = data.import_from("staging", "staging_charts")
m = metrics.headline()
pct = metrics.pct
f = filters.get()
ui.page_header("Overview", "How success is distributed across the catalogue")

store = f["store"]
if store == "App Store":
    top1 = dict(value=pct(m["top1_apple"]), sub="of US ratings")
    truly_sub = f"{m['truly_apple'] * 100:.1f} % App Store"
elif store == "Google Play":
    top1 = dict(value=pct(m["top1_play"]), sub="of worldwide installs")
    truly_sub = f"{m['truly_play'] * 100:.1f} % Google Play"
else:
    top1 = dict(value=f"{pct(m['top1_apple'])} · {pct(m['top1_play'])}",
                sub="of US ratings (App Store) · of installs (Play)")
    truly_sub = f"{m['truly_apple'] * 100:.1f} % App Store · {m['truly_play'] * 100:.1f} % Play"

ui.kpi_row([
    dict(label="Apps analysed", value="45,217", sub="App Store + 16,937 matched on Play"),
    dict(label="Top 1 % share", **top1),
    dict(label="Apps with no ratings", value=pct(m["no_ratings_apple"]),
         sub="App Store catalogue (US, weighted)"),
    dict(label="Truly successful", value="~1 in 10", sub=truly_sub),
])
st.write("")

a, b = st.columns([7, 5], gap="medium")
with a:
    ui.chart_card("Reach vs quality", data.load_figure_bare("graph", "web/Q_quadrants.json"),
                  source="3.1", caption="Google Play · random apps with ratings",
                  height=ui.H_HERO)
with b:
    conc = theme.compact(sc.concentration_curve(data.load_csv("staging", "concentration.csv"), f["store"]))
    conc.update_xaxes(title=None)
    conc.update_yaxes(title=None)
    ui.chart_card("Ratings are concentrated in few apps", conc, source="2.2 §7.2", height=ui.H_STACK,
                  caption="Share of ratings / installs held by the bottom x % of apps")
    win = theme.compact(sc.winners_vs_typical(data.load_csv("staging", "winners_by_genre.csv"),
                                              f["store"], top=6), legend_inside=False)
    win.update_layout(showlegend=False)
    win.update_xaxes(title=None)
    ui.chart_card("Winners vs the typical app", win, source="2.2 §8.7", height=ui.H_STACK,
                  variant="open", caption="Genre share among winners ÷ share in the catalogue (1 = same)")
ui.chart_card("Truly successful by genre",
              sc.truly_by_genre(data.load_csv("staging", "truly_by_genre.csv"), f["store"], f["genre"]),
              source="2.2 §9.5", height=ui.H_FULL, variant="open",
              caption="Top half of its genre in age-corrected reach and in reliable rating "
                      "· dashed = store average")

ui.section("Takeaways")
nr = m["no_ratings_apple"]
ui.insight_row([
    f"The top 1 % of apps hold {pct(m['top1_apple'])} of US ratings",
    "About half of the catalogue has no rating at all" if 0.45 <= nr <= 0.55
    else f"About {pct(round(nr * 20) / 20)} of apps have no rating at all",
    "Only ~1 in 10 apps is both widely used and well rated",
])
