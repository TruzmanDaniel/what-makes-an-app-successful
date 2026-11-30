"""2.9.4 · The final version of 2.9: ONE analysis, told in four steps.

  1 the question       what separates the apps that earn from the ones that are only downloaded?
  2 ★ the chart        two ways to earn: audience (x) vs how much an app looks like the earners (y, model 2.9.2)
  3 behind the height  what the model looks at, in real units, and how often it is right
  4 use it             an app before launch (orange line) and an app someone wants to buy (orange star)

Nothing heavy is recomputed here: it reads the outputs of 2.9.2 (scores, effects, AUC) and the dashboard data, and
reuses the chart and the scoring of ../2.9.1_dashboard/functions_dashboard.py, so the notebook, the Streamlit page
and the preview always show the same thing. Associations, not effects; one day of US charts; positions, not dollars.
"""
import json
import sys
from pathlib import Path

import plotly.graph_objects as go

HERE = Path(__file__).resolve().parent
REV = HERE.parent
OUT = HERE / "output"
ML_OUT = REV / "2.9.2_ml_model" / "output"
sys.path.insert(0, str(REV / "2.9.1_dashboard"))
import functions_dashboard as fdb  # noqa: E402

GROUPS = ["A", "B", "C"]

# what pushes the height: (variable in the effects table, label key, how to rescale the odds for a readable unit)
PUSHES = [("has_iap_google", "iap", 1), ("iap_max_google", "max", 1), ("description_length", "desc", 1),
          ("title_length", "title", 10), ("size_mb", "size", 1), ("has_ads_google", "ads", 1)]

# example apps of step 4 (the same as the dashboard's examples)
DEV_EXAMPLE = dict(genre="Finance", price=0, has_iap=True, has_ads=False, iap_min=4.99, iap_max=59.99,
                   title_length=28, description_length=2800, n_screenshots=8, n_languages=12, size_mb=150)
INV_EXAMPLE = dict(name="", genre="Finance", rank_grossing=0, rank_free=0, ratings=20000, years=6, days=200, price=0,
                   has_iap=False, has_ads=True, iap_min=None, iap_max=None, title_length=22, description_length=1800,
                   n_screenshots=5, n_languages=3, size_mb=60)

