# Decisiones de brava-poc

| ID | Fecha | Decisión | Quién decidió |
|----|-------|----------|---------------|
| brava-poc-1 | 2026-12-22 | Todos los recursos de Google (clave de Gemini, Drive, Sheets, Looker Studio, BigQuery) viven en la cuenta personal del responsable, no en cuentas de trabajo. | Responsable |
| brava-poc-2 | 2026-12-22 | El dinero en riesgo es el monto del pedido de cada reclamo real. A su lado, el riesgo crítico cuenta solo los reclamos de urgencia Alta. Los elogios, las consultas y los comentarios vacíos no suman riesgo. | Responsable |
| brava-poc-3 | 2026-12-22 | Un monto negativo pasa a positivo. Un monto faltante queda vacío y nunca se estima. Las dos filas siguen contando como reclamos y se marcan, y el dashboard dice cuántas no tienen monto. | Responsable |
| brava-poc-4 | 2026-12-22 | La urgencia es Alta cuando el cliente no puede vender o pagar, perdió mercadería, tiene producto no apto para el consumo o pide una solución inmediata. Media es un reclamo real sin ese impacto. Baja es una consulta, un elogio o un problema menor ya resuelto. | Responsable |
| brava-poc-5 | 2026-12-22 | El análisis por producto usa la columna `producto`. Una fila cuyo comentario nombra otro producto se marca y se informa como problema de calidad. | Responsable |
| brava-poc-6 | 2026-12-22 | El dataset final vive en BigQuery sin facturación. Looker Studio lo lee ahí y la planilla recibe una copia. Connected Sheets queda afuera porque necesita facturación. Las tablas del sandbox vencen a los 60 días. | Responsable |
| brava-poc-7 | 2026-12-22 | El entregable de procesamiento es un repositorio Git con un módulo probado y un notebook que abre en Colab, no solo un notebook de Colab ni solo un repositorio de scripts. Su visibilidad es brava-poc-10. | Responsable |
| brava-poc-8 | 2026-12-22 | Un comentario que entra en dos categorías toma la de su causa de origen, lo que falló primero, y no la de la solución que pide. Una entrega incompleta facturada entera y las cajas rotas al descargar son Logística/Entrega. | Responsable |
| brava-poc-9 | 2026-12-22 | La spec de brava-poc queda aceptada, con las definiciones que listaba como propuestas. | Responsable |
| brava-poc-10 | 2026-12-22 | El repositorio de GitHub de la entrega es público, con el CSV del challenge y `docs/trysm` adentro, para que el notebook abra en Colab sin cuenta. Crearlo y hacer push todavía necesitan el sí del responsable. | Responsable |
| brava-poc-11 | 2026-12-22 | La documentación de trabajo (`docs/trysm`) se publica con el repositorio y se escribe en español, como excepción a la regla de escribirla en inglés. El código, sus comentarios y los commits siguen en inglés. | Responsable |
| brava-poc-12 | 2026-12-22 | La clasificación de los 29 textos que devolvió `gemini-3.8-flash` queda aprobada sin correcciones manuales: 373 reclamos reales por ARS 296.557.873,39 y un riesgo crítico de 215 reclamos por ARS 185.202.548,03. "Latas con poco gas o mal selladas" queda en Alta y "Porter con sedimento" en Neutro, los dos textos en que `gemini-3.6-flash` dio otra etiqueta. | Responsable |
