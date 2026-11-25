"""Build GooglePlay-DB-Map_en.html and _es.html: the same interactive map as César's AppStore-DB-Map_*.html
(diagram + table cards + variables with type and range), filled from data/google_play/gp_*.csv.

César's page is used as the template, so both maps look and work the same. Variable descriptions reuse his
wording for the columns both stores share; Play-only columns are described in PLAY below.

    python 01_data_collection/google_play_db_map.py
"""
import json
import re
import statistics
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data" / "google_play"

# ----------------------------------------------------------------------------- tables
# name, group, (en, es) description, (en, es) grain, PK, FK
TABLES = [
    ("gp_apps_metadata", "core",
     ("Basic listing of each app found on Play: name, developer, category, age rating, release date, Android requirements, permissions.",
      "Ficha básica de cada app encontrada en Play: nombre, developer, categoría, edad recomendada, fecha de lanzamiento, requisitos de Android, permisos."),
     ("1 row per app found on Play", "1 fila por app encontrada en Play"), ["trackId"], ["package_name"]),
    ("gp_storefront_metrics", "core",
     ("Success metrics in the US store: rating, number of ratings, exact installs, price, version, age, days since the last update, rating per device.",
      "Métricas de éxito en la tienda de EE. UU.: rating, nº de valoraciones, instalaciones exactas, precio, versión, antigüedad, días desde la última actualización, rating por dispositivo."),
     ("1 row per app (country = us)", "1 fila por app (country = us)"), ["trackId", "country", "snapshot_date"], ["trackId"]),
    ("gp_app_match", "sample",
     ("Every App Store app of the sample and its Play app, if found: how it was matched, by whom, and why a candidate was rejected.",
      "Todas las apps del App Store de la muestra y su app de Play, si se encontró: cómo se emparejó, quién la buscó y por qué se descartó un candidato."),
     ("1 row per App Store app (found or not)", "1 fila por app del App Store (encontrada o no)"), ["trackId"], ["package_name"]),
    ("gp_apps_text", "content",
     ("Full description, short description and notes of the latest update (long text for NLP).",
      "Descripción completa, descripción corta y notas de la última actualización (texto largo para NLP)."),
     ("1 row per app", "1 fila por app"), ["trackId"], ["trackId"]),
    ("gp_reviews", "rank",
     ("The ~20 \"most relevant\" reviews shown on the page: stars, text, likes, version and the developer's reply. No usernames; the ID is hashed.",
      "Las ~20 reseñas \"más relevantes\" de la página: estrellas, texto, likes, versión y respuesta del developer. Sin nombres de usuario; el ID va cifrado."),
     ("1 row per review", "1 fila por reseña"), ["review_id_hash"], ["trackId"]),
    ("gp_page_features", "page",
     ("What only the page shows: ads, in-app purchases and their price range, star histogram, data safety, events, video, size of each section.",
      "Lo que solo enseña la página: anuncios, compras dentro de la app y su rango de precios, histograma de estrellas, seguridad de datos, eventos, vídeo, tamaño de cada sección."),
     ("1 row per app", "1 fila por app"), ["trackId", "country"], ["trackId"]),
    ("gp_similar_apps", "derived",
     ("\"Similar apps\": which apps Play recommends alongside each one. Edges of the graph.",
      "\"Apps similares\": qué apps recomienda Play junto a cada una. Aristas del grafo."),
     ("1 row per app → similar edge", "1 fila por arista app → similar"), ["package_name", "target_package"], ["trackId", "target_trackId"]),
    ("gp_more_by_developer", "derived",
     ("\"More by\": other apps of the same developer shown on the page. Edges of the graph.",
      "\"Más de\": otras apps del mismo developer que salen en la página. Aristas del grafo."),
     ("1 row per app → same-developer edge", "1 fila por arista app → mismo developer"), ["package_name", "target_package"], ["trackId", "target_trackId"]),
    ("gp_app_cards", "derived",
     ("Basic data of every app that appears in those sections, most of them outside our sample: the nodes of the graph, read from the small card.",
      "Datos básicos de todas las apps que salen en esas secciones, la mayoría fuera de la muestra: los nodos del grafo, leídos de la tarjeta pequeña."),
     ("1 row per linked app", "1 fila por app enlazada"), ["package_name"], ["target_trackId"]),
]

