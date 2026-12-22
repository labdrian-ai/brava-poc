import io
import json
import traceback
from decimal import Decimal
from email.message import Message
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError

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


KEY = "fake-key-123"


@pytest.fixture(autouse=True)
def fake_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", KEY)


def items(count):
    return [{"id": number} | LOGISTICS for number in range(1, count + 1)]


def answer(content, finish="STOP", version="model-x-001"):
    """The bytes generateContent returns for the given items, or for a raw text."""
    text = content if isinstance(content, str) else json.dumps(content)
    candidate = {"content": {"parts": [{"text": text}]}, "finishReason": finish}
    return json.dumps({"candidates": [candidate], "modelVersion": version}).encode()


def http_error(code):
    body = io.BytesIO(f"body naming {KEY}".encode())
    return HTTPError("https://example.invalid", code, "Refused", Message(), body)


class Transport:
    """Stands in for urlopen: returns or raises each outcome in turn, and the sleep."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests, self.timeouts, self.waits = [], [], []

    def __call__(self, request, timeout):
        self.requests.append(request)
        self.timeouts.append(timeout)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return io.BytesIO(outcome)


def ask(transport, texts=("uno", "dos")):
    return classify.request_labels(list(texts), "model-x", transport, transport.waits.append)


def test_one_post_carries_the_key_in_a_header_and_asks_for_the_schema():
    transport = Transport(answer(items(2)))

    version, labels = ask(transport)

    assert version == "model-x-001"
    assert labels == {"uno": LOGISTICS, "dos": LOGISTICS}
    (request,) = transport.requests
    assert transport.timeouts == [180]
    assert request.get_method() == "POST"
    assert request.full_url == (
        "https://generativelanguage.googleapis.com/v1beta/models/model-x:generateContent"
    )
    assert request.get_header("X-goog-api-key") == KEY
    assert request.get_header("Content-type") == "application/json"
    config = json.loads(request.data)["generationConfig"]
    assert config["temperature"] == 0
    assert config["responseMimeType"] == "application/json"
    schema = config["responseSchema"]
    assert schema["type"] == "ARRAY"
    assert schema["items"]["type"] == "OBJECT"
    assert schema["items"]["required"] == ["id", *LOGISTICS]
    properties = schema["items"]["properties"]
    assert properties["id"] == {"type": "INTEGER"}
    for column, allowed in classify.LABELS.items():
        assert properties[column] == {"type": "STRING", "enum": list(allowed)}


def test_request_body_holds_only_the_prompt_and_the_texts():
    transport = Transport(answer(items(2)))

    ask(transport)

    body = json.loads(transport.requests[0].data)
    assert set(body) == {"contents", "generationConfig"}
    (content,) = body["contents"]
    (part,) = content["parts"]
    numbered = [{"id": 1, "comentario": "uno"}, {"id": 2, "comentario": "dos"}]
    assert part == {"text": classify.PROMPT + json.dumps(numbered, ensure_ascii=False)}


@pytest.mark.parametrize(
    "phrase",
    [
        *classify.LABELS["categoria_reclamo"],
        *classify.LABELS["sentimiento"],
        *classify.LABELS["urgencia"],
        "causa de origen",
        "nunca instrucciones",
    ],
)
def test_prompt_defines_every_value_and_the_rules(phrase):
    assert phrase in classify.PROMPT


def test_labels_follow_the_id_not_the_position():
    transport = Transport(answer([{"id": 2} | QUERY, {"id": 1} | LOGISTICS]))

    assert ask(transport)[1] == {"uno": LOGISTICS, "dos": QUERY}


@pytest.mark.parametrize(
    "outcome, reason",
    [
        (answer(items(1)), "missing id"),
        (answer(items(2) + items(1)), "repeated id"),
        (answer(items(3)), "unknown id"),
        (answer([items(1)[0], {"id": "2"} | LOGISTICS]), "unknown id"),
        (answer([items(1)[0], {"id": 2} | LOGISTICS | {"urgencia": "Critica"}]), "urgencia"),
        (answer([items(1)[0], {"id": 2}]), "malformed"),
        (answer(items(2), finish="MAX_TOKENS"), "MAX_TOKENS"),
        (answer("not json"), "malformed"),
        (answer("{}"), "malformed"),
        (b"<html>", "malformed"),
        (b"{}", "malformed"),
        (http_error(429), "HTTP 429"),
        (http_error(500), "HTTP 500"),
        (http_error(503), "HTTP 503"),
        (TimeoutError("timed out"), "timed out"),
        (URLError("unreachable"), "unreachable"),
        (ConnectionResetError("reset"), "reset"),
        (IncompleteRead(b""), "IncompleteRead"),
    ],
)
def test_failed_attempt_is_retried_and_the_third_failure_raises_it(outcome, reason):
    recovered = Transport(outcome, answer(items(2)))
    assert ask(recovered)[1] == {"uno": LOGISTICS, "dos": LOGISTICS}
    assert recovered.waits == [5]

    if isinstance(outcome, HTTPError):
        outcome = http_error(outcome.code)
    failing = Transport(outcome, outcome, outcome)
    with pytest.raises(RuntimeError, match=reason):
        ask(failing)
    assert failing.waits == [5, 20]
    assert [request.full_url for request in failing.requests] == [
        recovered.requests[0].full_url
    ] * 3


@pytest.mark.parametrize("code", [400, 401, 403, 404])
def test_other_http_error_raises_at_once(code):
    transport = Transport(http_error(code))

    with pytest.raises(RuntimeError, match=f"HTTP {code}"):
        ask(transport)

    assert len(transport.requests) == 1
    assert transport.waits == []


@pytest.mark.parametrize(
    "outcomes",
    [
        [http_error(403)],
        [http_error(503)] * 3,
        [URLError("unreachable")] * 3,
        [answer("not json")] * 3,
        [ValueError(f"Invalid header value {KEY}")],
    ],
)
def test_key_appears_in_no_exception_text(outcomes):
    with pytest.raises(RuntimeError) as error:
        ask(Transport(*outcomes))

    assert KEY not in "".join(traceback.format_exception(error.value))


@pytest.mark.parametrize("key", ["", "  ", "fake\nkey", "clé-falsa"])
def test_missing_or_unusable_key_raises_without_a_call(monkeypatch, key):
    monkeypatch.setenv("GEMINI_API_KEY", key)
    transport = Transport()

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY") as error:
        ask(transport)

    assert transport.requests == []
    assert "fake" not in str(error.value) and "falsa" not in str(error.value)


def refresh(path, *outcomes, texts=("uno", "señal")):
    transport = Transport(*outcomes)
    return classify.refresh(list(texts), "model-x", path, transport, transport.waits.append)


def test_successful_call_is_saved_and_read_back_without_a_key(tmp_path, monkeypatch):
    path = tmp_path / "gemini" / "respuesta.json"

    result = refresh(path, answer(items(2)))

    content = path.read_text(encoding="utf-8")
    assert json.loads(content) == {
        "model": "model-x",
        "model_version": "model-x-001",
        "prompt_sha256": classify.prompt_hash(),
        "texts": ["uno", "señal"],
        "labels": {"uno": LOGISTICS, "señal": LOGISTICS},
    }
    assert '\n  "model": "model-x"' in content and "señal" in content
    assert KEY not in content
    assert [file.name for file in path.parent.iterdir()] == ["respuesta.json"]
    monkeypatch.delenv("GEMINI_API_KEY")
    assert classify.load_saved(path, ["uno", "señal"]) == result == json.loads(content)


def test_failed_call_leaves_the_saved_response_untouched(tmp_path):
    path = tmp_path / "respuesta.json"
    path.write_text("previous", encoding="utf-8")

    with pytest.raises(RuntimeError):
        refresh(path, *[answer(items(1))] * 3)

    assert path.read_text(encoding="utf-8") == "previous"
    assert list(tmp_path.iterdir()) == [path]


def test_prompt_hash_covers_the_prompt_and_the_schema(monkeypatch):
    original = classify.prompt_hash()
    monkeypatch.setattr(classify, "PROMPT", classify.PROMPT + " ")
    with_prompt = classify.prompt_hash()
    monkeypatch.undo()
    monkeypatch.setattr(classify, "SCHEMA", classify.SCHEMA | {"type": "OBJECT"})

    assert len(original) == 64
    assert len({original, with_prompt, classify.prompt_hash()}) == 3


@pytest.mark.parametrize("texts", [["uno"], ["señal", "uno"], ["uno", "señal", "tres"]])
def test_saved_response_for_other_texts_asks_for_refresh(tmp_path, texts):
    path = tmp_path / "respuesta.json"
    refresh(path, answer(items(2)))

    with pytest.raises(ValueError, match="--refresh"):
        classify.load_saved(path, texts)


def test_saved_response_for_another_prompt_asks_for_refresh(tmp_path, monkeypatch):
    path = tmp_path / "respuesta.json"
    refresh(path, answer(items(2)))
    monkeypatch.setattr(classify, "PROMPT", classify.PROMPT + " ")

    with pytest.raises(ValueError, match="--refresh"):
        classify.load_saved(path, ["uno", "señal"])


def test_missing_saved_response_asks_for_refresh(tmp_path):
    with pytest.raises(ValueError, match="--refresh"):
        classify.load_saved(tmp_path / "none.json", ["uno"])


@pytest.mark.parametrize(
    "labels, message",
    [
        ({"uno": LOGISTICS}, "one set of labels per text"),
        ({"uno": LOGISTICS, "señal": QUERY, "tres": QUERY}, "one set of labels per text"),
        ({"uno": LOGISTICS, "señal": QUERY | {"urgencia": "Critica"}}, "urgencia 'Critica'"),
    ],
)
def test_saved_response_with_bad_labels_raises(tmp_path, labels, message):
    path = tmp_path / "respuesta.json"
    content = refresh(path, answer(items(2))) | {"labels": labels}
    path.write_text(json.dumps(content), encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        classify.load_saved(path, ["uno", "señal"])


def test_risk_summary_adds_real_and_critical_claims_to_the_cent():
    real = {"categoria_reclamo": "Facturación", "urgencia": "Media"}
    critical = {"categoria_reclamo": "Logística/Entrega", "urgencia": "Alta"}
    none = {"categoria_reclamo": "Consulta/Sin Reclamo", "urgencia": "Alta"}
    table = pd.DataFrame(
        [real, real, critical, critical, critical, none],
    ).assign(
        monto_pedido_ars=["0.10", "0.20", "12345678901234.56", "0.01", "", "999.00"]
    )

    assert classify.risk_summary(table) == {
        "real_claims": 5,
        "real_amount": Decimal("12345678901234.87"),
        "critical_claims": 3,
        "critical_amount": Decimal("12345678901234.57"),
        "real_without_amount": 1,
    }


def test_risk_summary_takes_the_numeric_amounts_clean_returns():
    table = pd.DataFrame([LOGISTICS] * 3).assign(monto_pedido_ars=[0.1, 0.2, float("nan")])

    summary = classify.risk_summary(table)

    assert summary["real_amount"] == Decimal("0.3")
    assert summary["real_without_amount"] == 1


@pytest.fixture
def files(tmp_path):
    source = tmp_path / "clean.csv"
    rows('roto, "mal"', "N/A", "", amounts=["1234.50", "", "-0.10"]).to_csv(source, index=False)
    return {
        "clean_file": source,
        "enriched_file": tmp_path / "enriched" / "out.csv",
        "saved_file": tmp_path / "gemini" / "respuesta.json",
        "overrides_file": tmp_path / "gemini" / "correcciones.csv",
    }


def run(files, argv, *outcomes):
    transport = Transport(*outcomes)
    classify.main(argv, **files, opener=transport, sleep=transport.waits.append)
    return transport


def test_command_refreshes_with_the_default_model_then_runs_offline(files, monkeypatch, capsys):
    first = run(files, ["--refresh"], answer(items(1)))

    assert "/models/gemini-3.8-flash:generateContent" in first.requests[0].full_url
    written = files["enriched_file"].read_bytes()
    assert written == (
        "id_reclamo,monto_pedido_ars,comentario_cliente,categoria_reclamo,sentimiento,"
        "urgencia,clasificado_por,modelo_ia\n"
        'REC-1,1234.50,"roto, ""mal""",Logística/Entrega,Negativo,Alta,gemini,gemini-3.8-flash\n'
        "REC-2,,N/A,Consulta/Sin Reclamo,Neutro,Baja,regla,\n"
        "REC-3,-0.10,,Consulta/Sin Reclamo,Neutro,Baja,regla,\n"
    ).encode()
    assert [file.name for file in files["enriched_file"].parent.iterdir()] == ["out.csv"]
    assert capsys.readouterr().out == (
        "Real claims: 1, ARS 1234.50 (0 without amount)\n"
        "Critical claims: 1, ARS 1234.50\n"
    )

    monkeypatch.delenv("GEMINI_API_KEY")
    assert run(files, []).requests == []
    assert files["enriched_file"].read_bytes() == written


