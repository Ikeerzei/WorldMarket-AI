# Decisiones de WorldMarket AI y sus motivos

Qué se decidió, por qué y qué se descartó. Las normas de trabajo están en [AGENTS.md](../AGENTS.md) y el estado actual en [estado.md](estado.md).

## Producto

- **Proyecto personal de Iker**, privado e informativo. No ejecuta operaciones ni guarda credenciales bancarias.
- **IA local.** Qwen3 8B con Ollama evita costes por uso y mantiene los datos en casa. A cambio, el modelo es pequeño: Python calcula, valida y decide qué se muestra.
- **Primero fiabilidad, después aspecto.** Si falta un dato, se dice. Fidelity es el activo central y no se sustituye por otro más fácil de consultar.

## Instrumentos

| Instrumento | Identificación | Uso |
| --- | --- | --- |
| Fidelity MSCI World Index Fund P EUR Acc | ISIN `IE00BYX5NX33`, acumulación, EUR | Fondo que se sigue. Tiene un valor liquidativo (NAV) por día, no una cotización continua |
| iShares Core MSCI World UCITS ETF | IWDA, ISIN `IE00B4L5Y983` | Referencia de mercado, histórico y composición. Se usa su valor liquidativo oficial, no su precio en bolsa |
| Índice MSCI World | — | Referencia común de ambos. No se consulta: MSCI limita su uso y redistribución |