T = {
    "en": {
        "title": "What makes an app earn money?",
        "subtitle": "US App Store, 12 genres, one day of charts (22 Nov 2026). Notebook 2.9 in one analysis.",
        "s1": "1 · The question",
        "s1_text": "Two kinds of successful app share the US charts: the ones that **earn** (top-grossing) and the ones "
                   "that are **downloaded** (top-free). What separates them?",
        "groups_cols": ["Group", "What it is", "Apps"],
        "groups": {"A": ("A · Only earn", "top-grossing of its genre, not top-free"),
                   "B": ("B · Earn and download", "in both charts"),
                   "C": ("C · Only download", "top-free of its genre, not top-grossing")},
        "s2": "2 · ★ Two ways to earn",
        "s2_head": "What sets the apps that earn apart is how high they sit, not how big they are.",
        "metric": "{g}: typical app", "metric_val": "{p} %", "metric_sub": "like the earners · {r} US ratings",
        "s2_read": "**How to read it.** Each dot is a US chart app: purple = only earns, blue = earns and is "
                   "downloaded, green = only downloaded; the big dots are the typical app of each group. Further "
                   "right, more audience (US ratings); higher, more like the earners in how it charges and its store "
                   "page (model 2.9.2). Purple and blue are both high although one is small and the other huge; green "
                   "is low although it is big. Top left: earns small; top right: earns big; bottom right: a big "
                   "audience that does not charge like the earners.",
        "s2_title": "Two ways to earn: what matters is how you charge, not how big you are",
        "s3": "3 · Behind the height: what the model looks at",
        "s3_head": "Charging inside the app is almost everything; the store page adds a little.",
        "auc_money": "with how it charges", "auc_page": "store page only", "auc_genre": "genre only",
        "auc_val": "{n} of 10", "auc_sub": "pairs told apart",
        "s3_read": "**How to read it.** Each bar is how many times the odds of being an earner multiply when the app "
                   "has that feature (or doubles it), with everything else fixed. Purple, to the right of ×1 = more "
                   "like the earners; green, to the left = more like the download-only apps. The axis is logarithmic. "
                   "\"Pairs told apart\" = take one earner and one download-only app at random: how often the model "
                   "gives the higher score to the earner (5 of 10 = a coin toss).",
        "push": {"iap": "in-app purchases (yes)", "max": "most expensive purchase (each time it doubles)",
                 "desc": "description (each time it doubles)", "title": "title (10 more characters)",
                 "size": "size in MB (each time it doubles)", "ads": "ads (yes)"},
        "push_title": "What moves an app up or down: odds of being an earner, multiplied by",
        "s4": "4 · Use it: where does an app fall?",
        "s4_text": "In the dashboard anyone types an app's data and sees it on the chart. Two examples:",
        "dev_ex": "Before launch: a Finance app that charges $4.99–$59.99 inside the app, no ads",
        "inv_ex": "To buy: a Finance budget app with 20,000 ratings, ads only, in no chart",
        "s4_input": "Streamlit: these come from the inputs on the left (here, fixed examples).",
        "concl": "What it means",
        "concl_items": [
            "**You do not need to be huge to earn:** the typical app that only earns has 7 times fewer ratings than the "
            "typical download-only app.",
            "**You earn by charging inside the app:** 95 % of the apps that only earn have in-app purchases, against "
            "21 % of the download-only ones. Ads do not help (×0.43).",
            "**The store page adds a little:** lighter apps with longer descriptions and titles look more like the "
            "earners, but the page alone tells them apart in only 3 of 4 pairs.",
            "**For a buyer, bottom right is the target:** a big audience that does not charge like the earners.",
        ],
        "limits": "Limits",
        "limits_items": [
            "Associations, not effects: earners look like this; doing it does not make you earn.",
            "One day of US charts, 12 genres, apps already in a top 100. The chart gives positions, not dollars.",
            "How an app charges comes from its Google Play listing (about 70 % of the apps).",
        ],
    },
    "es": {
        "title": "¿Qué hace que una app gane dinero?",
        "subtitle": "App Store de EE. UU., 12 géneros, un día de rankings (22 nov 2026). El cuaderno 2.9 en un solo "
                    "análisis.",
        "s1": "1 · La pregunta",
        "s1_text": "En los rankings de EE. UU. conviven dos tipos de éxito: las apps que **facturan** (top de "
                   "facturación) y las que **se descargan** (top de gratis). ¿Qué las separa?",
        "groups_cols": ["Grupo", "Qué es", "Apps"],
        "groups": {"A": ("A · Solo factura", "en el top de facturación de su género, no en el de gratis"),
                   "B": ("B · Factura y se descarga", "en los dos rankings"),
                   "C": ("C · Solo se descarga", "en el top de gratis de su género, no en el de facturación")},
        "s2": "2 · ★ Dos formas de ganar dinero",
        "s2_head": "Lo que separa a las apps que facturan es la altura a la que están, no lo grandes que son.",
        "metric": "{g}: app típica", "metric_val": "{p} %",
        "metric_sub": "parecida a las que facturan · {r} valoraciones en EE. UU.",
        "s2_read": "**Cómo leerlo.** Cada punto es una app de los rankings de EE. UU.: morado = solo factura, azul = "
                   "factura y se descarga, verde = solo se descarga; los puntos grandes son la app típica de cada "
                   "grupo. Hacia la derecha, más audiencia (valoraciones en EE. UU.); hacia arriba, más se parece a "
                   "las que facturan por cómo cobra y por su ficha (modelo 2.9.2). Morado y azul están arriba aunque "
                   "uno sea pequeño y el otro enorme; el verde está abajo aunque sea grande. Arriba a la izquierda: "
                   "gana siendo pequeña; arriba a la derecha: gana siendo grande; abajo a la derecha: mucha audiencia "
                   "que no cobra como las que facturan.",
        "s2_title": "Dos formas de ganar dinero: importa cómo cobras, no lo grande que eres",
        "s3": "3 · Qué hay detrás de la altura: qué mira el modelo",
        "s3_head": "Cobrar dentro de la app lo es casi todo; la ficha de la tienda suma un poco.",
        "auc_money": "con cómo cobra", "auc_page": "solo la ficha", "auc_genre": "solo el género",
        "auc_val": "{n} de 10", "auc_sub": "parejas bien distinguidas",
        "s3_read": "**Cómo leerlo.** Cada barra es por cuánto se multiplican las probabilidades de ser de las que "
                   "facturan cuando la app tiene eso (o lo duplica), con todo lo demás igual. Morado, a la derecha de "
                   "×1 = más parecida a las que facturan; verde, a la izquierda = más parecida a las que solo se "
                   "descargan. El eje es logarítmico. \"Parejas bien distinguidas\" = coges una app que factura y una "
                   "que solo se descarga al azar: cuántas veces el modelo da más nota a la que factura (5 de 10 = "
                   "tirar una moneda).",
        "push": {"iap": "compras dentro de la app (sí)", "max": "compra más cara (cada vez que se duplica)",
                 "desc": "descripción (cada vez que se duplica)", "title": "título (10 caracteres más)",
                 "size": "tamaño en MB (cada vez que se duplica)", "ads": "anuncios (sí)"},
        "push_title": "Qué sube o baja a una app: las probabilidades de facturar se multiplican por",
        "s4": "4 · Úsalo: ¿dónde cae una app?",
        "s4_text": "En el dashboard cualquiera mete los datos de una app y la ve en la gráfica. Dos ejemplos:",
        "dev_ex": "Antes de lanzar: una app de Finanzas que cobra de $4,99 a $59,99 dentro de la app, sin anuncios",
        "inv_ex": "Para comprar: una app de presupuestos de Finanzas con 20.000 valoraciones, solo anuncios, fuera "
                  "de los rankings",
        "s4_input": "En Streamlit salen de los datos de la izquierda (aquí, ejemplos fijos).",
        "concl": "Qué significa",
        "concl_items": [
            "**No hace falta ser enorme para facturar:** la app típica que solo factura tiene 7 veces menos "
            "valoraciones que la típica que solo se descarga.",
            "**Se factura cobrando dentro de la app:** el 95 % de las que solo facturan tienen compras dentro, frente "
            "al 21 % de las que solo se descargan. Los anuncios no ayudan (×0,43).",
            "**La ficha suma un poco:** las apps más ligeras y con descripción y título más largos se parecen más a "
            "las que facturan, pero la ficha sola solo distingue 3 de cada 4 parejas.",
            "**Para quien compra, abajo a la derecha está el objetivo:** mucha audiencia que no cobra como las que "
            "facturan.",
        ],
        "limits": "Límites",
        "limits_items": [
            "Asociaciones, no causas: las que facturan son así; hacerlo no garantiza facturar.",
            "Un día de rankings de EE. UU., 12 géneros, apps que ya están en un top 100. El ranking da puestos, no "
            "dólares.",
            "Cómo cobra cada app sale de su ficha de Google Play (alrededor del 70 % de las apps).",
        ],
    },
}


