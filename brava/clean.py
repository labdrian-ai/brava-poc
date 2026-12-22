"""Clean the claims export into one row per claim, with quality flags."""

import csv
import re
from pathlib import Path

import pandas as pd

# YYYY-MM-DD, DD/MM/YYYY, DD-MM-YY. strptime is not used: it also takes 5/9/2026.
_DATES = (
    re.compile(r"(?P<year>[0-9]{4})-(?P<month>[0-9]{2})-(?P<day>[0-9]{2})"),
    re.compile(r"(?P<day>[0-9]{2})/(?P<month>[0-9]{2})/(?P<year>[0-9]{4})"),
    re.compile(r"(?P<day>[0-9]{2})-(?P<month>[0-9]{2})-(?P<year>[0-9]{2})"),
)

_DATA = Path(__file__).resolve().parents[1] / "data"
RAW_FILE = _DATA / "raw" / "reclamos_ventas_cerveceria_brava.csv"
CLEAN_DIR = _DATA / "clean"

COLUMNS = (
    "id_reclamo",
    "fecha_registro",
    "id_cliente",
    "nombre_cliente",
    "canal",
    "zona",
    "producto",
    "monto_pedido_ars",
    "comentario_cliente",
)

# Keys are compared trimmed and case-folded; an empty zone stays empty here.
_ZONES = {
    "": "",
    "amba oeste": "AMBA Oeste",
    "zona oeste": "AMBA Oeste",
    "amba norte": "AMBA Norte",
    "zona norte": "AMBA Norte",
    "amba sur": "AMBA Sur",
    "zona sur": "AMBA Sur",
    "caba": "CABA",
    "c.a.b.a.": "CABA",
    "capital federal": "CABA",
    "interior": "Interior",
    "interior país": "Interior",
}

_CHANNELS = {
    "On-Premise (Bares/Resto)": "On-Premise (Bares/Resto)",
    "On-Premise": "On-Premise (Bares/Resto)",
    "Distribuidor": "Distribuidor",
    "distribuidor": "Distribuidor",
    "Supermercado / Retail": "Supermercado / Retail",
    "Retail": "Supermercado / Retail",
}

_PRODUCTS = {
    "Brava Golden Lata 473ml (Pack x24)": "golden",
    "Brava Honey Barril 30L": "honey",
    "Brava IPA Barril 50L": "ipa",
    "Brava Porter Botella 710ml (Caja x12)": "porter",
    "Brava Lager Sin Alcohol Lata 473ml (Pack x24)": "lager",
}
_PRODUCT_NAMED = re.compile(rf"\b({'|'.join(_PRODUCTS.values())})\b", re.IGNORECASE)

# float() alone would also take "nan", "inf", "1e5" and "1_000". At most two decimals:
# "697.607" is a number with a thousands separator, not 697 pesos.
_AMOUNT = re.compile(r"-?[0-9]+(\.[0-9]{1,2})?")


def _check_field_counts(path):
    """pandas pads a short line with empty strings, so the counts are checked first."""
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.reader(file)
        header = next(reader, [])
        start = reader.line_num + 1
        for fields in reader:
            if fields and len(fields) != len(header):
                row = dict(zip(header, fields))
                named = f", id_reclamo {row['id_reclamo']}" if row.get("id_reclamo") else ""
                raise ValueError(
                    f"line {start}{named}: {len(fields)} fields, the header has {len(header)}"
                )
            start = reader.line_num + 1


def read_raw(path):
    _check_field_counts(path)
    # keep_default_na=False: by default "N/A" and an empty field both read as missing.
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def _bad(row_id, column, value):
    return ValueError(f"id_reclamo {row_id}: unexpected {column} {value!r}")


def _date(text):
    for pattern in _DATES:
        match = pattern.fullmatch(text)
        if match:
            year, month, day = (int(match[part]) for part in ("year", "month", "day"))
            return pd.Timestamp(year + 2000 if len(match["year"]) == 2 else year, month, day)
    raise ValueError(text)


def _id(text):
    if not text.strip():
        raise ValueError(text)
    return text


def _zone(text):
    return _ZONES[text.strip().casefold()]


def _amount(text):
    if text == "":
        return float("nan")
    if not _AMOUNT.fullmatch(text):
        raise ValueError(text)
    return float(text)


def _parse(rows, column, parser):
    """Apply parser to every value of a column, naming the row of the one it rejects."""
    parsed = []
    for row_id, value in zip(rows["id_reclamo"], rows[column]):
        try:
            parsed.append(parser(value))
        except (ValueError, KeyError):
            raise _bad(row_id, column, value) from None
    return pd.Series(parsed, index=rows.index)


