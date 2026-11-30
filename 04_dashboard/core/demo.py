"""Synthetic DEMO figures (seeded). Delete each function when its real chart arrives.
Heights are set by components.chart_card, not here."""
import numpy as np
import plotly.graph_objects as go

from core import data, theme

SEED = 7
ALL = "All genres"
DASH = dict(color=theme.MUTED, dash="dash", width=1)
NOGRID = dict(gridcolor="rgba(0,0,0,0)")
DIM = "#4b5563"


def _rng(extra: int = 0) -> np.random.Generator:
    return np.random.default_rng(SEED + extra)


def _stores(store: str) -> list[str]:
    return list(theme.STORE_COLORS) if store == "Both" else [store]


def _pick(genre: str, n: int = 12) -> list[str]:
    """First n genres, making sure the selected one is included."""
    names = data.genres()[:n]
    if genre != ALL and genre in data.genres() and genre not in names:
        names[-1] = genre
    return names


def _hl(names, genre, on=theme.ACCENT, off=DIM):
    return [on if genre in (ALL, g) else off for g in names]


def concentration_curve(store: str = "Both") -> go.Figure:
    x = np.linspace(0, 1, 101)
    fig = go.Figure(go.Scatter(x=x, y=x, mode="lines", name="Equal share", hoverinfo="skip",
                               line=DASH))
    for name, k in zip(theme.STORE_COLORS, (7.0, 9.0)):
        if name in _stores(store):
            y = (np.exp(k * x) - 1) / (np.exp(k) - 1)
            fig.add_trace(go.Scatter(
                x=x, y=y, mode="lines", name=name, line=dict(color=theme.STORE_COLORS[name], width=3),
                hovertemplate="Bottom %{x:.0%} of apps · %{y:.0%} of ratings<extra>" + name + "</extra>"))
    fig.update_layout(xaxis=dict(title="Share of apps", tickformat=".0%"),
                      yaxis=dict(title="Share of ratings", tickformat=".0%"))
    return fig


def reach_quality_quadrants(store: str = "Both") -> go.Figure:
    rng = _rng(1)
    fig = go.Figure()
    for name in theme.STORE_COLORS:
        x = rng.uniform(0, 100, 150)
        y = np.clip(3.2 + 0.012 * x + rng.normal(0, 0.6, 150), 1, 5)
        if name in _stores(store):
            fig.add_trace(go.Scatter(
                x=x, y=y, mode="markers", name=name, opacity=0.7,
                marker=dict(size=7, color=theme.STORE_COLORS[name], line=dict(width=0)),
                hovertemplate="Reach p%{x:.0f} · rating %{y:.1f}<extra>" + name + "</extra>"))
    fig.add_vline(x=50, line=DASH)
    fig.add_hline(y=3.8, line=DASH)
    for tx, ty, xa, ya, text in [(.01, .99, "left", "top", "Hidden gems"), (.99, .99, "right", "top", "Hits"),
                                 (.01, .01, "left", "bottom", "Struggling"),
                                 (.99, .01, "right", "bottom", "Popular but weak")]:
        fig.add_annotation(x=tx, y=ty, xref="paper", yref="paper", text=text, showarrow=False,
                           xanchor=xa, yanchor=ya, font=dict(size=11, color=theme.MUTED))
    fig.update_layout(xaxis=dict(title="Reach (percentile)", range=[0, 100]),
                      yaxis=dict(title="Reliable rating", range=[1, 5.05]))
    return fig


def success_by_genre(store: str = "Both", genre: str = ALL) -> go.Figure:
    names = data.genres()
    share = _rng(len(store)).uniform(0.04, 0.2, len(names))
    order = np.argsort(-share)
    names, share = [names[i] for i in order], share[order]
    fig = go.Figure(go.Bar(
        x=names, y=share,
        marker_color=_hl(names, genre) if genre != ALL else theme.ACCENT,
        hovertemplate="%{x} · %{y:.0%} truly successful<extra></extra>"))
    fig.add_hline(y=float(share.mean()), line=DASH, annotation_text="Average",
                  annotation_position="top right", annotation_font=dict(size=10, color=theme.MUTED))
    fig.update_layout(yaxis=dict(tickformat=".0%", title="Share of truly successful apps"),
                      xaxis=dict(NOGRID, tickangle=-40, tickfont=dict(size=10), automargin=True),
                      bargap=0.25)
    return fig


