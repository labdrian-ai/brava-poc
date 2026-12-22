"""Label each clean claim with a category, a sentiment and an urgency."""

from pathlib import Path

from brava.clean import read_raw

# The categories, sentiments and urgencies are the only values a label may take.
LABELS = {
    "categoria_reclamo": (
        "Logística/Entrega",
        "Calidad de Producto",
        "Facturación",
        "Quiebre de Stock",
        "Consulta/Sin Reclamo",
    ),
    "sentimiento": ("Positivo", "Neutro", "Negativo"),
    "urgencia": ("Alta", "Media", "Baja"),
}
# Comments that say nothing are labelled here and never sent to the model.
NO_CONTENT = ("", "N/A", "Sin comentarios.")
_RULE = {
    "categoria_reclamo": "Consulta/Sin Reclamo",
    "sentimiento": "Neutro",
    "urgencia": "Baja",
}


def texts(rows):
    """The distinct comments with content, in order of first appearance."""
    return [text for text in rows["comentario_cliente"].unique() if text not in NO_CONTENT]


def _check_labels(labels, where):
    for column, allowed in LABELS.items():
        if labels[column] not in allowed:
            raise ValueError(f"{where}: unexpected {column} {labels[column]!r}")


def load_overrides(path, texts):
    """Read the manual corrections as {text: labels}; the file is optional."""
    if not Path(path).exists():
        return {}
    table = read_raw(path)
    columns = ("comentario_cliente", *LABELS, "motivo")
    missing = [column for column in columns if column not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns: {', '.join(missing)}")
    overrides = {}
    for row in table.to_dict("records"):
        text = row["comentario_cliente"]
        if text not in texts:
            raise ValueError(f"{path}: unknown comment {text!r}")
        if text in overrides:
            raise ValueError(f"{path}: repeated comment {text!r}")
        _check_labels(row, f"{path}: comment {text!r}")
        overrides[text] = {column: row[column] for column in LABELS}
    return overrides


def classify(clean_rows, saved, overrides):
    """Return the rows with their labels, who gave them and with which model."""
    added = []
    for text in clean_rows["comentario_cliente"]:
        if text in NO_CONTENT:
            labels, source = _RULE, "regla"
        elif text in overrides:
            labels, source = overrides[text], "manual"
        else:
            labels, source = saved["labels"][text], "gemini"
        model = "" if source == "regla" else saved["model"]
        added.append(labels | {"clasificado_por": source, "modelo_ia": model})
    names = (*LABELS, "clasificado_por", "modelo_ia")
    columns = {name: [row[name] for row in added] for name in names}
    return clean_rows.assign(**columns)
