"""
csv_to_excel.py — Junta varios CSV en un único archivo Excel (.xlsx),
con una hoja por cada CSV.

Para cada CSV el script:
  * detecta la codificación (utf-8, utf-8 con BOM, cp1252, latin-1),
  * detecta el separador (',', ';', tab o '|') y lo verifica,
  * respeta campos entre comillas con saltos de línea y comas dentro,
  * convierte números y booleanos (True/False) a tipos reales de Excel,
  * aplica cabecera en negrita, filtro, panel congelado y ancho de columnas,
  * respeta los límites de Excel (31 caracteres por nombre de hoja,
    32.767 caracteres por celda, 1.048.576 filas por hoja -> se parte en
    varias hojas si hace falta).

Uso (desde la raíz del repo):
    python 01_data_collection/csv_to_excel.py <carpeta_o_csvs...> [-o salida.xlsx] [opciones]

Ejemplos:
    # Todos los CSV de una carpeta -> data/apple_app_store.xlsx
    python 01_data_collection/csv_to_excel.py data/apple_app_store

    # Elegir el archivo de salida
    python 01_data_collection/csv_to_excel.py data/apple_app_store -o data/app_store.xlsx

    # Solo algunos CSV (patrones glob, sin la extensión o con ella)
    python 01_data_collection/csv_to_excel.py data/apple_app_store --include "apps_*" chart_ranks

    # Todos menos algunos
    python 01_data_collection/csv_to_excel.py data/apple_app_store --exclude apps_text apps_media

    # Archivos concretos
    python 01_data_collection/csv_to_excel.py a.csv b.csv -o juntos.xlsx

    # Sin conversión de tipos (todo como texto)
    python 01_data_collection/csv_to_excel.py data/apple_app_store --as-text

Requisitos: pandas, openpyxl  (pip install pandas openpyxl)
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import re
import sys
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# Límites de Excel
MAX_ROWS = 1_048_576          # incluye la cabecera
MAX_CELL_CHARS = 32_767
MAX_SHEET_NAME = 31
INVALID_SHEET_CHARS = r'[]:*?/\\'

ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
DELIMITERS = ",;\t|"

# Caracteres de control que openpyxl no permite escribir en una celda
ILLEGAL_XML_CHARS = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")


# --------------------------------------------------------------------------- #
# Lectura y verificación de CSV
# --------------------------------------------------------------------------- #
def detect_encoding(path: Path) -> str:
    """Devuelve la primera codificación que decodifica el archivo completo."""
    raw = path.read_bytes()
    for enc in ENCODINGS:
        try:
            raw.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    return "latin-1"  # latin-1 nunca falla


def detect_delimiter(path: Path, encoding: str, forced: str | None) -> str:
    """Detecta el separador mirando una muestra del archivo."""
    if forced:
        return "\t" if forced in ("\\t", "tab") else forced
    with path.open(encoding=encoding, newline="") as fh:
        sample = fh.read(64_000)
    try:
        return csv.Sniffer().sniff(sample, delimiters=DELIMITERS).delimiter
    except csv.Error:
        # Fallback: el candidato más frecuente en la primera línea
        first_line = sample.splitlines()[0] if sample else ""
        return max(DELIMITERS, key=first_line.count) if first_line else ","


def verify_structure(path: Path, encoding: str, sep: str) -> tuple[int, list[int]]:
    """
    Recorre el CSV con el módulo csv y comprueba que todas las filas tengan
    el mismo número de columnas que la cabecera.
    Devuelve (n_columnas, lista_de_filas_con_problemas).
    """
    bad_rows: list[int] = []
    with path.open(encoding=encoding, newline="") as fh:
        reader = csv.reader(fh, delimiter=sep)
        header = next(reader, [])
        n_cols = len(header)
        for i, row in enumerate(reader, start=2):
            if row and len(row) != n_cols:
                bad_rows.append(i)
    return n_cols, bad_rows


def read_csv(path: Path, sep_override: str | None, as_text: bool) -> tuple[pd.DataFrame, dict]:
    encoding = detect_encoding(path)
    sep = detect_delimiter(path, encoding, sep_override)
    n_cols, bad_rows = verify_structure(path, encoding, sep)

    df = pd.read_csv(
        path,
        sep=sep,
        encoding=encoding,
        dtype=str,
        keep_default_na=False,   # celdas vacías -> "" (no "nan")
        on_bad_lines="warn",
    )
    if not as_text:
        df = infer_types(df)

    info = {"encoding": encoding, "sep": sep, "n_cols": n_cols, "bad_rows": bad_rows}
    return df, info


def infer_types(df: pd.DataFrame) -> pd.DataFrame:
    """Convierte columnas a número / booleano solo si TODOS los valores encajan."""
    out = df.copy()
    for col in out.columns:
        s = out[col]
        non_empty = s[s != ""]
        if non_empty.empty:
            continue

        # Booleanos
        lowered = non_empty.str.lower()
        if lowered.isin(["true", "false"]).all():
            out[col] = s.map({"True": True, "true": True, "TRUE": True,
                              "False": False, "false": False, "FALSE": False})
            continue

        # Mantener como texto los valores con ceros a la izquierda (códigos, CP...)
        if non_empty.str.match(r"^0\d").any():
            continue

        nums = pd.to_numeric(non_empty, errors="coerce")
        if nums.notna().all():
            # Enteros demasiado largos (>15 dígitos) pierden precisión en Excel
            if non_empty.str.fullmatch(r"-?\d{16,}").any():
                continue
            converted = pd.to_numeric(s.replace("", None), errors="coerce")
            if (converted.dropna() % 1 == 0).all():
                converted = converted.astype("Int64")
            out[col] = converted
    return out


# --------------------------------------------------------------------------- #
# Escritura en Excel
# --------------------------------------------------------------------------- #
def clean_for_excel(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Quita caracteres ilegales y recorta celdas demasiado largas."""
    truncated = 0
    out = df.copy()
    for col in out.columns:
        if out[col].dtype != object:
            continue
        s = out[col].astype(str).str.replace(ILLEGAL_XML_CHARS, "", regex=True)
        too_long = s.str.len() > MAX_CELL_CHARS
        truncated += int(too_long.sum())
        s[too_long] = s[too_long].str.slice(0, MAX_CELL_CHARS)
        out[col] = s.where(df[col].notna(), None)
    return out, truncated


