# Estado real de WorldMarket AI

Única fuente sobre qué funciona y con qué garantías. Actualizado el **01/01/2027**, versión V0.6. Lo pendiente se planifica en la [hoja de ruta](roadmap.md).

- **Simulado:** pasa las pruebas automáticas con datos ficticios o servidores locales.
- **Real:** ejecutado con el proveedor o el modelo verdadero mediante `tools/validar_real.py`.
- **Discord:** visto en Discord con la versión actual.

| Área | Simulado | Real | Discord | Situación |
| --- | :-: | :-: | :-: | --- |
| Comandos y permisos | Sí | — | Sí | `!act`, `!intact` y `!ayuda` usados en el servidor de Iker |
| Valor del fondo | Sí | Sí | Sí | 14,6927 € a 31/12/2026 desde EODHD, con ISIN, clase y divisa comprobados. Si faltan más de dos días laborables, se avisa. La hora de valoración no se publica |
| Bolsa mundial | Sí | Sí | Sí | Valor oficial de IWDA desde 2009, 4.360 de 4.362 sesiones de Londres, en euros con el cambio del BCE. Semana, mes y año. Se publica al día siguiente |
| Empresas que mueven la bolsa | Sí | Sí | Sí | 11 de 11 empresas, un 27 % del ETF. Cada precio se contrasta entre EODHD e iShares |
| Noticias | Sí | Sí | Sí | Elige hasta tres, importantes y de temas distintos. Responden 19 de 19 fuentes y todas aportan noticias |
| Calendario económico | Sí | Sí | Sí | El calendario de BLS devuelve 403 y se usa su página oficial. El informe dice qué organismo no responde |
| Análisis de la IA en `!act` | Sí | Sí | Sí | Cada texto se comprueba contra su fuente. Supera los 9 casos fijos en unos 10 segundos por análisis, o varias veces más si otros programas ocupan la memoria gráfica. Es un modelo pequeño: aún puede escribir una explicación floja o dejar un titular en inglés |
| Movimiento normal de la bolsa | Sí | Sí | Sí | Rango a una semana, en dólares, que reúne 8 de cada 10 resultados pasados, comprobado fuera de muestra. El de un mes no se publica: su mejora no es segura. No predice la dirección |
| Radar `!intact` | Sí | Sí | Sí | 11 de 11 empresas, en euros, con las cuentas oficiales de la SEC. La IA redacta sobre puntos decididos por Python y supera sus 4 casos fijos en unos 3 segundos. Una entrada favorable nunca se publica: falta comparar el precio con el de empresas parecidas. JPMorgan y Berkshire no se pueden evaluar: no declaran todas las cifras |
| Persistencia | Sí | Sí | Sí | Última respuesta de cada proveedor, informes y radar del día |
| Presentación de `!act` | Sí | Sí | Sí | Aprobada por Iker, en ordenador y en el móvil |
| Presentación de `!intact` | Sí | Sí | Sí | Tres tarjetas con el estilo de `!act`: activo, lectura de la IA y empresa en cifras. Vista en ordenador y en el móvil |
| Bolsas OPEN o CLOSED | Sí | Sí | Parcial | Visto CLOSED en los informes y en el perfil; falta ver el cambio a OPEN el lunes 04/01/2027. Horario oficial de Nueva York y Ámsterdam, con festivos y cierres anticipados. No detecta suspensiones extraordinarias. Actualiza mensajes y perfil con hasta 15 segundos de retraso |
| Claude Actions | Sí | Parcial | — | El orquestador reparte cada mensaje y se ve qué herramientas asigna, cuáles quedan en reserva y cuánto se ajusta Claude. Visto en la ventana real con una conversación inventada |
| Orquestador | Sí | Parcial | — | Reglas de palabras: unos 150 tokens y 0,2 segundos por mensaje. Claude recibió su primer encargo con un mensaje real de Iker el 01/01/2027; falta verlo dibujado en la aplicación. Puede equivocarse de tarea: es una orientación, no un límite |
| Aplicación de escritorio | Sí | Parcial | — | Inicio, Claude Actions y registro. Auditada y con el diseño aprobado por Iker el 01/01/2027. Iker ha comprobado que se mueve y se pone a pantalla completa; maximizar, `F11` y las protecciones se han probado en la ventana real sin ratón. Sin confirmar: estirarla por los bordes con el ratón |
| Fondo y bolsas en Inicio | Sí | Sí | — | Último valor que guardó el bot, con fecha, fuente y aviso si es antiguo o puede haber otro. Visto por Iker en su aplicación, con sus datos. No gasta consultas: solo se renueva al usar `!act` |

**Pruebas automáticas:** todas superadas en Windows con Python 3.13 el 01/01/2027. La integración continua las repite en cada push y todas las de V0.5 han terminado bien.
