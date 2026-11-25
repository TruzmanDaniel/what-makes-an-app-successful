"""Refresh AppStore-DB-Map_en.html and _es.html with the final App Store CSVs (data/apple_app_store/).

The maps were first written from the pilot run. This keeps their layout, descriptions and types, and rewrites
what depends on the data: row counts of every table and the "values / range" column of every variable.
Same helpers as google_play_db_map.py, so both maps show values the same way.

    python 01_data_collection/appstore_db_map.py
"""
import json
import re
from pathlib import Path

import pandas as pd

from google_play_db_map import guess, number, values

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data" / "apple_app_store"

ID_COLS = {"trackId", "similar_trackId", "artistId", "bundleId"}  # numeric-looking, but identifiers

TEXT = {  # lang: (old, new) replacements of the pilot wording
    "en": [("Row counts come from the example run (pilot mode); in the final collection they will be much larger.",
            "Row counts are from the final collection (21–22 Nov 2026)."),
           ("rows in the example.", "rows.")],
    "es": [("Las cifras de filas son de la ejecución de ejemplo (modo pilot); en la recogida final serán mucho mayores.",
            "Las cifras de filas son las de la recogida final (21–22 nov 2026)."),
           ("filas en el ejemplo.", "filas.")],
}


def load(name):
    path = DATA / f"{name}.csv"
    return pd.read_csv(path if path.exists() else DATA / f"{name}.csv.gz", low_memory=False)


def refresh(lang, data):
    path = HERE / f"AppStore-DB-Map_{lang}.html"
    s = path.read_text(encoding="utf-8")
    cols = json.loads(re.search(r"const COLS=(\{.*?\});\n", s).group(1))
    for name, rows in cols.items():
        df = data[name]
        for row in rows:
            c, k = row[0], row[2]
            if c in ID_COLS:
                k = "id"
            elif k in ("vacío", "vacio") or (k in ("num", "cat") and
                                           (not pd.api.types.is_numeric_dtype(df[c]) or df[c].dtype == bool)):
                k = guess(c, df[c])
            elif k == "cat" and pd.api.types.is_numeric_dtype(df[c]) and df[c].nunique() > 8:
                k = "num"
            row[2], row[3] = k, values(df[c], k, lang)
        # row count of the table card
        s = re.sub(rf'(\["{name}","\w+",)\d+(,)', rf"\g<1>{len(df)}\g<2>", s)
    s = re.sub(r"const COLS=\{.*?\};\n", lambda m: "const COLS=" + json.dumps(cols, ensure_ascii=False) + ";\n", s,
               flags=re.S)
    for old, new in TEXT[lang]:
        s = s.replace(old, new)
    path.write_text(s, encoding="utf-8")
    print(path.name, sum(len(v) for v in cols.values()), "variables,",
          number(len(data["analysis_apps"]), lang), "apps")


if __name__ == "__main__":
    s = (HERE / "AppStore-DB-Map_en.html").read_text(encoding="utf-8")
    names = json.loads(re.search(r"const COLS=(\{.*?\});\n", s).group(1))
    data = {n: load(n) for n in names}
    for lang in ("en", "es"):
        refresh(lang, data)
