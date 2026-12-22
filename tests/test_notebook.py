import json
import os
import re
import shutil
import subprocess
import sys
import types
from decimal import Decimal
from pathlib import Path

import nbformat
import pytest
from jupyter_client.kernelspec import KernelSpecManager
from jupyter_client.manager import KernelManager
from nbclient import NotebookClient

from brava import classify
from brava.clean import RAW_FILE, clean, quality_report, read_raw

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "reclamos_brava.ipynb"

# Loaded by the kernel at start-up: any connection outside this machine fails.
NO_NETWORK = """
import socket

_connect = socket.socket.connect


def connect(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in ("127.0.0.1", "::1"):
        raise OSError("the network is off in this test")
    return _connect(self, address)


def getaddrinfo(host, *args, **kwargs):
    if host not in (None, "localhost", "127.0.0.1", "::1"):
        raise OSError("the network is off in this test")
    return _getaddrinfo(host, *args, **kwargs)


_getaddrinfo = socket.getaddrinfo
socket.socket.connect = connect
socket.getaddrinfo = getaddrinfo
"""


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """A fake HOME, no key, no network and a kernel that runs on this interpreter."""
    home = tmp_path / "home"
    blocker = tmp_path / "blocker"
    spec = tmp_path / "kernels" / "project"
    for folder in (home, blocker, spec):
        folder.mkdir(parents=True)
    (blocker / "sitecustomize.py").write_text(NO_NETWORK)
    argv = [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"]
    (spec / "kernel.json").write_text(
        json.dumps({"argv": argv, "display_name": "project", "language": "python"})
    )
    for name in ("GEMINI_API_KEY", "MPLBACKEND", "PYTHONPATH"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("IPYTHONDIR", str(home / "ipython"))
    monkeypatch.setenv("MPLCONFIGDIR", str(home / "matplotlib"))
    monkeypatch.setenv("JUPYTER_RUNTIME_DIR", str(home / "runtime"))
    monkeypatch.setenv("PYTHONPATH", str(blocker))
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    return tmp_path


def notebook():
    return nbformat.read(NOTEBOOK, as_version=4)


def execute(book, folder, tmp_path):
    specs = KernelSpecManager(kernel_dirs=[str(tmp_path / "kernels")])
    manager = KernelManager(kernel_name="project", kernel_spec_manager=specs)
    client = NotebookClient(
        book, km=manager, timeout=120, resources={"metadata": {"path": str(folder)}}
    )
    return client.execute()


def cell(marker):
    """The source of the only code cell that holds the marker."""
    found = [c.source for c in notebook().cells if c.cell_type == "code" and marker in c.source]
    assert len(found) == 1, f"{len(found)} code cells hold {marker!r}"
    return found[0]


def narrative():
    return "\n".join(c.source for c in notebook().cells if c.cell_type == "markdown")


def computed():
    raw = read_raw(RAW_FILE)
    saved = classify.load_saved(classify.SAVED_FILE, classify.texts(clean(raw)))
    return raw, classify.classify(clean(raw), saved, {})


def es(value, decimals=2):
    """1234567.5 as 1.234.567,50."""
    return f"{value:,.{decimals}f}".translate(str.maketrans(",.", ".,"))


def test_runs_top_to_bottom_without_key_or_network(isolated):
    repo = isolated / "repo"
    for folder in ("brava", "data"):
        shutil.copytree(ROOT / folder, repo / folder)
    (repo / "notebooks").mkdir()

    book = execute(notebook(), repo / "notebooks", isolated)

    assert [c.execution_count for c in book.cells if c.cell_type == "code"][0] == 1
    assert not (repo / "notebooks" / "brava-poc").exists()


def test_setup_cell_clones_the_tag_when_brava_is_not_there(isolated):
    origin = isolated / "origin"
    shutil.copytree(ROOT / "brava", origin / "brava")
    git = ["git", "-C", str(origin), "-c", "user.name=test", "-c", "user.email=test@invalid"]
    for command in (["init", "-q"], ["add", "brava"], ["commit", "-qm", "x"], ["tag", "v1.0.0"]):
        subprocess.run([*git, *command], check=True)
    source = cell("REPO_URL =")
    assert 'REPO_URL = "https://github.com/OWNER/brava-poc.git"' in source or re.search(
        r'REPO_URL = "https://github\.com/[\w-]+/brava-poc\.git"', source
    )
    assert 'REPO_REF = "v1.0.0"' in source
    source = re.sub(r'REPO_URL = "[^"]+"', f'REPO_URL = "{origin.as_uri()}"', source)
    work = isolated / "content"
    work.mkdir()
    check = "import brava, pathlib\nassert pathlib.Path(brava.__file__).parts[-3] == 'brava-poc'"
    # Run twice: the second run of the cell must reuse the clone, not fail on it.
    book = nbformat.v4.new_notebook(
        cells=[nbformat.v4.new_code_cell(s) for s in (source, source, check)]
    )

    execute(book, work, isolated)

    assert (work / "brava-poc" / "brava" / "classify.py").is_file()


@pytest.mark.parametrize("secret", ["from-colab", None])
def test_refresh_takes_the_key_outside_the_notebook_and_keeps_the_saved_answer(
    monkeypatch, tmp_path, secret
):
    source = cell("REFRESH = False")
    saved = json.loads(classify.SAVED_FILE.read_text(encoding="utf-8"))
    before = classify.SAVED_FILE.read_bytes()
    calls = []

    def refresh(texts, model, path):
        calls.append((os.environ["GEMINI_API_KEY"], texts, model, Path(path)))
        return saved

    monkeypatch.setattr(classify, "refresh", refresh)
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    monkeypatch.setenv("GEMINI_API_KEY", "from-environment")
    colab = types.ModuleType("google.colab")
    colab.userdata = types.SimpleNamespace(get=lambda name: secret)
    google = types.ModuleType("google")
    google.colab = colab
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    namespace = {"classify": classify, "comments": saved["texts"], "saved": saved}

    exec(source, namespace)
    assert calls == []
    exec(source.replace("REFRESH = False", "REFRESH = True"), namespace)

    [(key, texts, model, path)] = calls
    assert key == (secret or "from-environment")
    assert (texts, model) == (saved["texts"], classify.DEFAULT_MODEL)
    assert path.is_relative_to(tmp_path)
    assert classify.SAVED_FILE.read_bytes() == before


def test_committed_outputs_show_a_full_run_without_errors():
    code = [c for c in notebook().cells if c.cell_type == "code"]

    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [o for c in code for o in c.outputs]
    assert [o for o in outputs if o.output_type == "error" or o.get("name") == "stderr"] == []
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 6


def test_file_holds_no_local_path_and_no_key():
    text = NOTEBOOK.read_text(encoding="utf-8")

    assert "/home/" not in text
    assert "/Users/" not in text
    # Google API keys, old and new formats.
    assert re.search(r"AIza[0-9A-Za-z_-]{30}|AQ\.[0-9A-Za-z_-]{30}", text) is None


def test_metadata_opens_as_python_3_in_colab():
    metadata = notebook().metadata

    assert metadata["kernelspec"]["name"] == "python3"
    assert "colab" in metadata


def test_summary_figures_are_the_ones_risk_summary_returns():
    _, rows = computed()
    summary = classify.risk_summary(rows)
    first = notebook().cells[0].source

    assert f"{summary['real_claims']} reclamos reales" in first
    assert f"ARS {es(summary['real_amount'])}" in first
    assert f"{summary['critical_claims']} " in first
    assert f"ARS {es(summary['critical_amount'])}" in first


def test_every_other_narrative_figure_matches_the_data():
    raw, rows = computed()
    real = rows[rows["categoria_reclamo"] != "Consulta/Sin Reclamo"]
    month = real["fecha_registro"].dt.month
    quality = real["categoria_reclamo"] == "Calidad de Producto"
    by_month = [int((quality & (month == m)).sum()) for m in (9, 10, 11)]
    november = real[quality & (month == 11)]
    honey = november["producto"].str.contains("Honey")
    zones = real.groupby("zona")["monto_pedido_ars"].sum()
    channels = real.groupby("canal")["monto_pedido_ars"].sum()
    products = real.groupby("producto")["monto_pedido_ars"].sum()
    report = quality_report(raw).set_index("problema")["filas_afectadas"]
    text = narrative()

    def millions(value):
        return es(Decimal(str(value)) / 1_000_000, 1)

    def share(part, whole):
        return f"{es(100 * part / whole, 0)} %"

    total = real["monto_pedido_ars"].sum()
    assert zones.idxmax() == "AMBA Oeste"
    assert channels.idxmax() == "On-Premise (Bares/Resto)"
    assert products.idxmax() == "Brava IPA Barril 50L"
    for phrase in (
        f"{by_month[0]}, {by_month[1]} y {by_month[2]} reclamos",
        f"AMBA Oeste concentra ARS {millions(zones.max())} M ({share(zones.max(), total)})",
        f"On-Premise suma ARS {millions(channels.max())} M ({share(channels.max(), total)})",
        f"IPA Barril 50L encabeza con ARS {millions(products.max())} M",
        f"{int(honey.sum())} de los {len(november)} reclamos de calidad de noviembre",
        f"ARS {millions(november[honey]['monto_pedido_ars'].sum())} M",
        f"{report['Montos vacíos']} reclamos sin monto",
        f"{report['Comentarios que nombran otro producto']} comentarios nombran otro producto",
        f"{len(classify.texts(rows))} textos distintos",
    ):
        assert phrase in text, phrase
    assert classify.risk_summary(rows)["real_without_amount"] == report["Montos vacíos"]


def test_narrative_names_the_category_leader_by_count_and_by_amount():
    _, rows = computed()
    real = rows[rows["categoria_reclamo"] != "Consulta/Sin Reclamo"]
    by_category = real.groupby("categoria_reclamo")["monto_pedido_ars"]
    counts = by_category.size().sort_values(ascending=False)
    amounts = by_category.sum().sort_values(ascending=False)

    def millions(value):
        return es(Decimal(str(value)) / 1_000_000, 1)

    leader, quality, billing = "Logística/Entrega", "Calidad de Producto", "Facturación"
    assert counts.index[0] == amounts.index[0] == leader
    assert list(counts.index).index(quality) == 1
    # The missing amounts could swap second and third place, so the text must not rank them.
    missing = real["monto_pedido_ars"].isna().groupby(real["categoria_reclamo"]).sum()
    assert list(amounts.index[1:3]) == [billing, quality]
    assert missing[quality] > 0 and missing[billing] == 0
    share = es(100 * amounts[leader] / amounts.sum(), 0)
    text = narrative()
    for phrase in (
        f"{leader} encabeza en cantidad, con {counts[leader]} reclamos",
        f"y en monto, con ARS {millions(amounts[leader])} M ({share} %)",
        f"{quality} es segunda por cantidad ({counts[quality]})",
        f"casi empatada con {billing} por monto (ARS {millions(amounts[quality])} M "
        f"y ARS {millions(amounts[billing])} M)",
        f"{missing[quality]} de sus reclamos no tienen monto y ninguno de {billing}",
    ):
        assert phrase in text, phrase