GROUPS = {
    "en": {
        "core": ("App core", "One row per app found on Play: who it is and how it is doing in the US store."),
        "sample": ("Matching with the App Store", "Which Play app belongs to each App Store app, and how we know."),
        "content": ("Listing text", "Long text, kept apart."),
        "rank": ("Reviews", "Opinions shown on the page."),
        "page": ("Page features", "Signals that only the Play page shows."),
        "derived": ("App graph", "Links between apps (Similar apps, More by) and the linked apps."),
    },
    "es": {
        "core": ("Núcleo de la app", "Una fila por app encontrada en Play: quién es y cómo le va en la tienda de EE. UU."),
        "sample": ("Emparejamiento con el App Store", "Qué app de Play corresponde a cada app del App Store, y cómo lo sabemos."),
        "content": ("Texto de la ficha", "Texto largo, separado."),
        "rank": ("Reseñas", "Opiniones que enseña la página."),
        "page": ("Rasgos de la página", "Señales que solo enseña la página de Play."),
        "derived": ("Grafo de apps", "Enlaces entre apps (Apps similares, Más de) y las apps enlazadas."),
    },
}

NODES = {  # x, y in César's 980 x 470 diagram
    "gp_apps_metadata": (470, 235), "gp_storefront_metrics": (470, 60), "gp_page_features": (470, 410),
    "gp_app_match": (150, 235), "gp_apps_text": (270, 120), "gp_reviews": (270, 350),
    "gp_similar_apps": (750, 120), "gp_more_by_developer": (750, 350), "gp_app_cards": (880, 235),
}
EDGES = {
    "en": [("gp_app_match", "gp_apps_metadata", "Apple ↔ Play"), ("gp_apps_metadata", "gp_storefront_metrics", "metrics"),
           ("gp_apps_metadata", "gp_page_features", "page"), ("gp_apps_metadata", "gp_apps_text", None),
           ("gp_apps_metadata", "gp_reviews", None), ("gp_apps_metadata", "gp_similar_apps", "similar"),
           ("gp_apps_metadata", "gp_more_by_developer", "more by"), ("gp_similar_apps", "gp_app_cards", None),
           ("gp_more_by_developer", "gp_app_cards", "target")],
    "es": [("gp_app_match", "gp_apps_metadata", "Apple ↔ Play"), ("gp_apps_metadata", "gp_storefront_metrics", "métricas"),
           ("gp_apps_metadata", "gp_page_features", "página"), ("gp_apps_metadata", "gp_apps_text", None),
           ("gp_apps_metadata", "gp_reviews", None), ("gp_apps_metadata", "gp_similar_apps", "similares"),
           ("gp_apps_metadata", "gp_more_by_developer", "más de"), ("gp_similar_apps", "gp_app_cards", None),
           ("gp_more_by_developer", "gp_app_cards", "destino")],
}

