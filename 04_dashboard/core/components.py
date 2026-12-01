"""Reusable UI blocks. No data logic."""
import html
import re

import streamlit as st

from core import theme

# Chart heights per layout slot (columns end level in the bento rows)
H_HERO, H_STACK, H_FULL, H_2COL, H_3COL = 560, 215, 420, 340, 280


def _e(text) -> str:
    return html.escape(str(text))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def page_header(title: str, subtitle: str, icon: str | None = None) -> None:
    prefix = f"{_e(icon)} " if icon else ""
    st.markdown(
        f'<div class="page-header"><div class="title">{prefix}{_e(title)}</div>'
        f'<div class="subtitle">{_e(subtitle)}</div></div>',
        unsafe_allow_html=True)


def _stat(it: dict) -> str:
    dot = '<span class="dot"></span>' if it.get("demo") else ""
    return (f'<div class="stat"><div class="label">{_e(it["label"])}</div>'
            f'<div class="value">{_e(it["value"])}</div>'
            f'<div class="sub">{dot}{_e(it.get("sub", ""))}</div></div>')


def kpi_row(items: list[dict]) -> None:
    """One band, KPIs side by side. Item keys: label, value, sub, demo."""
    st.markdown(f'<div class="stat-strip">{"".join(_stat(i) for i in items)}</div>',
                unsafe_allow_html=True)


def kpi_stack(items: list[dict]) -> None:
    """Same band, stacked vertically."""
    st.markdown(f'<div class="stat-strip vertical">{"".join(_stat(i) for i in items)}</div>',
                unsafe_allow_html=True)


def _title_line(title: str, source: str | None, demo: bool) -> None:
    meta = ""
    if demo:
        meta += '<span class="demo"><span class="dot"></span>Demo</span>'
    if source:
        meta += f'<span class="src">{_e(source)}</span>'
    st.markdown(
        f'<div class="card-title"><span class="name">{_e(title)}</span>'
        f'<span class="meta">{meta}</span></div>', unsafe_allow_html=True)


def block(title: str, variant: str = "panel"):
    """Container: 'panel' = filled surface, 'open' = hairline on top, no fill."""
    return st.container(key=f"{variant}-{_slug(title)}")


def chart_card(title: str, fig=None, source: str | None = None, demo: bool = False,
               height: int = H_2COL, caption: str | None = None, variant: str = "panel") -> None:
    with block(title, variant):
        _title_line(title, source, demo)
        if caption:
            st.markdown(f'<div class="caption">{_e(caption)}</div>', unsafe_allow_html=True)
        if fig is not None:
            theme.show(theme.style(fig, height))


def table_card(title: str, df, source: str | None = None, height: int = H_2COL,
               caption: str | None = None, variant: str = "panel", column_config=None,
               highlight_col: str | None = None, highlight_value=None) -> None:
    with block(title, variant):
        _title_line(title, source, False)
        if caption:
            st.markdown(f'<div class="caption">{_e(caption)}</div>', unsafe_allow_html=True)
        shown = df
        if highlight_value is not None and highlight_value != "All genres" and highlight_col:
            style = (f"background-color: {theme.SURFACE_2}; color: {theme.TEXT}; font-weight: 600")
            shown = df.style.apply(
                lambda r: [style if r[highlight_col] == highlight_value else ""] * len(r), axis=1)
        st.dataframe(shown, hide_index=True, width="stretch", height=height,
                     column_config=column_config)


def placeholder_card(title: str, source: str | None = None, note: str = "",
                     height: int = H_2COL, variant: str = "panel") -> None:
    with block(title, variant):
        _title_line(title, source, False)
        st.markdown(
            f'<div class="placeholder" style="min-height:{height - 20}px">'
            f'<div><b>Coming soon</b><br>{_e(note)}</div></div>',
            unsafe_allow_html=True)


def insight_row(items: list[str]) -> None:
    cells = "".join(f'<div class="insight"><div class="num">{i:02d}</div>'
                    f'<div class="text">{_e(t)}</div></div>' for i, t in enumerate(items, 1))
    st.markdown(f'<div class="insights">{cells}</div>', unsafe_allow_html=True)


def section(title: str) -> None:
    st.markdown(f'<div class="section">{_e(title)}</div>', unsafe_allow_html=True)


def sample_note(n) -> None:
    text = f"{n:,}" if isinstance(n, (int, float)) else _e(n)
    st.markdown(f'<div class="sample-note">n = {text}</div>', unsafe_allow_html=True)
