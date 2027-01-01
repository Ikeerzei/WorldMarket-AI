# Historial de cambios

## V0.6 · En desarrollo

- **Aplicación nueva**, con pestañas a la izquierda, fondo de mercado en negro y azul, y nítida hasta 4K.
- **El fondo y las bolsas, en Inicio:** último valor guardado del fondo con su fecha, su fuente y el cambio del último día, y si Nueva York y Ámsterdam están abiertas y hasta cuándo. No gasta consultas.
- **Claude Actions** sustituye a «Claude en directo»: un flujo con las acciones, los agentes, la lista de tareas, el ritmo por minuto y el contexto en uso. Se puede filtrar por herramienta.
- **Orquestador:** un programa propio lee cada mensaje de Iker antes que Claude, decide de qué tarea se trata y le da un encargo corto con las herramientas que necesita. Claude Actions muestra cuáles ha asignado, cuáles quedan en reserva y si Claude se sale del encargo.
- **Registro dentro de la aplicación:** historial de encendidos y apagados, con su duración y su motivo, y mensajes del bot con buscador y filtros. La vista principal los cuenta en español claro; los originales están en «Técnico».
- Retirados los enlaces «Ver registro» y «Crear icono en el escritorio». Un icono ya creado sigue funcionando.
- **Ventana completa:** se mueve, se estira por los bordes, se maximiza y se pone a pantalla completa con `F11`, sin un botón aparte.
- **Aplicación protegida:** solo puede mostrar su propia página, sin internet, y solo puede pedir doce acciones concretas a Python. Si una protección falla, se cierra en lugar de abrirse sin ella.
- **Más resistente:** unos archivos dañados ya no impiden encender el bot, una reconexión no pone a cero el tiempo encendido y el registro cuenta los cierres bruscos en cuanto se abre la ventana.
- Nueva dependencia: `pywebview`.

## V0.5 · 01/01/2027

### 01/01/2027 · Fuentes oficiales en lugar de Yahoo

- **El bot ya no usa Yahoo Finance**, que prohíbe la consulta automática. La bolsa mundial viene de iShares, el cambio de divisa del BCE, los precios de las empresas de EODHD y sus cuentas de la SEC. Todo sigue siendo gratuito.
- `!act`: un año completo de bolsa mundial sin sesiones ausentes y más parecido al fondo. El movimiento normal se da en dólares, la moneda del índice, y se exige un 99 % de confianza.
- `!intact`: cuentas oficiales, calculadas a partir de los informes presentados. Ya no hay PER previsto ni ETF en el radar.
- Las variaciones del fondo, la bolsa y las empresas usan las mismas fechas y se pueden comparar.
- **Noticias:** responden y aportan las 19 fuentes. Tres (Banco de Japón, Banco de Canadá y BIS) no aportaban nada por su formato, y ahora sí. Retiradas BLS, el Banco de Australia, Attitude Small Caps e Investing.com; añadida BEA.
- Si un proveedor falla, el informe sigue con su último dato y la fecha real. Un radar incompleto se muestra con un aviso en lugar de un error.
- La IA ya no comenta una bajada de tipos que la noticia no menciona ni contradice las oscilaciones de la bolsa. Si su resumen no es fiable, se muestra la descripción escrita por el bot.
- **Claude en directo**: la aplicación puede abrir una vista animada con lo que hace Claude Code en el proyecto. Lee los registros locales, sin gastar tokens.
- README nuevo. Eliminadas la dependencia `yfinance` y el código que dejó de usarse.

### 01/01/2027 · Seguridad y textos de la IA

- Los calendarios económicos y la composición de iShares se descargan con los mismos límites que las noticias y el valor del fondo.
- La IA ya no puede decir que la bolsa «podría seguir subiendo» o bajando, ni presentar una energía más cara como algo favorable.
- `!act` avisa si no responden la agenda económica, las empresas o el movimiento normal, y si el valor del fondo llega con más de dos días laborables de retraso. Antes esos fallos no se veían.

### 01/01/2027 · Bolsa mundial completa y movimiento normal

- `!act` muestra la bolsa mundial a una semana, un mes y un año. Antes, una sola sesión ausente en Yahoo dejaba sin dato el mes y el año.
- Nuevo apartado **Movimiento normal de la bolsa**: entre qué valores han quedado 8 de cada 10 semanas, ajustado a lo agitada que está ahora. No dice si subirá o bajará.
- Retirado el modelo de dirección, que decía siempre «sube», y sus estadísticas.
- La volatilidad ya no se exagera cuando falta una sesión.
- `!intact` mide los plazos como `!act`. Antes se alargaban con los festivos de cada bolsa: «Último año» llegaba a empezar casi dos semanas antes.
- `tools/evaluar_prevision.py` repite la evaluación con datos reales.

### 01/01/2027 · Nueva fuente del NAV

- El valor del fondo viene de la API oficial de EODHD en lugar de FT Markets, cuyas condiciones prohíben la consulta automática. Necesita `EODHD_API_KEY` en `.env`.
- La consulta tiene los mismos límites que los RSS: HTTPS público, tamaño, tiempo y redirecciones.
- Los informes reutilizan el valor del fondo durante seis horas, así que no se agotan las consultas gratuitas.
- `tools/validar_real.py nav` comprueba solo el valor del fondo.
- Si el NAV falla, el registro indica el motivo.

### 31/12/2026 · Bolsas en vivo, aplicación y nuevo `!intact`