# ----------------------------------------------------------------------------- variables
# Play-only columns, or shared names whose meaning differs on Play: (en, es, type or None = guess)
PLAY = {
    "trackId": ("App Store ID of the app (join key with the App Store tables).", "ID de la app en el App Store (clave de unión con las tablas del App Store).", "id"),
    "package_name": ("Play package name: the app's ID on Google Play.", "Nombre del paquete: el ID de la app en Google Play.", "id"),
    "artistId": ("Play developer ID.", "ID del developer en Play.", "id"),
    "primaryGenreId": ("Play category code.", "Código de la categoría de Play.", "cat"),
    "primaryGenreName": ("Play category (different list from Apple's genres).", "Categoría de Play (lista distinta de los géneros de Apple).", "cat"),
    "contentAdvisoryRating": ("Age rating in the US store (ESRB scale, not Apple's 4+ / 9+…).", "Edad recomendada en la tienda de EE. UU. (escala ESRB, no la 4+ / 9+… de Apple).", "cat"),
    "content_descriptors": ("Extra notes of the age rating (e.g. Users Interact, In-Game Purchases).", "Notas extra de la edad recomendada (p. ej. Users Interact, In-Game Purchases).", "cat"),
    "developer_country": ("Country of the developer, from the address on the page.", "País del developer, sacado de la dirección de la página.", "cat"),
    "min_android": ("Minimum Android version required.", "Versión mínima de Android.", "cat"),
    "target_sdk": ("Android API level the app is built for.", "Nivel de API de Android para el que está hecha.", "cat"),
    "n_screenshots": ("Number of screenshots.", "Nº de capturas de pantalla.", "num"),
    "n_permission_groups": ("Number of permission groups the app asks for.", "Nº de grupos de permisos que pide la app.", "num"),
    "permission_groups": ("Permission groups, separated by |.", "Grupos de permisos, separados por |.", "id"),
    "summary": ("Short description shown under the title.", "Descripción corta que sale bajo el título.", "texto"),
    "releaseNotes": ("Notes of the latest update (\"What's new\").", "Notas de la última actualización (\"Novedades\").", "texto"),
    "written_review_count": ("Number of ratings with a written review. The only rating count of Play that is per country: compare it with Apple's us count, not userRatingCount.",
                             "Nº de valoraciones con reseña escrita. Es el único recuento de Play que es por país: compárese con el recuento us de Apple, no userRatingCount.", "num"),
    "userRatingCount": ("Total number of ratings, all countries added up (proxy for reach, not downloads). Not comparable in level with Apple's userRatingCount, which counts one country.",
                        "Nº total de valoraciones, sumando todos los países (proxy de alcance, no son descargas). No es comparable en nivel con el userRatingCount de Apple, que cuenta un solo país.", "num"),
    "log_rating_count": ("log(1 + number of ratings): reach on a manageable scale. Built from the global userRatingCount.",
                         "log(1 + nº de valoraciones): el alcance en escala manejable. Calculado con el userRatingCount global.", "num"),
    "averageUserRating": ("Average rating (perceived quality). Play gives more weight to recent ratings, so it is not a plain average of all versions.",
                          "Rating medio (calidad percibida). Play da más peso a las valoraciones recientes, así que no es una media simple de todas las versiones.", "num"),
    "ratings_5": ("Number of 5-star ratings: the US star distribution scaled to the global total (the five add up to userRatingCount). Use only as shares.",
                  "Nº de valoraciones de 5 estrellas: el reparto de estrellas de EE. UU. escalado al total mundial (las cinco suman userRatingCount). Usar solo como proporción.", "num"),
    "share_1_star": ("Share of ratings that are 1 star (polarization), from the US star distribution.",
                     "Parte de las valoraciones que son de 1 estrella (polarización), según el reparto de estrellas de EE. UU.", "num"),
    "share_5_star": ("Share of ratings that are 5 stars, from the US star distribution.",
                     "Parte de las valoraciones que son de 5 estrellas, según el reparto de estrellas de EE. UU.", "num"),
    "country": ("Store the page was downloaded from (always us). Some variables are still global: see the tag of each one.",
                "Tienda de la que se descargó la página (siempre us). Algunas variables son globales igualmente: ver la etiqueta de cada una.", "cat"),
    "rating": ("Review stars (reviews shown in the US store).", "Estrellas de la reseña (reseñas que muestra la tienda de EE. UU.).", None),
    "installs_exact": ("Exact number of installs (Play only; Apple does not publish downloads).", "Nº exacto de instalaciones (solo Play; Apple no publica descargas).", "num"),
    "installs_label": ("Install bucket shown on the page.", "Tramo de instalaciones que enseña la página.", "cat"),
    "log_installs": ("log(1 + installs): reach on a manageable scale.", "log(1 + instalaciones): alcance en una escala manejable.", "num"),
    "price": ("Price in USD.", "Precio en USD.", "num"),
    "chart_rank": ("Position in a Play chart, if the page shows one.", "Posición en un chart de Play, si la página la enseña.", "num"),
    "chart_name": ("Which chart (e.g. top free social).", "Qué chart (p. ej. top free social).", "cat"),
    "score_by_device": ("Rating per device type (JSON, device code → rating). 2 = phone (same as the main rating); the other codes are other devices (tablet, Chromebook, watch, TV, car…), mapping not confirmed.",
                        "Rating por tipo de dispositivo (JSON, código → rating). 2 = móvil (igual que el rating principal); los demás códigos son otros dispositivos (tablet, Chromebook, reloj, TV, coche…), sin confirmar cuál es cuál.", "dev"),
    "available": ("The page was found in the US store.", "La página está en la tienda de EE. UU.", "bool"),
    "contains_ads": ("The page says \"Contains ads\" (Play only).", "La página dice \"Contiene anuncios\" (solo Play).", "bool"),
    "data_shared": ("Data safety: shares data with third parties.", "Seguridad de datos: comparte datos con terceros.", "bool"),
    "data_collected": ("Data safety: collects data.", "Seguridad de datos: recoge datos.", "bool"),
    "data_encrypted": ("Data safety: data is encrypted in transit.", "Seguridad de datos: los datos van cifrados.", "bool"),
    "data_deletable": ("Data safety: the user can ask to delete the data.", "Seguridad de datos: el usuario puede pedir que se borren.", "bool"),
    "data_shared_types": ("Types of data shared, as shown.", "Tipos de datos compartidos, tal como salen.", "texto"),
    "data_collected_types": ("Types of data collected, as shown.", "Tipos de datos recogidos, tal como salen.", "texto"),
    "n_similar_apps": ("Number of apps in \"Similar apps\".", "Nº de apps en \"Apps similares\".", None),
    "n_more_by_developer": ("Number of apps in \"More by\".", "Nº de apps en \"Más de\".", None),
    "n_reviews_on_page": ("Number of reviews on the page.", "Nº de reseñas en la página.", None),
    "thumbs_up": ("Number of people who found the review helpful.", "Nº de personas a las que les sirvió la reseña.", "num"),
    "has_dev_reply": ("The developer answered the review.", "El developer respondió a la reseña.", "bool"),
    "reply_date": ("Date of the developer's reply.", "Fecha de la respuesta del developer.", "fecha"),
    "target_package": ("Linked app (edge destination).", "App enlazada (destino de la arista).", "id"),
    "target_trackId": ("App Store ID of the linked app, if it is in our sample.", "ID en el App Store de la app enlazada, si está en la muestra.", "id"),
    "target_in_sample": ("The linked app is also in our sample.", "La app enlazada también está en la muestra.", "bool"),
    "apple_trackName": ("App name in the App Store.", "Nombre de la app en el App Store.", "id"),
    "apple_artistName": ("Developer name in the App Store.", "Nombre del developer en el App Store.", "id"),
    "play_trackName": ("App name on Play (empty if not found).", "Nombre de la app en Play (vacío si no se encontró).", "id"),
    "play_artistName": ("Developer name on Play.", "Nombre del developer en Play.", "id"),
    "match_method": ("How the Play app was found; rohan_* = Rohan's match, re-downloaded from the US store.", "Cómo se encontró la app de Play; rohan_* = emparejamiento de Rohan, descargado de nuevo de la tienda de EE. UU.", "cat"),
    "match_score": ("Title similarity between both stores, 0–1.", "Parecido del título entre las dos tiendas, 0–1.", "num"),
    "best_candidate": ("Package that was tried and rejected.", "Paquete que se probó y se descartó.", "id"),
    "rejected": ("Why that package was rejected.", "Por qué se descartó ese paquete.", "cat"),
    "rejected_method": ("Method of the rejected match.", "Método del emparejamiento descartado.", "cat"),
    "searched_by": ("Who matched the app: sergio (our search) or rohan (his crosswalk).", "Quién emparejó la app: sergio (nuestra búsqueda) o rohan (su cruce).", "cat"),
    "rohan_verified": ("Rohan's own check of his match.", "Comprobación de Rohan de su emparejamiento.", "bool"),
    "priority_group": ("Group of the App Store sample.", "Grupo de la muestra del App Store.", "cat"),
    "found_on_play": ("The app has a Play page (if False, it is not in the other tables).", "La app tiene página en Play (si es False, no está en las demás tablas).", "bool"),
    "n_requests": ("Play requests used to match the app.", "Peticiones a Play para emparejar la app.", "num"),
    "in_app_range_text": ("In-app price range as shown on the card.", "Rango de precios dentro de la app, tal como sale en la tarjeta.", "cat"),
    "seen_on": ("First app page where it was seen.", "Primera página de app en la que salió.", "id"),
    "times_seen": ("How many of our app pages link to it (rough in-degree).", "Cuántas de nuestras páginas enlazan a ella (grado de entrada aproximado).", "num"),
    "in_sample": ("The linked app is also one of our matched apps.", "La app enlazada también es una de nuestras apps emparejadas.", "bool"),
}
for _i, (_en, _es) in {4: ("4-star", "4 estrellas"), 3: ("3-star", "3 estrellas"), 2: ("2-star", "2 estrellas"),
                       1: ("1-star", "1 estrella")}.items():
    PLAY[f"ratings_{_i}"] = tuple(t.replace("5-star", _en).replace("5 estrellas", _es) for t in PLAY["ratings_5"][:2]) + ("num",)