def _impute_zones(rows):
    """Fill an empty zone from the same customer's other rows, when they agree on one."""
    known = rows[rows["zona"] != ""].groupby("id_cliente")["zona"].unique()
    empty = rows["zona"] == ""
    for index, row_id, customer in rows.loc[empty, ["id_reclamo", "id_cliente"]].itertuples():
        zones = known.get(customer, [])
        if len(zones) != 1:
            raise ValueError(
                f"id_reclamo {row_id}: zona '' and customer {customer} "
                f"has {len(zones)} zones elsewhere"
            )
        rows.loc[index, "zona"] = zones[0]
    return empty


def clean(raw):
    missing = [column for column in COLUMNS if column not in raw.columns]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    if raw.empty:
        raise ValueError("the export has no rows")
    # Every raw column counts: rows that differ only in an unpublished one still conflict.
    result = raw.drop_duplicates().reset_index(drop=True)[list(COLUMNS)]
    for column in ("id_reclamo", "id_cliente"):
        _parse(result, column, _id)
    repeated = result["id_reclamo"][result["id_reclamo"].duplicated()]
    if not repeated.empty:
        raise ValueError(f"id_reclamo {repeated.iloc[0]}: repeated with different content")
    result["fecha_registro"] = _parse(result, "fecha_registro", _date)
    result["zona"] = _parse(result, "zona", _zone)
    result["zona_imputada"] = _impute_zones(result)
    result["canal"] = _parse(result, "canal", _CHANNELS.__getitem__)
    amounts = _parse(result, "monto_pedido_ars", _amount).astype("float64")
    result["monto_pedido_ars"] = amounts.abs()
    result["monto_signo_corregido"] = amounts < 0
    result["monto_faltante"] = amounts.isna()
    products = _parse(result, "producto", _PRODUCTS.__getitem__)
    result["producto_discrepante"] = [
        any(name.lower() != product for name in _PRODUCT_NAMED.findall(comment))
        for product, comment in zip(products, result["comentario_cliente"])
    ]
    return result


def quality_report(raw):
    """Count each problem of the export. The client reads it, so its text is in Spanish."""
    result = clean(raw)
    unique = raw.drop_duplicates().reset_index(drop=True)
    removed = len(raw) - len(unique)
    rows = [
        (
            "Filas duplicadas",
            removed,
            f"Filas idénticas en todas las columnas: se conserva una y se eliminaron {removed}. "
            f"Este conteo es sobre las {len(raw)} filas exportadas; "
            f"los demás, sobre los {len(unique)} reclamos únicos.",
        ),
        (
            "Fechas en formato no ISO",
            (~unique["fecha_registro"].str.fullmatch(_DATES[0].pattern)).sum(),
            "DD/MM/AAAA y DD-MM-AA se leen con el día primero y se guardan como AAAA-MM-DD.",
        ),
        (
            "Zonas escritas de distintas formas",
            ((unique["zona"].str.strip() != "") & (unique["zona"] != result["zona"])).sum(),
            "Se unifican en AMBA Oeste, AMBA Norte, AMBA Sur, CABA e Interior.",
        ),
        (
            "Zonas vacías",
            result["zona_imputada"].sum(),
            "Se completan con la zona de los demás registros del mismo cliente y se marcan.",
        ),
        (
            "Canales escritos de distintas formas",
            (unique["canal"] != result["canal"]).sum(),
            "Se unifican en On-Premise (Bares/Resto), Distribuidor y Supermercado / Retail.",
        ),
        (
            "Montos negativos",
            result["monto_signo_corregido"].sum(),
            "Se toman como error de signo: se guardan en positivo y se marcan.",
        ),
        (
            "Montos vacíos",
            result["monto_faltante"].sum(),
            "Quedan vacíos y se marcan; no se estiman. El reclamo se cuenta igual.",
        ),
        (
            "Comentarios que nombran otro producto",
            result["producto_discrepante"].sum(),
            "Se marcan; el análisis usa la columna producto, que no se corrige.",
        ),
    ]
    return pd.DataFrame(rows, columns=["problema", "filas_afectadas", "criterio"])


def main(raw_file=RAW_FILE, clean_dir=CLEAN_DIR):
    raw = read_raw(raw_file)
    tables = {"reclamos_limpios.csv": clean(raw), "calidad_de_datos.csv": quality_report(raw)}
    # A failure while building or writing leaves the previous outputs untouched.
    # The two renames at the end are not atomic as a pair.
    clean_dir = Path(clean_dir)
    clean_dir.mkdir(parents=True, exist_ok=True)
    temporaries = {name: clean_dir / f".{name}.tmp" for name in tables}
    try:
        for name, table in tables.items():
            table.to_csv(
                temporaries[name],
                index=False,
                encoding="utf-8",
                lineterminator="\n",
                date_format="%Y-%m-%d",
                float_format="%.2f",
            )
        for name, temporary in temporaries.items():
            temporary.replace(clean_dir / name)
    finally:
        for temporary in temporaries.values():
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
