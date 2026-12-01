"""Headline numbers read from the analysis outputs. Cached, no UI."""
import streamlit as st

from core import data


def pct(x: float) -> str:
    return f"{x * 100:.0f} %"


@st.cache_data
def headline() -> dict:
    v = data.load_json("staging", "checks.json")["values"]
    conc = data.load_csv("staging", "concentration.csv")
    apple = conc[(conc["store"] == "App Store") & (conc["share_total"] == 0)]
    return dict(
        top1_apple=v["top1_ratings_apple"], top1_play=v["top1_installs_play"],
        truly_apple=v["truly_share_apple"], truly_play=v["truly_share_play"],
        no_ratings_apple=float(apple["share_apps"].max()),
    )
