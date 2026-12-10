# Hoja de ruta de WorldMarket AI

## Punto de partida

`!act` e `!intact` están implementados. Iker comunicó la prueba real de los comandos y la CI satisfactoria de la fase 6.1 en `v0.5-dev`. El rediseño adelanta la presentación y la disponibilidad de `!act`. Sigue pendiente validar la nueva presentación en Discord y contrastar muestras de mercado con los proveedores. [Contexto y limitaciones](contexto_proyecto.md) · [Integración continua](../README.md#integración-continua-con-github-actions)

| Prioridad | Estado | Objetivo | Criterios de aceptación |
| --- | --- | --- | --- |
| 1 · `!ayuda` y `!help` | Canal de origen confirmado por Iker. Prueba real del alias y del nuevo diseño pendiente. | Mostrar los comandos disponibles y su utilidad. | Ambos nombres activan la misma ayuda dinámica del propietario en el canal de origen, incluso durante un análisis. Las regresiones cubren el destino, la autorización y los fallos de envío. |
| 2 · `!act` | Fase 6.1 con CI comunicada. Rediseño y alternativa sin Ollama validados localmente. | Seleccionar y presentar datos del fondo y ETF con identidad, procedencia y corte coherentes. | Las regresiones conservan sesión, reserva, identidad, base exacta y coherencia Ollama–Discord. El rediseño adelanta rentabilidades visibles en ventanas comparables, presentación de contribución y claves atribuibles. Siguen pendientes el contraste periódico con Fidelity y Euronext y la evaluación cuantitativa, de atribución y de perspectivas. |
| 3 · `!intact` | Implementado. Mejora pendiente. | Revisar selección, fundamentales, valoración, volatilidad, riesgo, sector y noticias del activo. | Casos reproducibles justifican la selección combinando señales financieras, identifican las fuentes y sus fechas, y explican los datos ausentes. La valoración del momento de entrada se justifica cuando hay evidencia suficiente. Se comprueba el resultado sin candidato, la estabilidad del primer radar válido durante el día en `Europe/Madrid`, el cambio de día y el rechazo de informes inválidos, con almacenamiento temporal. |
| 4 · Optimización general | Presentación y tolerancia a fallos de `!act` adelantadas. | Mejorar fuentes, calidad de Qwen3, presentación y tiempos, y cerrar la validación de estabilidad. | Completar las comprobaciones indicadas debajo, incluida una medición de Ollama real y una evaluación de calidad predictiva, antes de ampliar los comandos. |
| 5 · `!analizar` | Futuro. | Analizar una empresa u otro activo a partir de un ticker o identificador válido. | Resuelve instrumento, mercado y divisa, distingue identificadores ambiguos y explica entradas desconocidas. El informe cita fuentes y fechas para precios, históricos, fundamentales y riesgos cuando estén disponibles. |
| 6 · `!comparar` | Futuro. | Comparar activos con métricas y periodos equivalentes. | La comparación identifica los activos y normaliza moneda, periodo y unidades cuando procede. Los casos con historiales insuficientes o métricas incompatibles explican la limitación y mantienen visibles las fuentes. |

### Comprobaciones de la prioridad 4

1. **Fuentes.** Contrastar muestras con el emisor, la bolsa o el organismo correspondiente. Verificar que un dato retrasado, un retraso desconocido, un cierre y una fuente fallida se comunican correctamente. Reproducir fallos parciales de composición y calendarios con datos de prueba.
2. **IA, presentación y rendimiento.** Fijar antes de medir la referencia, la métrica que se quiere mejorar y los resultados esperados para casos de evidencia suficiente e insuficiente. Comparar latencia, tokens y calidad con las mismas entradas y condiciones. Aceptar un ajuste de inferencia si mejora la métrica elegida y conserva las referencias válidas, las conclusiones justificadas y las abstenciones esperadas. Comprobar que los mensajes muestran primero el dato principal, identifican fuentes y avisos y respetan los límites de Discord.
3. **Estabilidad.** Ejecutar `python check_project.py` con el aislamiento previsto en `AGENTS.md`. Añadir cobertura específica de despacho, permisos, concurrencia y fallos según los hallazgos. Registrar qué pruebas automatizadas y comprobaciones de integración se ejecutaron y su resultado. Las pruebas del bot que requieran Discord u Ollama deben realizarse en un entorno autorizado.

Las prioridades 5 y 6 quedan detrás de las mejoras y de su validación, salvo decisión expresa de Iker. Actualiza el estado de cada prioridad al completar sus criterios o cuando Iker cambie el orden.

## Investigación futura · `!cartera`

Pendiente de aprobación de Iker. Evaluar el registro manual, la importación de extractos y la actualización de cotizaciones para seguimiento de inversiones. La investigación de Trade Republic se limita a mecanismos compatibles con sus condiciones y debidamente autorizados. Para decidir si se desarrolla, documentar fuentes autorizadas, datos mínimos, límites y riesgos de privacidad. El proyecto excluye la ejecución de órdenes, el almacenamiento de credenciales bancarias y la automatización no autorizada de inicios de sesión privados.