- **OPEN o CLOSED** para las bolsas de Nueva York y Ámsterdam en `!act`, `!intact` y el perfil del bot, con festivos, fines de semana y cierres anticipados. El último mensaje de cada comando se actualiza solo, también tras reiniciar el bot.
- **Aplicación para encender y apagar el bot** (`WorldMarketAI.cmd`), con su estado, el motivo si algo falla y un icono opcional en el escritorio. Ya no se pueden abrir dos bots a la vez.
- **`!intact` rehecho** con el estilo de `!act`: por qué destaca el activo, qué tiene a favor y en contra, y la empresa en cifras explicadas. La IA da ahora una lectura útil en unos 3 segundos; antes casi siempre respondía «evidencia insuficiente».
- Corregido un fallo que dejaba `!intact` sin funcionar los días en que JPMorgan pasaba el primer filtro.
- Las noticias de la empresa son solo las que la nombran en el titular: las de visados ya no aparecen como noticias de Visa.
- Si la IA no está disponible, `!intact` muestra los datos en lugar de un error, y no guarda ese radar.
- Corregida la rentabilidad anual de las acciones en USD, que salía siempre vacía.
- Corregida la evolución semanal y mensual del fondo: podía comparar precios de proveedores distintos.
- `tools/evaluar_ia.py` mide también `!intact`, con cuatro casos fijos.
- Corregidos los titulares que daban una subida de todo el año como si fuera del día («FTSE 100 sube un 10 %») o presentaban un índice concreto como la bolsa mundial. Si la IA lo repite, se muestra el titular original.

### 30/12/2026 · Nuevo `!act`

- Informe rediseñado en tres tarjetas: datos del fondo y de la bolsa, lectura de la IA, y noticias con agenda y calidad de los datos. Añade la variación diaria, la referencia de mercado y las próximas citas.
- Análisis de la IA rehecho: frases claras, cada una comprobada contra su fuente. Tarda unos 10 segundos en lugar de 40; la valoración de `!intact`, unos 6 en lugar de más de 60.
- Selección de noticias corregida: descarta listas, pódcast, opinión y criptomonedas, y recupera asuntos de mercado, comercio y geopolítica que antes se ignoraban.
- Sin IA, el informe conserva las noticias con una explicación general.
- Añadidos `tools/evaluar_ia.py` y ocho casos fijos para medir la calidad del análisis.

### 30/12/2026 · Contexto de la IA y base limpia

**Inteligencia artificial**

- Corregido un fallo que dejaba a Qwen sin la mayor parte de la información: `!act` enviaba 16.190 tokens y Ollama conservaba 4.098 sin avisar, con lo que se perdían casi todas las instrucciones. `!intact` también superaba su límite.
- El modelo recibe una versión breve de cada evidencia: unos 5.300 tokens en `!act` y 5.450 en `!intact`. Si algo no cabe, se descarta primero lo menos relevante; el recorte silencioso ya no es posible.
- `!act` ya no pide al modelo la valoración del activo del radar, que siempre se descartaba.

**Proyecto**

- `!act` avisa cuando descarta un NAV por una variación anómala, haya o no otro guardado.
- Eliminados la configuración de Codex, código sin uso, restos del NAV de Yahoo, un registro antiguo de pruebas y documentos duplicados.
- Pruebas reunidas en `tests/` con el diagnóstico incluido: un solo comando. Corregida una prueba de noticias que fallaba a veces.
- Dependencias directas con versión fija para que los dos ordenadores y GitHub usen las mismas.
- Añadidos `tools/validar_real.py` y la configuración de Claude Code (`CLAUDE.md`, `.claude/`).
- Documentación rehecha, con un documento por función.

**Pendiente:** Qwen todavía escribe cifras que el validador rechaza, por lo que el análisis de `!act` suele quedar vacío.

### 13 y 14/12/2026 · Fiabilidad de datos y noticias

- NAV de Fidelity desde FT Markets, con comprobación de ISIN, clase y antigüedad, bloqueo de variaciones del 20 % o más, último valor guardado en SQLite y variación semanal y mensual.
- RSS asíncronos con límites de tamaño, tiempo y redirecciones, y bloqueo de direcciones privadas. Retirado el feed de Financial Times por su licencia.
- Agrupación de noticias por acontecimiento y etiquetas para rumores, negaciones y contradicciones.
- Motor cuantitativo para IWDA que se abstiene si no hay identidad, sesiones o muestra suficientes.
- Informe `!act` reordenado y sin probabilidades no validadas.
- Comandos sin distinción de mayúsculas y error claro si `OWNER_ID` no es válido.

### 10/12/2026 · Ayuda, integración continua y sesiones

- Centro de ayuda `!ayuda` / `!help`, generado a partir de los comandos registrados.
- Integración continua con GitHub Actions.
- Corte horario común y calendario de Ámsterdam para interpretar IWDA.
- Diagnóstico de Ollama por tipo de fallo.

## V0.4 · Estable (09/12/2026)

- Rediseño de `!act` e `!intact`, con paginación para los límites de Discord.
- Más fuentes, mejor filtrado y contraste de noticias, y calendarios bursátiles y económicos.
- Composición del ETF desde el XML oficial, con caché.
- Validación de las evidencias y respuestas de la IA.
- Radar ampliado y almacenamiento del primer informe válido del día.

## V0.3 (07/12/2026)

- Modelo estadístico y backtesting.
- Análisis fundamental y valoración preliminar de empresas.

## V0.2 (07/12/2026)

- Inteligencia artificial local.
- Motor de información financiera, radar diario y SQLite.

## V0.1 (07/12/2026)

- Creación del bot de Discord y primeras consultas financieras.