La [ficha de Fidelity](https://www.fidelityinternational.com/FILPS/Documents/en/current/pro.en.xx.IE00BYX5NX33.pdf) y la [de iShares](https://www.ishares.com/uk/individual/en/products/251882/ISHARES-MSCI-WORLD-UCITS-ETF) confirman ambas identidades.

## NAV de Fidelity

El bot usa la API oficial de [EODHD](https://eodhd.com/financial-summary/IE00BYX5NX33.EUFUND) con una clave gratuita de Iker. El histórico solo trae fechas y precios, así que el ISIN, la clase y la divisa se comprueban aparte en su buscador, una vez al mes. El fondo publica un valor al día sin hora conocida: mientras falte el más reciente, se pregunta como mucho cada seis horas.

Sus [condiciones](https://eodhd.com/financial-apis/terms-conditions) permiten guardar y analizar los datos para uso personal, sin mostrarlos a otras personas: el canal de Discord debe ser privado. La clave viaja en la dirección de la consulta porque la API no admite otra forma; por eso ningún error ni registro incluye esa dirección.

**FT Markets se retiró el 01/01/2027.** Su [política de copyright](https://help.ft.com/article/copyright) (26/11/2026, apartado 2) prohíbe consultar sus páginas con programas y guardar sus datos de forma automática. Antes se retiró Yahoo para el fondo, porque no aporta su ISIN.

Reglas actuales:

- Un valor con más de siete días naturales, margen que cubre fines de semana y festivos, se muestra como antiguo y sin variaciones.
- Un cambio diario del 20 % o más no se usa hasta que los siguientes valores lo confirmen. Es una alerta, no una prueba de error.
- Si el proveedor falla, sigue el último valor guardado, con su fecha. Si la ficha deja de coincidir con la del fondo, ese valor pasa a antiguo.

| Alternativa | Por qué no se usa |
| --- | --- |
| Fidelity | Sin API pública de NAV diario. Sus webs de Luxemburgo, Alemania y España rechazan las consultas automáticas (403, 01/01/2027) |
| Yahoo Finance (`0P0001CLDK.F`) | No permite comprobar el ISIN |
| [Twelve Data](https://twelvedata.com/pricing) | El NAV exige un plan de pago (desde 99 USD al mes) y licencia para mostrarlo |
| [Eulerpool](https://eulerpool.com/financial-data-api/pricing) | El plan gratuito es solo para pruebas y Fidelity no figura entre sus gestoras |
| Borsa Italiana, Teleborsa, Banco Best, UNIQA/FactSet | Sin API ni permiso de uso automático verificados. Sirven para contrastar a mano |

## Bolsa mundial, empresas y cuentas

**Yahoo Finance se retiró por completo el 01/01/2027**: sus [condiciones](https://legal.yahoo.com/ie/en/yahoo/terms/otos/index.html) (apartado 2.4) prohíben la consulta automática sin permiso, también para uso personal. Se sustituyó por cuatro fuentes gratuitas:

| Dato | Fuente | Comprobación |
| --- | --- | --- |
| Valor diario de IWDA desde 2009, y peso de cada empresa | Documento oficial de iShares | ISIN, moneda, histórico completo y sin saltos imposibles |
| Cambio entre euro y dólar | BCE | Divisa, valores posibles e histórico completo |
| Cierres de las empresas | EODHD | El precio debe coincidir (±1 %) con el que da iShares el mismo día |
| Cuentas de las empresas | SEC | Identificador de la empresa; solo informes anuales y trimestrales |

- **El valor oficial de IWDA mejora al precio de bolsa que daba Yahoo:** confirma el ISIN, solo le faltan 2 de 4.362 sesiones y se parece más al fondo. Del 23 al 30/12/2026 el fondo subió un 0,22 %; el valor oficial, un 0,51 %, y el precio de Yahoo, un 0,99 %. Se publica al día siguiente.
- **Rentabilidades en euros, oscilaciones en dólares.** El BCE fija el cambio hacia las 14:15: usarlo para medir oscilaciones añadiría movimientos que no son de la bolsa.
- **Plazos de calendario** (el mismo día de la semana, del mes o del año anterior) en lugar de contar sesiones. Así el fondo, la bolsa y las empresas se comparan en las mismas fechas aunque sus festivos no coincidan. Si ese día no hubo dato se usa el anterior, hasta cinco días, y la fecha mostrada lo refleja. En el plazo de un año también vale el siguiente, porque EODHD gratis da justo un año.
- Los días de bolsa se comprueban con `exchange_calendars`: Londres para IWDA y Nueva York para las empresas. Ningún valor ausente se rellena.
- `!act` admite hasta cuatro días de retraso del proveedor y lo avisa. Más allá, el dato no se muestra ni se da a la IA como «la última semana».
- **Once empresas.** Se retiraron del radar los dos ETF (S&P 500 y empresas pequeñas): sin cuentas propias, nunca podían salir elegidos. El orden pone primero las cuentas y después la bolsa.
- **Cuentas de doce meses.** La SEC recibe cifras acumuladas del ejercicio; se reconstruyen como ejercicio anterior + acumulado − acumulado de hace un año. Manda la última versión presentada. Comprobado con todos los informes de tres años.
- **PER calculado** con el último cierre, las acciones y el beneficio de doce meses. No hay PER previsto: exigiría estimaciones de pago.
- **Sin evaluar:** los bancos no declaran una inversión comparable, así que JPMorgan no tiene caja libre, y Berkshire no declara sus acciones en un solo dato. Visa tampoco, pero se calculan con sus dividendos.
- **Cupo de EODHD (20 al día):** una consulta por empresa y día, hasta cuatro del valor del fondo y una al mes de su ficha. La última respuesta buena de cada proveedor se guarda en SQLite (`database/respuestas.py`) y se usa si falla.
- La SEC pide que los programas se identifiquen: el bot lo hace con su nombre en `data.sec.gov`. No se usa `www.sec.gov`, que exige un correo de contacto.

## Horarios

- **OPEN o CLOSED** se calcula con el horario oficial de Nueva York (la mayor parte del índice) y Ámsterdam (donde cotiza IWDA). Se nombran por su ciudad: otras bolsas europeas tienen festivos distintos, como Fráncfort el 31 de diciembre. El fondo Fidelity no abre ni cierra: tiene un valor al día. Cada línea dice hasta cuándo vale, para que un mensaje siga siendo cierto aunque el bot esté apagado y no pueda actualizarlo.

## Noticias

- **Selección por reglas**, no por la IA: tema, relevancia, fecha, tipo de fuente y duplicados.
- **Agrupación prudente:** misma categoría, títulos parecidos y menos de 48 horas. Solo compara el lote consultado y no demuestra que las fuentes sean independientes.
- **Una fuente que responde sin aportar nada es un fallo** y se declara. Así se descubrió que cinco llevaban tiempo sin dar ninguna noticia.
- Los límites de red (HTTPS, 1 MB, 100 entradas, tiempo, redirecciones y direcciones públicas) protegen al equipo y no se relajan para recuperar una fuente. Todas las demás descargas usan la misma protección, con su propio tamaño máximo: 15 MB para iShares y 30 MB para las cuentas de la SEC.

| Fuentes | Consideración |
| --- | --- |
| Reserva Federal, BCE, BEA, BIS y bancos centrales de Inglaterra, Japón y Canadá | Primarias dentro de su ámbito. Acreditan que se publicó algo, no todo lo que afirma |
| CNBC, The Guardian | Secundarias |
| Damodaran, A Wealth of Common Sense, Icaria Capital | Opinión y análisis, no confirmación de hechos |
| Financial Times (RSS) | Retirada: requiere licencia |
| BLS y Banco de Australia (RSS) | Retiradas: rechazan las consultas automáticas (403). La agenda de BLS sí funciona |
| Attitude Small Caps | Retirada: pesa más de 2 MB y los límites no se relajan |
| Investing.com | Retirada: no indica la zona horaria de sus noticias y su aviso legal exige permiso para reutilizar sus datos |
| Associated Press, API de BLS | Estudiadas y no integradas |

## Condiciones de uso de las fuentes

Revisadas el 01/01/2027, pensando en un bot privado, de un solo usuario y sin ánimo de lucro.

| Fuente | Qué se ha leído |
| --- | --- |
| EODHD | Permite guardar y analizar los datos para uso personal. No permite mostrarlos a otras personas |
| BCE | Permite reutilizar sus estadísticas gratis citando la fuente |
| SEC | Permite el acceso automático hasta diez consultas por segundo, con identificación |
| iShares / BlackRock (web del Reino Unido) | Uso personal e interno; prohíbe publicar o redistribuir. No menciona los programas. Su cláusula general contra copiar contenido choca con su propio botón de descarga, que es el archivo que usa el bot |
| CNBC | Uso personal. Prohíbe extraer datos de su web con programas, pero ofrece canales RSS para lectores automáticos, que es lo único que se lee |
| The Guardian | RSS públicos. Sus condiciones completas no se han podido leer |
| Resto de bancos centrales, BLS, BEA, BIS | Organismos públicos; sin revisar en detalle |
| Yahoo Finance y FT Markets | Prohíben la consulta automática. Retiradas |

Ningún dato se publica: el bot es privado y este repositorio no incluye datos de EODHD ni de iShares. Si alguna de estas condiciones cambia, hay que volver a revisarlas.

## Inteligencia artificial

- **Tres peticiones cortas en `!act`** en lugar de una larga: clasificar las noticias, redactar solo lo que se muestra y verificar cada frase. Antes una sola petición generaba apartados que nadie veía, tardaba unos 40 segundos y el modelo confundía las fuentes.
- **Python elige la noticia de cada texto.** El modelo no puede atribuir una frase a otra noticia, como hizo con una supuesta «salida a bolsa de Nvidia».
- **Sin cifras que copiar.** El modelo lee «sube de forma clara», no un porcentaje. Las cifras visibles las pone siempre Python.
- **Contexto económico propio.** Cada tema lleva una frase escrita por nosotros (`MECANISMOS`). Guía al modelo y sustituye su explicación si se rechaza.
- **Doble comprobación.** Primero reglas de Python: cifras y su periodo, nombres, sentido de los tipos de interés, oscilaciones de la bolsa, desmentidos, causas, consejos y papel favorable o adverso. Después, el propio modelo compara cada frase con su fuente. Reduce los errores; no garantiza que no quede ninguno.
- **Sin previsión de dirección.** `!act` muestra qué ayuda y qué riesgo vigilar, no si la bolsa subirá: el modelo no ha demostrado saberlo. Si escribe que la bolsa «podría seguir subiendo», esa frase se quita.
- **Contexto de 8192 tokens y `truncate: false`.** Cabe entero en la GPU de 8 GB. Si algo no cupiera, la petición falla y se ve; antes Ollama recortaba en silencio.

- **`!intact` parte de puntos decididos por Python.** Antes el modelo recibía las cifras de la empresa, rellenaba nueve apartados y casi siempre respondía «evidencia insuficiente». Ahora Python pone en palabras lo que hay a favor y en contra y el modelo lo redacta en tres frases. Si se rechaza la de «a favor» o la del riesgo, se muestra el punto original; sin un motivo fiable, no se publica la valoración. Se retiraron el horizonte y la confianza: eran opiniones del modelo sin respaldo.
- **Los límites de esos puntos** (por ejemplo, un PER de 25 o más es «alto») son orientativos y están en `analysis/radar_insights.py`. No son reglas de compra ni de venta.

- **Una empresa sin cifras suficientes se descarta y se nombra**, sin invalidar el radar. Si falla la consulta de alguna o la IA, el radar se muestra con su aviso pero no se guarda como el del día: pedirlo otra vez puede completarlo.
- **Una noticia es de la empresa solo si la nombra en el titular**, con reglas para no confundir Visa con los visados o Amazon con la selva.

## Aplicación de encendido

- **pywebview, desde la V0.6** (elegido por Iker el 01/01/2027). Tkinter no puede dibujar transparencias, brillos ni animaciones nítidas en 4K. Se descartó una ventana de Edge, que obliga a abrir un puerto local. La página se lee del disco: sin puertos, sin internet y sin librerías de JavaScript.
- **El fondo de velas es decorativo** y no lleva cifras: sus movimientos son aleatorios y nunca deben parecer precios reales.
- **Inicio enseña el valor que el bot ya guardó**, sin consultar a EODHD: abrir la ventana no puede gastar un cupo de 20 al día. A cambio, solo se renueva con `!act`, y la tarjeta avisa si ya puede haber otro. Un valor sin la identidad del fondo confirmada se muestra como antiguo, igual que en Discord.
- **Un solo hilo de cálculo para pandas** en la ventana (`OPENBLAS_NUM_THREADS`). El horario de las bolsas lo necesita y, sin ese límite, reservaba 860 MB en lugar de 120.
- **El historial lo escribe el bot**, no la ventana, así que también recoge lo que pasa con ella cerrada o al encenderlo desde la terminal. Un cierre brusco se anota en el siguiente encendido; hasta entonces, la ventana lo deduce porque el bot no está en marcha.
- **Gasto de gráfica limitado:** unos 75 cuadros por segundo con la ventana delante, 20 si está detrás y ninguno minimizada.
- **La ventana y el bot son procesos distintos**, así que cerrar la ventana no apaga el bot. Se comunican con archivos en `data/`: un bloqueo que impide tener dos bots, el estado y la orden de apagado. Se descartó un puerto local porque cualquier programa del equipo podría usarlo.
- **Lo que muestra la ventana no es de fiar.** El registro puede traer texto de noticias, de errores o de la IA, y nunca debe poder ejecutarse. Por eso la página solo escribe texto, no HTML, y una política estricta impide código incrustado y conexiones. El motor solo carga nuestro archivo, sin permisos, menús, herramientas de desarrollo ni archivos soltados encima.
- **La página solo puede pedir lo que está en `PETICIONES`** (`app/ventana.py`). Se descartó `js_api` de pywebview porque también deja llegar a los objetos internos de Python y, desde ellos, al sistema.
- **Sin protección no hay ventana:** si un ajuste de seguridad falla, se cierra y cuenta el motivo.
- **Solo se fuerza el cierre de un proceso de Python.** Windows reutiliza los números de proceso, y un estado antiguo podría señalar a otro programa.
- **Queda fuera** un programa que ya se ejecute con la cuenta de Iker: podría leer `data/` y `.env` sin pasar por la aplicación.
- **Mover y estirar los hace Windows**, no la página. Mover la ventana desde JavaScript fallaba y se descartó.
- **Apagado en dos tiempos:** el bot se cierra por sí mismo y, si un análisis lo retiene más de 12 segundos, se fuerza.

### Claude Actions

- **Lee los registros locales de Claude Code** (`~/.claude/projects`), que se escriben de todas formas. Se descartó que Claude informe por sí mismo, que gastaría tokens, y un aviso automático («hook») en cada acción.
- **Orquestador con reglas, elegido por Iker el 01/01/2027.** Un único aviso de Claude Code, antes de cada mensaje, llama a `app/orquestador.py`, que decide la tarea, las herramientas y las pautas. Se descartaron Qwen, que retrasaría cada mensaje y ocuparía la gráfica, y un dibujo sin programa detrás, que sería inventarlo.
- **Orienta, no prohíbe.** Mandan el mensaje de Iker y `AGENTS.md`. Usar algo en reserva se ve en ámbar, pero no se impide: limitarlo de verdad empeoraría el trabajo cuando las reglas se equivoquen.
- **Nunca puede detener un mensaje.** Claude Code solo lo bloquea si el aviso termina con el código 2; la orden acaba en `|| exit 1` porque Python usa el 2 cuando falta el archivo.
- **No guarda el mensaje**, solo la tarea, las herramientas y la hora, en `data/orquestador.jsonl`. Lo que lee Claude son textos nuestros.
- **El formato de esos registros no está documentado.** Una actualización puede cambiarlo; entonces la vista quedaría vacía, sin afectar al bot.
- **Solo muestra el tipo de acción, el archivo y la descripción** de cada orden. Nunca la orden ni su contenido, que podrían incluir datos privados.

## Presentación de `!act` e `!intact`

Tres tarjetas en un mensaje, para distinguir de un vistazo lo observado, lo interpretado y la actualidad. Lo primero es el fondo, o el activo del radar, y su valor. No se repiten conclusiones ni aparecen códigos internos, y cada noticia enlaza a su fuente desde el titular.

## Previsión: cuánto se mueve la bolsa, no hacia dónde

**No se predice si subirá o bajará.** El modelo anterior decía siempre «sube» y acertaba exactamente lo mismo que no tener modelo: 60,6 % a una semana y 67,9 % a un mes con los datos actuales. Se retiró el 01/01/2027, junto con las estadísticas y pruebas que calculaba en cada informe sin que se vieran.

**Sí se estima su movimiento normal** (`analysis/quant_forecast.py`), porque los periodos agitados y los tranquilos se agrupan:

- El rango reúne 8 de cada 10 resultados pasados de IWDA en dólares, la moneda del índice, a 5 y 20 sesiones, ajustados a lo movida que está la bolsa. La volatilidad usa el decaimiento clásico de 0,94, elegido antes de evaluar.
- Se compara con el mismo rango sin ajustar, en fechas que el cálculo no había visto y desde todas las sesiones: al empezar la cuenta en un solo día, el resultado mensual cambiaba según cuál fuera.
- Solo se publica si reúne entre el 75 % y el 85 % de los resultados y mejora al menos un 1 % incluso en el caso desfavorable, con un 99 % de confianza: al elegir el cálculo se probaron varios y alguno podía parecer bueno por azar. Se comprueba en cada informe, así que puede dejar de aparecer.

| Medido el 01/01/2027 | Resultados dentro del rango | Mejora (99 % de confianza) | Se publica |
| --- | --- | --- | --- |
| Una semana | 81,0 % | 7,4 % (de 2,3 % a 13,8 %) | Sí |
| Un mes | 79,0 % | 6,4 % (de −0,4 % a 13,6 %) | No: la mejora podría ser casualidad |

En euros la mejora no es segura (desde un 0,3 %), así que el rango se da en dólares y la tarjeta lo dice. El 80 % se cumple en conjunto; la tarjeta no promete ese acierto para cada momento.

`tools/evaluar_prevision.py` repite la medición con datos reales.

## Persistencia

SQLite local en `data/`, fuera de Git. `!intact` conserva el primer radar completo del día en horario de Madrid; si falta alguna empresa o la IA, no se guarda. Las tablas antiguas de precios y del NAV ya no se usan; no se borran porque contienen datos de Iker.
