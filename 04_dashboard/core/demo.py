"""Synthetic DEMO figures (seeded) still used by the Simulator page. Delete each when its real version arrives.
Heights are set by components.chart_card, not here."""
import plotly.graph_objects as go

from core import theme

ALL = "All genres"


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


def gauge(prob: float) -> go.Figure:
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=prob * 100, number=dict(suffix=" %", font=dict(color=theme.TEXT)),
        gauge=dict(axis=dict(range=[0, 100], tickcolor=theme.MUTED), bar=dict(color=theme.ACCENT),
                   bgcolor=theme.SURFACE_2, borderwidth=0, steps=[dict(range=[0, 100], color=theme.SURFACE_2)])))
    fig.update_layout(margin=dict(l=36, r=36, t=24, b=8))
    return fig
