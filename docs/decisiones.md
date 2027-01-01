# Decisiones de WorldMarketAI y sus motivos

Qué se decidió, por qué y qué se descartó. Las normas de trabajo están en [AGENTS.md](../AGENTS.md) y el estado actual en [estado.md](estado.md).

## Producto

- **Proyecto personal de Iker**, privado e informativo. No ejecuta operaciones ni guarda credenciales bancarias.
- **IA local.** Qwen3 8B con Ollama evita costes por uso y mantiene los datos en casa. A cambio, el modelo es pequeño: Python calcula, valida y decide qué se muestra.
- **Primero fiabilidad, después aspecto.** Si falta un dato, se dice. Fidelity es el activo central y no se sustituye por otro más fácil de consultar.

## Instrumentos

| Instrumento | Identificación | Uso |
| --- | --- | --- |
| Fidelity MSCI World Index Fund P EUR Acc | ISIN `IE00BYX5NX33`, acumulación, EUR | Fondo que se sigue. Tiene un valor liquidativo (NAV) por día, no una cotización continua |
| iShares Core MSCI World UCITS ETF | `IWDA.AS`, ISIN `IE00B4L5Y983`, Euronext Ámsterdam, EUR | Referencia de mercado, histórico y composición |
| Índice MSCI World | — | Referencia común de ambos. No se consulta: MSCI limita su uso y redistribución |

