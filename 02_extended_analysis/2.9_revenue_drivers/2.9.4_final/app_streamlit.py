"""Streamlit page of 2.9.4: what makes an app earn money, in four steps.

Run from this folder:  streamlit run app_streamlit.py
preview.html (python build_preview.py) shows the same page in any browser, with fixed example apps in step 4.
"""
import pandas as pd
import streamlit as st

import functions_final as ff

st.set_page_config(page_title="What makes an app earn money", layout="wide")


@st.cache_data
def data():
    return ff.load()


D = data()
lang = st.sidebar.radio("Language / Idioma", ["es", "en"], horizontal=True)
t = ff.T[lang]
es = lang == "es"
R = ff.headline_numbers(D)

st.title(t["title"])
st.caption(t["subtitle"])

# 1 · the question
st.header(t["s1"])
st.markdown(t["s1_text"])
st.dataframe(pd.DataFrame([[*t["groups"][g], R["groups"][g]["apps"]] for g in ff.GROUPS], columns=t["groups_cols"]),
             hide_index=True, use_container_width=True)

# 2 · the main chart
st.header(t["s2"])
st.markdown(f"**{t['s2_head']}**")
cols = st.columns(3)
for col, g in zip(cols, ff.GROUPS):
    r = R["groups"][g]
    col.metric(t["metric"].format(g=t["groups"][g][0]),
               t["metric_val"].format(p=round(100 * r["median_like_earners"])),
               t["metric_sub"].format(r=ff.fdb.fmt(r["median_us_ratings"], lang)), delta_color="off")
genres = sorted(D["stats"]["genres"])
genre = st.selectbox("Género" if es else "Genre", ["Todos" if es else "All", *genres])
st.plotly_chart(ff.fig_main(D, lang, None if genre in ("Todos", "All") else genre), use_container_width=True)
st.info(t["s2_read"])

# 3 · behind the height
st.header(t["s3"])
st.markdown(f"**{t['s3_head']}**")
cols = st.columns(3)
for col, key, lab in zip(cols, ["with_charging", "page_only", "genre_only"], ["auc_money", "auc_page", "auc_genre"]):
    col.metric(t[lab], t["auc_val"].format(n=round(10 * R["auc"][key])), t["auc_sub"], delta_color="off")
st.plotly_chart(ff.fig_pushes(D, lang), use_container_width=True)
st.info(t["s3_read"])

# 4 · use it: the app comes from the sidebar
st.header(t["s4"])
st.sidebar.header("Tu app" if es else "Your app")
who = st.sidebar.radio("", ["Antes de lanzar", "Para comprar"] if es else ["Before launch", "To buy"])
investor = who in ("Para comprar", "To buy")
g = st.sidebar.selectbox("Género de la app" if es else "App genre", genres, index=genres.index("Finance"))
has_iap = st.sidebar.checkbox("Compras dentro de la app" if es else "In-app purchases", not investor)
lo, hi = (st.sidebar.slider("Compra más barata y más cara (USD)" if es else "Cheapest and most expensive purchase (USD)",
                            0.99, 300.0, (4.99, 59.99)) if has_iap else (None, None))
rec = dict(genre=g, price=0, has_iap=has_iap, has_ads=st.sidebar.checkbox("Anuncios" if es else "Ads", investor),
           iap_min=lo, iap_max=hi,
           title_length=st.sidebar.slider("Caracteres del título" if es else "Title characters", 1, 30, 28),
           description_length=st.sidebar.slider("Caracteres de la descripción" if es else "Description characters",
                                                100, 4000, 2800, 100),
           n_screenshots=st.sidebar.slider("Capturas de iPhone" if es else "iPhone screenshots", 1, 10, 8),
           n_languages=st.sidebar.slider("Idiomas" if es else "Languages", 1, 40, 12),
           size_mb=st.sidebar.slider("Tamaño (MB)" if es else "Size (MB)", 5, 2000, 150, 5))
if investor:
    rec.update(name="", rank_grossing=0, rank_free=0, years=5, days=30,
               ratings=st.sidebar.number_input("Valoraciones en EE. UU." if es else "US ratings", 0, 100_000_000, 20000))
    rec = ff.fdb.app_record(D["stats"], rec, lang)
b = ff.fdb.block_main(D["stats"], rec, lang, investor=investor)
st.markdown(f"**{b['headline']}**")
for line in b["details"]:
    st.markdown(f"- {line}")
st.plotly_chart(b["fig"], use_container_width=True)

# what it means
st.header(t["concl"])
st.success("\n".join(f"- {x}" for x in t["concl_items"]))
st.warning("**" + t["limits"] + ".** " + " ".join(t["limits_items"]))
