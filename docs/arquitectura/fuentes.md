# Fuentes y supuestos de la diapositiva de arquitectura

Verificado el 2026-12-22. "Diseño" marca una decisión de esta propuesta: ninguna página la documenta. "Propuesta" marca un número que el cliente debe confirmar. Nada de esto se desplegó ni se ejecutó.

## Flujo

| En la diapositiva | Fundamento | Fuente |
|---|---|---|
| Unos 12 registros por segundo en promedio | 1.000.000 / 86.400 = 11,6 | Aritmética; el pico real se desconoce |
| Archivos: Cloud Storage y luego una carga a BigQuery | La carga por lotes lee archivos desde Cloud Storage. Una carga por sistema de origen es Diseño: un archivo defectuoso no frena a los demás | https://docs.cloud.google.com/bigquery/docs/batch-loading-data |
| Eventos: Pub/Sub escribe en BigQuery | Suscripción de BigQuery. La entrega es al menos una vez, por lo que el paso 1 elimina los duplicados | https://docs.cloud.google.com/pubsub/docs/bigquery |
| Los mensajes rechazados se apartan (tema de mensajes no entregados, dead-letter topic) | El mensaje reenviado lleva el motivo | https://docs.cloud.google.com/pubsub/docs/bigquery |
| Los dos caminos entran en el paso 1 y pasan por el enmascaramiento | Diseño | Sin fuente externa |
| Paso 1: Dataform sobre BigQuery unifica formatos y elimina duplicados | `uniqueKey` combina (merge) en lugar de agregar. Ver "Reglas de duplicados" | https://docs.cloud.google.com/dataform/docs/create-tables |
| Paso 2: Sensitive Data Protection enmascara personas, empresas, teléfonos, DNI y CUIT | Detectores incorporados: PERSON_NAME, ORGANIZATION_NAME ("A name of a chain store, business or organization"), PHONE_NUMBER, ARGENTINA_DNI_NUMBER. CUIT/CUIL necesita un infoType personalizado. Diseño: el nombre del cliente de la propia fila se conoce, así que se reemplaza directamente; una lista de exclusión mantiene legibles los nombres de marca y de producto de la propia cervecería | https://docs.cloud.google.com/sensitive-data-protection/docs/infotypes-reference |
| El enmascaramiento se ejecuta desde Cloud Run | Workflows puede ejecutar un job de Cloud Run | https://docs.cloud.google.com/workflows/docs/tutorials/execute-cloud-run-jobs |
| Paso 3: separa los textos ya clasificados; una regla resuelve los comentarios vacíos | Diseño, heredado de la PoC. Clave almacenada: hash del texto enmascarado + versión del prompt + modelo | Sin fuente externa |
| BigQuery AI.GENERATE llama a Gemini en los dos caminos | Función SQL. Su `output_schema` acepta `enum`, por lo que la categoría, el sentimiento y la urgencia solo toman los valores permitidos | https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-generate |
| Streaming, cada 15 min | Diseño. La ingesta es continua, la clasificación corre en microlotes | Sin fuente externa |
| La urgencia alta se ve en minutos | Objetivo de diseño, no medido: hasta 15 min de espera más el procesamiento. Dos condiciones: configurar la actualización de datos (data freshness) de Data Studio en 15 min (el valor predeterminado para BigQuery es de 12 horas) y aceptar que una ejecución de 15 min espera mientras la ejecución nocturna está activa | https://docs.cloud.google.com/data-studio/manage-data-freshness |
| Gemini 3.5 Flash-Lite | Disponibilidad general; se sirve en la multirregión `eu` | https://docs.cloud.google.com/gemini/platform/models/gemini/3-5-flash-lite |
| "Gemini platform (ex Vertex AI)" | Nombre actual del producto; las páginas de facturación dicen "Gemini Enterprise Agent Platform (formerly Vertex AI)" | https://docs.cloud.google.com/gemini/platform/overview |
| Los resultados van al detalle; el resumen se calcula a partir del detalle | Diseño. El resumen se actualiza en cada ejecución y no contiene datos de clientes | Sin fuente externa |
| "Data Studio (ex Looker Studio)" | Cambió de nombre en abril de 2026 | https://docs.cloud.google.com/data-studio/welcome |
| Google Sheets con Connected Sheets, sobre una vista sin datos de clientes | Los resultados de las consultas se guardan en el archivo, y las personas con acceso solo a Sheets pueden trabajar con ellos. Por eso el archivo lee una vista autorizada sin nombre ni ID de cliente y solo con el comentario enmascarado. Requiere facturación, a diferencia de la PoC | https://docs.cloud.google.com/bigquery/docs/connected-sheets y https://docs.cloud.google.com/bigquery/docs/authorized-views |