La [ficha de Fidelity](https://www.fidelityinternational.com/FILPS/Documents/en/current/pro.en.xx.IE00BYX5NX33.pdf) y la [de iShares](https://www.ishares.com/uk/individual/en/products/251882/ISHARES-MSCI-WORLD-UCITS-ETF) confirman ambas identidades.

## NAV de Fidelity

El bot usa la API oficial de [EODHD](https://eodhd.com/financial-summary/IE00BYX5NX33.EUFUND) con una clave gratuita de Iker. El histórico solo trae fechas y precios, así que antes se comprueban el ISIN, la clase y la divisa en su buscador. Son dos consultas de las 20 diarias del plan gratuito. Mientras el bot está encendido, los informes del mismo día las reutilizan durante seis horas: el fondo publica un valor al día, pero no se sabe a qué hora.

Sus [condiciones](https://eodhd.com/financial-apis/terms-conditions) permiten guardar y analizar los datos para uso personal, sin mostrarlos a otras personas: el canal de Discord debe ser privado. La clave viaja en la dirección de la consulta porque la API no admite otra forma; por eso ningún error ni registro incluye esa dirección.

**FT Markets se retiró el 01/01/2027.** Su [política de copyright](https://help.ft.com/article/copyright) (26/11/2026, apartado 2) prohíbe consultar sus páginas con programas y guardar sus datos de forma automática. Antes se retiró Yahoo, que no aporta el ISIN del fondo.

Reglas actuales:

- Se rechaza un NAV con más de siete días naturales, margen que cubre fines de semana y festivos.
- Un cambio diario del 20 % o más se bloquea y no se guarda. Es una alerta, no una prueba de error.
- Si el proveedor falla, se muestra el último NAV guardado como antiguo y sin variaciones.

| Alternativa | Por qué no se usa |
| --- | --- |
| Fidelity | Sin API pública de NAV diario. Sus webs de Luxemburgo, Alemania y España rechazan las consultas automáticas (403, 01/01/2027) |
| Yahoo Finance (`0P0001CLDK.F`) | No permite comprobar el ISIN |
| [Twelve Data](https://twelvedata.com/pricing) | El NAV exige un plan de pago (desde 99 USD al mes) y licencia para mostrarlo |
| [Eulerpool](https://eulerpool.com/financial-data-api/pricing) | El plan gratuito es solo para pruebas y Fidelity no figura entre sus gestoras |
| Borsa Italiana, Teleborsa, Banco Best, UNIQA/FactSet | Sin API ni permiso de uso automático verificados. Sirven para contrastar a mano |

## IWDA y calendario

- Los precios vienen de Yahoo mediante `yfinance`. El histórico se pide ajustado y excluye el día en curso.
- Las sesiones se comprueban con `exchange_calendars` (XAMS). Una rentabilidad compara el primer y el último cierre de su periodo: que Yahoo no dé una sesión intermedia no la altera. Si falta la inicial se usa la anterior, y la fecha mostrada lo refleja; si faltan dos seguidas, no se publica. Para la volatilidad no se cuenta el salto de un hueco. Ningún precio ausente se rellena. El radar usa los mismos plazos, en sesiones de Ámsterdam, y admite empezar hasta tres sesiones antes porque Nueva York y las divisas tienen otros festivos.
- `!act` admite hasta cuatro días de retraso del proveedor y lo avisa. Más allá, el dato no se muestra ni se da a la IA como «la última semana».
- **OPEN o CLOSED** se calcula con el horario oficial de Nueva York (la mayor parte del índice) y Ámsterdam (donde cotiza IWDA). Se nombran por su ciudad: otras bolsas europeas tienen festivos distintos, como Fráncfort el 31 de diciembre. El fondo Fidelity no abre ni cierra: tiene un valor al día. Cada línea dice hasta cuándo vale, para que un mensaje siga siendo cierto aunque el bot esté apagado y no pueda actualizarlo.
- El 31/12/2015 fue festivo según [Euronext](https://www.euronext.com/en/trading/trading-hours-holidays), aunque la librería lo marca como sesión; está corregido en `calendar_data.py`.

## Noticias

- **Selección por reglas**, no por la IA: tema, relevancia, fecha, tipo de fuente y duplicados.
- **Agrupación prudente:** misma categoría, títulos parecidos y menos de 48 horas. Solo compara el lote consultado y no demuestra que las fuentes sean independientes.
- **Reacción del mercado:** se describe como coincidencia temporal, nunca como causa.
- Los límites de red (HTTPS, 1 MB, 100 entradas, tiempo, redirecciones y direcciones públicas) protegen al equipo y no se relajan para recuperar una fuente. Las demás descargas propias, como los calendarios o la composición de iShares (hasta 15 MB), usan la misma protección. Yahoo queda fuera porque la descarga la hace `yfinance`.

| Fuentes | Consideración |
| --- | --- |
| Reserva Federal, BCE, BLS, Bancos de Inglaterra, Japón y Canadá, RBA, BIS | Primarias dentro de su ámbito. Acreditan que se publicó algo, no todo lo que afirma |
| CNBC, Investing.com, The Guardian | Secundarias. Uso personal; condiciones de redistribución sin verificar |
| Damodaran, A Wealth of Common Sense, Icaria Capital, Attitude Small Caps | Opinión y análisis, no confirmación de hechos |
| Financial Times (RSS) | Retirada: requiere licencia |
| Associated Press, SEC EDGAR, API de BLS | Estudiadas y no integradas |

## Condiciones de uso de las fuentes

Revisadas el 01/01/2027, pensando en un bot privado, de un solo usuario y sin ánimo de lucro.

| Fuente | Qué se ha leído |
| --- | --- |
| EODHD | Permite guardar y analizar los datos para uso personal. No permite mostrarlos a otras personas |
| FT Markets | Prohíbe la consulta automática. Retirada |
| **Yahoo Finance** | **Prohíbe la consulta automática sin permiso previo, también para uso personal** ([apartado 2.4](https://legal.yahoo.com/ie/en/yahoo/terms/otos/index.html)). El bot la usa mediante `yfinance` para IWDA, las empresas y el radar |
| CNBC, The Guardian, Investing.com | Se leen por sus canales RSS, pensados para lectores automáticos. Sus condiciones completas no se han podido leer |
| iShares / BlackRock | No se han podido leer |
| Bancos centrales, BLS, BEA, BIS | Organismos públicos; sin revisar en detalle |

**Pendiente de Iker: qué hacer con Yahoo.** Sin él no hay bolsa mundial, empresas ni `!intact`. Las opciones son mantenerlo sabiendo que incumple sus condiciones, pagar una fuente que lo permita (EODHD cuesta desde 19,99 € al mes solo con precios y los fundamentales van aparte) o reducir el bot al fondo y las noticias.

## Inteligencia artificial

- **Tres peticiones cortas en `!act`** en lugar de una larga: clasificar las noticias, redactar solo lo que se muestra y verificar cada frase. Antes una sola petición generaba apartados que nadie veía, tardaba unos 40 segundos y el modelo confundía las fuentes.
- **Python elige la noticia de cada texto.** El modelo no puede atribuir una frase a otra noticia, como hizo con una supuesta «salida a bolsa de Nvidia».
- **Sin cifras que copiar.** El modelo lee «sube de forma clara», no un porcentaje. Las cifras visibles las pone siempre Python.
- **Contexto económico propio.** Cada tema lleva una frase escrita por nosotros (`MECANISMOS`). Guía al modelo y sustituye su explicación si se rechaza.
- **Doble comprobación.** Primero reglas de Python: cifras y su periodo, nombres, sentido de los tipos de interés, desmentidos, causas, consejos y papel favorable o adverso. Después, el propio modelo compara cada frase con su fuente. Reduce los errores; no garantiza que no quede ninguno.
- **Sin previsión de dirección.** `!act` muestra qué ayuda y qué riesgo vigilar, no si la bolsa subirá: el modelo no ha demostrado saberlo. Si escribe que la bolsa «podría seguir subiendo», esa frase se quita.
- **Contexto de 8192 tokens y `truncate: false`.** Cabe entero en la GPU de 8 GB. Si algo no cupiera, la petición falla y se ve; antes Ollama recortaba en silencio.

- **`!intact` parte de puntos decididos por Python.** Antes el modelo recibía las cifras de la empresa, rellenaba nueve apartados y casi siempre respondía «evidencia insuficiente». Ahora Python pone en palabras lo que hay a favor y en contra, el modelo lo redacta en tres frases. Si se rechaza la de «a favor» o la del riesgo, se muestra el punto original; sin un motivo fiable, no se publica la valoración. Se retiraron el horizonte y la confianza: eran opiniones del modelo sin respaldo.
- **Los límites de esos puntos** (por ejemplo, un PER de 25 o más es «alto») son orientativos y están en `analysis/radar_insights.py`. No son reglas de compra ni de venta.

- **Una empresa sin cifras suficientes se descarta y se nombra**, sin invalidar el radar. Yahoo no publica el flujo de caja de los bancos: antes, si JPMorgan pasaba el primer filtro, `!intact` fallaba todo el día. Un fallo de consulta sí lo invalida, porque se arregla repitiendo.
- **Una noticia es de la empresa solo si la nombra en el titular**, con reglas para no confundir Visa con los visados o Amazon con la selva.

## Aplicación de encendido

- **Tkinter**, incluido en Python: sin dependencias nuevas ni instalador. Un icono junto al reloj exigiría una librería externa.
- **La ventana y el bot son procesos distintos**, así que cerrar la ventana no apaga el bot. Se comunican con archivos en `data/`: un bloqueo que impide tener dos bots, el estado y la orden de apagado. Se descartó un puerto local porque cualquier programa del equipo podría usarlo.
- **Apagado en dos tiempos:** el bot se cierra por sí mismo y, si un análisis lo retiene más de 12 segundos, se fuerza.

### Claude en directo

- **Lee los registros locales de Claude Code** (`~/.claude/projects`), que se escriben de todas formas. Se descartaron los «hooks», que se ejecutan en cada acción y exigen cambiar la configuración, y que Claude informe por sí mismo, que gastaría tokens.
- **El formato de esos registros no está documentado.** Una actualización puede cambiarlo; entonces la vista quedaría vacía, sin afectar al bot.
- **Solo muestra el tipo de acción, el archivo y la descripción** de cada orden. Nunca la orden ni su contenido, que podrían incluir datos privados.

## Presentación de `!act` e `!intact`

Tres tarjetas en un mensaje, para distinguir de un vistazo lo observado, lo interpretado y la actualidad. Lo primero es el fondo, o el activo del radar, y su valor. No se repiten conclusiones ni aparecen códigos internos, y cada noticia enlaza a su fuente desde el titular.

## Previsión: cuánto se mueve la bolsa, no hacia dónde

**No se predice si subirá o bajará.** El modelo anterior decía siempre «sube» y acertaba exactamente lo mismo que no tener modelo: 61,7 % a una semana y 65,9 % a un mes. Se retiró el 01/01/2027, junto con las estadísticas y pruebas que calculaba en cada informe sin que se vieran.

**Sí se estima su movimiento normal** (`analysis/quant_forecast.py`), porque los periodos agitados y los tranquilos se agrupan:

- El rango reúne 8 de cada 10 resultados pasados de IWDA, a 5 y 20 sesiones, ajustados a lo movida que está la bolsa. La volatilidad usa el decaimiento clásico de 0,94, elegido antes de evaluar.
- Se compara con el mismo rango sin ajustar, en fechas que el cálculo no había visto y desde todas las sesiones: al empezar la cuenta en un solo día, el resultado mensual cambiaba según cuál fuera.
- Solo se publica si reúne entre el 75 % y el 85 % de los resultados y mejora al menos un 1 % incluso en el caso desfavorable. Se comprueba en cada informe, así que puede dejar de aparecer.

| Medido el 01/01/2027 | Resultados dentro del rango | Mejora (95 % de confianza) | Se publica |
| --- | --- | --- | --- |
| Una semana | 80,9 % | 4,8 % (de 1,9 % a 8,2 %) | Sí |
| Un mes | 80,6 % | 5,1 % (de 0,2 % a 10,6 %) | No: la mejora podría ser casualidad |

El 80 % se cumple en conjunto. En épocas muy tranquilas el rango semanal ha reunido algo menos (74 %) y en las muy agitadas algo más (85 %); por eso la tarjeta no promete ese acierto para cada momento.

`tools/evaluar_prevision.py` repite la medición con datos reales.

## Persistencia

SQLite local en `data/`, fuera de Git. `!intact` conserva el primer radar completo del día en horario de Madrid; si faltan activos, fundamentales o la IA, no se guarda. Cada ordenador tiene sus propios datos.
