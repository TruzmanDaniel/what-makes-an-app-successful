"""Dashboard of notebook 2.9 — ready for Streamlit (st.plotly_chart / st.markdown / st.dataframe).

Two kinds of client, two tabs:

  DEVELOPER  "Does my app look like the apps that EARN in my genre (A, only top-grossing) or like the ones that
             are ONLY DOWNLOADED (C, only top-free)?"            -> where_is_your_app(stats, profile, lang)
             MAIN: two ways to earn (audience vs likeness to the earners, model 2.9.2)
             beta: summary · 1 your genre (target ladder) · 2 how you charge · 3 your prices · 4 your store page
  INVESTOR   "I am thinking of buying THIS app: what does the data say?" (e.g. a Bending Spoons-style buyer)
                                                                 -> investor_view(stats, options, lang)
             one app the investor wants to buy: MAIN chart · beta: the app · its genre · its rivals · factories

Layers (same style as functions_store_fit.py, 2.10):
  1. market   load_data() + market_stats(): all the numbers, small and JSON-serialisable (computed once)
  2. views    the two functions above. Every block is a dict:
                headline (one sentence), details (sentences), fig (plotly or None), table ({columns, rows} or None),
                fig_more + more_label (optional, a second chart shown folded), signals (developer tab only)

`profile` keys: genre (str), price (download price, 0 = free), has_iap, has_ads (bool), iap_min, iap_max (USD),
title_length, description_length (characters), n_screenshots, n_languages, size_mb. Only things a developer
knows BEFORE launch. Associations, not effects; US App Store, one day; chart positions, not dollars.
"""
import math
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

HERE = Path(__file__).resolve().parent if "__file__" in globals() else Path(".")

GROUP_COLOR = {"A": "#bf5af2", "B": "#0a84ff", "C": "#34c759"}      # same colours as 2.9
YOU = "#ff9f0a"                                                     # your app / your genre, everywhere
GREY = "#9aa5b1"
ACCENT = "#6b4de6"
MIN_N = 10                                                          # fewer apps than this -> "too few apps"
MODELS = ["Paid download", "IAP + ads", "IAP only", "Ads only", "Free, no IAP or ads"]
MODEL_COLOR = {"Paid download": "#a2845e", "IAP + ads": "#5e5ce6", "IAP only": "#bf5af2",
               "Ads only": "#64d2ff", "Free, no IAP or ads": "#c7c7cc"}
BANDS = [(1, 10), (11, 25), (26, 50), (51, 75), (76, 100)]          # grossing-rank bands of the target ladder
APART, SAME = 0.80, 0.55                                            # our cut-offs for "two markets" / "one market"

# listing variable -> (column in dashboard_apps, compared on log scale?, is a signal?)
LISTING = {
    "title_length": ("title_length", False, True),
    "description_length": ("description_length", True, True),
    "n_screenshots": ("n_screenshots_iphone", False, True),
    "n_languages": ("n_languages", True, True),
    "size_mb": ("size_mb", True, False),             # context: size is not a store-page decision
}
DOT = {"yes": "🟢", "no": "🔴", "same": "⚪", "few": "⚪"}

