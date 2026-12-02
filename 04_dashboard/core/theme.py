"""Design tokens + plotly template (dark, matches the repo README SVGs)."""
import re

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

BG, SURFACE, SURFACE_2, BORDER = "#0d1117", "#161b22", "#1b2433", "#2a313c"
TEXT, TEXT_2, MUTED, ACCENT = "#f0f3f6", "#b7bec8", "#7d8590", "#3987e5"

APPLE, GOOGLE = "#3987e5", "#199e70"
STORE_COLORS = {"App Store": APPLE, "Google Play": GOOGLE}
ORANGE = "#d95926"

COLORWAY = ["#3987e5", "#d95926", "#199e70", "#c98500",
            "#d55181", "#0ca30c", "#9085e9", "#e66767"]
# Sequential: low = near surface (dark), high = bright
SEQUENTIAL = ["#0f2a4a", "#184f95", "#2a78d6", "#5b9ef0", "#a9cdf7"]
# Diverging: orange <-> neutral <-> blue
DIVERGING = [ORANGE, "#4b5563", ACCENT]

FONT = "Plus Jakarta Sans, Segoe UI, Arial, sans-serif"
PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}

# Hover cards: dark, larger, medium weight; the full trace name is shown
HOVER = dict(bgcolor=SURFACE_2, bordercolor=BORDER, align="left", namelength=-1,
             font=dict(color=TEXT, family=FONT, size=14, weight=500))


def _trace_color(t) -> str | None:
    """Solid colour of a trace (marker or line), if it has a single one."""
    for part in ("marker", "line"):
        c = getattr(getattr(t, part, None), "color", None)
        if isinstance(c, str):
            return c
    return None


def _hover(fig: go.Figure) -> None:
    """Every trace's hover card uses the dark card style (Plotly would otherwise paint the
    name box with the trace colour, often semi-transparent and hard to read); the border
    keeps the trace colour so the series stays identifiable."""
    fig.update_layout(hoverlabel=HOVER)
    for t in fig.data:
        if not hasattr(t, "hoverlabel"):
            continue
        color = _trace_color(t)
        t.hoverlabel.update(bgcolor=SURFACE_2, font=HOVER["font"], namelength=-1, align="left",
                            bordercolor=color or BORDER)
        # Plotly draws the trace name in a separate side box that ignores bgcolor; move it
        # inside the card (bold, in the series colour) and drop the side box.
        tpl = getattr(t, "hovertemplate", None)
        if isinstance(tpl, str) and t.name:
            extra = re.search(r"<extra>(.*?)</extra>", tpl)
            if extra is None or extra.group(1):     # side box shown (default or custom text)
                body = tpl[:extra.start()] if extra else tpl
                span = f"<span style='color:{color}'>" if color else "<span>"
                t.hovertemplate = f"{body}<br>{span}<b>{t.name}</b></span><extra></extra>"


def _template() -> go.layout.Template:
    axis = dict(gridcolor=BORDER, gridwidth=1, zeroline=False,
                showline=False, linecolor=BORDER, ticks="")
    return go.layout.Template(layout=dict(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, color=TEXT_2, size=13),
        title=dict(x=0, xanchor="left", font=dict(size=15, color=TEXT)),
        xaxis=axis, yaxis=axis, colorway=COLORWAY,
        hoverlabel=HOVER,
        margin=dict(l=8, r=8, t=48, b=8),
        legend=dict(orientation="h", yanchor="bottom", y=1.02,
                    xanchor="left", x=0),
        bargap=0.35,
    ), data=dict(bar=[go.Bar(marker=dict(line=dict(width=0)))]))


pio.templates["appdash"] = _template()
pio.templates.default = "plotly_dark+appdash"


def show(fig: go.Figure, **kw) -> None:
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, **kw)


def compact(fig: go.Figure, legend_inside: bool = True) -> go.Figure:
    """For small slots (H_STACK): smaller fonts, tight margins, legend over the plot area."""
    fig.update_layout(font=dict(size=11), margin=dict(l=4, r=4, t=8, b=4))
    fig.update_xaxes(title_font=dict(size=11), tickfont=dict(size=10))
    fig.update_yaxes(title_font=dict(size=11), tickfont=dict(size=10))
    if legend_inside:
        fig.update_layout(legend=dict(orientation="v", x=0.01, y=0.99, xanchor="left", yanchor="top",
                                      bgcolor="rgba(0,0,0,0)", font=dict(size=10)))
    return fig


def style(fig: go.Figure, height: int | None = None) -> go.Figure:
    """Re-skin a figure (e.g. imported, built with plotly_white) to the dashboard look.
    Keeps trace colours; idempotent for our own figures."""
    fig.update_layout(template="plotly_dark+appdash", paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family=FONT, color=TEXT_2))
    fig.update_xaxes(gridcolor=BORDER, linecolor=BORDER, zeroline=False)
    fig.update_yaxes(gridcolor=BORDER, linecolor=BORDER, zeroline=False)
    _hover(fig)
    if height:
        fig.update_layout(height=height)
    return fig
