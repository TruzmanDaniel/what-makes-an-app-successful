import streamlit as st

from core import components as ui, data, demo

ui.page_header("Simulator", "Estimate the chance your app succeeds")

FREQ = ["Weekly", "Monthly", "Quarterly", "Yearly or less"]
FREQ_BONUS = dict(zip(FREQ, [0.12, 0.08, 0.02, -0.06]))


def demo_probability(p: dict) -> float:
    """Transparent toy heuristic, NOT a model."""
    prob = 0.10 + FREQ_BONUS[p["freq"]]
    prob += 0.002 * p["shots"] + 0.003 * p["langs"]
    prob -= 0.01 * min(p["price"], 10)
    prob += 0.03 if p["iap"] else 0
    prob -= 0.03 if p["ads"] else 0
    prob += 0.02 if p.get("video") else 0
    return min(max(prob, 0.01), 0.95)


st.session_state.setdefault("sim_prob", demo_probability(
    dict(freq="Monthly", shots=5, langs=3, price=0.0, iap=False, ads=False, video=False)))
st.session_state.setdefault("sim_genre", data.genres()[0])

left, right = st.columns([1, 2], gap="medium")
with left:
    with st.container(key="panel-your-app"):
        st.markdown('<div class="card-title"><span class="name">Your app</span></div>',
                    unsafe_allow_html=True)
        with st.form("sim_form", border=False):
            genre = st.selectbox("Genre", data.genres())
            price = st.number_input("Price (USD)", 0.0, 100.0, 0.0, 0.5)
            iap = st.toggle("In-app purchases")
            ads = st.toggle("Ads")
            video = st.toggle("Promo video")
            freq = st.selectbox("Update frequency", FREQ, index=1)
            shots = st.slider("Screenshots", 0, 10, 5)
            langs = st.slider("Languages", 1, 40, 3)
            if st.form_submit_button("Estimate", type="primary", width="stretch"):
                st.session_state["sim_genre"] = genre
                st.session_state["sim_prob"] = demo_probability(
                    dict(freq=freq, shots=shots, langs=langs, price=price, iap=iap, ads=ads, video=video))
genre = st.session_state["sim_genre"]
with right:
    g, k = st.columns([3, 2], gap="medium")
    with g:
        ui.chart_card("Chance of success", demo.gauge(st.session_state["sim_prob"]), demo=True,
                      height=ui.H_3COL, caption="Model coming soon")
    with k:
        ui.kpi_stack([
            dict(label="Reach in your genre", value="Top 12 %", sub="Demo value", demo=True),
            dict(label="Rating bar in your genre", value="4.5 ★", sub="Demo value", demo=True),
            dict(label="Competition", value="High", sub="Demo value", demo=True),
        ])
    a, b = st.columns(2, gap="medium")
    with a:
        ui.placeholder_card("What moves your chance", "model · SHAP", "Drivers for this app",
                            height=200, variant="open")
    with b:
        ui.chart_card("Better on iOS or Android?", demo.store_fit_indicator(genre),
                      source="2.10", demo=True, height=200, variant="open")
