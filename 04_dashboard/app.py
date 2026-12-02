"""Entry point: streamlit run 04_dashboard/app.py"""
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="What makes an app successful?", page_icon="📱",
                   layout="wide", initial_sidebar_state="expanded")

from core import filters, theme  # noqa: E402,F401  (theme registers the plotly template)

css = (Path(__file__).parent / "assets" / "style.css").read_text(encoding="utf-8")
st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

PAGES = [
    st.Page("views/overview.py", title="Overview", icon=":material/dashboard:",
            url_path="overview", default=True),
    st.Page("views/drivers.py", title="Drivers", icon=":material/trending_up:",
            url_path="drivers"),
    st.Page("views/market.py", title="Market", icon=":material/public:", url_path="market"),
    st.Page("views/simulator.py", title="Simulator", icon=":material/tune:", url_path="simulator"),
]

# Which global filters apply on each page
FILTERS_BY_PAGE = {
    "Overview": dict(store=True, genre=True),
    "Drivers": dict(store=True, genre=False),
    "Market": dict(store=False, genre=True, genre_help="Highlights the genre on the charts"),
    "Simulator": dict(store=False, genre=False),
}

pg = st.navigation(PAGES, position="top")
filters.render_global(**FILTERS_BY_PAGE[pg.title])
pg.run()
