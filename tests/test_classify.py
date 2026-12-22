from pathlib import Path

import pandas as pd
import pytest

from brava import classify

CLEAN = Path(__file__).resolve().parents[1] / "data/clean/reclamos_limpios.csv"

LOGISTICS = {
    "categoria_reclamo": "Logística/Entrega",
    "sentimiento": "Negativo",
    "urgencia": "Alta",
}
QUERY = {
    "categoria_reclamo": "Consulta/Sin Reclamo",
    "sentimiento": "Neutro",
    "urgencia": "Baja",
}
ADDED = [*LOGISTICS, "clasificado_por", "modelo_ia"]


def rows(*comments, amounts=None):
    amounts = amounts or ["100.00"] * len(comments)
    return pd.DataFrame(
        {
            "id_reclamo": [f"REC-{n}" for n in range(1, len(comments) + 1)],
            "monto_pedido_ars": amounts,
            "comentario_cliente": list(comments),
        },
        dtype=str,
    )


def saved(labels, model="model-x"):
    return {"model": model, "texts": list(labels), "labels": labels}


def write_overrides(path, *overrides):
    columns = ["comentario_cliente", *LOGISTICS, "motivo"]
    pd.DataFrame(
        [{"motivo": "criterio"} | LOGISTICS | row for row in overrides], columns=columns
    ).to_csv(path, index=False)
    return path


def test_texts_are_the_distinct_comments_with_content_in_order_of_first_appearance():
    result = classify.texts(rows("b", "", "a", "N/A", "b", "Sin comentarios.", "B"))

    assert result == ["b", "a", "B"]


def test_comment_without_content_is_classified_by_the_rule():
    result = classify.classify(rows("", "N/A", "Sin comentarios."), saved({}), {})

    assert result[ADDED].to_dict("records") == [
        QUERY | {"clasificado_por": "regla", "modelo_ia": ""}
    ] * 3


def test_saved_labels_join_their_rows_and_input_stays_unchanged():
    source = rows("roto", "N/A", "roto", "hola", amounts=["-0.10", "", "1234.50", "7"])
    before = source.copy()

    result = classify.classify(source, saved({"roto": LOGISTICS, "hola": QUERY}), {})

    pd.testing.assert_frame_equal(result[list(before.columns)], before)
    pd.testing.assert_frame_equal(source, before)
    assert list(result.columns) == [*before.columns, *ADDED]
    gemini = {"clasificado_por": "gemini", "modelo_ia": "model-x"}
    assert result[ADDED].to_dict("records") == [
        LOGISTICS | gemini,
        QUERY | {"clasificado_por": "regla", "modelo_ia": ""},
        LOGISTICS | gemini,
        QUERY | gemini,
    ]


def test_override_replaces_the_three_labels_of_its_exact_text(tmp_path):
    path = write_overrides(tmp_path / "c.csv", {"comentario_cliente": "hola"})

    overrides = classify.load_overrides(path, ["hola", "Hola"])
    result = classify.classify(
        rows("hola", "Hola", "hola"), saved({"hola": QUERY, "Hola": QUERY}), overrides
    )

    manual = LOGISTICS | {"clasificado_por": "manual", "modelo_ia": "model-x"}
    assert result[ADDED].to_dict("records") == [
        manual,
        QUERY | {"clasificado_por": "gemini", "modelo_ia": "model-x"},
        manual,
    ]


def test_missing_overrides_file_means_no_override(tmp_path):
    assert classify.load_overrides(tmp_path / "none.csv", ["hola"]) == {}


@pytest.mark.parametrize(
    "overrides, message",
    [
        ([{"comentario_cliente": "Hola "}], "unknown"),
        ([{"comentario_cliente": "N/A"}], "unknown"),
        ([{"comentario_cliente": "hola"}, {"comentario_cliente": "hola"}], "repeated"),
        ([{"comentario_cliente": "hola", "categoria_reclamo": "Otro"}], "categoria_reclamo"),
        ([{"comentario_cliente": "hola", "sentimiento": "neutro"}], "sentimiento"),
        ([{"comentario_cliente": "hola", "urgencia": ""}], "urgencia"),
    ],
)
def test_bad_override_raises(tmp_path, overrides, message):
    path = write_overrides(tmp_path / "c.csv", *overrides)

    with pytest.raises(ValueError, match=message):
        classify.load_overrides(path, ["hola"])


def test_overrides_without_a_column_raise(tmp_path):
    path = tmp_path / "c.csv"
    path.write_text("comentario_cliente,categoria_reclamo,sentimiento,urgencia\n", encoding="utf-8")

    with pytest.raises(ValueError, match="motivo"):
        classify.load_overrides(path, ["hola"])


def test_real_file_has_29_texts_and_the_rule_covers_the_rest():
    source = classify.read_raw(CLEAN)
    texts = classify.texts(source)

    result = classify.classify(source, saved({text: LOGISTICS for text in texts}), {})

    assert len(texts) == 29
    assert len(result) == 400
    empty = source["comentario_cliente"].isin(["", "N/A", "Sin comentarios."])
    assert empty.any()
    assert list(result["clasificado_por"] == "regla") == list(empty)
    assert (result.loc[~empty, "clasificado_por"] == "gemini").all()