# Scope of the country-sensitive variables: every page comes from the US store (gl=us), but Play shows some
# values for all countries together. Checked on 5 apps (us / es / in) and on the final data (see DECISIONS.md).
SCOPE = {
    "us": ["averageUserRating", "written_review_count", "share_1_star", "share_5_star", "price", "currency", "is_free",
           "iap_min_price", "iap_max_price", "in_app_range_text", "contentAdvisoryRating", "content_descriptors",
           "chart_rank", "chart_name", "score_by_device", "n_similar_apps", "n_reviews_on_page", "rating", "content",
           "thumbs_up", "has_dev_reply"],
    "global": ["userRatingCount", "log_rating_count", "ratings_1", "ratings_2", "ratings_3", "ratings_4", "ratings_5",
               "installs_exact", "installs_label", "log_installs", "contains_ads", "n_permission_groups",
               "permission_groups"],
}
SCOPE_TAG = {"en": {"us": "<b>US store.</b> ", "global": "<b>Global (all countries).</b> "},
             "es": {"us": "<b>Tienda de EE. UU.</b> ", "global": "<b>Global (todos los países).</b> "}}
SCOPE_OF = {c: s for s, cols in SCOPE.items() for c in cols}

TEXT = {"description", "summary", "releaseNotes", "content", "sellerUrl", "data_shared_types", "data_collected_types"}


