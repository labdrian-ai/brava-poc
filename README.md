# Brava: reclamos de clientes

Prueba de concepto que convierte la exportación de reclamos de una cervecería (septiembre a noviembre de 2026) en un dataset limpio y clasificado con Gemini, para ver de qué se quejan los clientes, dónde y cuánto dinero en pedidos está en riesgo.

## Resultado

- 373 reclamos reales por ARS 296.557.873,39 en pedidos en riesgo (10 sin monto: es un piso).
- 215 son críticos (urgencia Alta) y suman ARS 185.202.548,03.
- En noviembre los reclamos de calidad pasan de 16 a 75, y 70 de ellos son de Honey.

## Abrir en Colab

[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/OWNER/brava-poc/blob/v1.0.0/notebooks/reclamos_brava.ipynb)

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
| `docs/trysm/` | Especificación y decisiones |

## Decisiones

Los criterios (qué es riesgo, cómo se tratan los montos, qué significa cada urgencia) y quién los tomó están en [docs/trysm/works/brava-poc](docs/trysm/works/brava-poc/decisions.md).

## Tablero, planilla y arquitectura

<!-- links: parent fills in -->
