import os
import subprocess
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path

import pandas as pd
import pytest

from brava import clean

RAW = Path(__file__).resolve().parents[1] / "data/raw/reclamos_ventas_cerveceria_brava.csv"


def test_real_file_meets_the_unit_check():
    result = clean.clean(clean.read_raw(RAW))

    assert len(result) == 400
    assert (result["zona"] != "").all()
    assert set(result["zona"]) == {"AMBA Oeste", "AMBA Norte", "AMBA Sur", "CABA", "Interior"}
    assert set(result["canal"]) == {
        "On-Premise (Bares/Resto)",
        "Distribuidor",
        "Supermercado / Retail",
    }
    assert result["monto_faltante"].sum() == 10
    assert result["monto_pedido_ars"].isna().sum() == 10
    assert result["monto_signo_corregido"].sum() == 5
    assert result["zona_imputada"].sum() == 14
    assert result["producto_discrepante"].sum() == 28
    cents = sum(round(amount * 100) for amount in result["monto_pedido_ars"].dropna())
    assert Decimal(cents) / 100 == Decimal("306375958.81")


def raw(*rows):
    """A raw frame as read_raw returns it: all text, one valid row plus overrides."""
    valid = {
        "id_reclamo": "REC-1",
        "fecha_registro": "2026-09-01",
        "id_cliente": "CLI-1",
        "nombre_cliente": "Bar",
        "canal": "Distribuidor",
        "zona": "CABA",
        "producto": "Brava IPA Barril 50L",
        "monto_pedido_ars": "100.00",
        "comentario_cliente": "Todo bien",
    }
    return pd.DataFrame([valid | row for row in rows or [{}]], dtype=str)


def test_identical_rows_keep_one_in_order_of_first_appearance():
    result = clean.clean(raw({"id_reclamo": "REC-2"}, {}, {"id_reclamo": "REC-2"}))

    assert list(result["id_reclamo"]) == ["REC-2", "REC-1"]


def test_same_id_with_different_content_raises():
    # "caba" and "CABA" normalise alike: the comparison is on raw values.
    with pytest.raises(ValueError, match="REC-1"):
        clean.clean(raw({}, {"zona": "caba"}))


@pytest.mark.parametrize(
    "text, expected",
    [("2026-09-05", "2026-09-05"), ("05/09/2026", "2026-09-05"), ("05-09-26", "2026-09-05")],
)
def test_dates_read_day_first(text, expected):
    result = clean.clean(raw({"fecha_registro": text}))

    assert result["fecha_registro"].iloc[0] == pd.Timestamp(expected)


@pytest.mark.parametrize(
    "text", ["", "5/9/2026", "2026/09/05", "05-09-2026", "31/09/2026", "09/13/2026", "2026-09-05 10:00"]
)
def test_other_or_impossible_date_raises(text):
    with pytest.raises(ValueError) as error:
        clean.clean(raw({"fecha_registro": text}))

    assert "REC-1" in str(error.value) and repr(text) in str(error.value)


@pytest.mark.parametrize(
    "zone, variants",
    [
        ("AMBA Oeste", ["AMBA Oeste", "AMBA OESTE", "amba oeste", "Zona Oeste"]),
        ("AMBA Norte", ["AMBA Norte", "amba norte", "AMBA Norte ", "Zona Norte"]),
        ("AMBA Sur", ["AMBA Sur", "amba sur", "Zona Sur"]),
        ("CABA", ["CABA", "caba", "C.A.B.A.", "Capital Federal"]),
        ("Interior", ["Interior", "interior", "Interior País"]),
    ],
)
def test_zone_variants_are_normalised(zone, variants):
    rows = [{"id_reclamo": f"REC-{n}", "zona": v} for n, v in enumerate(variants)]

    result = clean.clean(raw(*rows))

    assert list(result["zona"]) == [zone] * len(variants)
    assert list(result["zona_imputada"]) == [False] * len(variants)


def test_unknown_zone_raises():
    with pytest.raises(ValueError, match="REC-1.*'Cuyo'"):
        clean.clean(raw({"zona": "Cuyo"}))


