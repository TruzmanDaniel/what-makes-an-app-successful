"""Draft Streamlit page for the 2.9 dashboard: a developer tab and an investor tab.

Run from this folder:  streamlit run app_streamlit.py
Needs dashboard_apps.csv and dashboard_genres.csv (python build_dashboard_data.py).
"""
import pandas as pd
import streamlit as st

import functions_dashboard as fdb

st.set_page_config(page_title="What makes an app earn money", layout="wide")


@st.cache_data
def stats():
    return fdb.market_stats(*fdb.load_data())


def show_block(title, b):
    """One block: title, headline, details, chart, table, folded second chart."""
    st.header(title)
    st.markdown(f"**{b['headline']}**")
    for d in b["details"]:
        st.markdown(f"- {d}")
    if b["fig"] is not None:
        st.plotly_chart(b["fig"], use_container_width=True)
    if b["table"]:
        if b["table"].get("title"):
            st.caption(b["table"]["title"])
        st.dataframe(pd.DataFrame(b["table"]["rows"], columns=b["table"]["columns"]), hide_index=True,
                     use_container_width=True)
    if b.get("extra_table"):
        st.caption(b["extra_table"]["title"])
        st.dataframe(pd.DataFrame(b["extra_table"]["rows"], columns=b["extra_table"]["columns"]), hide_index=True,
                     use_container_width=True)
    if b["fig_more"] is not None:
        with st.expander(b["more_label"]):
            st.plotly_chart(b["fig_more"], use_container_width=True)


S = stats()
lang = st.sidebar.radio("Language / Idioma", ["en", "es"], horizontal=True)
es = lang == "es"
genres = sorted(S["genres"])
dev_tab, inv_tab = st.tabs(["Desarrollador" if es else "Developer", "Inversor" if es else "Investor"])

# ---------------------------------------------------------------- developer
st.sidebar.header("Tu app" if es else "Your app")
genre = st.sidebar.selectbox("Género" if es else "Genre", genres)
price = st.sidebar.number_input("Precio de descarga (USD, 0 = gratis)" if es else "Download price (USD, 0 = free)",
                                0.0, 100.0, 0.0, 0.99)
has_iap = st.sidebar.checkbox("Compras dentro de la app" if es else "In-app purchases", True)
iap_min = iap_max = None
if has_iap:
    iap_min, iap_max = st.sidebar.slider("Compra más barata y más cara (USD)" if es else
                                         "Cheapest and most expensive purchase (USD)", 0.99, 300.0, (2.99, 49.99))
has_ads = st.sidebar.checkbox("Anuncios" if es else "Ads", False)
st.sidebar.subheader("Ficha" if es else "Store page")
profile = dict(
    genre=genre, price=price, has_iap=has_iap, has_ads=has_ads, iap_min=iap_min, iap_max=iap_max,
    title_length=st.sidebar.slider("Caracteres del título" if es else "Title characters", 1, 30, 25),
    description_length=st.sidebar.slider("Caracteres de la descripción" if es else "Description characters",
                                         100, 4000, 2000, 100),
    n_screenshots=st.sidebar.slider("Capturas de iPhone" if es else "iPhone screenshots", 1, 10, 6),
    n_languages=st.sidebar.slider("Idiomas" if es else "Languages", 1, 40, 5),
    size_mb=st.sidebar.slider("Tamaño (MB)" if es else "Size (MB)", 5, 2000, 150, 5))

with dev_tab:
    R = fdb.where_is_your_app(S, profile, lang)
    st.title("¿Tu app se parece a las que facturan?" if es else "Does your app look like the apps that earn?")
    if R["main"]:
        show_block("Dos formas de ganar dinero: ¿dónde cae tu app?" if es else "Two ways to earn: where does your app fall?",
                   R["main"])
    st.divider()
    st.subheader("Más detalle · beta" if es else "More detail · beta")
    for key, (t_es, t_en) in {
            "summary": ("Resumen: tus señales", "Summary: your signals"),
            "genre": ("1 · Tu género: ¿a qué apuntas?", "1 · Your genre: what do you aim at?"),
            "charging": ("2 · ¿Cobras como las que facturan?", "2 · Do you charge like the earners?"),
            "prices": ("3 · ¿Tus precios son normales?", "3 · Are your prices normal?"),
            "listing": ("4 · ¿Tu ficha se parece a la de las que facturan?", "4 · Does your page look like the earners'?"),
    }.items():
        show_block(t_es if es else t_en, R[key])

