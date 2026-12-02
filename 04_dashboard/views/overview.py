import streamlit as st

from core import components as ui, data, filters, metrics, theme

sc = data.import_from("staging", "staging_charts")
m = metrics.headline()
pct, count = metrics.pct, metrics.count
f = filters.get()
ui.page_header("Overview", "How success is distributed across the catalogue")

store = f["store"]
if store == "App Store":
    top1 = dict(value=pct(m["top1_apple"]), sub="of US ratings")
    entry = dict(value=f"{count(m['entry1_apple'])} ratings",
                 sub=f"US ratings · top 10 % from {count(m['entry10_apple'])}")
    truly_sub = f"{m['truly_apple'] * 100:.1f} % App Store"
elif store == "Google Play":
    top1 = dict(value=pct(m["top1_play"]), sub="of worldwide installs")
    entry = dict(value=f"{count(m['entry1_play'])} installs",
                 sub=f"top 10 % from {count(m['entry10_play'])} installs")
    truly_sub = f"{m['truly_play'] * 100:.1f} % Google Play"
else:
    top1 = dict(value=f"{pct(m['top1_apple'])} · {pct(m['top1_play'])}",
                sub="of US ratings (App Store) · of installs (Play)")
    entry = dict(value=f"{count(m['entry1_apple'])} · {count(m['entry1_play'])}",
                 sub="US ratings (App Store) · installs (Play)")
    truly_sub = f"{m['truly_apple'] * 100:.1f} % App Store · {m['truly_play'] * 100:.1f} % Play"


def focus_genre(fig, genre, col=4):
    """Highlight one genre's points (genre = customdata[col]); returns (apps in genre, of them truly successful),
    or None if the saved figure has no genre column (JSON older than 3.1's genre export)."""
    if not fig.data or len(fig.data[0].customdata[0]) <= col:
        return None
    n = hit = 0
    for t in fig.data:
        on = [c[col] == genre for c in t.customdata]
        t.marker.opacity = [0.9 if o else 0.07 for o in on]
        t.marker.size = [8 if o else 4 for o in on]
        n += sum(on)
        hit += sum(on) if t.name.startswith("Truly successful") else 0
    return n, hit

ui.kpi_row([
    dict(label="Apps analysed", value="45,217", sub="App Store + 16,937 matched on Play"),
    dict(label="Top 1 % share", **top1),
    dict(label="Top 1 % starts at", **entry),
    dict(label="Truly successful", value="~1 in 10", sub=truly_sub),
])
st.write("")

a, b = st.columns([7, 5], gap="medium")
with a:
    quad = data.load_figure_bare("graph", "web/Q_quadrants.json")
    cap = "Google Play · random apps with ratings · percentiles within each genre"
    if f["genre"] != filters.ALL_GENRES:
        res = focus_genre(quad, f["genre"])
        if res is None:
            cap += " · re-run 3.1 §5.1 to enable the genre filter here"
        else:
            n, hit = res
            cap = (f"{f['genre']}: {n} apps, {hit / n:.0%} truly successful · Google Play random sample" if n
                   else f"No {f['genre']} apps in the Google Play random sample")
    ui.chart_card("Reach vs quality", quad, source="3.1", caption=cap, height=ui.H_HERO)
with b:
    conc = theme.compact(sc.top_share_curve(data.load_csv("staging", "top_share.csv"), f["store"]))
    conc.update_xaxes(title=None)
    conc.update_yaxes(title=None)
    conc.update_layout(legend=dict(x=0.99, y=0.02, xanchor="right", yanchor="bottom"))
    ui.chart_card("A few apps take almost everything", conc, source="2.2 §7.2", height=ui.H_STACK,
                  caption="Share of US ratings / installs held by the top x % of apps (log scale)")
    win = theme.compact(sc.winners_vs_typical(data.load_csv("staging", "winners_by_genre.csv"),
                                              f["store"], top=6), legend_inside=False)
    win.update_layout(showlegend=False)
    win.update_xaxes(title=None)
    ui.chart_card("Winners vs the typical app", win, source="2.2 §8.7", height=ui.H_STACK,
                  variant="open", caption="Genre share among winners ÷ share in the catalogue (1 = same)")
# Not "truly successful by genre": that label ranks apps within their own genre, so every genre gets a similar
# share by construction. Chance of success compares genres on one store-wide bar.
ui.chart_card("Chance of success by genre",
              sc.success_by_genre(data.load_csv("extended", "2.8_genre_map.csv"), f["store"], f["genre"]),
              source="2.8", height=ui.H_FULL, variant="open",
              caption="Share of App Store apps launched 2022–2025 that reach the top 5 % of the store "
                      "· bars = 95 % range")

ui.section("Takeaways")
ui.insight_row([
    f"The top 1 % of apps hold {pct(m['top1_apple'])} of US ratings",
    f"Entering the top 1 % takes about {count(m['entry1_apple'])} US ratings "
    f"({count(m['entry1_play'])} installs on Play)",
    "Only ~1 in 10 apps is both widely used and well rated",
])
