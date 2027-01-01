# Hoja de ruta

## V0.6 · Publicada el 01/01/2027

Objetivo: el diseño de la aplicación. El bot no cambia.

| Paso | Estado |
| --- | --- |
| 1. Aplicación nueva con pestañas, fondo de mercado, Claude Actions y registro | Hecho (01/01/2027) |
| 2. Ventana completa (mover, estirar, maximizar, `F11`), revisión de errores y protección | Hecho (01/01/2027) |
| 3. Valor del fondo y estado de las bolsas en Inicio | Hecho (01/01/2027) |
| 4. Orquestador real en Claude Actions y Registro claro | Hecho (01/01/2027) |
| 5. Ajustes del diseño hasta que Iker lo apruebe | Hecho: aprobado el 01/01/2027 |
| 6. Revisión final y publicación en `main` | Hecho: autorizada por Iker el 01/01/2027 |

## V0.5 · Publicada el 01/01/2027

Cada paso terminó validado y con su propio commit. La situación detallada de cada área está en [estado.md](estado.md).

| Paso | Estado | Objetivo | Se considera terminado cuando |
| --- | --- | --- | --- |
| 1. Contexto de la IA | Hecho (30/12/2026) | Que Qwen reciba completas las reglas y las evidencias importantes | `!act` e `!intact` reales sin recorte en Ollama |
| 2. Base limpia | Hecho (30/12/2026) | Sin restos de Codex, código muerto ni documentos contradictorios | Un solo comando de pruebas y un documento por función |
| 3. Conclusiones de la IA | Hecho (30/12/2026) | Análisis útil, coherente y respaldado por su fuente | Los casos fijos de `tools/evaluar_ia.py` salen correctos y el informe real no queda vacío |
| 4. Fuente del NAV | Hecho (01/01/2027): EODHD en lugar de FT Markets | Sustituir FT Markets por una fuente que permita el uso | NAV real desde la fuente nueva, con ISIN y divisa comprobados |
| 5. Datos de mercado y radar | Hecho (01/01/2027): iShares, BCE, EODHD y SEC en lugar de Yahoo | Datos completos y de fuentes que permitan el uso | Casos corregidos, con pruebas y ejecución real |
| 6. Predicciones | Hecho (01/01/2027): se estima cuánto se mueve la bolsa, no hacia dónde | Comparar con «siempre sube» y replantear el horizonte mensual | Evaluación fuera de muestra reproducible |
| 7. Rediseño de Discord | Hecho (01/01/2027), en ordenador y móvil. Falta ver el cambio a OPEN del lunes 04/01 | Informes claros, fáciles y profesionales, pensados para móvil | Diseño aprobado por Iker y comprobado en Discord |
| 8. Pruebas finales y publicación | Hecho (01/01/2027) | Discord, proveedores, integración continua, seguridad y rendimiento | Todo validado y fusión en `main` autorizada por Iker |

## Pendiente de Iker

- Ver el cambio de CLOSED a OPEN el lunes 04/01/2027.

## Después de V0.6

Ideas sin compromiso; cada una necesita la aprobación de Iker antes de empezar.

- `!analizar`: informe de una empresa o activo a partir de su identificador.
- `!comparar`: comparación de activos con la misma moneda y periodo.
- `!cartera`: seguimiento del capital invertido. Exige decidir antes qué datos se guardan y cómo se protegen. Sin órdenes ni credenciales bancarias.
- Radar con más empresas o clases de activos. Con la clave gratuita de EODHD apenas caben más de 11 empresas.
- Informes semanales y mensuales, e históricos comparados.
- Relación entre acontecimientos, sectores y mercados.
- Modelos predictivos más avanzados, siempre evaluados fuera de muestra.
- Otra vista de flujo para los pasos del bot: proveedores, cálculos y peticiones a la IA.
- Alertas personalizadas, Telegram y panel web.