# ---------------------------------------------------------------- investor
TRI = {"No lo sé / I don't know": None, "Sí / Yes": True, "No": False}
with inv_tab:
    st.title("¿Compro esta app? Lo que dicen sus datos" if es else "Should I buy this app? What its data says")
    st.caption("Mete los datos de la app que quieres comprar (cualquier app, no hace falta que esté en nuestra base "
               "de datos)." if es else "Type the data of the app you want to buy (any app, it does not need to be in "
               "our database).")
    c1, c2, c3 = st.columns(3)
    inp = dict(
        name=c1.text_input("Nombre (opcional)" if es else "Name (optional)"),
        genre=c1.selectbox("Género" if es else "Genre", genres, key="i_genre"),
        rank_grossing=c1.number_input("Puesto en el top de facturación (0 = no está)" if es else
                                      "Top-grossing rank (0 = not in it)", 0, 100, 0),
        rank_free=c1.number_input("Puesto en el top de gratis (0 = no está)" if es else "Top-free rank (0 = not in it)",
                                  0, 100, 0),
        ratings=c2.number_input("Valoraciones en EE. UU." if es else "US ratings", 0, 100_000_000, 5000),
        years=c2.number_input("Años en la tienda" if es else "Years on the store", 0.0, 20.0, 5.0, 0.5),
        days=c2.number_input("Días desde la última actualización" if es else "Days since the last update", 0, 5000, 30),
        price=c2.number_input("Precio de descarga (USD)" if es else "Download price (USD)", 0.0, 100.0, 0.0, 0.99),
        has_iap=TRI[c3.selectbox("¿Compras dentro?" if es else "In-app purchases?", list(TRI))],
        has_ads=TRI[c3.selectbox("¿Anuncios?" if es else "Ads?", list(TRI), key="i_ads")],
        iap_min=c3.number_input("Compra más barata ($)" if es else "Cheapest purchase ($)", 0.0, 1000.0, 2.99),
        iap_max=c3.number_input("Compra más cara ($)" if es else "Most expensive purchase ($)", 0.0, 1000.0, 49.99),
        title_length=c1.number_input("Caracteres del título" if es else "Title characters", 1, 30, 25),
        description_length=c2.number_input("Caracteres de la descripción" if es else "Description characters", 0, 4000,
                                           2000),
        n_screenshots=c3.number_input("Capturas de iPhone" if es else "iPhone screenshots", 0, 10, 6),
        n_languages=c1.number_input("Idiomas" if es else "Languages", 1, 100, 1),
        size_mb=c2.number_input("Tamaño (MB)" if es else "Size (MB)", 1, 5000, 100))
    if not inp["has_iap"]:
        inp["iap_min"] = inp["iap_max"] = None
    V = fdb.investor_view(S, inp, lang)
    if V["main"]:
        show_block("Dos formas de ganar dinero: ¿dónde cae esta app?" if es else "Two ways to earn: where does this app fall?",
                   V["main"])
    st.divider()
    st.subheader("Más detalle · beta" if es else "More detail · beta")
    for key, (t_es, t_en) in {
            "app": ("La app: ¿qué dicen sus datos?", "The app: what does its data say?"),
            "genre": ("Su género: ¿cómo es el negocio?", "Its genre: what is the business like?"),
            "peers": ("Sus rivales directas", "Its direct rivals"),
            "factories": ("Fábricas de apps en su género", "App factories in its genre"),
    }.items():
        show_block(t_es if es else t_en, V[key])
