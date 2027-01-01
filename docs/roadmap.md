# Hoja de ruta

## V0.5 · Publicada el 01/01/2027

Cada paso terminó validado y con su propio commit. La situación detallada de cada área está en [estado.md](estado.md).

| Paso | Estado | Objetivo | Se considera terminado cuando |
| --- | --- | --- | --- |
| 1. Contexto de la IA | Hecho (30/12/2026) | Que Qwen reciba completas las reglas y las evidencias importantes | `!act` e `!intact` reales sin recorte en Ollama |
| 2. Base limpia | Hecho (30/12/2026) | Sin restos de Codex, código muerto ni documentos contradictorios | Un solo comando de pruebas y un documento por función |
| 3. Conclusiones de la IA | Hecho (30/12/2026) | Análisis útil, coherente y respaldado por su fuente | Los casos fijos de `tools/evaluar_ia.py` salen correctos y el informe real no queda vacío |
| 4. Fuente del NAV | Hecho (01/01/2027): EODHD en lugar de FT Markets | Sustituir FT Markets por una fuente que permita el uso | NAV real desde la fuente nueva, con ISIN y divisa comprobados |
| 5. Datos de mercado y radar | Hecho (01/01/2027) | Sesiones ausentes de IWDA | Casos corregidos, con pruebas y ejecución real |
| 6. Predicciones | Hecho (01/01/2027): se estima cuánto se mueve la bolsa, no hacia dónde | Comparar con «siempre sube» y replantear el horizonte mensual | Evaluación fuera de muestra reproducible |
| 7. Rediseño de Discord | Hecho en ordenador (01/01/2027). Falta que Iker lo vea en el móvil y el cambio a OPEN del lunes 04/01 | Informes claros, fáciles y profesionales, pensados para móvil | Diseño aprobado por Iker y comprobado en Discord |
| 8. Pruebas finales y publicación | Hecho (01/01/2027) | Discord, proveedores, integración continua, seguridad y rendimiento | Todo validado y fusión en `main` autorizada por Iker |

## Pendiente de Iker

- **Yahoo Finance prohíbe la consulta automática** y de él dependen la bolsa mundial, las empresas y el radar. Las opciones están en [decisiones.md](decisiones.md#condiciones-de-uso-de-las-fuentes).
- Ver los informes en el móvil.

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