def winners_vs_typical(store: str = "Both") -> go.Figure:
    feats = ["Updated last 3 months", "Has IAP", "Has video", "Languages > 5", "Free",
             "Description > 2k chars"]
    rng = _rng(len(store) + 3)
    base = rng.uniform(0.15, 0.6, 6)
    win = np.clip(base + rng.uniform(0.05, 0.3, 6), 0, 0.95)
    xs, ys = [], []
    for f, a, b in zip(feats, base, win):
        xs += [a, b, None]
        ys += [f, f, None]
    fig = go.Figure(go.Scatter(x=xs, y=ys, mode="lines", hoverinfo="skip", showlegend=False,
                               line=dict(color=theme.BORDER, width=3)))
    for name, vals, c in [("Catalogue", base, theme.COLORWAY[0]), ("Winners", win, theme.COLORWAY[1])]:
        fig.add_trace(go.Scatter(x=vals, y=feats, mode="markers", name=name,
                                 marker=dict(size=11, color=c),
                                 hovertemplate="%{y} · %{x:.0%}<extra>" + name + "</extra>"))
    fig.update_layout(xaxis=dict(tickformat=".0%", title="Share of apps"),
                      yaxis=dict(NOGRID, autorange="reversed"))
    return fig


def importance_bars(lens: str = "Reach") -> go.Figure:
    names = ["Rating count (early)", "Update recency", "Genre", "Screenshots",
             "Languages", "Price", "Description length", "In-app purchases"]
    vals = np.sort(_rng(len(lens)).uniform(0.04, 0.3, len(names)))
    fig = go.Figure(go.Bar(
        x=vals, y=names, orientation="h", marker_color=theme.ACCENT,
        hovertemplate="%{y} · %{x:.0%} importance for " + lens.lower() + "<extra></extra>"))
    fig.update_layout(xaxis=dict(tickformat=".0%", title="Importance"), yaxis=NOGRID)
    return fig


def binned_means(store: str = "Both") -> go.Figure:
    bins = ["0-1", "1-3", "3-6", "6-12", "12-24", "24+"]
    rng = _rng()
    fig = go.Figure()
    for name, base in zip(theme.STORE_COLORS, (4.2, 3.6)):
        mean = base - np.arange(6) * rng.uniform(0.35, 0.5)
        ci = rng.uniform(0.15, 0.4, 6)
        if name in _stores(store):
            c = theme.STORE_COLORS[name]
            fig.add_trace(go.Scatter(
                x=bins, y=mean, name=name, mode="lines+markers", line=dict(color=c, width=2),
                error_y=dict(type="data", array=ci, color=c, thickness=1.5),
                hovertemplate="%{x} months · reach index %{y:.1f}<extra>" + name + "</extra>"))
    fig.update_layout(xaxis=dict(title="Months since last update"), yaxis=dict(title="Mean reach (index)"))
    return fig


def topic_bars() -> go.Figure:
    topics = ["Bugs & crashes", "Ads", "Price", "Design", "Features", "Support", "Battery"]
    rng = _rng()
    share, stars = np.sort(rng.uniform(0.04, 0.3, len(topics)))[::-1], rng.uniform(1.8, 4.6, len(topics))
    fig = go.Figure(go.Bar(
        x=share, y=topics, orientation="h", customdata=stars,
        marker=dict(color=stars, colorscale=theme.SEQUENTIAL, cmin=1, cmax=5,
                    colorbar=dict(title="Stars", thickness=8, len=0.8)),
        hovertemplate="%{y} · %{x:.0%} of reviews · %{customdata:.1f} stars<extra></extra>"))
    fig.update_layout(xaxis=dict(title="Share of reviews", tickformat=".0%"),
                      yaxis=dict(NOGRID, autorange="reversed"))
    return fig


def neglect_bars() -> go.Figure:
    groups = ["Android neglected", "iOS neglected", "Both stale"]
    fig = go.Figure(go.Bar(
        x=groups, y=[-0.18, -0.09, -0.31], marker_color=[theme.GOOGLE, theme.APPLE, theme.MUTED],
        error_y=dict(type="data", array=[0.05, 0.04, 0.07], color=theme.TEXT_2, thickness=1.5),
        hovertemplate="%{x} · %{y:+.2f} stars vs both current<extra></extra>"))
    fig.update_layout(yaxis=dict(title="Rating change (stars)"), xaxis=NOGRID)
    return fig


def opportunity_scatter(genre: str = ALL) -> go.Figure:
    names = data.genres()
    rng = _rng()
    n = len(names)
    demand, success, supply = rng.uniform(1, 10, n), rng.uniform(0.03, 0.3, n), rng.uniform(10, 60, n)
    top5 = set(np.argsort(-(demand * success))[:5])
    labels = [g if (i in top5 or g == genre) else "" for i, g in enumerate(names)]
    fig = go.Figure(go.Scatter(
        x=demand, y=success, mode="markers+text", text=labels, textposition="top center",
        textfont=dict(color=theme.TEXT_2, size=11), customdata=names,
        marker=dict(size=supply, sizemode="area", sizeref=2 * supply.max() / 34**2,
                    color=_hl(names, genre, theme.ACCENT, theme.BORDER), opacity=0.85, line=dict(width=0)),
        hovertemplate="%{customdata} · demand %{x:.1f} · success rate %{y:.0%}<extra></extra>"))
    fig.add_vline(x=float(np.median(demand)), line=DASH)
    fig.add_hline(y=float(np.median(success)), line=DASH)
    fig.update_layout(xaxis=dict(title="Demand (index)"), yaxis=dict(title="Success rate", tickformat=".0%"))
    return fig