# ---------------------------------------------------------------- data
def load():
    """Everything the four steps need: the dashboard stats (with the 2.9.2 model), the points of the main chart, the
    model's effects and AUC. Run 2.9.2 and ../2.9.1_dashboard/build_dashboard_data.py first."""
    import pandas as pd
    stats = fdb.market_stats(*fdb.load_data(REV / "2.9.1_dashboard"))
    points = pd.read_csv(ML_OUT / "2.9.2_two_ways.csv")
    effects = pd.read_csv(ML_OUT / "2.9.2_effects_dev_money.csv").set_index("variable")
    auc = pd.read_csv(ML_OUT / "2.9.2_auc.csv")
    return {"stats": stats, "points": points, "effects": effects, "auc": auc}


def headline_numbers(d):
    """The numbers the four steps quote (also saved as final_results.json for the team dashboard and the slides)."""
    import pandas as pd
    p = d["points"]
    by = p.groupby("group").agg(apps=("score", "size"), median_ratings=("userRatingCount_us", "median"),
                                median_score=("score", "median"))
    auc = d["auc"].set_index(["features", "model"])["auc"]
    apps = pd.read_csv(REV / "2.9.1_dashboard" / "dashboard_apps.csv")
    share = apps.groupby("group")[["has_iap_google", "has_ads_google"]].mean()
    e = d["effects"]
    return {
        "groups": {g: {"apps": int(by.loc[g, "apps"]), "median_us_ratings": float(by.loc[g, "median_ratings"]),
                       "median_like_earners": round(float(by.loc[g, "median_score"]), 3),
                       "share_with_iap": round(float(share.loc[g, "has_iap_google"]), 3),
                       "share_with_ads": round(float(share.loc[g, "has_ads_google"]), 3)} for g in GROUPS},
        "ratings_ratio_C_over_A": round(float(by.loc["C", "median_ratings"] / by.loc["A", "median_ratings"]), 1),
        "auc": {"with_charging": round(float(auc[("dev_money", "boosting")]), 3),
                "with_charging_logistic": round(float(auc[("dev_money", "logistic")]), 3),
                "page_only": round(float(auc[("dev_no_money", "boosting")]), 3),
                "genre_only": round(float(auc[("genre_only", "boosting")]), 3)},
        "odds": {k: {"odds_x": round(float(e.loc[v, "odds_x"]) ** s, 2), "low": round(float(e.loc[v, "low"]) ** s, 2),
                     "high": round(float(e.loc[v, "high"]) ** s, 2)} for v, k, s in PUSHES},
        "source": "2.9.2_ml_model/output (two_ways, effects_dev_money, auc); US charts 22 Nov 2026",
    }