def make_sheet_name(stem: str, used: set[str], suffix: str = "") -> str:
    name = "".join("_" if c in INVALID_SHEET_CHARS else c for c in stem).strip("'") or "Sheet"
    name = name[: MAX_SHEET_NAME - len(suffix)] + suffix
    base, n = name, 2
    while name.lower() in used:
        tag = f"_{n}"
        name = base[: MAX_SHEET_NAME - len(tag)] + tag
        n += 1
    used.add(name.lower())
    return name


def format_sheet(ws, df: pd.DataFrame) -> None:
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="305496")
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")

    ws.freeze_panes = "A2"
    if df.shape[1]:
        ws.auto_filter.ref = ws.dimensions

    # Ancho de columna según la cabecera y una muestra de valores
    sample = df.head(500)
    for idx, col in enumerate(df.columns, start=1):
        lengths = sample[col].astype(str).str.len() if len(sample) else pd.Series([0])
        width = max(len(str(col)), int(lengths.quantile(0.9)) if len(lengths) else 0)
        ws.column_dimensions[get_column_letter(idx)].width = min(max(width + 2, 8), 60)


def collect_csvs(inputs: list[str], include: list[str], exclude: list[str]) -> list[Path]:
    files: list[Path] = []
    for item in inputs:
        p = Path(item)
        if p.is_dir():
            files.extend(sorted(p.glob("*.csv")))
        elif p.is_file():
            files.append(p)
        else:
            files.extend(sorted(Path().glob(item)))  # permitir globs

    def matches(path: Path, patterns: list[str]) -> bool:
        return any(fnmatch.fnmatch(path.name, pat) or fnmatch.fnmatch(path.stem, pat)
                   for pat in patterns)

    if include:
        files = [f for f in files if matches(f, include)]
    if exclude:
        files = [f for f in files if not matches(f, exclude)]

    seen, unique = set(), []
    for f in files:
        key = f.resolve()
        if key not in seen:
            seen.add(key)
            unique.append(f)
    return unique