def test_empty_zone_comes_from_the_customers_other_rows():
    result = clean.clean(
        raw(
            {"id_reclamo": "REC-1", "zona": ""},
            {"id_reclamo": "REC-2", "zona": "caba"},
            {"id_reclamo": "REC-3", "zona": "Capital Federal"},
            {"id_reclamo": "REC-4", "id_cliente": "CLI-2", "zona": "Zona Sur"},
        )
    )

    assert list(result["zona"]) == ["CABA", "CABA", "CABA", "AMBA Sur"]
    assert list(result["zona_imputada"]) == [True, False, False, False]


@pytest.mark.parametrize("other_zones", [[], [""], ["CABA", "Interior"]])
def test_empty_zone_without_exactly_one_customer_zone_raises(other_zones):
    others = [{"id_reclamo": f"REC-{n}", "zona": z} for n, z in enumerate(other_zones, 2)]

    with pytest.raises(ValueError, match="REC-1.*zona ''"):
        clean.clean(raw({"zona": ""}, *others))


@pytest.mark.parametrize(
    "channel, variants",
    [
        ("On-Premise (Bares/Resto)", ["On-Premise (Bares/Resto)", "On-Premise"]),
        ("Distribuidor", ["Distribuidor", "distribuidor"]),
        ("Supermercado / Retail", ["Supermercado / Retail", "Retail"]),
    ],
)
def test_channel_variants_are_normalised(channel, variants):
    rows = [{"id_reclamo": f"REC-{n}", "canal": v} for n, v in enumerate(variants)]

    result = clean.clean(raw(*rows))

    assert list(result["canal"]) == [channel] * len(variants)


@pytest.mark.parametrize("channel", ["", "Kiosco"])
def test_unknown_or_empty_channel_raises(channel):
    with pytest.raises(ValueError, match=f"REC-1.*canal '{channel}'"):
        clean.clean(raw({"canal": channel}))


def test_negative_amount_becomes_positive_and_is_flagged():
    result = clean.clean(
        raw({"monto_pedido_ars": "-697607.89"}, {"id_reclamo": "REC-2"})
    )

    assert list(result["monto_pedido_ars"]) == [697607.89, 100.0]
    assert list(result["monto_signo_corregido"]) == [True, False]


def test_empty_amount_stays_empty_and_is_flagged():
    result = clean.clean(raw({"monto_pedido_ars": ""}, {"id_reclamo": "REC-2"}))

    assert pd.isna(result["monto_pedido_ars"].iloc[0])
    assert list(result["monto_faltante"]) == [True, False]
    assert list(result["monto_signo_corregido"]) == [False, False]


@pytest.mark.parametrize("text", ["abc", "nan", "inf", "-inf", "1.234,50", "1e5", " ", "697.607", "-1.005"])
def test_non_numeric_amount_raises(text):
    with pytest.raises(ValueError) as error:
        clean.clean(raw({"monto_pedido_ars": text}))

    assert "REC-1" in str(error.value) and repr(text) in str(error.value)


@pytest.mark.parametrize(
    "comment, mismatch",
    [
        ("La Honey vino turbia", True),
        ("la GOLDEN no llegó", True),
        ("Faltó porter.", True),
        ("Sin stock de Lager Sin Alcohol", True),
        ("La ipa y la Honey golpeadas", True),
        ("La IPA vino golpeada", False),
        ("Faltaron latas y barriles de 50L", False),
        ("Goldenrod y honeymoon", False),
        ("", False),
    ],
)
def test_comment_naming_another_product_is_flagged(comment, mismatch):
    result = clean.clean(raw({"comentario_cliente": comment}))

    assert result["producto_discrepante"].iloc[0] == mismatch
    assert result["producto"].iloc[0] == "Brava IPA Barril 50L"


@pytest.mark.parametrize("product", ["", "Brava Stout Barril 50L", "Brava Honey"])
def test_unknown_product_raises(product):
    with pytest.raises(ValueError, match=f"REC-1.*producto '{product}'"):
        clean.clean(raw({"producto": product}))


@pytest.mark.parametrize("column", clean.COLUMNS)
def test_missing_column_raises(column):
    with pytest.raises(ValueError, match=column):
        clean.clean(raw().drop(columns=column))


