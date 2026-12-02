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


def _mtime(source: str, filename: str) -> float:
    return _path(source, filename).stat().st_mtime


# The file's modification time is part of each cache key: when an analysis re-saves an output, the next run
# reads the new file instead of the cached copy (no server restart needed).
@st.cache_data
def _read_csv(source: str, filename: str, mtime: float, **kwargs) -> pd.DataFrame:
    return pd.read_csv(_path(source, filename), **kwargs)


def load_csv(source: str, filename: str, **kwargs) -> pd.DataFrame:
    return _read_csv(source, filename, _mtime(source, filename), **kwargs)


@st.cache_data
def _read_text(source: str, filename: str, mtime: float) -> str:
    return _path(source, filename).read_text(encoding="utf-8")


def load_json(source: str, filename: str):
    return json.loads(_read_text(source, filename, _mtime(source, filename)))


def _figure_text(source: str, filename: str) -> str:
    return _read_text(source, filename, _mtime(source, filename))


def load_figure(source: str, filename: str):
    """Plotly figure from a figure JSON (text cached, figure rebuilt).
    skip_invalid: JSONs saved with Plotly 5 carry template keys Plotly 6 removed (heatmapgl); ignore them."""
    return pio.from_json(_figure_text(source, filename), skip_invalid=True)


def load_figure_bare(source: str, filename: str):
    """Saved figure without its own title (the card already shows one)."""
    fig = load_figure(source, filename)
    fig.update_layout(title=None)
    return fig


_loaded: dict[str, float] = {}


def import_from(code_key: str, module_name: str):
    """Import a module from an analysis folder without copying it. Streamlit only reloads the views, so a
    module whose .py file changed since it was imported is reloaded here."""
    folder = str(CODE_DIRS[code_key])
    if folder not in sys.path:
        sys.path.insert(0, folder)
    mod = importlib.import_module(module_name)
    mtime = Path(mod.__file__).stat().st_mtime
    if _loaded.setdefault(module_name, mtime) != mtime:
        mod = importlib.reload(mod)
        _loaded[module_name] = mtime
    return mod


@st.cache_data
def genres() -> list[str]:
    try:
        df = load_csv("extended", "2.8_genre_map.csv", usecols=["genre"])
        return sorted(df["genre"].dropna().unique().tolist())
    except FileNotFoundError:
        return FALLBACK_GENRES
