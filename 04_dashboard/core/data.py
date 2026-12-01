"""Cached loaders. Read outputs of other folders; never copy data here."""
import importlib
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.io as pio
import streamlit as st

from core.paths import CODE_DIRS, SOURCES

FALLBACK_GENRES = [
    "Book", "Business", "Education", "Entertainment", "Finance", "Food & Drink",
    "Games", "Health & Fitness", "Lifestyle", "Medical", "Music", "Navigation",
    "News", "Photo & Video", "Productivity", "Reference", "Shopping",
    "Social Networking", "Sports", "Travel", "Utilities",
]


def _path(source: str, filename: str) -> Path:
    path = SOURCES[source] / filename
    if not path.exists():
        raise FileNotFoundError(f"Expected file not found: {path}")
    return path


@st.cache_data
def load_csv(source: str, filename: str, **kwargs) -> pd.DataFrame:
    return pd.read_csv(_path(source, filename), **kwargs)


@st.cache_data
def load_json(source: str, filename: str):
    return json.loads(_path(source, filename).read_text(encoding="utf-8"))


@st.cache_data
def _figure_text(source: str, filename: str) -> str:
    return _path(source, filename).read_text(encoding="utf-8")


def load_figure(source: str, filename: str):
    """Plotly figure from a figure JSON (text cached, figure rebuilt).
    skip_invalid: JSONs saved with Plotly 5 carry template keys Plotly 6 removed (heatmapgl); ignore them."""
    return pio.from_json(_figure_text(source, filename), skip_invalid=True)


def load_figure_bare(source: str, filename: str):
    """Saved figure without its own title (the card already shows one)."""
    fig = load_figure(source, filename)
    fig.update_layout(title=None)
    return fig


def import_from(code_key: str, module_name: str):
    """Import a module from an analysis folder without copying it."""
    folder = str(CODE_DIRS[code_key])
    if folder not in sys.path:
        sys.path.insert(0, folder)
    return importlib.import_module(module_name)


@st.cache_data
def genres() -> list[str]:
    try:
        df = load_csv("extended", "2.8_genre_map.csv", usecols=["genre"])
        return sorted(df["genre"].dropna().unique().tolist())
    except FileNotFoundError:
        return FALLBACK_GENRES