# ---------------------------------------------------------------- texts (es / en)
# texts of the main chart (merged into T below)
TM = {
    "en": {
        "two_title": "Two ways to earn: {g}",
        "two_x": "audience: US ratings (log scale)", "two_y": "looks like the earners (%)",
        "two_hover": "%{customdata}<br>%{x:,.0f} ratings · %{y:.0f} % like the earners<extra></extra>",
        "two_median": "typical {grp}",
        "two_entry": "entry to the grossing chart ({e} ratings)",
        "two_q": ["EARNS SMALL", "EARNS BIG", "NEITHER", "BIG AUDIENCE, DOES NOT CHARGE LIKE THE EARNERS"],
        "two_you_line": "{n}: {p} %",
        "main_head_dev": "{n} looks {p} % like the apps that earn in {g}: {verdict}.",
        "main_head_inv": "{n} looks {p} % like the apps that earn in {g}, with {r} US ratings: {zone}.",
        "main_verdict": {"high": "it sits with the earners", "mid": "halfway between earners and download-only apps",
                    "low": "it sits with the apps that are only downloaded"},
        "zone": {"small": "it earns small (charges like the earners without a big audience)",
                 "big": "it earns big (charges like the earners and has a big audience)",
                 "untapped": "a big audience that does not charge like the earners: monetisation to unlock",
                 "neither": "neither a big audience nor a way of charging like the earners"},
        "main_up": "Pushes it towards the earners: {x}.", "main_down": "Pulls it towards the download-only apps: {x}.",
        "main_none": "nothing stands out",
        "main_note": "The height is a likeness, not a chance of earning: model 2.9.2 tells an earner from a download-only "
                     "app in 88 of 100 pairs, and only compares apps that are already in a US top 100.",
        "push": {"charging": "how it charges (in-app purchases and their prices)", "ads": "ads",
                 "size_mb": "size", "description_length": "description length", "title_length": "title length",
                 "n_languages": "languages", "n_screenshots_iphone": "screenshots"},
    },
    "es": {
        "two_title": "Dos formas de ganar dinero: {g}",
        "two_x": "audiencia: valoraciones en EE. UU. (escala log)", "two_y": "se parece a las que facturan (%)",
        "two_hover": "%{customdata}<br>%{x:,.0f} valoraciones · %{y:.0f} % parecida a las que facturan<extra></extra>",
        "two_median": "típica {grp}",
        "two_entry": "entrada al top de facturación ({e} valoraciones)",
        "two_q": ["GANA SIENDO PEQUEÑA", "GANA SIENDO GRANDE", "NI LO UNO NI LO OTRO",
                  "MUCHA AUDIENCIA, NO COBRA COMO LAS QUE FACTURAN"],
        "two_you_line": "{n}: {p} %",
        "main_head_dev": "{n} se parece en un {p} % a las apps que facturan en {g}: {verdict}.",
        "main_head_inv": "{n} se parece en un {p} % a las apps que facturan en {g}, con {r} valoraciones en EE. UU.: "
                         "{zone}.",
        "main_verdict": {"high": "está con las que facturan", "mid": "a medio camino entre las que facturan y las que solo "
                    "se descargan", "low": "está con las que solo se descargan"},
        "zone": {"small": "gana siendo pequeña (cobra como las que facturan sin una gran audiencia)",
                 "big": "gana siendo grande (cobra como las que facturan y tiene mucha audiencia)",
                 "untapped": "mucha audiencia que no cobra como las que facturan: monetización por explotar",
                 "neither": "ni tiene mucha audiencia ni cobra como las que facturan"},
        "main_up": "La acerca a las que facturan: {x}.", "main_down": "La acerca a las que solo se descargan: {x}.",
        "main_none": "nada destaca",
        "main_note": "La altura es un parecido, no la probabilidad de facturar: el modelo 2.9.2 distingue una app que "
                     "factura de una que solo se descarga en 88 de cada 100 parejas, y solo compara apps que ya están "
                     "en un top 100 de EE. UU.",
        "push": {"charging": "cómo cobra (compras dentro y sus precios)", "ads": "los anuncios", "size_mb": "el tamaño",
                 "description_length": "el largo de la descripción", "title_length": "el largo del título",
                 "n_languages": "los idiomas", "n_screenshots_iphone": "las capturas"},
    },
}
T = {
    "en": {
        "group": {"A": "Only earn", "B": "Earn and download", "C": "Only download", None: "In no chart",
                  "you": "Your app",
                  "earners": "Earners (top-grossing)"},
        "model": {m: m for m in MODELS},
        "var": {"title_length": "Title length", "description_length": "Description length",
                "n_screenshots": "iPhone screenshots", "n_languages": "Languages", "size_mb": "Size (MB)"},
        "panel": {"title_length": "Title length (characters)", "description_length": "Description length (characters)",
                  "n_screenshots": "iPhone screenshots", "n_languages": "Languages", "size_mb": "Size (MB)"},
        "band": "ranks {a}–{b}",
        # developer · 1 genre
        "ladder_title": "How many US ratings do the apps have at each step of the {g} grossing chart?",
        "ladder_y": "typical US ratings (median, log scale)", "ladder_x": "position in the top-grossing chart",
        "ladder_hover": "%{x}: about %{y:,.0f} ratings (%{customdata} apps)",
        "genre_head": "{g}: to enter the grossing chart (ranks 76–100) apps have about {entry} ratings; "
                      "to reach the top 10, about {top10}.",
        "market": {"apart": "You can earn without being huge: {s} of 100 earners in {g} are not among the most downloaded.",
                   "same": "Here earning and downloads go together: only {s} of 100 earners in {g} are not among the "
                           "most downloaded, so you will need volume.",
                   "mixed": "There is room for both paths: {s} of 100 earners in {g} are not among the most downloaded."},
        "conc": {"low": "There is room: the 5 developers with most apps hold only {top5} of the top-grossing 100.",
                 "mid": "Somewhat concentrated: the 5 developers with most apps hold {top5} of the top-grossing 100.",
                 "high": "Concentrated: the 5 developers with most apps hold {top5} of the top-grossing 100."},
        "easy_warn": "Careful: entering is easy, but in {g} much of the money is paid outside the App Store (web, "
                     "physical shops), so the grossing chart sees only part of it.",
        "cutoffs": "\"Two markets\" = 80 or more of 100 earners are not top-free; \"one market\" = 55 or fewer "
                   "(our cut-offs).",
        "bench_title": "Apps that earn in the {g} top 50 without being huge",
        "bench_cols": ["App", "Grossing rank", "US ratings"],
        "map_more": "Compare with other genres",
        "map_title": "Where is it easier to earn? (lower-left = less competition and a lower entry bar)",
        "map_x": "apps in the genre (competition, log scale)",
        "map_y": "ratings of the apps at grossing ranks 76–100 (log scale)",
        "map_color": "apps that<br>charge",
        "map_hover": "{g}<br>apps in the genre: {apps}<br>ratings to enter the grossing chart: {entry}"
                     "<br>top-5 developers hold {top5}<br>apps that charge: {ch}<br>typical price ceiling: ${ceil}",
        # developer · 2 charging
        "charge_title": "How do the apps of each group charge in {g}? (your model in full colour)",
        "charge_x": "apps out of 100",
        "charge_head": "The most common model among the earners in {g}: {top} ({x} of 100). Yours, {m}: {a} of 100 "
                       "earners and {c} of 100 apps that are only downloaded.",
        "charge_like": "Your model looks like the earners'.",
        "charge_unlike": "Your model looks like that of the apps that are only downloaded.",
        "paid_warn": "Almost no chart app charges to download (7 of about 2,000): paid apps hardly reach these charts.",
        "subs_note": "We cannot tell subscriptions from one-off purchases for most apps, so subscription is not an option here.",
        "charge_n": "From the apps we found on Google Play: {na} earners and {nc} only downloaded.",
        # developer · 3 prices
        "price_title": "In-app purchase prices in {g} (band = usual most expensive purchase of the earners)",
        "price_x": "price in USD (log scale)", "price_band": "usual most expensive purchase of the earners",
        "price_none": "Your app has no in-app purchases, so there is no price to compare.",
        "price_head": "Your most expensive purchase (${p}) costs more than the most expensive one of {pct} of 100 "
                      "earners in {g}.",
        "price_in": "It is within the usual range of the earners: their most expensive purchase is usually between "
                    "${lo} and ${hi} (often an annual subscription or a lifetime purchase).",
        "price_low": "It is below the usual range of the earners (${lo}–${hi}). Their most expensive purchase is "
                     "often an annual subscription or a lifetime purchase: do you offer one?",
        "price_high": "It is above the usual range of the earners (${lo}–${hi}).",
        "price_min": "Your cheapest purchase (${p}) against the typical cheapest one of the earners (${t}).",
        "price_vs": "Here we compare only with the earners: apps that are only downloaded rarely have in-app purchases.",
        "price_few": "Too few earners with known prices in {g} to compare.",
        # developer · 4 listing
        "list_head": "Store-page features where earners and only-downloaded apps clearly differ in {g}: {n}. "
                     "Yours looks like the earners in {k} of them.",
        "list_none": "In {g} no store-page feature clearly separates the earners from the apps that are only downloaded.",
        "list_cols": ["Feature", "Your app", "Typical earner", "Typical only-downloaded", "What it suggests"],
        "verdict": {"yes": "Like the earners", "no": "Closer to the apps that are only downloaded",
                    "same": "No clear difference between the two groups", "few": "Too few apps to compare",
                    "ctx": "Context only: size is not a store-page decision"},
        "list_clear": "\"Clear difference\": the gap between earners and only-downloaded apps of {g} is too big to be "
                      "chance (Mann–Whitney test, p < 0.05).",
        "title_tip": "Apple cuts titles at 30 characters: what usually matters is using them for keywords.",
        "list_more": "See the detail chart",
        "list_title": "Your page against each group in {g} (thick line = middle half of the apps, dot = typical)",
        # developer · summary
        "sum_head": "{y} signals in favour, {n} against, {o} without a clear difference or with too few apps.",
        "sum_cols": ["", "Signal", "Why"],
        "sum_main": "★ How you charge is the signal that separates the most (in the whole analysis, 95 of 100 earners "
                    "charge inside the app against 21 of 100 apps that are only downloaded).",
        "sum_prob": "This is not a probability of earning: that is what the machine learning model (step 3) will give.",
        "sig": {"charging": "★ How you charge", "price": "Price of your purchases"},
        "r_charge": "{a} of 100 earners charge like you; {c} of 100 only-downloaded apps",
        "r_price": "your top purchase ${p}; usual among earners ${lo}–${hi}",
        "r_list": "you {x}; typical earner {a}; typical only-downloaded {c}",
        "r_few": "too few apps to compare",
        "caveat": "Relations, not causes. US App Store only, one day. We measure chart positions, not dollars.",
        # investor
        "i_map_head": "Lower-left = less competition and fewer ratings needed to enter; colour = how many apps of "
                      "the genre charge; size = typical price ceiling of the earners.",
        "i_map_warn": "Easy is not the same as profitable: in Shopping and Travel much of the money is paid outside "
                      "the App Store.",
        "i_cols": ["Genre", "Apps in the genre", "Ratings to enter", "Earners not top-free (of 100)",
                   "Top-5 developers", "Apps that charge", "Price ceiling ($)"],
        "i_genre_head": "{g}: entering the grossing chart takes about {entry} ratings and the top 10 about {top10}.",
        "i_mix": "How the earners charge (of 100): {mix}.",
        "i_prices": "Most expensive purchase of the earners: usually ${lo}–${hi}.",
        "fac_title": "App factories: developers with 2 or more apps in the US grossing charts",
        "fac_x": "apps in the grossing charts",
        "fac_head": "{n} developers have 2 or more apps in the grossing charts; {k} of them are in {g}.",
        "fac_head_all": "{n} developers have 2 or more apps in the grossing charts. Choose a genre to see which are in it.",
        "pick": "Showing {g}: choose a genre in the filters to see another one.",
        "fac_note": "Repeating a formula across genres is the strategy of studios like these: where they are shows "
                    "where it works, and who you would compete with.",
        "fac_cols": ["Developer", "Apps", "Genres", "Examples"],
        "cand_head": "{n} apps earn (grossing chart) but look neglected: on the store for {y}+ years, no update for "
                     "{d}+ days and fewer than {r} US ratings.",
        "cand_none": "No app meets these filters. Loosen them.",
        "cand_cols": ["App", "Genre", "Developer", "Grossing rank", "US ratings", "Usual for its rank", "Years",
                      "Days without update"],
        "cand_note": "Apps to look at, not investment advice: we see one day of chart positions, not revenue.",
        "app_status": {"A": "{n} earns (rank {rg} in the {g} grossing chart) without being among the most downloaded.",
                       "B": "{n} earns (rank {rg} in the {g} grossing chart) and is also among the most downloaded "
                            "(rank {rf} in top-free).",
                       "C": "{n} is not among the 100 apps that earn the most in {g}, but it is among the most "
                            "downloaded (rank {rf} in top-free): an audience the App Store does not turn into money.",
                       None: "{n} is in neither US chart of {g}. By its ratings ({r}) it is the size of the apps at "
                             "{band} of the grossing chart."},
        "app_band_none": "{n} is in neither US chart of {g}, and with {r} ratings it is smaller than the typical app "
                         "that enters the grossing chart ({e}).",
        "app_small": "It earns with far fewer ratings than usual for its rank ({r} vs {u}): a lot of money from few "
                     "users.",
        "app_big": "It has far more ratings than usual for its rank ({r} vs {u}): a big audience for what it earns, "
                   "maybe room to charge better.",
        "app_normal": "Normal size for its rank ({r} ratings; usual {u}).",
        "app_stale": "No update for {d} days, against {m} for the typical earner in {g}: it looks neglected.",
        "app_fresh": "Updated normally ({d} days since the last update; typical earner in {g}: {m}).",
        "app_noiap": "It has no in-app purchases, while {x} of 100 earners in {g} do: untapped monetisation.",
        "app_cheap": "Its most expensive purchase (${p}) is below the earners' usual range (${lo}–${hi}): room on price.",
        "app_price_ok": "Its prices are within the earners' usual range (${lo}–${hi}).",
        "app_price_high": "Its most expensive purchase (${p}) is above the earners' usual range (${lo}–${hi}).",
        "app_unknown": "You did not say whether it has in-app purchases, so we cannot judge how it charges.",
        "app_facts": ["Fact", "Value"],
        "app_rows": ["Genre", "Group", "Grossing rank", "Top-free rank", "US ratings",
                     "Usual ratings for its grossing rank", "Years on the store", "Days since the last update",
                     "How it charges", "In-app purchases (cheapest–most expensive)"],
        "app_vs": "Against the earners of its genre (same signals as the developer tab)",
        "app_note": "A starting point for a deeper look, not a valuation: one day of chart positions, not revenue.",
        "ladder_you": "{n}: {r} ratings",
        "peers_head": "The {k} apps around {n} in the {g} {chart} chart (ranks {a}–{b}): its direct rivals.",
        "peers_head_size": "{n} is in neither chart: these are the {k} apps of the {g} grossing chart with the most "
                           "similar number of ratings, the earners of its size.",
        "peers_more": "{n} has more ratings than {x} of them and was updated more recently than {y}.",
        "chart": {"g": "grossing", "f": "top-free"},
        "peers_cols": ["", "App", "Rank", "US ratings", "Years", "Days since update", "How it charges",
                       "Most expensive purchase ($)"],
        "inv_genre_head": "{g}, the genre of {n}: entering the grossing chart takes about {entry} ratings and the top 10 "
                          "about {top10}. The orange line is {n}.",
        "map_more_inv": "Compare {g} with other genres",
        "all": "all genres",
        "app_default": "The app",
    },
    "es": {
        "group": {"A": "Solo factura", "B": "Factura y se descarga", "C": "Solo se descarga", None: "En ningún ranking",
                  "you": "Tu app",
                  "earners": "Las que facturan (top de facturación)"},
        "model": {"Paid download": "De pago", "IAP + ads": "Compras + anuncios", "IAP only": "Solo compras",
                  "Ads only": "Solo anuncios", "Free, no IAP or ads": "Gratis, sin compras ni anuncios"},
        "var": {"title_length": "Longitud del título", "description_length": "Longitud de la descripción",
                "n_screenshots": "Capturas de iPhone", "n_languages": "Idiomas", "size_mb": "Tamaño (MB)"},
        "panel": {"title_length": "Longitud del título (caracteres)",
                  "description_length": "Longitud de la descripción (caracteres)",
                  "n_screenshots": "Capturas de iPhone", "n_languages": "Idiomas", "size_mb": "Tamaño (MB)"},
        "band": "puestos {a}–{b}",
        "ladder_title": "¿Cuántas valoraciones tienen las apps en cada tramo del ranking de facturación de {g}?",
        "ladder_y": "valoraciones típicas en EE. UU. (mediana, escala log)",
        "ladder_x": "posición en el ranking de facturación",
        "ladder_hover": "%{x}: unas %{y:,.0f} valoraciones (%{customdata} apps)",
        "genre_head": "{g}: para entrar en el ranking de facturación (puestos 76–100) las apps tienen unas {entry} "
                      "valoraciones; para llegar al top 10, unas {top10}.",
        "market": {"apart": "Puedes facturar sin ser masiva: {s} de cada 100 que facturan en {g} no están entre las "
                            "más descargadas.",
                   "same": "Aquí facturar y ser descargada van juntos: solo {s} de cada 100 que facturan en {g} no "
                           "están entre las más descargadas, así que necesitarás volumen.",
                   "mixed": "Hay sitio para los dos caminos: {s} de cada 100 que facturan en {g} no están entre las "
                            "más descargadas."},
        "conc": {"low": "Hay hueco: los 5 desarrolladores con más apps solo tienen {top5} del top 100 de facturación.",
                 "mid": "Algo concentrado: los 5 desarrolladores con más apps tienen {top5} del top 100 de facturación.",
                 "high": "Concentrado: los 5 desarrolladores con más apps tienen {top5} del top 100 de facturación."},
        "easy_warn": "Ojo: entrar es fácil, pero en {g} mucho dinero se paga fuera de la App Store (web, tiendas "
                     "físicas), así que el ranking de facturación solo ve una parte.",
        "cutoffs": "«Dos mercados» = 80 o más de cada 100 que facturan no están en el top de gratis; «un mercado» = 55 "
                   "o menos (cortes nuestros).",
        "bench_title": "Apps que facturan en el top 50 de {g} sin ser enormes",
        "bench_cols": ["App", "Puesto en facturación", "Valoraciones EE. UU."],
        "map_more": "Comparar con otros géneros",
        "map_title": "¿Dónde es más fácil facturar? (abajo a la izquierda = menos competencia y entrada más baja)",
        "map_x": "apps en el género (competencia, escala log)",
        "map_y": "valoraciones de las apps en los puestos 76–100 de facturación (escala log)",
        "map_color": "apps que<br>cobran",
        "map_hover": "{g}<br>apps en el género: {apps}<br>valoraciones para entrar en facturación: {entry}"
                     "<br>los 5 mayores desarrolladores tienen {top5}<br>apps que cobran: {ch}"
                     "<br>techo de precio típico: {ceil} $",
        "charge_title": "¿Cómo cobran las apps de cada grupo en {g}? (tu modelo, a todo color)",
        "charge_x": "apps de cada 100",
        "charge_head": "Lo más habitual entre las que facturan en {g}: {top} ({x} de cada 100). El tuyo, {m}: {a} de "
                       "cada 100 que facturan y {c} de cada 100 que solo se descargan.",
        "charge_like": "Tu forma de cobrar se parece a la de las que facturan.",
        "charge_unlike": "Tu forma de cobrar se parece a la de las que solo se descargan.",
        "paid_warn": "Casi ninguna app de los rankings cobra por descargarse (7 de unas 2.000): las apps de pago "
                     "apenas llegan a estos rankings.",
        "subs_note": "Para la mayoría de apps no sabemos distinguir suscripción de pago único, así que la suscripción "
                     "no es una opción aquí.",
        "charge_n": "Con las apps que encontramos en Google Play: {na} que facturan y {nc} que solo se descargan.",
        "price_title": "Precio de las compras dentro en {g} (franja = compra más cara habitual de las que facturan)",
        "price_x": "precio en USD (escala log)", "price_band": "compra más cara habitual de las que facturan",
        "price_none": "Tu app no tiene compras dentro, así que no hay precio que comparar.",
        "price_head": "Tu compra más cara ({p} $) cuesta más que la compra más cara de {pct} de cada 100 apps que "
                      "facturan en {g}.",
        "price_in": "Está dentro de lo habitual entre las que facturan: su compra más cara suele estar entre {lo} y "
                    "{hi} $ (a menudo una suscripción anual o un pago para siempre).",
        "price_low": "Está por debajo de lo habitual entre las que facturan ({lo}–{hi} $). Su compra más cara suele "
                     "ser una suscripción anual o un pago para siempre: ¿tienes una opción así?",
        "price_high": "Está por encima de lo habitual entre las que facturan ({lo}–{hi} $).",
        "price_min": "Tu compra más barata ({p} $) frente a la típica más barata de las que facturan ({t} $).",
        "price_vs": "Aquí solo comparamos con las que facturan: las que solo se descargan casi nunca tienen compras "
                    "dentro.",
        "price_few": "Hay muy pocas apps que facturan con precios conocidos en {g} para comparar.",
        "list_head": "Variables de la ficha en las que las que facturan y las que solo se descargan se diferencian "
                     "claramente en {g}: {n}. En {k} de ellas tu app se parece a las que facturan.",
        "list_none": "En {g} ninguna variable de la ficha separa claramente a las que facturan de las que solo se "
                     "descargan.",
        "list_cols": ["Variable", "Tu app", "Típica que factura", "Típica que solo se descarga", "Qué sugiere"],
        "verdict": {"yes": "Como las que facturan", "no": "Más cerca de las que solo se descargan",
                    "same": "Sin diferencia clara entre los dos grupos", "few": "Muy pocas apps para comparar",
                    "ctx": "Solo contexto: el tamaño no es una decisión de ficha"},
        "list_clear": "«Diferencia clara»: la diferencia entre las que facturan y las que solo se descargan en {g} es "
                      "demasiado grande para ser casualidad (test de Mann–Whitney, p < 0,05).",
        "title_tip": "Apple corta el título en 30 caracteres: lo que suele importar es aprovecharlos con palabras clave.",
        "list_more": "Ver la gráfica de detalle",
        "list_title": "Tu ficha frente a cada grupo en {g} (línea gruesa = la mitad central de las apps, punto = la típica)",
        "sum_head": "{y} señales a favor, {n} en contra y {o} sin diferencia clara o con pocas apps.",
        "sum_cols": ["", "Señal", "Por qué"],
        "sum_main": "★ Cómo cobras es la señal que más separa (en todo el análisis, 95 de cada 100 que facturan cobran "
                    "dentro de la app, frente a 21 de cada 100 que solo se descargan).",
        "sum_prob": "Esto no es una probabilidad de facturar: eso lo dará el modelo de machine learning (paso 3).",
        "sig": {"charging": "★ Cómo cobras", "price": "Precio de tus compras"},
        "r_charge": "{a} de cada 100 que facturan cobran como tú; {c} de cada 100 que solo se descargan",
        "r_price": "tu compra más cara {p} $; lo habitual entre las que facturan {lo}–{hi} $",
        "r_list": "tú {x}; típica que factura {a}; típica que solo se descarga {c}",
        "r_few": "muy pocas apps para comparar",
        "caveat": "Son relaciones, no causas. Solo App Store de EE. UU. y un día. Medimos posiciones en el ranking, "
                  "no dólares.",
        "i_map_head": "Abajo a la izquierda = menos competencia y menos valoraciones para entrar; color = cuántas apps "
                      "del género cobran; tamaño = techo de precio típico de las que facturan.",
        "i_map_warn": "Fácil no es lo mismo que rentable: en Shopping y Travel gran parte del dinero se paga fuera de "
                      "la App Store.",
        "i_cols": ["Género", "Apps en el género", "Valoraciones para entrar", "Facturan sin estar en gratis (de 100)",
                   "Top-5 desarrolladores", "Apps que cobran", "Techo de precio ($)"],
        "i_genre_head": "{g}: para entrar en el ranking de facturación hacen falta unas {entry} valoraciones y para el "
                        "top 10, unas {top10}.",
        "i_mix": "Cómo cobran las que facturan (de cada 100): {mix}.",
        "i_prices": "Compra más cara de las que facturan: suele estar entre {lo} y {hi} $.",
        "fac_title": "Fábricas de apps: desarrolladores con 2 o más apps en los rankings de facturación de EE. UU.",
        "fac_x": "apps en los rankings de facturación",
        "fac_head": "{n} desarrolladores tienen 2 o más apps en los rankings de facturación; {k} de ellos están en "
                    "{g}.",
        "fac_head_all": "{n} desarrolladores tienen 2 o más apps en los rankings de facturación. Elige un género para ver "
                        "cuáles están en él.",
        "pick": "Mostrando {g}: elige un género en los filtros para ver otro.",
        "fac_note": "Repetir la fórmula en varios géneros es la estrategia de estudios como estos: dónde están dice "
                    "dónde funciona y con quién competirías.",
        "fac_cols": ["Desarrollador", "Apps", "Géneros", "Ejemplos"],
        "cand_head": "{n} apps facturan (están en el ranking de facturación) pero parecen descuidadas: {y} años o más "
                     "en la tienda, {d} días o más sin actualizarse y menos de {r} valoraciones en EE. UU.",
        "cand_none": "Ninguna app cumple estos filtros. Relájalos.",
        "cand_cols": ["App", "Género", "Desarrollador", "Puesto en facturación", "Valoraciones EE. UU.",
                      "Habitual para su puesto", "Años", "Días sin actualizar"],
        "cand_note": "Apps a mirar, no una recomendación de inversión: vemos posiciones en el ranking de un día, no "
                     "ingresos.",
        "app_status": {"A": "{n} factura (puesto {rg} en el ranking de facturación de {g}) sin estar entre las más "
                            "descargadas.",
                       "B": "{n} factura (puesto {rg} en el ranking de facturación de {g}) y además está entre las más "
                            "descargadas (puesto {rf} en gratis).",
                       "C": "{n} no está entre las 100 que más facturan en {g}, pero sí entre las más descargadas "
                            "(puesto {rf} en gratis): tiene una audiencia que la App Store no convierte en dinero.",
                       None: "{n} no está en ninguno de los dos rankings de EE. UU. de {g}. Por sus valoraciones ({r}) "
                             "tiene el tamaño de las apps de los {band} del ranking de facturación."},
        "app_band_none": "{n} no está en ninguno de los dos rankings de EE. UU. de {g}, y con {r} valoraciones es más "
                         "pequeña que la app típica que entra en el ranking de facturación ({e}).",
        "app_small": "Factura con muchas menos valoraciones de lo habitual para su puesto ({r} frente a {u}): saca "
                     "mucho dinero de pocos usuarios.",
        "app_big": "Tiene muchas más valoraciones de lo habitual para su puesto ({r} frente a {u}): mucha audiencia "
                   "para lo que factura, quizá con margen para cobrar mejor.",
        "app_normal": "Tamaño normal para su puesto ({r} valoraciones; lo habitual, {u}).",
        "app_stale": "Lleva {d} días sin actualizarse, frente a {m} de la típica que factura en {g}: parece descuidada.",
        "app_fresh": "Se actualiza con normalidad ({d} días desde la última versión; la típica que factura en {g}: {m}).",
        "app_noiap": "No tiene compras dentro, y {x} de cada 100 que facturan en {g} sí: monetización sin explotar.",
        "app_cheap": "Su compra más cara ({p} $) está por debajo de lo habitual entre las que facturan ({lo}–{hi} $): "
                     "margen en el precio.",
        "app_price_ok": "Sus precios están dentro de lo habitual entre las que facturan ({lo}–{hi} $).",
        "app_price_high": "Su compra más cara ({p} $) está por encima de lo habitual entre las que facturan ({lo}–{hi} $).",
        "app_unknown": "No has dicho si tiene compras dentro, así que no podemos valorar cómo cobra.",
        "app_facts": ["Dato", "Valor"],
        "app_rows": ["Género", "Grupo", "Puesto en facturación", "Puesto en gratis",
                     "Valoraciones EE. UU.", "Valoraciones habituales para su puesto en facturación",
                     "Años en la tienda", "Días desde la última versión", "Cómo cobra",
                     "Compras dentro (más barata–más cara)"],
        "app_vs": "Frente a las que facturan en su género (las mismas señales que en la pestaña de desarrollador)",
        "app_note": "Un punto de partida para mirarla más a fondo, no una valoración: posiciones en el ranking de un "
                    "día, no ingresos.",
        "ladder_you": "{n}: {r} valoraciones",
        "peers_head": "Las {k} apps alrededor de {n} en el ranking de {chart} de {g} (puestos {a}–{b}): sus rivales "
                      "directas.",
        "peers_head_size": "{n} no está en ningún ranking: estas son las {k} apps del ranking de facturación de {g} con "
                           "un número de valoraciones más parecido, las que facturan con su tamaño.",
        "peers_more": "{n} tiene más valoraciones que {x} de ellas y se actualizó más recientemente que {y}.",
        "chart": {"g": "facturación", "f": "gratis"},
        "peers_cols": ["", "App", "Puesto", "Valoraciones EE. UU.", "Años", "Días sin actualizar", "Cómo cobra",
                       "Compra más cara ($)"],
        "inv_genre_head": "{g}, el género de {n}: para entrar en el ranking de facturación hacen falta unas {entry} "
                          "valoraciones y para el top 10, unas {top10}. La línea naranja es {n}.",
        "map_more_inv": "Comparar {g} con otros géneros",
        "all": "todos los géneros",
        "app_default": "La app",
    },
}