def cesar_cols(lang):
    s = (HERE / f"AppStore-DB-Map_{lang}.html").read_text(encoding="utf-8")
    cols = json.loads(re.search(r"const COLS=(\{.*?\});\n", s).group(1))
    return s, {c: (d, k) for rows in cols.values() for c, d, k, _ in rows}


def number(x, lang):
    s = f"{x:,.0f}" if float(x).is_integer() else f"{x:,.2f}".rstrip("0").rstrip(".")
    return s.translate(str.maketrans(",.", ".,")) if lang == "es" else s


def guess(col, s):
    if col in TEXT:
        return "texto"
    if s.dtype == bool or set(s.dropna().unique()) <= {True, False} and s.notna().any():
        return "bool"
    if col.endswith(("_date", "_at")) or col in ("updated", "currentVersionReleaseDate"):
        return "fecha"
    if pd.api.types.is_numeric_dtype(s):
        return "num" if s.nunique() > 8 else "cat"
    return "id" if s.nunique() > 0.5 * max(s.notna().sum(), 1) else "cat"


def values(s, kind, lang):
    es = lang == "es"
    s = s.dropna()
    if s.empty:
        return "sin datos" if es else "no data"
    n = lambda x: number(x, lang)  # noqa: E731
    if kind == "texto":
        return "texto libre" if es else "free text"
    if kind == "id":
        return f"{n(s.nunique())} {'valores distintos' if es else 'distinct values'}"
    if kind == "fecha":
        d = s.astype(str).str[:10]
        return f"{d.min()} → {d.max()}"
    if kind == "num":
        return f"{n(s.min())} → {n(s.max())}  ({'mediana' if es else 'median'} {n(statistics.median(s))})"
    if kind == "dev":
        keys = pd.Series([k for v in s for k in json.loads(v)]).value_counts()
        return ("códigos: " if es else "codes: ") + " · ".join(f"{k} ({n(v)})" for k, v in keys.items())
    vc = s.astype(str).str.replace(r"\.0$", "", regex=True).value_counts()
    if len(vc) <= 8:
        return " · ".join(f"{k} ({n(v)})" for k, v in vc.items())
    return f"{n(len(vc))} {'valores, p. ej.:' if es else 'values, e.g.:'} " + " · ".join(vc.index[:4])


