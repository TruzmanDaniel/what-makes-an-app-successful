"""Global (sidebar) and page-level filters, persisted in session_state."""
import streamlit as st

from core import data

STORES = ["Both", "App Store", "Google Play"]
ALL_GENRES = "All genres"


def _title_block() -> None:
    st.markdown('<div class="side-title">What makes an app successful?</div>'
                '<div class="side-sub">Team 6 · UC3M</div>', unsafe_allow_html=True)


def _footer() -> None:
    st.markdown('<div class="side-foot">Data: App Store (US) + Google Play · 2026</div>',
                unsafe_allow_html=True)


def render_global(store: bool = True, genre: bool = True, genre_help: str | None = None) -> None:
    """Draw global filters; unused ones are disabled (value is kept)."""
    st.session_state.setdefault("store", "Both")
    st.session_state.setdefault("genre", ALL_GENRES)
    with st.sidebar:
        _title_block()
        st.divider()
        st.segmented_control("Store", STORES, key="store", disabled=not store,
                             format_func=lambda s: {"App Store": "Apple", "Google Play": "Play"}.get(s, s),
                             help=None if store else "Not used on this page")
        st.selectbox("Genre", [ALL_GENRES] + data.genres(), key="genre",
                     disabled=not genre,
                     help=genre_help if genre else "Not used on this page")
        _footer()


def get() -> dict:
    # segmented_control returns None if the user deselects: treat as "Both"
    return dict(store=st.session_state.get("store") or "Both",
                genre=st.session_state.get("genre", ALL_GENRES))


def page_filters(page: str, spec: list[dict]) -> dict:
    """One row of page-level controls. Keys are namespaced per page."""
    values = {}
    cols = st.columns(len(spec), gap="medium")
    for col, s in zip(cols, spec):
        key = f"{page}.{s['key']}"
        opts, kind = s["options"], s.get("kind", "segmented")
        default = s.get("default", opts[0])
        with col:
            if kind == "select":
                val = st.selectbox(s["label"], opts, index=opts.index(default), key=key,
                                   help=s.get("help"))
            else:
                widget = st.pills if kind == "pills" else st.segmented_control
                val = widget(s["label"], opts, default=default, key=key, help=s.get("help"))
        values[s["key"]] = val if val is not None else default
    return values