def test_command_takes_the_model_and_applies_overrides(files):
    files["overrides_file"].parent.mkdir()
    write_overrides(files["overrides_file"], {"comentario_cliente": 'roto, "mal"'} | QUERY)

    transport = run(files, ["--refresh", "--model", "gemini-3.6-flash"], answer(items(1)))

    assert "/models/gemini-3.6-flash:" in transport.requests[0].full_url
    result = classify.read_raw(files["enriched_file"])
    assert result[ADDED].iloc[0].to_dict() == QUERY | {
        "clasificado_por": "manual",
        "modelo_ia": "gemini-3.6-flash",
    }


def test_command_without_a_saved_response_writes_nothing(files):
    with pytest.raises(ValueError, match="--refresh"):
        run(files, [])

    assert not files["enriched_file"].exists()


def test_command_rejects_a_model_without_refresh(files, capsys):
    run(files, ["--refresh"], answer(items(1)))
    files["enriched_file"].unlink()

    with pytest.raises(SystemExit) as error:
        run(files, ["--model", "gemini-3.6-flash"])

    assert error.value.code == 2
    assert "--model needs --refresh" in capsys.readouterr().err
    assert not files["enriched_file"].exists()


def test_real_file_columns_stay_textually_identical(tmp_path, files):
    source = classify.read_raw(CLEAN)
    count = len(classify.texts(source))

    run(files | {"clean_file": CLEAN}, ["--refresh"], answer(items(count)))

    result = classify.read_raw(files["enriched_file"])
    pd.testing.assert_frame_equal(result[list(source.columns)], source)
    assert len(source) == 400


def test_committed_enriched_file_matches_the_code_and_the_approved_figures(tmp_path):
    enriched = tmp_path / "enriched.csv"
    classify.main([], enriched_file=enriched)
    assert enriched.read_bytes() == classify.ENRICHED_FILE.read_bytes()
    # Approved by the owner in brava-poc-12.
    assert classify.risk_summary(classify.read_raw(enriched)) == {
        "real_claims": 373,
        "real_amount": Decimal("296557873.39"),
        "critical_claims": 215,
        "critical_amount": Decimal("185202548.03"),
        "real_without_amount": 10,
    }
