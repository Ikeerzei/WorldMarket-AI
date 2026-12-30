# Estado real de WorldMarketAI

Única fuente sobre qué funciona y con qué garantías. Actualizado el **30/12/2026**, rama `v0.5-dev`. Lo pendiente se planifica en la [hoja de ruta](roadmap.md).

- **Simulado:** pasa las pruebas automáticas con datos ficticios o servidores locales.
- **Real:** ejecutado con el proveedor o el modelo verdadero mediante `tools/validar_real.py`.
- **Discord:** visto en Discord con la versión actual.

| Área | Simulado | Real | Discord | Situación |
| --- | :-: | :-: | :-: | --- |
| Comandos y permisos | Sí | — | No | Iker comprobó versiones anteriores; falta repetirlo con la actual |
| NAV de Fidelity | Sí | Sí | No | 14,77 € a 29/12/2026, con ISIN y clase comprobados. Faltan revisar las condiciones de uso de FT Markets y la hora de valoración |
| IWDA | Sí | Parcial | No | Yahoo no aporta el ISIN y le faltan sesiones: 31/12/2010, 06/03/2026 y 18/12/2026. Por eso no hay rentabilidad mensual ni anual comparable |
| Composición y empresas | Sí | Sí | No | 1.212 posiciones; se cotizan 12 empresas, un 27,6 % del ETF |
| Noticias | Sí | Parcial | No | Responden 19 de 25 fuentes. Fallan las tres de BLS y la RBA (403), y Damodaran y Attitude Small Caps (más de 1 MB) |
| Calendario económico | Sí | Sí | No | El calendario de BLS devuelve 403 y se usa su página oficial |
| Lo que recibe la IA | Sí | Sí | No | Cabe completo: unos 5.300 tokens en `!act` y 5.450 en `!intact` |
| Lo que concluye la IA | Parcial | **No fiable** | No | Escribe cifras que el validador rechaza, así que el análisis suele quedar vacío. No se comprueba que la fuente citada respalde la frase |
| Previsión cuantitativa | Sí | Se abstiene | No | Falta la identidad completa de IWDA. El horizonte mensual reúne 66 de las 100 evaluaciones exigidas |
| Radar `!intact` | Sí | Parcial | No | Analiza 13 de 13 activos, pero la rentabilidad anual de las acciones en USD sale siempre vacía y nunca llega a valorar una entrada como favorable |
| Persistencia | Sí | Sí | — | Probada con bases de datos temporales, no con la de Iker |
| Presentación | Sí | Sí | No | `!act` no muestra la variación diaria, IWDA ni los próximos acontecimientos. Sin IA, tampoco noticias |

**Pruebas automáticas:** 145, todas superadas en Windows con Python 3.13. La integración continua las repite en cada push; su último resultado no se ha consultado.