def test_comment_passes_through_and_na_stays_distinct_from_empty(tmp_path):
    comments = ["", "N/A", "Sin comentarios.", "  igual, con coma  "]
    path = tmp_path / "raw.csv"
    raw(*[{"id_reclamo": f"REC-{n}", "comentario_cliente": c} for n, c in enumerate(comments)]).to_csv(
        path, index=False, encoding="utf-8-sig"
    )

    result = clean.clean(clean.read_raw(path))

    assert result.columns[0] == "id_reclamo"
    assert list(result["comentario_cliente"]) == comments


def write_lines(path, *lines):
    path.write_text("\n".join([",".join(clean.COLUMNS), *lines]) + "\n", encoding="utf-8-sig")
    return path


GOOD_LINE = 'REC-1,2026-09-01,CLI-1,Bar,Distribuidor,CABA,Brava IPA Barril 50L,100.00,"a, b"'


@pytest.mark.parametrize(
    "line, named",
    [
        ("REC-7,2026-09-01,CLI-1", "line 3, id_reclamo REC-7"),
        (GOOD_LINE.replace("REC-1", "REC-8") + ",extra", "line 3, id_reclamo REC-8"),
        (",2026-09-01", "line 3:"),
    ],
)
def test_line_with_another_number_of_fields_raises(tmp_path, line, named):
    path = write_lines(tmp_path / "raw.csv", GOOD_LINE, line)

    with pytest.raises(ValueError, match=named):
        clean.read_raw(path)


@pytest.mark.parametrize("column", ["id_reclamo", "id_cliente"])
@pytest.mark.parametrize("blank", ["", "  "])
def test_blank_id_raises(column, blank):
    with pytest.raises(ValueError, match=f"unexpected {column} '{blank}'"):
        clean.clean(raw({column: blank}))


def test_export_without_rows_raises(tmp_path):
    path = write_lines(tmp_path / "raw.csv")

    with pytest.raises(ValueError, match="no rows"):
        clean.main(path, tmp_path / "clean")

    assert not (tmp_path / "clean").exists()


def test_extra_column_is_not_published():
    frame = raw({"email": "a@x.com"}, {"email": "a@x.com"})[["email", *reversed(clean.COLUMNS)]]

    result = clean.clean(frame)
    report = clean.quality_report(frame)

    assert len(result) == 1
    assert list(result.columns) == [
        *clean.COLUMNS,
        "zona_imputada",
        "monto_signo_corregido",
        "monto_faltante",
        "producto_discrepante",
    ]
    assert report["filas_afectadas"].iloc[0] == 1


def test_same_id_with_a_different_extra_column_raises():
    frame = raw({"email": "a@x.com"}, {"email": "b@x.com"})

    with pytest.raises(ValueError, match="REC-1: repeated with different content"):
        clean.clean(frame)
    with pytest.raises(ValueError, match="REC-1: repeated with different content"):
        clean.quality_report(frame)


def test_blank_zone_counts_only_as_empty():
    report = clean.quality_report(raw({"zona": "  "}, {"id_reclamo": "REC-2"}))

    counts = dict(zip(report["problema"], report["filas_afectadas"]))
    assert counts["Zonas vacías"] == 1
    assert counts["Zonas escritas de distintas formas"] == 0


def test_duplicates_row_says_which_rows_each_count_is_over():
    report = clean.quality_report(raw({}, {}, {"id_reclamo": "REC-2"}))

    assert (
        "Este conteo es sobre las 3 filas exportadas; los demás, sobre los 2 reclamos únicos."
        in report["criterio"].iloc[0]
    )


def test_quality_report_counts_each_problem():
    rows = [
        {"id_reclamo": "REC-1", "fecha_registro": "01/09/2026", "zona": "caba", "canal": "Retail"},
        {"id_reclamo": "REC-1", "fecha_registro": "01/09/2026", "zona": "caba", "canal": "Retail"},
        {"id_reclamo": "REC-1", "fecha_registro": "01/09/2026", "zona": "caba", "canal": "Retail"},
        {"id_reclamo": "REC-2", "fecha_registro": "02-09-26", "zona": ""},
        {"id_reclamo": "REC-3", "zona": "CABA", "monto_pedido_ars": "-5"},
        {"id_reclamo": "REC-4", "monto_pedido_ars": "", "comentario_cliente": "Honey"},
    ]

    report = clean.quality_report(raw(*rows))

    assert list(report.columns) == ["problema", "filas_afectadas", "criterio"]
    assert dict(zip(report["problema"], report["filas_afectadas"])) == {
        "Filas duplicadas": 2,
        "Fechas en formato no ISO": 2,
        "Zonas escritas de distintas formas": 1,
        "Zonas vacías": 1,
        "Canales escritos de distintas formas": 1,
        "Montos negativos": 1,
        "Montos vacíos": 1,
        "Comentarios que nombran otro producto": 1,
    }
    criteria = dict(zip(report["problema"], report["criterio"]))
    assert "se eliminaron 2" in criteria["Filas duplicadas"]
    assert all(criteria.values())


