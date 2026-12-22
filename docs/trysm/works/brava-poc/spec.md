# brava-poc

Estado: aceptada (brava-poc-9) y entregada el 2026-12-22. Tipo de cambio: proyecto nuevo.

## Qué y por qué

El Director Comercial de Brava no puede ver de qué se quejan los clientes, dónde, ni cuánto dinero en pedidos está en riesgo. La PoC convierte una exportación CSV (2026-09 a 2026-11) en un dataset limpio y clasificado, un dashboard ejecutivo, una planilla que el equipo Comercial puede consultar solo y una arquitectura productiva para 1 millón de registros diarios.

El dashboard responde tres preguntas: dónde está el principal foco de reclamos; qué zonas, canales y productos concentran el mayor riesgo económico; qué acción operativa va primero.

La consigna pide el foco "actualmente", así que la primera respuesta separa el total de tres meses del último mes. Una lectura de los datos crudos por palabras clave, antes de Gemini, muestra por qué: los cuatro textos sobre Honey en mal estado pasan de 5 reclamos en septiembre y 3 en octubre a 68 en noviembre, unos ARS 43 M, en todas las zonas, mientras la logística lidera el total de tres meses.

Entregables: repositorio Git con un notebook, dataset final, dashboard en Looker Studio, archivo de Google Sheets y diagrama de arquitectura. El texto que lee el cliente y esta wiki están en español (brava-poc-11); el código y sus comentarios, en inglés.

## Definiciones

Decididas: riesgo (brava-poc-2), montos (brava-poc-3), urgencia (brava-poc-4), producto (brava-poc-5), cuentas (brava-poc-1), almacenamiento (brava-poc-6), repositorio con notebook (brava-poc-7).

Aceptadas con esta spec (brava-poc-9):

- **Duplicados**: las 18 filas repetidas son idénticas en todas las columnas; se conserva una por `id_reclamo`. El mismo ID con contenido distinto detiene la corrida con un error.
- **Fechas**: `YYYY-MM-DD`, `DD/MM/YYYY` y `DD-MM-YY`, guardadas como fecha. El día va primero: 36 de las 53 fechas con barra tienen un primer número mayor que 12 y ninguna tiene un segundo número mayor que 12. Una fecha en otro formato detiene la corrida.
- **Zona**: normalizada a AMBA Oeste, AMBA Norte, AMBA Sur, CABA, Interior. Las 14 vacías se completan con las demás filas del cliente, ya que cada cliente tiene una sola zona; quedan marcadas.
- **Canal**: normalizado a On-Premise (Bares/Resto), Distribuidor, Supermercado / Retail.
- **Categorías**: las cinco de la consigna: Logística/Entrega, Calidad de Producto, Facturación, Quiebre de Stock, Consulta/Sin Reclamo. Un reclamo real es toda fila fuera de la última. Un texto que entra en dos toma la de su causa de origen (brava-poc-8).
- **Foco**: se muestra por cantidad de reclamos y por monto, porque el orden puede ser distinto.
- **Sentimiento**: Negativo expresa daño o disgusto; Neutro informa o pregunta algo sin ninguno de los dos; Positivo es un elogio.
- **Correcciones a Gemini**: cuando el responsable no está de acuerdo con una etiqueta, se corrige el prompt y los 29 textos se procesan otra vez. Lo que siga distinto va a un archivo de correcciones aparte y sus filas dicen `manual`; la respuesta guardada nunca se edita a mano.
- **Comentarios sin contenido** (vacío, `N/A`, `Sin comentarios.`): no se envían a Gemini; una regla les asigna Consulta/Sin Reclamo, Neutro, Baja, y una columna dice si la fila la clasificó la regla, Gemini o una corrección manual.
- **Gemini**: los 29 textos distintos van en un solo pedido de salida estructurada, a un único modelo cuyo nombre queda en el dataset, y después se unen a las filas. Solo se envía el texto del comentario, porque Google usa el contenido del nivel gratuito para mejorar sus productos. Un ítem faltante o repetido, o un valor fuera de la lista permitida, se reintenta y después detiene la corrida; nada se completa en silencio. La respuesta se guarda en el repositorio, así el notebook corre de nuevo sin clave.

## Tecnología

