"""Interactive Plotly charts for the dashboard, built only from the saved tables in output/.

Usage (e.g. in Streamlit):
    import charts
    t = charts.load_tables()                      # or pass your own path
    genre = st.selectbox("Genre", charts.genres(t))
    st.plotly_chart(charts.slopegraph(t["groups"], genre))
    st.plotly_chart(charts.gap_chart(t["groups"], genre))
    st.plotly_chart(charts.lag_curve(t["lag_curve"], genre))

Every function takes a genre ("All genres" or a genre name) and, for the group charts, the neglect threshold
("> 6 months" or "> 1 year"). Cells with fewer than 20 apps are drawn faded and marked "few apps".
"""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

OUT = Path(__file__).resolve().parent / "output"
ALL = "All genres"
APPLE, GOOGLE = "#0a84ff", "#34a853"   # store colours used across the project
GROUP_COLOR = {"both current": "#636366", "Android neglected": GOOGLE, "iOS neglected": APPLE, "both stale": "#aeaeb2"}
FONT = dict(family="Inter, Arial, sans-serif", size=13)


def load_tables(out=OUT):
    out = Path(out)
    return {name: pd.read_csv(out / f"{name}.csv") for name in ("groups", "lag_curve", "genre_counts")}


def genres(tables):
    """Genres available for the filter: 'All genres' first, then the rest alphabetically."""
    g = sorted(set(tables["groups"]["genre"]) - {ALL})
    return [ALL] + g


def _layout(fig, title, **kw):
    fig.update_layout(title=dict(text=title, x=0, font=dict(size=16)), font=FONT, template="plotly_white",
                      margin=dict(l=10, r=10, t=60, b=10), hoverlabel=dict(font_size=12), **kw)
    return fig


def _pick(groups, genre, definition):
    t = groups[(groups["genre"] == genre) & (groups["definition"] == definition)]
    if t.empty:
        raise ValueError(f"no rows for genre={genre!r}, definition={definition!r}")
    return t


def slopegraph(groups, genre=ALL, definition="> 6 months"):
    """Mean iOS rating -> mean Android rating of the same apps, one line per maintenance group."""
    t = _pick(groups, genre, definition)
    fig = go.Figure()
    for r in t.itertuples():
        color = GROUP_COLOR.get(r.group, "#8e8e93")
        few = "" if r.reliable else " (few apps)"
        fig.add_trace(go.Scatter(
            x=["App Store (iOS)", "Google Play (Android)"], y=[r.rating_ios, r.rating_android], mode="lines+markers+text",
            name=f"{r.group}{few}", line=dict(color=color, width=4 if r.group != "both current" else 3,
                                                  dash="solid" if r.reliable else "dot"),
            marker=dict(size=10), opacity=1 if r.reliable else 0.5,
            text=[f"{r.rating_ios:.2f}", f"{r.rating_android:.2f}"], textposition=["middle left", "middle right"],
            hovertemplate=(f"<b>{r.group}</b><br>%{{x}}: %{{y:.2f}}★<br>gap Android − iOS: {r.gap_mean:+.2f}★ "
                           f"[{r.gap_ci_low:+.2f}, {r.gap_ci_high:+.2f}]<br>apps: {r.n:,}<extra></extra>")))
    fig.update_yaxes(title="mean rating (★)", rangemode="normal")
    fig.update_xaxes(range=[-0.35, 1.35])
    return _layout(fig, f"Same apps, two stores: rating by maintenance · {genre} · neglected = {definition} without update",
                   legend=dict(orientation="h", y=-0.15))


def gap_chart(groups, genre=ALL, definition="> 6 months"):
    """Rating gap (Android − iOS) per group with 95 % bootstrap intervals; dashed line = both-current baseline."""
    t = _pick(groups, genre, definition)
    base = t.loc[t["group"] == "both current", "gap_mean"]
    fig = go.Figure(go.Bar(
        x=t["group"], y=t["gap_mean"], marker_color=[GROUP_COLOR.get(g, "#8e8e93") for g in t["group"]],
        marker_opacity=[1 if r else 0.45 for r in t["reliable"]],
        error_y=dict(type="data", symmetric=False, array=t["gap_ci_high"] - t["gap_mean"],
                     arrayminus=t["gap_mean"] - t["gap_ci_low"], color="#3a3a3c"),
        customdata=t[["n", "change_vs_baseline", "change_ci_low", "change_ci_high"]].to_numpy(),
        hovertemplate=("<b>%{x}</b><br>gap Android − iOS: %{y:+.2f}★<br>vs both current: %{customdata[1]:+.2f}★ "
                       "[%{customdata[2]:+.2f}, %{customdata[3]:+.2f}]<br>apps: %{customdata[0]:,}<extra></extra>")))
    if len(base):
        fig.add_hline(y=float(base.iloc[0]), line_dash="dash", line_color="#636366",
                      annotation_text="both current", annotation_position="top left")
    fig.add_hline(y=0, line_color="#c7c7cc")
    fig.update_yaxes(title="Android rating − iOS rating (★)")
    return _layout(fig, f"How much lower Play rates the same app · {genre} · neglected = {definition}", showlegend=False)


def lag_curve(lag_table, genre=ALL):
    """Rating gap across the update lag between the two versions (no thresholds), with 95 % intervals."""
    t = lag_table[lag_table["genre"] == genre]
    if t.empty:
        raise ValueError(f"no rows for genre={genre!r}")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=list(t["group"]) + list(t["group"])[::-1], y=list(t["gap_ci_high"]) + list(t["gap_ci_low"])[::-1],
                             fill="toself", fillcolor="rgba(99,99,102,0.15)", line=dict(width=0), hoverinfo="skip",
                             showlegend=False))
    fig.add_trace(go.Scatter(
        x=t["group"], y=t["gap_mean"], mode="lines+markers", line=dict(color="#3a3a3c", width=3),
        marker=dict(size=[12 if r else 7 for r in t["reliable"]],
                    color=[APPLE if str(g).startswith("iOS") else GOOGLE if str(g).startswith("Android") else "#636366"
                           for g in t["group"]]),
        customdata=t[["n"]].to_numpy(),
        hovertemplate="<b>%{x}</b><br>gap Android − iOS: %{y:+.2f}★<br>apps: %{customdata[0]:,}<extra></extra>", showlegend=False))
    fig.add_hline(y=0, line_color="#c7c7cc")
    fig.update_yaxes(title="Android rating − iOS rating (★)")
    fig.update_xaxes(title="which version is older, and by how much", tickangle=-30)
    return _layout(fig, f"The older a store's version, the worse that store rates the app · {genre}")


def counts_table(genre_counts, definition="> 6 months"):
    """Apps per genre and maintenance group (how much each genre filter can be trusted)."""
    t = genre_counts[genre_counts["definition"] == definition].drop(columns="definition")
    fig = go.Figure(go.Table(header=dict(values=list(t.columns), fill_color="#f2f2f7", align="left"),
                             cells=dict(values=[t[c] for c in t.columns], align="left")))
    return _layout(fig, f"Apps per genre and group · neglected = {definition}")