def write_raw(path, *rows):
    raw(*rows).to_csv(path, index=False, encoding="utf-8-sig")
    return path


def test_run_writes_the_two_files(tmp_path):
    source = write_raw(
        tmp_path / "raw.csv",
        {"fecha_registro": "05/09/2026", "monto_pedido_ars": "-1.5", "comentario_cliente": "N/A"},
        {"id_reclamo": "REC-2", "monto_pedido_ars": "", "comentario_cliente": ""},
    )
    out = tmp_path / "clean"

    clean.main(source, out)

    assert (out / "reclamos_limpios.csv").read_bytes() == (
        ",".join(clean.COLUMNS)
        + ",zona_imputada,monto_signo_corregido,monto_faltante,producto_discrepante\n"
        "REC-1,2026-09-05,CLI-1,Bar,Distribuidor,CABA,Brava IPA Barril 50L,1.50,N/A,"
        "False,True,False,False\n"
        "REC-2,2026-09-01,CLI-1,Bar,Distribuidor,CABA,Brava IPA Barril 50L,,,"
        "False,False,True,False\n"
    ).encode()
    report = (out / "calidad_de_datos.csv").read_text(encoding="utf-8")
    assert report.startswith("problema,filas_afectadas,criterio\nFilas duplicadas,0,")
    assert "Montos vacíos,1," in report


def test_failed_run_writes_no_file(tmp_path):
    source = write_raw(tmp_path / "raw.csv", {}, {"id_reclamo": "REC-2", "canal": "Kiosco"})
    out = tmp_path / "clean"

    with pytest.raises(ValueError, match="REC-2"):
        clean.main(source, out)

    assert not out.exists()


def test_committed_outputs_match_the_code(tmp_path):
    clean.main(clean.RAW_FILE, tmp_path)

    for name in ("reclamos_limpios.csv", "calidad_de_datos.csv"):
        assert (tmp_path / name).read_bytes() == (clean.CLEAN_DIR / name).read_bytes(), name


def test_failure_while_writing_leaves_the_previous_outputs(tmp_path, monkeypatch):
    source = write_raw(tmp_path / "raw.csv")
    out = tmp_path / "clean"
    out.mkdir()
    names = ["calidad_de_datos.csv", "reclamos_limpios.csv"]
    for name in names:
        (out / name).write_text("previous", encoding="utf-8")
    to_csv = pd.DataFrame.to_csv
    calls = []

    def fail_on_the_second(table, path, **options):
        calls.append(path)
        to_csv(table, path, **options)
        if len(calls) == 2:
            raise OSError("disk full")

    monkeypatch.setattr(pd.DataFrame, "to_csv", fail_on_the_second)

    with pytest.raises(OSError, match="disk full"):
        clean.main(source, out)

    assert sorted(path.name for path in out.iterdir()) == names
    assert [(out / name).read_text(encoding="utf-8") for name in names] == ["previous"] * 2


def test_locked_libraries_are_the_ones_colab_runs():
    installed = {name: version(name) for name in ("numpy", "python-dateutil", "pytz")}

    assert installed == {"numpy": "2.4.6", "python-dateutil": "2.9.0.post0", "pytz": "2025.2"}


def test_git_does_not_rewrite_line_endings_under_data(tmp_path):
    path = "data/raw/reclamos_ventas_cerveceria_brava.csv"
    output = subprocess.run(
        ["git", "check-attr", "text", "--", path],
        cwd=RAW.parents[2],
        env=os.environ | {"HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    assert output == f"{path}: text: unset\n"
