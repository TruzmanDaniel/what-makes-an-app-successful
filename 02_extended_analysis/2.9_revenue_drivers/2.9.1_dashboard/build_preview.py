"""Build preview.html: the Streamlit page as a single HTML file (python build_preview.py, from this folder).

The page runs the real functions_dashboard.py in the browser (Pyodide), on the same market stats, so what you
see is what the dashboard shows. Needs internet the first time (Pyodide, plotly).
"""
import json
from pathlib import Path

import functions_dashboard as fdb

HERE = Path(__file__).resolve().parent

# Investor examples, typed as data (the investor's form): three real chart apps and one app in no chart.
INV_REAL = {"Zacks Mobile App · Finance": {"es": "Finanzas antigua y descuidada", "en": "Old, neglected finance app"},
            "YNAB · Finance": {"es": "Finanzas del top 10", "en": "Top-10 finance app"},
            "8 Ball Pool™ · Games": {"es": "Juego muy descargado", "en": "Heavily downloaded game"}}
INV_FREE = {"name": {"es": "Presupuestos fuera de los rankings", "en": "Budget app in no chart"},
            "data": dict(name="", genre="Finance", rank_grossing=0, rank_free=0, ratings=20000, years=6, days=200,
                         price=0, has_iap=False, has_ads=True, iap_min=None, iap_max=None, title_length=22,
                         description_length=1800, n_screenshots=5, n_languages=3, size_mb=60)}
INPUT_KEYS = ["genre", "rank_grossing", "rank_free", "ratings", "years", "days", "price", "has_iap", "has_ads",
              "iap_min", "iap_max", *fdb.LISTING]


def inv_examples(stats):
    out = []
    for label, name in INV_REAL.items():
        a = stats["apps"][label]
        d = {k: a.get(k) for k in INPUT_KEYS}
        d.update(name=a["name"], rank_grossing=a["rank_grossing"] or 0, rank_free=a["rank_free"] or 0,
                 years=round(a["years"], 1), ratings=round(a["ratings"]), days=round(a["days"]))
        out.append({"name": name, "data": d})
    return out + [INV_FREE]

# Test apps: one per kind of case the dashboard has to handle.
EXAMPLES = [
    {"name": {"es": "Finanzas que cobra", "en": "Finance app that charges"},
     "profile": dict(genre="Finance", price=0, has_iap=True, has_ads=False, iap_min=4.99, iap_max=59.99,
                     title_length=28, description_length=2800, n_screenshots=8, n_languages=12, size_mb=150)},
    {"name": {"es": "Juego solo con anuncios", "en": "Game with ads only"},
     "profile": dict(genre="Games", price=0, has_iap=False, has_ads=True, iap_min=None, iap_max=None,
                     title_length=15, description_length=900, n_screenshots=5, n_languages=1, size_mb=90)},
    {"name": {"es": "Editor de fotos grande", "en": "Big photo editor"},
     "profile": dict(genre="Photo & Video", price=0, has_iap=True, has_ads=True, iap_min=2.99, iap_max=99.99,
                     title_length=30, description_length=3500, n_screenshots=10, n_languages=30, size_mb=250)},
    {"name": {"es": "Tienda gratis", "en": "Free shopping app"},
     "profile": dict(genre="Shopping", price=0, has_iap=False, has_ads=False, iap_min=None, iap_max=None,
                     title_length=20, description_length=1500, n_screenshots=6, n_languages=2, size_mb=120)},
]


def main():
    apps, genres = fdb.load_data()
    stats = fdb.market_stats(apps, genres)
    page = (HERE / "preview_template.html").read_text(encoding="utf-8")
    page = (page.replace("/*STATS*/null", json.dumps(stats))
                .replace('/*PY*/""', json.dumps((HERE / "functions_dashboard.py").read_text(encoding="utf-8")))
                .replace("/*EXAMPLES*/[]", json.dumps(EXAMPLES, ensure_ascii=False))
                .replace("/*INV_EXAMPLES*/[]", json.dumps(inv_examples(stats), ensure_ascii=False)))
    (HERE / "preview.html").write_text(page, encoding="utf-8")
    print("preview.html written")


if __name__ == "__main__":
    main()