### Reglas de duplicados (Diseño)

1. La consulta de origen deja una fila por sistema de origen + número de reclamo con `ROW_NUMBER` antes del merge. `uniqueKey` por sí solo no alcanza: un MERGE falla cuando varias filas de origen coinciden con una misma fila de destino. https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/dml-syntax
2. `updatePartitionFilter` busca la clave solo en las particiones recientes, así que su ventana debe cubrir el reenvío más antiguo que pueda hacer un origen. Propuesta: 90 días, igual que la retención de los datos crudos. Una ventana más corta insertaría el reclamo dos veces y duplicaría su importe. https://docs.cloud.google.com/dataform/docs/create-tables
3. Una aserción diaria verifica que la clave sea única en toda la tabla. https://docs.cloud.google.com/dataform/docs/test-data

## Orquestación

| En la diapositiva | Fundamento | Fuente |
|---|---|---|
| Cloud Scheduler y Workflows | La opción serverless liviana de Google para ejecutar Dataform junto a otras API | https://docs.cloud.google.com/dataform/docs/schedule-runs |
| Un flujo, dos programaciones (nocturna, cada 15 min) | Diseño | Sin fuente externa |
| Una fila ilegible se aparta | Diseño: tabla de cuarentena con el motivo | Sin fuente externa |
| Si Gemini falla, el texto queda como "Sin clasificar" y se reintenta | Una consulta puede terminar bien aunque algunas filas fallen, así que decide la columna de estado. El reclamo conserva su importe en el resumen. Después de tres fallas, una alerta (Propuesta) | https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-generate-text |
| Dataform controla la calidad antes de publicar | Las aserciones se ejecutan en cada actualización y alertan si fallan | https://docs.cloud.google.com/dataform/docs/test-data |
| Cloud Monitoring avisa cuando una ejecución falla o no corre | Ver "Control de ejecuciones" | https://docs.cloud.google.com/logging/docs/alerting/log-based-alerts |

### Control de ejecuciones (Diseño)

