# Hoja de ruta

## Plan de cierre de V0.5

Cada paso termina validado y con su propio commit en `v0.5-dev`. V0.5 se publica en `main` al completar el paso 8. La situación detallada de cada área está en [estado.md](estado.md).

| Paso | Estado | Objetivo | Se considera terminado cuando |
| --- | --- | --- | --- |
| 1. Contexto de la IA | Hecho (30/12/2026) | Que Qwen reciba completas las reglas y las evidencias importantes | `!act` e `!intact` reales sin recorte en Ollama |
| 2. Base limpia | Hecho (30/12/2026) | Sin restos de Codex, código muerto ni documentos contradictorios | Un solo comando de pruebas y un documento por función |
| 3. Conclusiones de la IA | Hecho (30/12/2026) | Análisis útil, coherente y respaldado por su fuente | Los casos fijos de `tools/evaluar_ia.py` salen correctos y el informe real no queda vacío |
| 4. Fuente del NAV | **Siguiente.** Necesita una decisión de Iker | Revisar las condiciones de FT Markets y proteger la descarga como los RSS | Decisión documentada y límites de red aplicados |
| 5. Datos de mercado y radar | Rentabilidad anual en USD hecha (31/12/2026) | Sesiones ausentes de IWDA | Casos corregidos, con pruebas y ejecución real |
| 6. Predicciones | Pendiente | Comparar con «siempre sube» y replantear el horizonte mensual | Criterio decidido por Iker y evaluación fuera de muestra reproducible |
| 7. Rediseño de Discord | `!act` aprobado en ordenador; `!intact`, OPEN o CLOSED en vivo y la aplicación de encendido, hechos y pendientes de que Iker los pruebe | Informes claros, fáciles y profesionales, pensados para móvil | Diseño aprobado por Iker y comprobado en Discord |
| 8. Pruebas finales y publicación | Pendiente | Discord, proveedores, integración continua, seguridad y rendimiento. Las pruebas de la previsión piden un calendario desde 2010 que la librería dejará de ofrecer en 2030 | Todo validado y fusión en `main` autorizada por Iker |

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