# ---------------------------------------------------------------- small helpers
for _l in T:
    T[_l].update(TM[_l])


def fmt(x, lang="en", dec=0):
    """Number with the separators of the language (es: 11.784,5 / en: 11,784.5)."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    s = f"{x:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") if lang == "es" else s


def pct_word(x, lang="en"):
    return f"{round(100 * x)} %" if lang == "es" else f"{round(100 * x)}%"


def quantile(v, q):
    """Same as numpy's default (linear) quantile on a sorted list."""
    if not v:
        return float("nan")
    pos = (len(v) - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def share_below(v, x):
    """Share of the values below x (ties count half): 'more than 70 of 100' = 0.7."""
    if not v:
        return float("nan")
    return (sum(1 for a in v if a < x) + 0.5 * sum(1 for a in v if a == x)) / len(v)


def your_model(profile):
    """How the user's app charges, with the same five models as notebook 2.9."""
    if (profile.get("price") or 0) > 0:
        return "Paid download"
    iap, ads = bool(profile.get("has_iap")), bool(profile.get("has_ads"))
    return "IAP + ads" if iap and ads else "IAP only" if iap else "Ads only" if ads else "Free, no IAP or ads"


def _layout(fig, title, height):
    fig.update_layout(title=dict(text=title, x=0, xanchor="left", font=dict(size=15)) if title else None,
                      height=height, margin=dict(l=10, r=20, t=60 if title else 10, b=40),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Inter, Segoe UI, sans-serif", size=12))
    return fig


def _block(headline, details=(), fig=None, table=None, fig_more=None, more_label=None, signals=(), extra_table=None):
    return {"headline": headline, "details": [d for d in details if d], "fig": fig, "table": table,
            "extra_table": extra_table, "fig_more": fig_more, "more_label": more_label, "signals": list(signals)}


def _clean(o):
    """NaN -> None, numpy numbers -> Python numbers (so the stats are valid JSON)."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, (np.floating, float)):
        return None if math.isnan(float(o)) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    return o


# ---------------------------------------------------------------- 1. market
def load_data(folder=HERE):
    """The files written by build_dashboard_data.py: apps, genres and the 2.9.2 model (None if missing)."""
    import json
    import pandas as pd                       # only here, so the views also run without pandas (HTML preview)
    f = folder / "dashboard_model.json"
    model = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    return pd.read_csv(folder / "dashboard_apps.csv"), pd.read_csv(folder / "dashboard_genres.csv"), model


def _sorted(s, dec=2):
    return sorted(round(float(v), dec) for v in s.dropna())


def market_stats(apps, genres, model=None):
    """Everything both tabs need, computed once (cache it in Streamlit, or save it as JSON for the preview).

    Per genre: charging models, purchase prices and listing variables of each group (as sorted lists, so any
    percentile can be read later); whether earners and only-downloaded apps really differ in each listing variable
    (Mann–Whitney, p < 0.05); the target ladder (median ratings per grossing-rank band); benchmark apps.
    Overall: app factories (developers with >= 2 grossing apps) and the grossing apps for the "apps to look at" list.
    """
    from scipy.stats import mannwhitneyu
    out = {"model": model, "genres": genres.set_index("genre").to_dict("index"),
           "genre_order": genres.sort_values("entry_ratings")["genre"].tolist(), "by_genre": {}}
    gross = apps[apps["rank_grossing"].notna()].copy()
    gross["band"] = [next(i for i, (a, b) in enumerate(BANDS) if a <= r <= b) for r in gross["rank_grossing"]]
    band_median = gross.groupby(["genre", "band"])["userRatingCount_us"].median()

    for g, d in apps.groupby("genre"):
        bg = {"models": {}, "price": {}, "listing": {k: {} for k in LISTING}, "differs": {}}
        for grp, x in d.groupby("group"):
            m = x["model"].dropna()
            bg["models"][grp] = {"n": int(len(m)), **{k: float((m == k).mean()) if len(m) else 0.0 for k in MODELS}}
            p = x.dropna(subset=["iap_min_google", "iap_max_google"])
            bg["price"][grp] = {"min": _sorted(p["iap_min_google"]), "max": _sorted(p["iap_max_google"])}
            for k, (col, _, _) in LISTING.items():
                bg["listing"][k][grp] = _sorted(x[col], 1)
        for k in LISTING:
            a, c = bg["listing"][k].get("A", []), bg["listing"][k].get("C", [])
            bg["differs"][k] = bool(min(len(a), len(c)) >= MIN_N and mannwhitneyu(a, c).pvalue < 0.05)
        gg = gross[gross["genre"] == g]
        bg["ladder"] = [{"band": i, "median": band_median.get((g, i), float("nan")),
                         "n": int((gg["band"] == i).sum())} for i in range(len(BANDS))]
        bg["days_earners"] = float(gg["days_since_update_us"].median())
        if "score" in d:                                              # main chart: [name, group, ratings, score]
            pts = d.dropna(subset=["score"])
            bg["points"] = [[r.trackName, r.group, max(float(r.userRatingCount_us), 1.0), round(float(r.score), 4)]
                            for r in pts.itertuples()]
        bench = gg[(gg["group"] == "A") & (gg["rank_grossing"] <= 50)].nsmallest(5, "userRatingCount_us")
        bg["bench"] = [[r.trackName, int(r.rank_grossing), int(r.userRatingCount_us)] for r in bench.itertuples()]
        out["by_genre"][g] = bg

    dev = (gross.sort_values("rank_grossing").groupby(["artistId", "artistName"])
           .agg(apps=("trackId", "size"), genres=("genre", lambda s: sorted(set(s))),
                examples=("trackName", lambda s: list(s.head(3)))).reset_index())
    dev = dev[dev["apps"] >= 2].sort_values(["apps", "artistName"], ascending=[False, True])
    out["factories"] = [{"name": r.artistName, "apps": int(r.apps), "genres": r.genres, "examples": r.examples}
                        for r in dev.itertuples()]
    out["grossing_apps"] = [
        {"name": r.trackName, "genre": r.genre, "dev": r.artistName, "rank": int(r.rank_grossing),
         "ratings": float(r.userRatingCount_us), "usual": float(band_median[(r.genre, r.band)]),
         "years": float(r.app_age_years), "days": float(r.days_since_update_us)}
        for r in gross.itertuples()]
    # every chart app, for the investor's app lookup (label "name · genre", unique)
    usual = {i: band_median.get((r.genre, r.band)) for i, r in zip(gross.index, gross.itertuples())}
    out["apps"] = {}
    for i, r in apps.sort_values(["genre", "trackName"]).iterrows():
        label = f"{r.trackName} · {r.genre}"
        while label in out["apps"]:
            label += " ·"
        out["apps"][label] = {
            "name": r.trackName, "dev": r.artistName, "genre": r.genre, "group": r.group,
            "rank_grossing": r.rank_grossing, "rank_free": r.rank_free, "ratings": r.userRatingCount_us,
            "usual": usual.get(i), "years": r.app_age_years, "days": r.days_since_update_us, "price": r.price_us,
            "has_iap": None if _isna(r.has_iap_google) else bool(r.has_iap_google),
            "has_ads": None if _isna(r.has_ads_google) else bool(r.has_ads_google),
            "iap_min": r.iap_min_google, "iap_max": r.iap_max_google,
            **{k: r[col] for k, (col, _, _) in LISTING.items()}}
    return _clean(out)


def _isna(x):
    return x is None or (isinstance(x, float) and math.isnan(x))


# ---------------------------------------------------------------- shared charts
def fig_ladder(stats, g, lang="en", app=None):
    """Median US ratings per grossing-rank band of one genre: the target a client aims at (entry band in orange).
    `app` (a record of stats["apps"]): its ratings drawn as an orange dashed line."""
    t = T[lang]
    lad = stats["by_genre"][g]["ladder"][::-1]                       # from the entry (76–100) up to the top 10
    x = [t["band"].format(a=BANDS[r["band"]][0], b=BANDS[r["band"]][1]) for r in lad]
    y = [r["median"] for r in lad]
    fig = go.Figure(go.Bar(x=x, y=y, marker_color=[YOU if r["band"] == 4 else ACCENT for r in lad],
                           text=[fmt(v, lang) for v in y], textposition="outside", customdata=[r["n"] for r in lad],
                           hovertemplate=t["ladder_hover"] + "<extra></extra>", cliponaxis=False, showlegend=False))
    if app is not None and app.get("ratings"):
        fig.add_trace(go.Scatter(x=x, y=[app["ratings"]] * len(x), mode="lines", showlegend=False,
                                 line=dict(color=YOU, width=3, dash="dash"), hoverinfo="skip"))
        fig.add_annotation(x=x[-1], y=math.log10(app["ratings"]), text=t["ladder_you"].format(
            n=app["name"], r=fmt(app["ratings"], lang)), showarrow=False, yshift=12, xanchor="right",
            font=dict(color=YOU, size=12))
        fig.update_traces(selector=dict(type="bar"), marker_color=ACCENT)    # orange is the app here
    fig.update_yaxes(type="log", title=t["ladder_y"])
    fig.update_xaxes(title=t["ladder_x"])
    return _layout(fig, t["ladder_title"].format(g=g), 400)


def fig_genre_map(stats, highlight=None, lang="en"):
    """All genres: competition (x) vs ratings to enter the grossing chart (y); colour = share that charges,
    size = typical price ceiling of the earners; `highlight` genre outlined in orange."""
    t = T[lang]
    rows = [(name, stats["genres"][name]) for name in stats["genre_order"]]
    ceil = [r["median_max_iap"] or 0 for _, r in rows]
    fig = go.Figure(go.Scatter(
        x=[r["catalogue_apps"] for _, r in rows], y=[r["entry_ratings"] for _, r in rows], mode="markers+text",
        text=[n for n, _ in rows], textposition="top center", showlegend=False,
        marker=dict(size=[12 + 0.12 * c for c in ceil], color=[r["charging_share"] for _, r in rows],
                    colorscale=[[0, "#cfc6f2"], [1, "#3d1f9e"]], cmin=0, cmax=0.7, showscale=True,
                    colorbar=dict(title=dict(text=t["map_color"]), tickformat=".0%", thickness=12, len=0.6),
                    line=dict(width=[4 if n == highlight else 1 for n, _ in rows],
                              color=[YOU if n == highlight else "white" for n, _ in rows])),
        textfont=dict(size=[13 if n == highlight else 11 for n, _ in rows]),
        hovertext=[t["map_hover"].format(g=n, apps=fmt(r["catalogue_apps"], lang), entry=fmt(r["entry_ratings"], lang),
                                         top5=pct_word(r["top5_dev_share"], lang), ch=pct_word(r["charging_share"], lang),
                                         ceil=fmt(r["median_max_iap"], lang, 2)) for n, r in rows],
        hoverinfo="text"))
    fig.update_xaxes(type="log", title=t["map_x"])
    fig.update_yaxes(type="log", title=t["map_y"])
    return _layout(fig, t["map_title"], 480)


# ---------------------------------------------------------------- MAIN: two ways to earn
PUSH_OF = {"price_us": "charging", "has_iap_google": "charging", "iap_min_google": "charging",
           "iap_max_google": "charging", "has_ads_google": "ads", "size_mb": "size_mb",
           "description_length": "description_length", "title_length": "title_length", "n_languages": "n_languages",
           "n_screenshots_iphone": "n_screenshots_iphone"}


def model_input(rec):
    """A developer profile or an investor record -> the variables of the 2.9.2 model (None = unknown)."""
    iap = rec.get("has_iap")
    num = lambda v: None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)
    return {"genre": rec["genre"], "price_us": num(rec.get("price")) or 0.0,
            "has_iap_google": None if iap is None else float(bool(iap)),
            "has_ads_google": None if rec.get("has_ads") is None else float(bool(rec["has_ads"])),
            "iap_min_google": num(rec.get("iap_min")) if iap else None,
            "iap_max_google": num(rec.get("iap_max")) if iap else None,
            "title_length": num(rec.get("title_length")), "description_length": num(rec.get("description_length")),
            "n_screenshots_iphone": num(rec.get("n_screenshots")), "n_languages": num(rec.get("n_languages")),
            "size_mb": num(rec.get("size_mb"))}


def model_score(spec, x):
    """Same as functions_ml.score (2.9.2): likeness to the earners and each variable's push, in plain Python."""
    z = spec["intercept"] + spec["genre"].get(x.get("genre"), 0.0)
    pushes = {}
    for v in spec["num"]:
        val = x.get(v["var"])
        missing = val is None or (isinstance(val, float) and math.isnan(val))
        val = v["fill"] if missing else (math.log1p(float(val)) if v["log"] else float(val))
        p = v["coef"] * (val - v["mean"]) / v["scale"]
        if v["miss_scale"]:
            p += v["miss_coef"] * ((1.0 if missing else 0.0) - v["miss_mean"]) / v["miss_scale"]
        pushes[v["var"]] = p
        z += p
    return 1 / (1 + math.exp(-z)), pushes


def fig_two_ways(points, lang="en", entry=None, app=None, title=None, height=520, colors=None, label_bg=None):
    """THE chart of 2.9: every chart app as a dot, audience (x, US ratings) vs likeness to the earners (y, %).

    points: [name, group, ratings, score] lists. entry: ratings to enter the grossing chart (vertical line).
    app: {"name", "score", "ratings" (None for an app not launched: drawn as a horizontal orange line)}.
    colors: {group: colour} to override GROUP_COLOR (e.g. a dashboard where blue / green already mean the stores).
    label_bg: background behind the corner labels, so dots never hide them.
    """
    t = T[lang]
    colors = {**GROUP_COLOR, **(colors or {})}
    fig = go.Figure()
    for grp in "CAB":
        pts = [p for p in points if p[1] == grp]
        if not pts:
            continue
        name = t["group"][grp]
        fig.add_trace(go.Scatter(x=[p[2] for p in pts], y=[100 * p[3] for p in pts], mode="markers", name=name,
                                 marker=dict(color=colors[grp], size=7, opacity=0.55),
                                 customdata=[p[0] for p in pts], hovertemplate=t["two_hover"]))
        xs, ys = sorted(p[2] for p in pts), sorted(100 * p[3] for p in pts)
        fig.add_trace(go.Scatter(x=[quantile(xs, .5)], y=[quantile(ys, .5)], mode="markers", showlegend=False,
                                 marker=dict(color=colors[grp], size=20, line=dict(color="black", width=1.5)),
                                 hovertemplate=t["two_median"].format(grp=name.lower()) + "<extra></extra>"))
    lo = min([p[2] for p in points] + ([app["ratings"]] if app and app.get("ratings") else [])) / 2
    hi = max([p[2] for p in points] + ([app["ratings"]] if app and app.get("ratings") else [])) * 2
    fig.add_hline(y=50, line_dash="dot", line_color=GREY)
    if entry:
        fig.add_vline(x=entry, line_dash="dot", line_color=GREY)
        fig.add_annotation(x=math.log10(entry), y=1, yref="paper", text=t["two_entry"].format(e=fmt(entry, lang)),
                           showarrow=False, xanchor="left", yanchor="top", xshift=4, font=dict(size=10, color=GREY))
    # top labels in the top corners; bottom labels just under the 50 % line, where there are few dots
    for (x, y, yref, xa, ya), q in zip([(0, 1, "paper", "left", "top"), (1, 1, "paper", "right", "top"),
                                        (0, 48, "y", "left", "top"), (1, 48, "y", "right", "top")], t["two_q"]):
        fig.add_annotation(x=x, y=y, xref="paper", yref=yref, text=f"<b>{q}</b>", showarrow=False, xanchor=xa,
                           yanchor=ya, font=dict(size=10, color=GREY), yshift=-18 if yref == "paper" else 0,
                           bgcolor=label_bg)
    if app is not None:
        label = t["two_you_line"].format(n=app["name"], p=round(100 * app["score"]))
        if app.get("ratings"):
            fig.add_trace(go.Scatter(x=[app["ratings"]], y=[100 * app["score"]], mode="markers+text", text=[label],
                                     textposition="top center", textfont=dict(color=YOU, size=13), showlegend=False,
                                     marker=dict(color=YOU, size=18, symbol="star", line=dict(color="black", width=1)),
                                     hoverinfo="skip"))
        else:
            fig.add_hline(y=100 * app["score"], line_color=YOU, line_width=3, line_dash="dash")
            fig.add_annotation(x=0.5, xref="paper", y=100 * app["score"], text=f"<b>{label}</b>", showarrow=False,
                               xanchor="center", yanchor="bottom" if app["score"] < 0.85 else "top",
                               font=dict(color=YOU, size=13), bgcolor="rgba(255,159,10,0.15)")
    fig.update_xaxes(type="log", title=t["two_x"], range=[math.log10(lo), math.log10(hi)])
    fig.update_yaxes(title=t["two_y"], range=[-4, 108])
    fig.update_layout(legend=dict(orientation="h", y=-0.18))
    return _layout(fig, title, height)


def block_main(stats, rec, lang="en", investor=False):
    """MAIN block (both tabs): where the app falls in the two ways to earn, and what pushes it up or down."""
    t, g = T[lang], rec["genre"]
    spec, pts = stats.get("model"), stats["by_genre"][g].get("points")
    if not spec or not pts:
        return None
    p, push = model_score(spec, model_input(rec))
    grouped = {}
    for var, v in push.items():
        if var in PUSH_OF:
            grouped[PUSH_OF[var]] = grouped.get(PUSH_OF[var], 0.0) + v
    name = rec.get("name") or (t["app_default"] if investor else t["group"]["you"])
    ups = [t["push"][k] for k, v in sorted(grouped.items(), key=lambda kv: -kv[1]) if v > 0.15][:3]
    downs = [t["push"][k] for k, v in sorted(grouped.items(), key=lambda kv: kv[1]) if v < -0.15][:3]
    entry = stats["genres"][g]["entry_ratings"]
    ratings = rec.get("ratings") if investor else None
    if ratings:
        zone = ("big" if ratings >= entry else "small") if p >= 0.5 else ("untapped" if ratings >= entry else "neither")
        head = t["main_head_inv"].format(n=name, p=round(100 * p), g=g, r=fmt(ratings, lang), zone=t["zone"][zone])
    else:
        verdict = "high" if p >= 0.6 else "mid" if p >= 0.4 else "low"
        head = t["main_head_dev"].format(n=name, p=round(100 * p), g=g, verdict=t["main_verdict"][verdict])
    details = [t["main_up"].format(x=", ".join(ups) or t["main_none"]),
               t["main_down"].format(x=", ".join(downs) or t["main_none"]), t["main_note"]]
    fig = fig_two_ways(pts, lang, entry=entry, app={"name": name, "score": p, "ratings": ratings},
                       title=t["two_title"].format(g=g))
    return _block(head, details, fig=fig)


def _genre_facts(stats, g, lang):
    """Plain-advice sentences about a genre: one or two markets, concentration, easy-entry warning, cut-offs."""
    t, info = T[lang], stats["genres"][g]
    s, top5 = info["grossing_not_free"], info["top5_dev_share"]
    kind = "apart" if s >= APART else "same" if s <= SAME else "mixed"
    conc = "low" if top5 <= 0.10 else "high" if top5 >= 0.20 else "mid"
    return [t["market"][kind].format(s=round(100 * s), g=g), t["conc"][conc].format(top5=pct_word(top5, lang)),
            t["easy_warn"].format(g=g) if info["entry_ratings"] < 1000 else None, t["cutoffs"]]


def _top10(stats, g):
    return stats["by_genre"][g]["ladder"][0]["median"]


# ---------------------------------------------------------------- 2a. developer tab
def block_genre(stats, profile, lang="en"):
    """Developer · 1 — your genre: the target ladder, advice, benchmark apps; the genre map folded."""
    t, g = T[lang], profile["genre"]
    info = stats["genres"][g]
    bench = stats["by_genre"][g]["bench"]
    table = {"title": t["bench_title"].format(g=g), "columns": t["bench_cols"],
             "rows": [[n, r, fmt(v, lang)] for n, r, v in bench]} if bench else None
    return _block(t["genre_head"].format(g=g, entry=fmt(info["entry_ratings"], lang), top10=fmt(_top10(stats, g), lang)),
                  _genre_facts(stats, g, lang), fig=fig_ladder(stats, g, lang), table=table,
                  fig_more=fig_genre_map(stats, g, lang), more_label=t["map_more"])


def fig_models(mods, groups, highlight, lang="en"):
    """Horizontal stacked bars: the charging-model mix of each group (out of 100); `highlight` model in full colour."""
    t = T[lang]
    fig = go.Figure()
    for m in MODELS:
        vals = [100 * mods[k][m] for k in groups]
        fig.add_trace(go.Bar(
            y=[t["group"][k] for k in groups], x=vals, name=t["model"][m], orientation="h",
            marker=dict(color=MODEL_COLOR[m], opacity=1 if highlight in (None, m) else 0.3,
                        line=dict(width=3 if m == highlight else 0, color=YOU)),
            text=[f"{v:.0f}" if v >= 6 else "" for v in vals], textposition="inside", insidetextanchor="middle",
            hovertemplate="%{y} · " + t["model"][m] + ": %{x:.0f} / 100<extra></extra>"))
    fig.update_layout(barmode="stack", legend=dict(orientation="h", yanchor="top", y=-0.55, x=0, title=None))
    fig.update_xaxes(title=t["charge_x"], range=[0, 100])
    fig.update_yaxes(categoryorder="array", categoryarray=[t["group"][k] for k in reversed(groups)], title=None)
    return fig


def block_charging(stats, profile, lang="en"):
    """Developer · 2 — the full charging-model mix of each group, your model highlighted, and the most common one."""
    t, g = T[lang], profile["genre"]
    model = your_model(profile)
    mods = stats["by_genre"][g]["models"]
    groups = [k for k in "ABC" if mods.get(k, {}).get("n", 0) >= MIN_N]
    fig = _layout(fig_models(mods, groups, model, lang), t["charge_title"].format(g=g), 200 + 60 * len(groups))
    fig.update_layout(margin=dict(b=130))
    a, c = mods.get("A", {}), mods.get("C", {})
    na, nc = a.get("n", 0), c.get("n", 0)
    top = max(MODELS, key=lambda m: a.get(m, 0))
    status = "few" if min(na, nc) < MIN_N else "yes" if a[model] > c[model] else "no"
    head = t["charge_head"].format(g=g, top=t["model"][top], x=round(100 * a.get(top, 0)), m=t["model"][model],
                                   a=round(100 * a.get(model, 0)), c=round(100 * c.get(model, 0)))
    reason = t["r_few"] if status == "few" else t["r_charge"].format(a=round(100 * a[model]), c=round(100 * c[model]))
    return _block(head, [t["charge_like"] if status == "yes" else t["charge_unlike"] if status == "no" else None,
                         t["paid_warn"] if model == "Paid download" else None, t["subs_note"],
                         t["charge_n"].format(na=na, nc=nc)], fig=fig,
                  signals=[{"key": "charging", "label": t["sig"]["charging"], "status": status, "reason": reason}])


def block_prices(stats, profile, lang="en"):
    """Developer · 3 — typical cheapest → most expensive purchase of each group, the earners' usual band, yours."""
    t, g = T[lang], profile["genre"]
    pr = stats["by_genre"][g]["price"]
    amax = pr.get("A", {}).get("max", [])
    fig = go.Figure()
    rows = [k for k in "ABC" if len(pr.get(k, {}).get("max", [])) >= MIN_N]
    lo = hi = None
    if len(amax) >= MIN_N:
        lo, hi = quantile(amax, 0.25), quantile(amax, 0.75)
        # the band is a filled trace on a hidden 0–1 axis (shapes on log axes render inconsistently)
        fig.add_trace(go.Scatter(x=[lo, hi, hi, lo, lo], y=[0, 0, 1, 1, 0], yaxis="y2", fill="toself", mode="lines",
                                 line=dict(width=0), fillcolor="rgba(191,90,242,0.15)", showlegend=False,
                                 hovertemplate=t["price_band"] + f": ${lo:.2f}–${hi:.2f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=[(lo * hi) ** 0.5], y=[0.96], yaxis="y2", mode="text", text=[t["price_band"]],
                                 textfont=dict(size=11, color=GROUP_COLOR["A"]), showlegend=False, hoverinfo="skip"))
        fig.update_layout(yaxis2=dict(overlaying="y", range=[0, 1], visible=False, fixedrange=True))
    for k in rows:
        fig.add_trace(go.Scatter(x=[quantile(pr[k]["min"], 0.5), quantile(pr[k]["max"], 0.5)], y=[t["group"][k]] * 2,
                                 mode="lines+markers", showlegend=False, line=dict(color=GROUP_COLOR[k], width=6),
                                 marker=dict(size=11),
                                 hovertemplate=f"{t['group'][k]}: $%{{x:.2f}} (n = {len(pr[k]['max'])})<extra></extra>"))
    has = bool(profile.get("has_iap")) and bool(profile.get("iap_max"))
    if has:
        fig.add_trace(go.Scatter(x=[profile.get("iap_min") or profile["iap_max"], profile["iap_max"]],
                                 y=[t["group"]["you"]] * 2, mode="lines+markers", showlegend=False,
                                 line=dict(color=YOU, width=6), marker=dict(size=13),
                                 hovertemplate=t["group"]["you"] + ": $%{x:.2f}<extra></extra>"))
    order = [t["group"][k] for k in reversed(rows)] + ([t["group"]["you"]] if has else [])
    fig.update_yaxes(categoryorder="array", categoryarray=order, title=None)
    fig.update_xaxes(type="log", title=t["price_x"], tickprefix="$")
    _layout(fig, t["price_title"].format(g=g), 170 + 55 * len(order))

    sig = {"key": "price", "label": t["sig"]["price"]}
    if not has:
        return _block(t["price_none"], fig=fig)
    if lo is None:
        return _block(t["price_few"].format(g=g), fig=fig, signals=[{**sig, "status": "few", "reason": t["r_few"]}])
    p = profile["iap_max"]
    where = "price_in" if lo <= p <= hi else "price_low" if p < lo else "price_high"
    mn = profile.get("iap_min")
    return _block(t["price_head"].format(p=fmt(p, lang, 2), g=g, pct=round(100 * share_below(amax, p))),
                  [t[where].format(lo=fmt(lo, lang, 2), hi=fmt(hi, lang, 2)),
                   t["price_min"].format(p=fmt(mn, lang, 2), t=fmt(quantile(pr["A"]["min"], 0.5), lang, 2)) if mn else None,
                   t["price_vs"]], fig=fig,
                  signals=[{**sig, "status": "yes" if where == "price_in" else "no",
                            "reason": t["r_price"].format(p=fmt(p, lang, 2), lo=fmt(lo, lang, 2), hi=fmt(hi, lang, 2))}])


def _closer_to_A(a, c, x, log):
    f = math.log1p if log else (lambda z: z)
    return abs(f(x) - f(quantile(a, 0.5))) < abs(f(x) - f(quantile(c, 0.5)))


def fig_listing(stats, profile, keys, lang="en"):
    """One panel per listing variable: middle half and typical value of each group, the user's value in orange."""
    t, g = T[lang], profile["genre"]
    li = stats["by_genre"][g]["listing"]
    fig = make_subplots(rows=max(len(keys), 1), cols=1, vertical_spacing=0.1, subplot_titles=[t["panel"][k] for k in keys])
    for i, k in enumerate(keys, start=1):
        for grp in "CBA":
            v = li[k].get(grp, [])
            if len(v) < MIN_N:
                continue
            fig.add_trace(go.Scatter(x=[quantile(v, 0.25), quantile(v, 0.75)], y=[t["group"][grp]] * 2, mode="lines",
                                     showlegend=False, line=dict(color=GROUP_COLOR[grp], width=7), hoverinfo="skip"),
                          row=i, col=1)
            fig.add_trace(go.Scatter(x=[quantile(v, 0.5)], y=[t["group"][grp]], mode="markers", showlegend=False,
                                     marker=dict(color=GROUP_COLOR[grp], size=13, line=dict(width=2, color="white")),
                                     hovertemplate=f"{t['group'][grp]}: %{{x:,.0f}} (n = {len(v)})<extra></extra>"),
                          row=i, col=1)
        x = profile[k]
        fig.add_vline(x=x, line=dict(color=YOU, width=3), row=i, col=1)
        fig.add_trace(go.Scatter(x=[x], y=[t["group"]["A"]], mode="markers", marker=dict(opacity=0), showlegend=False,
                                 hovertemplate=t["group"]["you"] + ": %{x:,.0f}<extra></extra>"), row=i, col=1)
        if LISTING[k][1]:
            fig.update_xaxes(type="log", row=i, col=1)
    return _layout(fig, t["list_title"].format(g=g), 150 + 130 * len(keys))


def block_listing(stats, profile, lang="en"):
    """Developer · 4 — table: you vs the typical earner and the typical only-downloaded app, with a verdict only
    where the two groups really differ in your genre; size as context. The panels are the folded detail."""
    t, g = T[lang], profile["genre"]
    bg = stats["by_genre"][g]
    keys = [k for k in LISTING if profile.get(k) is not None]
    rows, signals = [], []
    for k in keys:
        a, c = bg["listing"][k].get("A", []), bg["listing"][k].get("C", [])
        x = profile[k]
        ma, mc = quantile(a, 0.5), quantile(c, 0.5)
        if not LISTING[k][2]:
            status = "ctx"
        elif min(len(a), len(c)) < MIN_N:
            status = "few"
        elif not bg["differs"][k]:
            status = "same"
        else:
            status = "yes" if _closer_to_A(a, c, x, LISTING[k][1]) else "no"
        rows.append([t["var"][k], fmt(x, lang), fmt(ma, lang), fmt(mc, lang), t["verdict"][status]])
        if status != "ctx":
            reason = (t["r_few"] if status == "few"
                      else t["r_list"].format(x=fmt(x, lang), a=fmt(ma, lang), c=fmt(mc, lang)))
            if status == "same":
                reason = t["verdict"]["same"] + " (" + reason + ")"
            signals.append({"key": k, "label": t["var"][k], "status": status, "reason": reason})
    clear = [s for s in signals if s["status"] in ("yes", "no")]
    head = (t["list_head"].format(k=sum(s["status"] == "yes" for s in clear), n=len(clear), g=g) if clear
            else t["list_none"].format(g=g))
    return _block(head, [t["list_clear"].format(g=g), t["title_tip"] if "title_length" in keys else None],
                  table={"title": None, "columns": t["list_cols"], "rows": rows},
                  fig_more=fig_listing(stats, profile, keys, lang), more_label=t["list_more"], signals=signals)


def block_summary(blocks, profile, lang="en"):
    """Developer · summary — every signal with its reason: 🟢 like the earners, 🔴 like the only-downloaded apps,
    ⚪ no clear difference or too few apps. Counted, not weighted (the model of step 3 will weigh them)."""
    t = T[lang]
    sig = [s for b in blocks for s in b["signals"]]
    y = sum(s["status"] == "yes" for s in sig)
    n = sum(s["status"] == "no" for s in sig)
    return _block(t["sum_head"].format(y=y, n=n, o=len(sig) - y - n), [t["sum_main"], t["sum_prob"], t["caveat"]],
                  table={"title": None, "columns": t["sum_cols"],
                         "rows": [[DOT[s["status"]], s["label"], s["reason"]] for s in sig]}, signals=sig)


def where_is_your_app(stats, profile, lang="en"):
    """Developer tab: summary + four blocks for one app (see the module docstring for the block format)."""
    out = {"main": block_main(stats, profile, lang),
           "genre": block_genre(stats, profile, lang), "charging": block_charging(stats, profile, lang),
           "prices": block_prices(stats, profile, lang), "listing": block_listing(stats, profile, lang)}
    out["summary"] = block_summary([out["charging"], out["prices"], out["listing"]], profile, lang)
    return out


# ---------------------------------------------------------------- 2b. investor tab
def inv_map(stats, genre=None, lang="en"):
    """Investor · I1 — the opportunity map and a sortable table of every genre."""
    t = T[lang]
    rows = []
    for g in stats["genre_order"]:
        r = stats["genres"][g]
        rows.append([g, round(r["catalogue_apps"]), round(r["entry_ratings"]), round(100 * r["grossing_not_free"]),
                     round(100 * r["top5_dev_share"]), round(100 * r["charging_share"]), r["median_max_iap"]])
    return _block(t["i_map_head"], [t["i_map_warn"], t["cutoffs"]], fig=fig_genre_map(stats, genre, lang),
                  table={"title": None, "columns": t["i_cols"], "rows": rows, "sortable": True})


def inv_genre(stats, g, lang="en", chosen=True):
    """Investor · I2 — the business of one genre: ladder, one or two markets, concentration, how earners charge."""
    t = T[lang]
    info, bg = stats["genres"][g], stats["by_genre"][g]
    mods = {k: v for k, v in bg["models"].items() if k in "AB"}
    n = sum(v["n"] for v in mods.values()) or 1
    mix = {m: sum(v[m] * v["n"] for v in mods.values()) / n for m in MODELS}
    mix_txt = ", ".join(f"{round(100 * v)} {t['model'][m].lower()}"
                        for m, v in sorted(mix.items(), key=lambda kv: -kv[1]) if v >= 0.05)
    earn_max = sorted(bg["price"].get("A", {}).get("max", []) + bg["price"].get("B", {}).get("max", []))
    prices = (t["i_prices"].format(lo=fmt(quantile(earn_max, 0.25), lang, 2), hi=fmt(quantile(earn_max, 0.75), lang, 2))
              if len(earn_max) >= MIN_N else None)
    return _block(t["i_genre_head"].format(g=g, entry=fmt(info["entry_ratings"], lang), top10=fmt(_top10(stats, g), lang)),
                  ([] if chosen else [t["pick"].format(g=g)]) + _genre_facts(stats, g, lang)[:3]
                  + [t["i_mix"].format(mix=mix_txt), prices],
                  fig=fig_ladder(stats, g, lang))


def inv_factories(stats, g=None, lang="en", top=20):
    """Investor · I3 — developers with >= 2 grossing apps (the top `top` in the chart); those in genre `g` in orange."""
    t = T[lang]
    fac = stats["factories"]
    show = [f for f in fac if g is None or g in f["genres"]][:top]   # with a genre: the factories present in it
    fig = go.Figure(go.Bar(
        y=[f["name"] for f in show], x=[f["apps"] for f in show], orientation="h", showlegend=False,
        marker_color=YOU if g else ACCENT,
        hovertext=[", ".join(f["genres"]) + "<br>" + ", ".join(f["examples"]) for f in show], hoverinfo="text+x"))
    fig.update_yaxes(autorange="reversed", title=None)
    fig.update_xaxes(title=t["fac_x"], dtick=1)
    _layout(fig, t["fac_title"], 120 + 24 * len(show))
    k = sum(g in f["genres"] for f in fac)
    rows = [[f["name"], f["apps"], ", ".join(f["genres"]), ", ".join(f["examples"])] for f in fac
            if g is None or g in f["genres"]]
    head = t["fac_head"].format(n=len(fac), k=k, g=g) if g else t["fac_head_all"].format(n=len(fac))
    return _block(head, [t["fac_note"]], fig=fig,
                  table={"title": None, "columns": t["fac_cols"], "rows": rows, "sortable": True})


def inv_candidates(stats, g=None, min_years=5, min_days=90, max_ratings=5000, lang="en"):
    """Investor · I4 — grossing apps that look neglected: old, not updated for a while, and with fewer than
    `max_ratings` US ratings (the usual ratings for their genre and rank band are shown for comparison)."""
    t = T[lang]
    rows = [a for a in stats["grossing_apps"]
            if (g is None or a["genre"] == g) and a["years"] >= min_years and a["days"] >= min_days
            and a["ratings"] < max_ratings]
    rows.sort(key=lambda a: a["rank"])
    head = t["cand_head"].format(n=len(rows), y=fmt(min_years, lang), d=fmt(min_days, lang), r=fmt(max_ratings, lang))
    return _block(head if rows else t["cand_none"], [t["cand_note"]],
                  table={"title": None, "columns": t["cand_cols"], "sortable": True,
                         "rows": [[a["name"], a["genre"], a["dev"], a["rank"], round(a["ratings"]), round(a["usual"]),
                                   round(a["years"], 1), round(a["days"])] for a in rows]})


def app_profile(a):
    """An app record -> the developer-tab profile (how it charges stays unknown when has_iap is None)."""
    return {"genre": a["genre"], "price": a.get("price") or 0, "has_iap": a.get("has_iap"), "has_ads": a.get("has_ads"),
            "iap_min": a.get("iap_min"), "iap_max": a.get("iap_max"),
            **{k: a[k] for k in LISTING if a.get(k) is not None}}


def _band_of(rank):
    return next((i for i, (lo, hi) in enumerate(BANDS) if lo <= rank <= hi), None) if rank else None


def app_record(stats, inp, lang="en"):
    """The investor's inputs -> an app record. `inp` keys: name, genre, rank_grossing, rank_free (None / 0 = not in
    that chart), ratings (US), years (on the store), days (since the last update), price, has_iap / has_ads
    (True / False / None = unknown), iap_min, iap_max, and the listing variables of the developer tab."""
    a = {k: inp.get(k) for k in ["genre", "rank_grossing", "rank_free", "ratings", "years", "days", "price", "has_iap",
                                 "has_ads", "iap_min", "iap_max", *LISTING]}
    a["name"] = inp.get("name") or T[lang]["app_default"]
    a["rank_grossing"] = a["rank_grossing"] or None
    a["rank_free"] = a["rank_free"] or None
    a["group"] = ("B" if a["rank_grossing"] and a["rank_free"] else "A" if a["rank_grossing"]
                  else "C" if a["rank_free"] else None)
    b = _band_of(a["rank_grossing"])
    a["usual"] = stats["by_genre"][a["genre"]]["ladder"][b]["median"] if b is not None else None
    return a


def inv_app(stats, a, lang="en"):
    """Investor · the app the investor is thinking of buying: where it stands, what a buyer could improve
    (untapped monetisation, low prices, neglect, size for its rank) and the developer-tab signals."""
    t = T[lang]
    g, bg = a["genre"], stats["by_genre"][a["genre"]]

    def ints(v):
        return "–" if v is None else fmt(v, lang)

    notes = []
    if a["group"] is None:
        lad = [r for r in bg["ladder"] if r["median"]]
        near = min(lad, key=lambda r: abs(math.log10(1 + r["median"]) - math.log10(1 + (a["ratings"] or 0))))
        smallest = min(r["median"] for r in lad)
        if (a["ratings"] or 0) < 0.5 * smallest:                  # smaller than any step of the ladder
            head = t["app_band_none"].format(n=a["name"], g=g, r=fmt(a["ratings"] or 0, lang),
                                             e=fmt(stats["genres"][g]["entry_ratings"], lang))
        else:
            band = t["band"].format(a=BANDS[near["band"]][0], b=BANDS[near["band"]][1])
            head = t["app_status"][None].format(n=a["name"], g=g, r=fmt(a["ratings"] or 0, lang), band=band)
    else:
        head = t["app_status"][a["group"]].format(n=a["name"], g=g, rg=ints(a["rank_grossing"]),
                                                  rf=ints(a["rank_free"]))
    if a["usual"] and a["ratings"] is not None:
        ratio = a["ratings"] / a["usual"]
        key = "app_small" if ratio < 0.5 else "app_big" if ratio > 2 else "app_normal"
        notes.append(t[key].format(r=fmt(a["ratings"], lang), u=fmt(a["usual"], lang)))
    m = bg["days_earners"]
    if a["days"] is not None:
        notes.append(t["app_stale" if a["days"] > max(60, 3 * m) else "app_fresh"].format(
            d=fmt(a["days"], lang), m=fmt(m, lang), g=g))
    prof = app_profile(a)
    known = a["has_iap"] is not None or (a["price"] or 0) > 0
    if not known:
        notes.append(t["app_unknown"])
    elif not a["has_iap"]:
        A = bg["models"].get("A", {})
        notes.append(t["app_noiap"].format(x=round(100 * (A.get("IAP only", 0) + A.get("IAP + ads", 0))), g=g))
    else:
        amax = bg["price"].get("A", {}).get("max", [])
        if len(amax) >= MIN_N and a["iap_max"]:
            lo, hi = quantile(amax, 0.25), quantile(amax, 0.75)
            key = "app_cheap" if a["iap_max"] < lo else "app_price_high" if a["iap_max"] > hi else "app_price_ok"
            notes.append(t[key].format(p=fmt(a["iap_max"], lang, 2), lo=fmt(lo, lang, 2), hi=fmt(hi, lang, 2)))

    model = t["model"][your_model(prof)] if known else "–"
    iap = (f"{fmt(a['iap_min'], lang, 2)}–{fmt(a['iap_max'], lang, 2)} $" if a.get("has_iap") and a["iap_max"]
           else "–")
    vals = [g, t["group"][a["group"]], ints(a["rank_grossing"]), ints(a["rank_free"]), ints(a["ratings"]),
            ints(a["usual"]), "–" if a["years"] is None else fmt(a["years"], lang, 1), ints(a["days"]), model, iap]
    blocks = ([block_charging(stats, prof, lang), block_prices(stats, prof, lang)] if known else [])
    blocks.append(block_listing(stats, prof, lang))
    vs = block_summary(blocks, prof, lang)["table"]
    vs["title"] = t["app_vs"]
    return _block(head, notes + [t["app_note"]],
                  table={"title": None, "columns": t["app_facts"], "rows": [list(r) for r in zip(t["app_rows"], vals)]},
                  extra_table=vs)


def _row(t, x, key, mark=False):
    known = x.get("has_iap") is not None or (x.get("price") or 0) > 0
    return ["▶" if mark else "", x["name"], int(x[key]) if x.get(key) else "–", round(x["ratings"] or 0),
            "–" if x["years"] is None else round(x["years"], 1), "–" if x["days"] is None else round(x["days"]),
            t["model"][your_model(app_profile(x))] if known else "–",
            x["iap_max"] if x.get("has_iap") and x.get("iap_max") else "–"]


def inv_peers(stats, a, lang="en", k=5):
    """Investor · the app's direct rivals: the chart apps up to `k` ranks above and below the rank the investor
    typed (grossing chart first, else top-free). If the app is in no chart: the 2k grossing apps of its genre with the
    most similar number of ratings. The app itself is inserted as the row marked ▶."""
    t = T[lang]
    g = a["genre"]
    pool = [x for x in stats["apps"].values() if x["genre"] == g]
    if a["group"] is not None:
        key, chart = ("rank_grossing", "g") if a["rank_grossing"] else ("rank_free", "f")
        r0 = a[key]
        near = [x for x in pool if x[key] is not None and abs(x[key] - r0) <= k and x[key] != r0]
        rows = sorted([_row(t, x, key) for x in near] + [_row(t, a, key, mark=True)],
                      key=lambda r: (r[2], r[0] != "▶"))
        ranks = [r[2] for r in rows]
        head = t["peers_head"].format(k=len(near), n=a["name"], g=g, chart=t["chart"][chart], a=min(ranks),
                                      b=max(ranks))
    else:
        key = "rank_grossing"
        lr = math.log10(1 + (a["ratings"] or 0))
        near = sorted((x for x in pool if x[key] is not None),
                      key=lambda x: abs(math.log10(1 + x["ratings"]) - lr))[:2 * k]
        rows = sorted([_row(t, x, key) for x in near] + [_row(t, a, key, mark=True)], key=lambda r: r[3])
        head = t["peers_head_size"].format(k=len(near), n=a["name"], g=g)
    more = t["peers_more"].format(n=a["name"], x=sum(x["ratings"] < (a["ratings"] or 0) for x in near),
                                  y=sum((x["days"] or 0) > (a["days"] or 0) for x in near))
    return _block(head, [more], table={"title": None, "columns": t["peers_cols"], "rows": rows, "sortable": True})


def investor_view(stats, inp, lang="en"):
    """Investor tab, centred on ONE app the investor is thinking of buying, described by its data (see
    app_record for the keys; it does not need to be in our database).
    Blocks: app (where it stands, what a buyer could improve, signals) · genre (ladder with the app, market facts;
    genre map folded) · peers (its direct rivals, or the earners of its size) · factories in its genre.
    inv_candidates (scan for neglected earners) is kept for a future version with an up-to-date database."""
    t = T[lang]
    a = app_record(stats, inp, lang)
    g = a["genre"]
    gen = inv_genre(stats, g, lang)
    gen["headline"] = t["inv_genre_head"].format(g=g, n=a["name"], entry=fmt(stats["genres"][g]["entry_ratings"], lang),
                                                 top10=fmt(_top10(stats, g), lang))
    gen["fig"] = fig_ladder(stats, g, lang, app=a)
    gen["fig_more"], gen["more_label"] = fig_genre_map(stats, g, lang), t["map_more_inv"].format(g=g)
    return {"main": block_main(stats, a, lang, investor=True),
            "app": inv_app(stats, a, lang), "genre": gen, "peers": inv_peers(stats, a, lang),
            "factories": inv_factories(stats, g, lang)}