- Una tabla de control recibe una fila por ejecución: programación, inicio, fin, estado.
- **Una ejecución a la vez.** Las ejecuciones de Workflows son independientes (https://docs.cloud.google.com/workflows/docs/overview), por lo que una fila de bloqueo en la tabla de control permite que una ejecución empiece solo si no hay otra activa. Sin ella, dos ejecuciones podrían pagar por el mismo texto. El bloqueo vence, así que una ejecución caída no traba a las demás.
- **Falta la ejecución nocturna.** La ejecución de 15 min verifica que exista la fila de la noche anterior y, si no existe, registra un error; una alerta basada en registros notifica. La ausencia de métricas no puede cubrir esto: su límite es de 23,5 horas, y la métrica de Workflows se etiqueta por estado y revisión, no por programación. https://docs.cloud.google.com/monitoring/alerts/metric-absence y https://docs.cloud.google.com/workflows/docs/monitor
- **Faltan ejecuciones de 15 min.** Las cubre una alerta por ausencia de métricas.
- **Cuota diaria agotada.** BigQuery rechaza la consulta entera, no filas sueltas. El flujo lo detecta, no lo cuenta como falla, pausa la clasificación hasta el reinicio, envía un aviso y sigue con la publicación. El reinicio es a la medianoche, hora del Pacífico, 05:00 en Buenos Aires en diciembre. https://docs.cloud.google.com/bigquery/docs/control-genai-costs
- Si se quita el streaming, la verificación de la ejecución nocturna necesita su propia programación.

## Control de costos

| En la diapositiva | Fundamento | Fuente |
|---|---|---|
| Cargar archivos en BigQuery no se cobra | Gratis en el grupo de slots compartido | https://docs.cloud.google.com/bigquery/docs/batch-loading-data |
| Pago por uso | Workflows no cobra mientras está inactivo; BigQuery on-demand es Diseño | https://docs.cloud.google.com/workflows/docs/overview |
| Cada texto distinto se paga una vez por versión del prompt | Es así con la clave almacenada y el bloqueo de arriba. Un cambio de prompt o de modelo vuelve a clasificar, y a pagar, todos los textos | Diseño |
| USD 143 por día, unos USD 4.300 por mes, solo Gemini | Fórmula abajo; 143,28 x 30 = 4.298. Las llamadas desde BigQuery se facturan a la tarifa por lotes | https://cloud.google.com/model-garden/pricing y https://docs.cloud.google.com/bigquery/docs/choose-text-generation-function |
| Agrupar textos por solicitud podría bajarlo a menos de la mitad | 20 textos por solicitud: USD 49 a 57 por día, si una muestra etiquetada muestra la misma calidad. No probado | Aritmética |
| Freno diario: una cuota de BigQuery, unos USD 220 | Cuota diaria de tokens por proyecto; las llamadas nuevas se rechazan cuando se agota y los textos pendientes pasan al día siguiente. Cubre AI.GENERATE: la página de esa función remite a esta cuota. El valor predeterminado es de 200 mil millones de tokens de entrada, así que hay que bajarlo a mano | https://docs.cloud.google.com/bigquery/docs/control-genai-costs y https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-generate |
| Respaldo mensual: tope de gasto (spend cap) | Un presupuesto con tope de gasto pausa el servicio hasta el mes siguiente o hasta que alguien lo levante. La Gemini platform es elegible. Límites: solo mensual, un proyecto y un servicio, sin cuentas de revendedor, no es instantáneo. Monto (Propuesta): entre USD 4.300 (caso principal) y USD 6.600 (el freno diario alcanzado todos los días) | https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps |

### Fórmula

USD por día = N x d x (I x Pin + O x Pout) / 1.000.000

| Término | Valor | Estado |
|---|---|---|
| N, comentarios por día | 1.000.000 | Del enunciado |
| d, proporción de textos no clasificados antes | 100% | Peor caso. Los 29 textos en 400 filas de la PoC no deben extrapolarse |
| I, tokens de entrada por texto | 660 = 60 de comentario + 600 de instrucciones | Supuesto, no medido |
| O, tokens de salida por texto | 25 | Supuesto, no medido |
| Pin, Pout por 1M de tokens | USD 0,165 y USD 1,375 | Precio de lista: Gemini 3.5 Flash-Lite, Flex/Batch, endpoint no global |

- d = 100%: 660M x 0,165 + 25M x 1,375 = 108,90 + 34,38 = USD 143,28.
- d = 50%: USD 71.64. d = 10%: USD 14.33.
- Los 600 tokens de instrucciones son el 69% de la cifra principal. Eso es lo que ahorra la agrupación.
- Cuota de 1.000M de tokens de entrada y 40M de salida (Propuesta, alrededor de 1,5 veces el caso principal): 165 + 55 = USD 220.
- **Los tokens de razonamiento (thinking) no están en la cifra.** Se facturan como salida y cuentan para la cuota de salida. Este modelo usa de forma predeterminada el razonamiento mínimo, que no es cero. Cada 10 tokens de salida adicionales por texto suman USD 13,75 por día, y con 40 por texto se agota la cuota de salida. Medir los tokens de salida y de razonamiento en una muestra antes de fijar la cuota. https://docs.cloud.google.com/gemini/platform/models/capabilities/thinking
- Tampoco están incluidos: las consultas y el almacenamiento de BigQuery, Sensitive Data Protection, Pub/Sub, Cloud Run, el registro de logs ni los impuestos.

## Seguridad y privacidad

| En la diapositiva | Fundamento | Fuente |
|---|---|---|
| Ingesta, enmascaramiento, BigQuery y Gemini en la Unión Europea | Cada servicio necesita su propia configuración; ver "Regiones" | Ver "Regiones" |
| La UE es un destino adecuado según la Ley 25.326 | Está en la lista de Argentina; Estados Unidos, Brasil y Chile no. Los abogados del cliente deben confirmar esta lectura | https://www.argentina.gob.ar/transferencias-internacionales |
| Si el enmascaramiento falla, el texto no sale | Diseño; cubre los errores, no las detecciones omitidas | Sin fuente externa |
| El enmascaramiento no es infalible: se mide en una muestra antes de producción | "Built-in infoType detectors are not a perfectly accurate detection method." La muestra es Diseño | https://docs.cloud.google.com/sensitive-data-protection/docs/infotypes-reference |
| Los nombres de empresas también se enmascaran | La ley abarca "personas físicas o de existencia ideal" | https://servicios.infoleg.gob.ar/infolegInternet/anexos/60000-64999/64790/texact.htm |
| Gemini recibe solo el comentario, sin las columnas de cliente e importe | Diseño, heredado de la PoC. Un cliente igual puede escribir un importe dentro del comentario; los importes no se enmascaran | Sin fuente externa |
| Google no lo usa para entrenamiento sin permiso | Términos del servicio, sección 18. No es retención cero: pueden aplicarse el registro para detección de abusos y el almacenamiento en caché de hasta 24 horas | https://cloud.google.com/terms/service-terms y https://docs.cloud.google.com/gemini/platform/resources/zero-data-retention |
| IAM: permisos mínimos por servicio y por persona | Una cuenta de servicio por servicio (Diseño) | https://docs.cloud.google.com/iam/docs/service-account-overview |
| Etiquetas de política (policy tags) | Acceso a nivel de columna para las pocas personas que consultan el detalle en BigQuery; no está en la edición Standard de BigQuery. No acompañan a los datos hacia una planilla, de ahí la vista | https://docs.cloud.google.com/bigquery/docs/column-level-security-intro y https://docs.cloud.google.com/bigquery/docs/editions-intro |
| Cloud Audit Logs | Los registros de acceso a datos (Data Access) de BigQuery están activados de forma predeterminada; en otros servicios hay que activarlos. Abrir una planilla no es una lectura de BigQuery | https://docs.cloud.google.com/logging/docs/audit |
| Los datos crudos vencen a los 90 días | Vencimiento de particiones; el bucket necesita su propia regla. Los 90 días son una Propuesta | https://docs.cloud.google.com/bigquery/docs/managing-partitioned-tables |

### Regiones

Los valores predeterminados no son la UE, así que hay que configurar cada fila. `europe-west4` figura en la página de ubicaciones de todos los servicios de esta tabla excepto Pub/Sub, que no tiene una página así: su política recibe una lista de nombres de regiones.

| Servicio | Configuración | Fuente |
|---|---|---|
| Pub/Sub | Política de almacenamiento de mensajes solo con regiones de la UE y `enforceInTransit`. Sin ella, los mensajes se almacenan en la región más cercana al publicador. Los publicadores fuera de Google Cloud deben usar entonces un endpoint de la UE | https://docs.cloud.google.com/pubsub/docs/resource-location-restriction |
| Cloud Storage | Bucket en la UE | https://docs.cloud.google.com/storage/docs/locations |
| Sensitive Data Protection | Multirregión `europe` o `europe-west4`. El valor predeterminado es global, donde Google elige la ubicación | https://docs.cloud.google.com/sensitive-data-protection/docs/specifying-location y https://docs.cloud.google.com/sensitive-data-protection/docs/locations |
| Cloud Run | `europe-west4` | https://docs.cloud.google.com/run/docs/locations |
| Workflows, Cloud Scheduler | `europe-west4` | https://docs.cloud.google.com/workflows/docs/locations y https://docs.cloud.google.com/scheduler/docs/locations |
| Dataform | `europe-west4` | https://docs.cloud.google.com/dataform/docs/locations |
| BigQuery, y Gemini a través de él | `EU`, o una región de la UE distinta de `europe-west2` y `europe-west6`: solo entonces las funciones de IA usan el endpoint `eu` | https://docs.cloud.google.com/bigquery/docs/generative-ai-overview y https://docs.cloud.google.com/gemini/platform/resources/data-residency |
| Google Sheets | No está cubierto por la afirmación de la diapositiva. La ubicación del archivo depende de la edición de Google Workspace, un motivo más para la vista sin datos de clientes | https://knowledge.workspace.google.com/admin/compliance/choose-a-geographic-location-for-your-data |

## Fuera de la diapositiva

- **No se necesita Dataflow**: los mensajes no requieren procesamiento antes de almacenarse, así que Pub/Sub escribe directo en BigQuery. https://docs.cloud.google.com/pubsub/docs/bigquery
- **Capacidad del lote nocturno**: de 7,6 a 10 millones de filas por job para AI.GENERATE, con 500 tokens de entrada y 50 de salida por llamada. Google lo llama un benchmark; corre sobre cuota compartida dinámica (dynamic shared quota), que no garantiza ningún rendimiento. https://docs.cloud.google.com/bigquery/quotas
- **Por qué el enmascaramiento no se llama desde Workflows**: una ejecución tiene 512 KB para todas sus variables, y no entrarían solicitudes de hasta 0,5 MB. https://docs.cloud.google.com/workflows/quotas y https://docs.cloud.google.com/sensitive-data-protection/limits
- **Modelo**: Gemini 3.5 Flash-Lite es más económico que el de la PoC, `gemini-3.8-flash`. Se compara con una muestra revisada antes de salir a producción.

## Por confirmar

- Si algún sistema de origen puede publicar eventos. Si ninguno puede, se quita el camino de streaming y solo cambia la verificación de la ejecución nocturna.
- La calidad de las etiquetas de Gemini 3.5 Flash-Lite contra una muestra etiquetada por personas, con un texto por solicitud y agrupados.
- La calidad del enmascaramiento en comentarios cortos en español rioplatense.
- La cantidad real de tokens, razonamiento incluido, y la proporción real de textos repetidos.
- Con cuánta demora un origen puede reenviar o corregir un reclamo, lo que define la ventana de 90 días.
- Que el tope de gasto también detenga las llamadas a Gemini hechas desde BigQuery. Se facturan bajo la Gemini platform, pero la página de topes de gasto no las nombra.
- Si el cliente compra Google Cloud directamente: las cuentas de revendedor no tienen topes de gasto.

Fuente tipográfica: Archivo, SIL Open Font License 1.1, https://github.com/Omnibus-Type/Archivo
