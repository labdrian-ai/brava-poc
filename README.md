# Brava: reclamos de clientes

Prueba de concepto que convierte la exportación de reclamos de una cervecería (septiembre a noviembre de 2026) en un dataset limpio y clasificado con Gemini, para ver de qué se quejan los clientes, dónde y cuánto dinero en pedidos está en riesgo.

## Resultado

- 373 reclamos reales por ARS 296.557.873,39 en pedidos en riesgo (10 sin monto: es un piso).
- 215 son críticos (urgencia Alta) y suman ARS 185.202.548,03.
- En noviembre los reclamos de calidad pasan de 16 a 75, y 70 de ellos son de Honey.

## Abrir en Colab

[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/labdrian-ai/brava-poc/blob/v1.0.0/notebooks/reclamos_brava.ipynb)

No hace falta clave: usa la respuesta de Gemini guardada en el repositorio.

## Correr en local

Con [uv](https://docs.astral.sh/uv/) instalado, desde la raíz del repositorio:

```bash
uv sync
uv run pytest -q
uv run python -m brava.clean      # regenera data/clean
uv run python -m brava.classify   # regenera data/enriched, sin clave
```

El notebook ya está ejecutado y se lee en GitHub; la prueba `tests/test_notebook.py` lo vuelve a correr entero sin clave ni red.

Para preguntarle de nuevo a Gemini, definí `GEMINI_API_KEY` en el entorno y corré `uv run python -m brava.classify --refresh`. Ese comando sí reemplaza la respuesta guardada.

## Carpetas

| Ruta | Contenido |
|------|-----------|
| `brava/` | Módulo de limpieza y clasificación |
| `data/raw/` | La exportación original |
| `data/clean/` | Datos limpios y tabla de problemas de calidad |
| `data/gemini/` | La respuesta guardada del modelo |
| `data/enriched/` | El dataset final |
| `notebooks/` | El notebook con la exploración, los criterios y los resultados |
| `tests/` | Pruebas |
| `docs/tablero/` | Captura del tablero |
| `docs/arquitectura/` | Diapositiva de arquitectura, con sus fuentes |
| `docs/trysm/` | Especificación y decisiones |

## Decisiones

Los criterios (qué es riesgo, cómo se tratan los montos, qué significa cada urgencia) y quién los tomó están en [docs/trysm/works/brava-poc](docs/trysm/works/brava-poc/decisions.md).

## Tablero, planilla y arquitectura

- **Tablero**: [Brava - Reclamos y dinero en riesgo](https://datastudio.google.com/reporting/ffff7c8d-8aea-4532-927e-956dc60b2b7d) en Data Studio (ex Looker Studio), con filtros por zona, canal, producto, categoría, urgencia y mes. Data Studio pide entrar con una cuenta de Google, cualquiera sirve; sin cuenta, está la captura, también en [PDF](docs/tablero/tablero.pdf).
- **Planilla**: [Cervecería Brava - Análisis de reclamos](https://docs.google.com/spreadsheets/d/1cr5HtHf8QdygeQO6dLEQy65Tm1oEoHfo2jzBwseLKDw/edit) en Google Sheets. Se abre sin cuenta, y los segmentadores de la hoja Análisis funcionan en modo de solo lectura.
- **Arquitectura productiva**: [diapositiva en PDF](docs/arquitectura/arquitectura.pdf) para 1 millón de registros por día, con sus [fuentes y supuestos](docs/arquitectura/fuentes.md).

Las tablas de BigQuery que alimentan el tablero vencen el 2027-02-20, por el límite del sandbox. `data/enriched/reclamos_enriquecidos.csv` las vuelve a cargar.

![Tablero de reclamos de Brava](docs/tablero/tablero.png)
