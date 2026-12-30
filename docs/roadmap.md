# Hoja de ruta

## Plan de cierre de V0.5

Cada paso termina validado y con su propio commit en `v0.5-dev`. V0.5 se publica en `main` al completar el paso 8. La situación detallada de cada área está en [estado.md](estado.md).

| Paso | Estado | Objetivo | Se considera terminado cuando |
| --- | --- | --- | --- |
| 1. Contexto de la IA | Hecho (30/12/2026) | Que Qwen reciba completas las reglas y las evidencias importantes | `!act` e `!intact` reales sin recorte en Ollama |
| 2. Base limpia | Hecho (30/12/2026) | Sin restos de Codex, código muerto ni documentos contradictorios | Un solo comando de pruebas y un documento por función |
| 3. Conclusiones de la IA | **Siguiente** | Análisis útil, coherente y respaldado por la fuente que cita | Con un conjunto fijo de casos reales no hay afirmaciones sin respaldo ni contradicciones, y el análisis no queda vacío si hay evidencia |
| 4. Fuente del NAV | Necesita una decisión de Iker | Revisar las condiciones de FT Markets y proteger la descarga como los RSS | Decisión documentada y límites de red aplicados |
| 5. Datos de mercado y radar | Pendiente | Rentabilidad anual de las acciones en USD, sesiones ausentes de IWDA y noticias visibles aunque falle la IA | Casos corregidos, con pruebas y ejecución real |
| 6. Predicciones | Pendiente | Comparar con «siempre sube» y replantear el horizonte mensual | Criterio decidido por Iker y evaluación fuera de muestra reproducible |
| 7. Rediseño de Discord | Pendiente | Presentación nueva de `!act` e `!intact`, pensada para móvil, con variación diaria, IWDA y próximos acontecimientos | Diseño aprobado por Iker y comprobado en Discord |
| 8. Pruebas finales y publicación | Pendiente | Discord, proveedores, integración continua, seguridad y rendimiento | Todo validado y fusión en `main` autorizada por Iker |

## Después de V0.5

Ideas sin compromiso; cada una necesita la aprobación de Iker antes de empezar.

- `!analizar`: informe de una empresa o activo a partir de su identificador.
- `!comparar`: comparación de activos con la misma moneda y periodo.
- `!cartera`: seguimiento del capital invertido. Exige decidir antes qué datos se guardan y cómo se protegen. Sin órdenes ni credenciales bancarias.
- Radar con más clases de activos.
- Informes semanales y mensuales, e históricos comparados.
- Relación entre acontecimientos, sectores y mercados.
- Modelos predictivos más avanzados, siempre evaluados fuera de muestra.
- Alertas personalizadas, Telegram y panel web.
