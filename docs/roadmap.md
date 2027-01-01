# Hoja de ruta

## Plan de cierre de V0.5

Cada paso termina validado y con su propio commit en `v0.5-dev`. V0.5 se publica en `main` al completar el paso 8. La situación detallada de cada área está en [estado.md](estado.md).

| Paso | Estado | Objetivo | Se considera terminado cuando |
| --- | --- | --- | --- |
| 1. Contexto de la IA | Hecho (30/12/2026) | Que Qwen reciba completas las reglas y las evidencias importantes | `!act` e `!intact` reales sin recorte en Ollama |
| 2. Base limpia | Hecho (30/12/2026) | Sin restos de Codex, código muerto ni documentos contradictorios | Un solo comando de pruebas y un documento por función |
| 3. Conclusiones de la IA | Hecho (30/12/2026) | Análisis útil, coherente y respaldado por su fuente | Los casos fijos de `tools/evaluar_ia.py` salen correctos y el informe real no queda vacío |
| 4. Fuente del NAV | Hecho (01/01/2027): EODHD en lugar de FT Markets | Sustituir FT Markets por una fuente que permita el uso | NAV real desde la fuente nueva, con ISIN y divisa comprobados |
| 5. Datos de mercado y radar | **Siguiente.** Rentabilidad anual en USD hecha (31/12/2026) | Sesiones ausentes de IWDA | Casos corregidos, con pruebas y ejecución real |
| 6. Predicciones | Pendiente | Comparar con «siempre sube» y replantear el horizonte mensual | Criterio decidido por Iker y evaluación fuera de muestra reproducible |
| 7. Rediseño de Discord | `!act` aprobado en ordenador e `!intact` probado. Falta que Iker confirme OPEN o CLOSED en vivo, la aplicación de encendido y el móvil | Informes claros, fáciles y profesionales, pensados para móvil | Diseño aprobado por Iker y comprobado en Discord |
| 8. Pruebas finales y publicación | Pendiente | Discord, proveedores, integración continua, seguridad y rendimiento. Los calendarios y la composición de iShares aún no usan `descarga_segura.py`. Revisar las condiciones de uso del resto de fuentes, empezando por Yahoo. Poner al día el README. Las pruebas de la previsión piden un calendario desde 2010 que la librería dejará de ofrecer en 2030 | Todo validado y fusión en `main` autorizada por Iker |

## Después de V0.5

Ideas sin compromiso; cada una necesita la aprobación de Iker antes de empezar.

- `!analizar`: informe de una empresa o activo a partir de su identificador.
- `!comparar`: comparación de activos con la misma moneda y periodo.
- `!cartera`: seguimiento del capital invertido. Exige decidir antes qué datos se guardan y cómo se protegen. Sin órdenes ni credenciales bancarias.
- Radar con más clases de activos.
- Informes semanales y mensuales, e históricos comparados.
- Relación entre acontecimientos, sectores y mercados.
- Modelos predictivos más avanzados, siempre evaluados fuera de muestra.
- **Aplicación de encendido con diseño propio** de Iker y una vista gráfica, en directo, de lo que hace el bot: cada proveedor, cálculo y petición a la IA. Hoy no hay agentes ni orquestador dentro del bot; antes hay que decidir qué se quiere representar.
- Alertas personalizadas, Telegram y panel web.