def build(lang, data):
    tpl, theirs = cesar_cols(lang)
    es = lang == "es"
    cols, T = {}, []
    for name, grp, desc, grain, pk, fk in TABLES:
        df = data[name]
        rows = []
        for c in df.columns:
            if c in PLAY:
                d, k = PLAY[c][1 if es else 0], PLAY[c][2]
            elif c in theirs:
                d, k = theirs[c]
            else:
                raise KeyError(f"no description for {name}.{c}")
            if c in SCOPE_OF:
                d = SCOPE_TAG[lang][SCOPE_OF[c]] + d
            k = k if k and k not in ("vacío", "vacio") else guess(c, df[c])
            if k in ("num", "cat") and (not pd.api.types.is_numeric_dtype(df[c]) or df[c].dtype == bool):
                k = guess(c, df[c])
            elif k == "cat" and df[c].nunique() > 8:
                k = "num"
            rows.append([c, d, "cat" if k == "dev" else k, values(df[c], k, lang)])
        cols[name] = rows
        T.append([name, grp, len(df), desc[es], grain[es], pk, fk, ", ".join(df.columns)])
    G = {k: {"name": v[0], "c": "--" + k, "p": v[1]} for k, v in GROUPS[lang].items()}
    js = lambda o: json.dumps(o, ensure_ascii=False)  # noqa: E731
    out = tpl
    out = re.sub(r"const G=\{.*?\n\};", "const G=" + js(G) + ";", out, flags=re.S)
    out = re.sub(r"const T=\[.*?\n\];", "const T=[\n" + ",\n".join(" " + js(t) for t in T) + "\n];", out, flags=re.S)
    out = re.sub(r"const N=\{.*?\n\};", "const N=" + js({k: [*v, next(t[1] for t in TABLES if t[0] == k)] for k, v in NODES.items()}) + ";", out, flags=re.S)
    out = re.sub(r"const E=\[.*?\n\];", "const E=" + js([[a, b] + ([l] if l else []) for a, b, l in EDGES[lang]]) + ";", out, flags=re.S)
    out = re.sub(r"const COLS=\{.*?\};\n", lambda m: "const COLS=" + js(cols) + ";\n", out, flags=re.S)
    out = out.replace('"apps_metadata"', '"gp_apps_metadata"')
    n_apps = len(data["gp_app_match"])
    n_found = int(data["gp_app_match"].found_on_play.sum())
    if es:
        out = out.replace("<title>Mapa de datos App Store</title>", "<title>Mapa de datos Google Play</title>")
        out = re.sub(r"<h1>.*?</h1>", "<h1>Base de datos Google Play</h1>", out)
        lead = (f"Las {len(TABLES)} tablas que genera <code>GooglePlay/google_play_collect.py</code>: la parte de Google Play de las "
                f"{number(n_apps, lang)} apps de la muestra del App Store, todas descargadas de la tienda de <b>EE. UU.</b> "
                f"({number(n_found, lang)} encontradas en Play). Se unen con las tablas del App Store por <b>trackId</b>; "
                f"<b>package_name</b> es el ID en Play. Las cifras de filas son las de la recogida final (23–25 nov 2026).")
        out = out.replace("filas en el ejemplo.", "filas.")
        out = out.replace("Relaciones entre tablas alrededor de apps_metadata", "Relaciones entre tablas alrededor de gp_apps_metadata")
        note = ("PK = clave de la tabla · FK punteada = enlaza con otra tabla. Las relaciones 1:N (reseñas, apps similares…) van en tablas "
                "aparte para no duplicar filas. Columnas como en el App Store; las que solo existen en Play se añaden con nombre propio.")
    else:
        out = out.replace("<title>App Store Data Map</title>", "<title>Google Play Data Map</title>")
        out = re.sub(r"<h1>.*?</h1>", "<h1>Google Play Database</h1>", out)
        lead = (f"The {len(TABLES)} tables produced by <code>GooglePlay/google_play_collect.py</code>: the Google Play side of the "
                f"{number(n_apps, lang)} apps in the App Store sample, all downloaded from the <b>US</b> store "
                f"({number(n_found, lang)} found on Play). They join with the App Store tables on <b>trackId</b>; "
                f"<b>package_name</b> is the Play ID. Row counts are from the final collection (23–25 Nov 2026).")
        out = out.replace("rows in the example.", "rows.")
        out = out.replace("Relationships between tables around apps_metadata", "Relationships between tables around gp_apps_metadata")
        note = ("PK = table key · dashed FK = links to another table. 1:N relationships (reviews, similar apps…) go in separate tables "
                "to avoid duplicating rows. Column names follow the App Store tables; Play-only columns are added with their own name.")
    out = re.sub(r'<p class="lead">.*?</p>', f'<p class="lead">{lead}</p>', out, flags=re.S)
    out = re.sub(r'<p class="note">.*?</p>', f'<p class="note">{note}</p>', out, flags=re.S)
    path = HERE / f"GooglePlay-DB-Map_{lang}.html"
    path.write_text(out, encoding="utf-8")
    print(path.name, sum(len(v) for v in cols.values()), "variables")


if __name__ == "__main__":
    data = {t[0]: pd.read_csv(DATA / f"{t[0]}.csv", low_memory=False) for t in TABLES}
    for lang in ("en", "es"):
        build(lang, data)