# ---------------------------------------------------------------- the three charts
def _pts(p):
    return [[r.trackName, r.group, max(float(r.userRatingCount_us), 1.0), float(r.score)] for r in p.itertuples()]


def fig_main(d, lang="en", genre=None):
    """Step 2: the main chart, all genres (or one genre, with its entry line)."""
    p = d["points"] if genre is None else d["points"][d["points"]["genre"].eq(genre)]
    entry = d["stats"]["genres"][genre]["entry_ratings"] if genre else None
    title = T[lang]["s2_title"] + ("" if genre is None else f" · {genre}")
    return fdb.fig_two_ways(_pts(p), lang, entry=entry, title=title, height=560)


def fig_pushes(d, lang="en"):
    """Step 3: what moves an app up or down, odds x N in real units, with the 90 % range."""
    t, e = T[lang], d["effects"]
    rows = []
    for v, k, s in PUSHES:
        rows.append((t["push"][k], e.loc[v, "odds_x"] ** s, e.loc[v, "low"] ** s, e.loc[v, "high"] ** s))
    rows.sort(key=lambda r: r[1])
    lab = (lambda x: f"×{x:,.2f}".replace(".", ",") if lang == "es" else f"×{x:,.2f}")
    lab0 = (lambda x: f"×{x:,.0f}")
    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=[f"{r[0]}  <b>{lab0(r[1]) if r[1] >= 10 else lab(r[1])}</b>" for r in rows], x=[r[1] - 1 if r[1] >= 1 else r[1] - 1 for r in rows], base=[1] * len(rows),
        orientation="h", marker_color=[fdb.GROUP_COLOR["A"] if r[1] > 1 else fdb.GROUP_COLOR["C"] for r in rows],
        error_x=dict(type="data", symmetric=False, array=[r[3] - r[1] for r in rows],
                     arrayminus=[r[1] - r[2] for r in rows], color=fdb.GREY, thickness=1),
        hoverinfo="skip", showlegend=False))
    fig.add_vline(x=1, line_color=fdb.GREY)
    fig.update_xaxes(type="log", tickvals=[0.25, 0.5, 1, 2, 5, 10, 50, 100, 300],
                     ticktext=["×0.25", "×0.5", "×1", "×2", "×5", "×10", "×50", "×100", "×300"])
    return fdb._layout(fig, t["push_title"], 380)


def examples(d, lang="en"):
    """Step 4: the two example apps on the chart (blocks of the dashboard: headline, details, fig)."""
    s = d["stats"]
    return {"dev": fdb.block_main(s, DEV_EXAMPLE, lang),
            "inv": fdb.block_main(s, fdb.app_record(s, INV_EXAMPLE, lang), lang, investor=True)}


def save_outputs(d):
    """The three outputs of 2.9.4: the main chart, what pushes, and the headline numbers."""
    OUT.mkdir(exist_ok=True)
    (OUT / "2.9.4_two_ways.json").write_text(fig_main(d).to_json(), encoding="utf-8")
    d["points"].to_csv(OUT / "2.9.4_two_ways.csv", index=False)
    (OUT / "2.9.4_what_pushes.json").write_text(fig_pushes(d).to_json(), encoding="utf-8")
    (OUT / "2.9.4_final_results.json").write_text(json.dumps(headline_numbers(d), indent=1), encoding="utf-8")