| Necesidad | Elección | Verificado |
|-----------|----------|------------|
| Procesamiento | Python con pandas: un módulo chico y probado, y un notebook que lo explica y abre en Colab. Su primera celda descarga el repositorio en una versión fija, porque Colab abre solo el archivo del notebook | Versiones fijadas al construir: Python 3.13 y pandas 2.2.3, las que publica [Colab](https://github.com/googlecolab/backend-info), 2026-12-22 |
| Clasificación | `gemini-3.8-flash`, o `gemini-3.6-flash` mientras el primero esté saturado; los dos estables y sin costo en el nivel gratuito; clave en `GEMINI_API_KEY` | [modelos](https://aistudio.google.com/docs/models), [precios](https://aistudio.google.com/docs/pricing), 2026-12-22. Ahí no se publican los límites de texto. El 2026-12-22 la clave funcionó con 3.6; 3.8 respondió 503 o agotó el tiempo |
| Almacenamiento | BigQuery sandbox: sin tarjeta, 10 GiB, las tablas vencen a los 60 días, sin DML ni streaming; CSV cargado desde la consola | [sandbox](https://docs.cloud.google.com/bigquery/docs/sandbox), [guía de carga](https://docs.cloud.google.com/bigquery/docs/quickstarts/load-data-console), que cubre el sandbox, 2026-12-22. `bq load` sin facturación no está verificado |
| Dashboard | Looker Studio (renombrado Data Studio en abril de 2026), armado en el navegador, con credenciales del propietario para que quien lo mire no necesite acceso a BigQuery | [cambio de nombre](https://cloud.google.com/blog/products/data-analytics/looker-studio-is-data-studio), [credenciales](https://docs.cloud.google.com/data-studio/data-credentials-article), 2026-12-22. Probado ese día: un informe compartido por enlace pide entrar con una cuenta de Google |
| Planilla | Google Sheets a través de su conector, filtrada con segmentadores de datos (slicers), que un visitante de solo lectura puede usar | Conectado a la cuenta personal; [slicers](https://support.google.com/docs/answer/9245556), 2026-12-22. Abrir la planilla y usar un segmentador sin iniciar sesión: probado el 2026-12-22 |

Skills: `dataviz` para el dashboard, `anthropic-skills:google-workspace` para la planilla. Ninguna para instalar.

Diseño: la marca de la consigna, Ámbar Dorado `#D97706`, Negro Malta `#1C1917`, Crema Espuma `#F5F5F4`, Gris Pizarra `#57534E`, y el logo del PDF de la consigna.

## Fuera de alcance

- Desplegar la arquitectura productiva: es un diagrama.
- Connected Sheets y cualquier recurso que necesite facturación.
- Estimar montos faltantes o corregir el producto de una fila.

## Units

Las unidades de trabajo. trysm lee este título y la columna ID, por eso el título queda en inglés.

| ID | Unidad | Resultado | Verificación | Estado |
|----|--------|-----------|--------------|--------|
| 1 | Clean | Dataset limpio con marcas de calidad, y una tabla corta de cada problema y su criterio | Los tests pasan; 400 filas, ninguna zona vacía, 5 zonas, 3 canales, 10 montos vacíos, los montos suman ARS 306.375.958,81 | Hecha |
| 2 | Classify | Categoría, sentimiento y urgencia en cada fila | Los tests pasan sin red; el responsable revisa los 29 textos clasificados y aprueba el riesgo crítico resultante; 373 reclamos reales por ARS 296.557.873,39, o cada diferencia explicada | Hecha (brava-poc-12) |
| 3 | Publish data | CSV final y la tabla de BigQuery | La cantidad de filas y el monto total coinciden entre el CSV y BigQuery | Hecha: `brava_poc.reclamos`, 400 filas y ARS 306.375.958,81; vence el 2027-02-20 |
| 4 | Notebook | Notebook con la exploración, los criterios y los resultados | Corre de principio a fin en una sesión real de Colab, abierto desde el enlace que se entrega, sin clave. Necesita antes el repositorio público (brava-poc-10) | Hecha: las 14 celdas corrieron en Colab desde el enlace público, sin clave, y dieron el mismo archivo final, 2026-12-22 |
| 5 | Spreadsheet | Copia de los datos, tabla dinámica por zona y categoría (cantidad y monto), indicador con fórmula, tendencia por mes, gráfico, segmentadores | Los totales coinciden con el CSV; en una ventana privada, un visitante de solo lectura cambia un segmentador y las cifras cambian | Hecha |
| 6 | Dashboard | Reporte de Looker Studio de una página con filtros interactivos, el cambio mensual por categoría, la acción recomendada y capturas de alta resolución | Los totales coinciden con el CSV; el enlace abre con una cuenta de Google que no es la del responsable; la captura se lee bien | Hecha: el responsable lo abrió con otra cuenta y vio los datos, 2026-12-22 |
| 7 | Architecture | Una slide, exportada a PDF: ingesta, enriquecimiento por lotes y streaming, orquestación, control de costos, seguridad y privacidad, para 1 millón de registros diarios | Cubre cada componente que lista la consigna; lo que afirma de cada servicio está verificado en la documentación vigente | Hecha |

La acción recomendada de la unidad 6 se escribe a partir de los datos clasificados, y el responsable la aprueba.

## Entrega

Un correo con cinco ítems: el enlace al repositorio y el que abre su notebook en Colab, el dataset final (archivo o enlace), el enlace o las capturas de Looker Studio, el enlace de Google Sheets y el diagrama de arquitectura en PDF. Antes de enviarlo, cada enlace se abre en una ventana privada, sin sesión iniciada, para probar que los evaluadores pueden verlo; el dashboard es la excepción, porque Data Studio pide una cuenta de Google. El correo siempre lleva las capturas y dice cuándo vencen las tablas de BigQuery; el CSV las vuelve a cargar.

El repositorio es público (brava-poc-10). Crearlo, hacer push y enviar el correo esperan, cada uno, el sí del responsable.
