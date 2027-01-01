# Estado real de WorldMarketAI

Única fuente sobre qué funciona y con qué garantías. Actualizado el **01/01/2027**, versión V0.5. Lo pendiente se planifica en la [hoja de ruta](roadmap.md).

- **Simulado:** pasa las pruebas automáticas con datos ficticios o servidores locales.
- **Real:** ejecutado con el proveedor o el modelo verdadero mediante `tools/validar_real.py`.
- **Discord:** visto en Discord con la versión actual.

| Área | Simulado | Real | Discord | Situación |
| --- | :-: | :-: | :-: | --- |
| Comandos y permisos | Sí | — | Sí | `!act`, `!intact` y `!ayuda` usados en el servidor de Iker |
| NAV de Fidelity | Sí | Sí | Sí | 14,7388 € a 30/12/2026 desde la API de EODHD, con ISIN, clase y divisa comprobados y 31 valores desde el 17/11, sin huecos. Si faltan más de dos días laborables, se avisa. Las variaciones solo comparan precios del mismo proveedor. La hora de valoración no se publica |
| IWDA | Sí | Sí | Sí | Rentabilidad a una semana, un mes y un año. Yahoo no da tres sesiones (31/12/2010, 06/03/2026 y 18/12/2026), que ya no impiden calcularla. Tampoco aporta el ISIN: se comprueban símbolo, divisa y mercado |
| Composición y empresas | Sí | Sí | Sí | 1.212 posiciones; se cotizan 12 empresas, un 27,6 % del ETF |
| Noticias | Sí | Parcial | Sí | Elige hasta tres, importantes y de temas distintos. Responden 19 de 25 fuentes. Fallan las tres de BLS y la RBA (403), y Damodaran y Attitude Small Caps (más de 1 MB) |
| Calendario económico | Sí | Sí | Sí | El calendario de BLS devuelve 403 y se usa su página oficial. El informe dice qué organismo no responde |
| Análisis de la IA en `!act` | Sí | Sí | Sí | Cada texto se comprueba contra su fuente. Supera los 9 casos fijos en unos 10 segundos por análisis, o varias veces más si otros programas ocupan la memoria gráfica. Es un modelo pequeño: aún puede escribir una explicación floja o poco precisa |
| Movimiento normal de la bolsa | Sí | Sí | Sí | Rango a una semana que reúne 8 de cada 10 resultados pasados, comprobado fuera de muestra. El de un mes no se publica: su mejora no es segura. No predice la dirección |
| Radar `!intact` | Sí | Sí | Sí | Analiza 13 de 13 activos, en euros y con los mismos plazos que `!act`. La IA redacta sobre puntos decididos por Python y supera sus 4 casos fijos en unos 3 segundos. Una entrada favorable nunca se publica: falta comparar el precio con el de empresas parecidas. JPMorgan no se puede evaluar: Yahoo no publica su flujo de caja |
| Persistencia | Sí | Sí | — | Probada con bases de datos temporales, no con la de Iker |
| Presentación de `!act` | Sí | Sí | Escritorio | Aprobada por Iker en ordenador el 31/12/2026. Falta verla en el móvil |
| Presentación de `!intact` | Sí | Sí | Sí | Tres tarjetas con el estilo de `!act`: activo, lectura de la IA y empresa en cifras. Falta verla en el móvil |
| Bolsas OPEN o CLOSED | Sí | Sí | Parcial | Visto CLOSED en los informes y en el perfil; falta ver el cambio a OPEN el lunes 04/01/2027. Horario oficial de Nueva York y Ámsterdam, con festivos y cierres anticipados. No detecta suspensiones extraordinarias. Actualiza mensajes y perfil con hasta 15 segundos de retraso |
| Claude en directo | Sí | Sí | — | Vista animada de las acciones, los agentes y los pasos de Claude Code. Falta que Iker elija el diseño |
| Aplicación de encendido | Sí | Sí | Sí | Enciende, conecta con la cuenta de Iker y apaga |

**Pruebas automáticas:** todas superadas en Windows con Python 3.13 el 01/01/2027. La integración continua las repite en cada push y todas las de V0.5 han terminado bien.