def earn_vs_download(genre: str = ALL) -> go.Figure:
    names = _pick(genre)
    vals = _rng(5).uniform(0.05, 0.6, len(names))
    order = np.argsort(vals)
    names, vals = [names[i] for i in order], vals[order]
    fig = go.Figure(go.Bar(
        x=vals, y=names, orientation="h", marker_color=_hl(names, genre),
        hovertemplate="%{y} · %{x:.0%} of top-grossing are also top-free<extra></extra>"))
    fig.update_layout(xaxis=dict(tickformat=".0%", title="% also top-free"),
                      yaxis=dict(NOGRID, tickfont=dict(size=10)), bargap=0.25)
    return fig


def store_gap_bars(genre: str = ALL) -> go.Figure:
    names = _pick(genre)
    gap = _rng().normal(0.1, 0.25, len(names))
    order = np.argsort(gap)
    gap, names = gap[order], [names[i] for i in order]
    colors = [(theme.GOOGLE if g >= 0 else theme.APPLE) if genre in (ALL, n) else DIM
              for g, n in zip(gap, names)]
    fig = go.Figure(go.Bar(
        x=gap, y=names, orientation="h", marker_color=colors,
        hovertemplate="%{y} · Play rates %{x:+.2f} stars vs App Store<extra></extra>"))
    fig.add_vline(x=0, line=dict(color=theme.DIVERGING[1], width=1.5))
    fig.update_layout(xaxis=dict(title="Gap (Play − iOS)"),
                      yaxis=dict(NOGRID, tickfont=dict(size=10)), bargap=0.25)
    return fig


def store_fit_indicator(genre: str = ALL) -> go.Figure:
    v = (sum(map(ord, genre)) % 100) / 50 - 1  # -1 = iOS, +1 = Android
    fig = go.Figure()
    fig.add_shape(type="rect", x0=-1, x1=0, y0=-.25, y1=.25, fillcolor=theme.APPLE, opacity=0.55, line_width=0)
    fig.add_shape(type="rect", x0=0, x1=1, y0=-.25, y1=.25, fillcolor=theme.GOOGLE, opacity=0.55, line_width=0)
    fig.add_trace(go.Scatter(x=[v], y=[0], mode="markers", showlegend=False,
                             marker=dict(size=16, color=theme.TEXT, symbol="diamond"),
                             hovertemplate="Fit score %{x:+.2f}<extra></extra>"))
    for x, t, a in [(-1, "iOS", "left"), (1, "Android", "right")]:
        fig.add_annotation(x=x, y=.55, text=t, showarrow=False, xanchor=a, font=dict(size=12, color=theme.TEXT_2))
    fig.update_layout(xaxis=dict(visible=False, range=[-1.02, 1.02]), yaxis=dict(visible=False, range=[-1, 1]),
                      margin=dict(l=8, r=8, t=8, b=8))
    return fig


def network_placeholder() -> go.Figure:
    rng = _rng()
    n = 60
    comm = rng.integers(0, 3, n)
    pos = np.array([[0, 0], [3, 1], [1, 3.2]])[comm] + rng.normal(0, 0.7, (n, 2))
    ex, ey = [], []
    for i in range(n):
        for j in rng.choice(np.where(comm == comm[i])[0], 2):
            ex += [pos[i, 0], pos[j, 0], None]
            ey += [pos[i, 1], pos[j, 1], None]
    fig = go.Figure(go.Scatter(x=ex, y=ey, mode="lines", hoverinfo="skip",
                               line=dict(color=theme.BORDER, width=0.7)))
    for c in range(3):
        m = comm == c
        fig.add_trace(go.Scatter(x=pos[m, 0], y=pos[m, 1], mode="markers",
                                 hovertemplate="Community " + "ABC"[c] + "<extra></extra>",
                                 marker=dict(size=9, color=theme.COLORWAY[c], line=dict(width=0))))
    fig.update_layout(showlegend=False, xaxis=dict(visible=False), yaxis=dict(visible=False))
    return fig


def gauge(prob: float) -> go.Figure:
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=prob * 100, number=dict(suffix=" %", font=dict(color=theme.TEXT)),
        gauge=dict(axis=dict(range=[0, 100], tickcolor=theme.MUTED), bar=dict(color=theme.ACCENT),
                   bgcolor=theme.SURFACE_2, borderwidth=0, steps=[dict(range=[0, 100], color=theme.SURFACE_2)])))
    fig.update_layout(margin=dict(l=36, r=36, t=24, b=8))
    return fig
