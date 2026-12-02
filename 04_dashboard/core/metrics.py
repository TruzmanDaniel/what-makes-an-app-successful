"""Headline numbers read from the analysis outputs. Cached, no UI."""
import streamlit as st

from core import data


def pct(x: float) -> str:
    return f"{x * 100:.0f} %"


def count(x: float) -> str:
    """6922 -> '6.9K', 8529119 -> '8.5M'."""
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if x >= div:
            return f"{x / div:.1f}".rstrip("0").rstrip(".") + suf
    return f"{x:.0f}"


@st.cache_data
def headline() -> dict:
    v = data.load_json("staging", "checks.json")["values"]
    th = data.load_csv("staging", "entry_thresholds.csv").set_index(["store", "top"])["min_value"]
    return dict(
        top1_apple=v["top1_ratings_apple"], top1_play=v["top1_installs_play"],
        truly_apple=v["truly_share_apple"], truly_play=v["truly_share_play"],
        # minimum US ratings / installs to be in the top 1 % and top 10 % of the weighted catalogue
        entry1_apple=th[("App Store", 0.01)], entry1_play=th[("Google Play", 0.01)],
        entry10_apple=th[("App Store", 0.1)], entry10_play=th[("Google Play", 0.1)],
    )