def default_output(inputs: list[str]) -> Path:
    first = Path(inputs[0])
    if first.is_dir():
        first = first.resolve()
        return first.parent / f"{first.name}.xlsx"
    return Path("output.xlsx")


def convert(files: list[Path], output: Path, sep: str | None, as_text: bool) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    used_names: set[str] = set()
    max_data_rows = MAX_ROWS - 1

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for path in files:
            df, info = read_csv(path, sep, as_text)
            df, truncated = clean_for_excel(df)

            sep_label = {"\t": "TAB"}.get(info["sep"], info["sep"])
            msg = (f"  {path.name:35} -> {len(df):>8} filas x {df.shape[1]:>3} cols "
                   f"| sep='{sep_label}' enc={info['encoding']}")
            print(msg)
            if info["bad_rows"]:
                shown = ", ".join(map(str, info["bad_rows"][:10]))
                print(f"    ! {len(info['bad_rows'])} filas con nº de columnas distinto "
                      f"a la cabecera ({info['n_cols']}): {shown}...")
            if truncated:
                print(f"    ! {truncated} celdas recortadas a {MAX_CELL_CHARS} caracteres")

            # Partir en varias hojas si supera el límite de filas de Excel
            chunks = [df.iloc[i:i + max_data_rows] for i in range(0, max(len(df), 1), max_data_rows)]
            for n, chunk in enumerate(chunks, start=1):
                suffix = f"_{n}" if len(chunks) > 1 else ""
                sheet = make_sheet_name(path.stem, used_names, suffix)
                chunk.to_excel(writer, sheet_name=sheet, index=False)
                format_sheet(writer.sheets[sheet], chunk)
                if len(chunks) > 1:
                    print(f"    -> hoja '{sheet}' ({len(chunk)} filas)")
                elif sheet != path.stem:
                    print(f"    -> nombre de hoja: '{sheet}'")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Convierte uno o varios CSV en un Excel con una hoja por CSV.")
    parser.add_argument("inputs", nargs="+",
                        help="Carpeta(s) con CSV, archivos CSV o patrones glob.")
    parser.add_argument("-o", "--output", type=Path,
                        help="Archivo .xlsx de salida (por defecto: <carpeta>.xlsx junto a la carpeta).")
    parser.add_argument("--include", nargs="*", default=[],
                        help="Solo estos CSV (nombres o patrones glob, p.ej. 'apps_*').")
    parser.add_argument("--exclude", nargs="*", default=[],
                        help="Excluir estos CSV (nombres o patrones glob).")
    parser.add_argument("--sep", default=None,
                        help="Forzar separador (',', ';', 'tab', '|'). Por defecto se detecta.")
    parser.add_argument("--as-text", action="store_true",
                        help="No convertir tipos: todas las celdas como texto.")
    args = parser.parse_args(argv)

    files = collect_csvs(args.inputs, args.include, args.exclude)
    if not files:
        print("No se encontraron archivos CSV.", file=sys.stderr)
        return 1

    output = args.output or default_output(args.inputs)
    if output.suffix.lower() != ".xlsx":
        output = output.with_suffix(".xlsx")

    print(f"Convirtiendo {len(files)} CSV -> {output}")
    try:
        convert(files, output, args.sep, args.as_text)
    except PermissionError:
        print(f"No se puede escribir {output}. ¿Está abierto en Excel?", file=sys.stderr)
        return 1
    print(f"Listo: {output} ({len(files)} archivos CSV)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
