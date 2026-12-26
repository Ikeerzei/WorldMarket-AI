
# 🌍 WorldMarket AI

**V0.5 en desarrollo en `v0.5-dev`. V0.4 estable en `main`.**

Proyecto en desarrollo activo: puede haber funciones incompletas, inestables o sujetas a cambios.

Bot de inteligencia financiera desarrollado en Python,
especializado en el análisis de mercados, el seguimiento
del MSCI World y la detección de oportunidades de inversión.

WorldMarket AI combina datos financieros, análisis estadístico,
noticias económicas e inteligencia artificial local para
generar informes directamente en Discord.

## 🎯 Objetivo del proyecto

Desarrollar una herramienta de análisis financiero capaz de
recopilar, filtrar, contrastar e interpretar información
procedente de diferentes fuentes.

El proyecto busca ofrecer información relevante y comprensible,
priorizando la transparencia, la actualidad de los datos
y la identificación de sus limitaciones.

## 🤖 Comandos disponibles

### !ayuda / !help - Centro de ayuda

Muestra los comandos disponibles y cómo utilizarlos. Solo el propietario
puede invocarlo, incluso mientras se ejecuta un análisis. El bot responde
en el canal del servidor o en la conversación privada donde se escribió
`!ayuda` o `!help`. En un servidor, el listado es visible para quienes tengan acceso
al canal.

La ayuda se genera a partir del registro de Discord.py. Para incluir un
comando, define su descripción en `brief` y su título en
`extras["titulo_ayuda"]`. `extras["icono_ayuda"]` permite añadir un icono.
Los alias se muestran en la misma ficha del comando. `usage` permite precisar la sintaxis y
`extras["ejemplo_ayuda"]` permite añadir un ejemplo cuando sea útil.
Los comandos ocultos, deshabilitados o con comprobaciones propias de acceso
quedan fuera del listado.

### !act - MSCI World

Informe vertical del MSCI World. Separa el dato del fondo Fidelity
de la cotización de IWDA, muestra rentabilidades históricas semanales y mensuales
cuando son comparables y presenta noticias y fuentes enlazadas. Las perspectivas
semanal y mensual son cualitativas mientras no exista una evaluación fuera de
muestra que justifique estimaciones y probabilidades calibradas. El informe no
presenta cifras predictivas no validadas.

El motor cuantitativo exige que Yahoo confirme el ISIN e identidad de IWDA. Evalúa por separado retornos logarítmicos del ETF ajustado
en EUR a 5 y 20 sesiones XAMS. Usa una media expansiva de retornos no solapados,
walk-forward cronológico y deriva cero como referencia; calcula MAE, RMSE,
acierto direccional, Brier, fiabilidad por bandas, cobertura de intervalos y
errores en extremos. Exige coincidencia completa con las sesiones XAMS y se
abstiene con menos de 100 pronósticos fuera de muestra o sin mejora estable frente
a la referencia. Ninguna probabilidad se declara calibrada. IWDA es un proxy, no
el índice MSCI World ni el NAV del fondo Fidelity; el retraso del histórico de
Yahoo no está confirmado.

El calendario económico alimenta el análisis. Un acontecimiento relevante puede
aparecer entre las claves, con su fecha futura indicada. Si Ollama falla, el
informe sigue mostrando los datos y las publicaciones atribuibles disponibles.

Fidelity se consulta en Yahoo Finance solo si la respuesta confirma ISIN
`IE00BYX5NX33`, EUR y tipo de fondo. Se rechazan observaciones de más de siete
dias naturales. Si la consulta falla, `!act` puede mostrar el ultimo dato que
supero esas validaciones y quedo guardado en SQLite, con su fecha y antiguedad;
no se calcula una variacion reciente con ese dato. Yahoo no confirma aqui el NAV
del emisor, su hora de valoracion ni su retraso. No hay un proveedor alternativo
automatizado aprobado.

Validacion externa y prueba local controlada: Qwen3 8B respondio mediante `analizar_con_ia` en ~21 s con evidencia sintetica; el ajuste de contexto solo se aplica a `!act`. Yahoo no incluye el ISIN de IWDA en sus metadatos, por lo que la identidad queda parcial y el motor de produccion se abstiene por identidad antes de evaluar el historico. Como limitacion adicional, una evaluacion con identidad completa detecto sesiones XAMS abiertas ausentes el 31/12/2010 y 06/03/2026; 2015-12-31 fue cierre oficial. Fidelity no tiene NAV diario automatizable autorizado. Discord no se autentico. La validacion guiada puede comenzar, pero no se declara listo para lanzamiento. Validacion local actual: 104 pruebas, 40 comprobaciones de `check_project.py`, `pip check` y `git diff --check` pasaron.

#### Noticias de `!act`

Las noticias se reciben de los feeds RSS configurados en `services/news_data.py`. Python valida enlaces HTTPS públicos, tamaño, cantidad de entradas y fechas conscientes de zona horaria, y elimina publicaciones futuras respecto al corte. El análisis asigna temas y relevancia con reglas deterministas. Una agrupación conservadora por tema, similitud de texto y ventana de 48 horas reduce titulares del mismo lote; no consulta un histórico de acontecimientos y no demuestra que las fuentes sean independientes. «Sin repetición detectada» solo describe el lote consultado.

Las publicaciones institucionales acreditan que el organismo emitió ese material; los titulares que mencionan rumores se etiquetan como no verificados. La reacción solo se muestra si el histórico ajustado en EUR de IWDA coincide con la identidad confirmada y todas las sesiones XAMS; se informa como movimiento entre cierres y asociación temporal, sin atribuir causalidad. La fecha de publicación no se presenta como fecha del acontecimiento. Si el histórico no satisface esos controles, el informe indica que no se midió la reacción.

La cobertura sigue siendo parcial. Fed, BCE y BLS ofrecen fuentes RSS oficiales gratuitas; el acceso y la frecuencia dependen de cada feed. Reuters/AP no se integran como proveedores licenciados. El feed RSS de FT se retiró porque sus condiciones requieren licencia/clave para republicación. SEC EDGAR y BLS API quedan como opciones investigadas, no conectadas; sus límites, alcance y requisitos se detallan en [contexto del proyecto](docs/contexto_proyecto.md). No se añadieron credenciales, proveedores de pago ni dependencias. En una consulta externa de solo lectura (13/12/2026), se procesaron correctamente 19 de 25 feeds; ver limitaciones y resultados por fuente en el [inventario funcional](docs/inventario_funcional_v0.5.md). Las pruebas automatizadas de transporte usan servidores HTTP locales controlados.

### Validacion manual de Discord

Configura localmente `DISCORD_TOKEN` y `OWNER_ID` segun `.env.example`, habilita Message Content Intent en Developer Portal y arranca `.venv\Scripts\python.exe main.py` desde un servidor privado de pruebas. Concede solo ver canal, enviar mensajes y embeds. Comprueba `!act`/`!ACT`, `!InTaCt` y `!ayuda`/`!HELP`; solo la cuenta cuyo ID coincide con `OWNER_ID` debe recibir respuesta. No compartas el token. La guia completa esta en [inventario funcional](docs/inventario_funcional_v0.5.md#guia-de-validacion-manual-de-discord).

### !intact - Radar de inversion

Análisis diario de posibles oportunidades de inversión.

- Selección cuantitativa de activos.
- Último precio histórico disponible.
- Rendimientos semanales, mensuales, trimestrales y anuales.
- Volatilidad histórica anualizada.
- Análisis fundamental de empresas.
- Crecimiento de ingresos y beneficios.
- Valoración empresarial mediante ratios financieros.
- Deuda, efectivo y flujo de caja libre.
- Valoración del momento de entrada.
- Riesgos y noticias específicas del activo.
- Persistencia diaria mediante SQLite.

El radar conserva el primer informe válido de cada día.
No fuerza recomendaciones cuando las evidencias son insuficientes.

## 🧠 Inteligencia artificial

WorldMarket AI utiliza Qwen3 8B mediante Ollama.

El modelo se ejecuta localmente, sin necesidad de contratar
una API de inteligencia artificial ni pagar por token.

Python obtiene y valida los datos, calcula las cifras y selecciona las evidencias.
Qwen3 interpreta esas evidencias en una respuesta con formato JSON y referencias
obligatorias. Python comprueba las referencias y las cifras que se muestran.

## 📊 Fuentes de información

### Datos financieros

- Yahoo Finance.
- iShares / BlackRock.

Fidelity NAV usa Yahoo Finance como unica fuente automatica actual. Twelve Data
permite consultar fondos mediante ISIN y ofrece historicos, pero su NAV requiere
un plan de pago y el uso de datos en una aplicacion para usuarios necesita una
licencia comercial. No se conecta sin autorizacion. Borsa Italiana/FIDA y otros
agregadores no se usan como fallback: no se verifico un permiso adecuado de
automatizacion y redistribucion.

### Organismos oficiales

- Reserva Federal de Estados Unidos.
- Banco Central Europeo.
- Bureau of Labor Statistics.
- Bureau of Economic Analysis.
- Bank of England.
- Bank of Japan.
- Bank of Canada.
- Reserve Bank of Australia.
- Bank for International Settlements.

### Medios financieros

- CNBC.
- Financial Times.
- The Guardian.
- Investing.com.

### Análisis profesionales

- Aswath Damodaran.
- Ben Carlson.
- Icaria Capital.
- Attitude Small Caps.

La disponibilidad de las fuentes depende de sus servicios
externos. El sistema distingue publicaciones institucionales,
noticias financieras y opiniones profesionales.

La coincidencia entre publicaciones no garantiza su veracidad.

## ⚙️ Tecnologías utilizadas

- Python.
- Discord.py y aiohttp para Discord y transporte asíncrono RSS.
- Ollama.
- Qwen3 8B.
- SQLite.
- Yahoo Finance / yfinance.
- Pandas.
- NumPy.
- Requests.
- Feedparser.
- JSON Schema.
- Beautiful Soup.
- Exchange Calendars.
- iCalendar.
- Git y GitHub.

## Estructura del proyecto

```text
WorldMarketAI-v05/
|-- ai/                 # Cliente Ollama y validación de evidencia/respuesta
|-- analysis/           # Análisis financiero, cuantitativo, noticias y fuentes
|-- database/           # Persistencia SQLite y radar diario
|-- data/               # Datos locales ignorados por Git
|-- docs/               # Contexto, hoja de ruta, inventario y guía multiagente
|-- services/           # Proveedores, RSS, calendarios y orquestación de informes
|-- ui/                 # Embeds, paginación y presentación Discord
|-- main.py             # Bot y comandos
|-- check_project.py    # Diagnóstico interno
|-- requirements.txt
|-- test_*.py           # Pruebas unitarias, mocks e integraciones locales
```

## Instalacion en Windows

### 1. Clonar el repositorio

```powershell
git clone https://github.com/Ikeerzei/WorldMarketAI.git
cd WorldMarketAI
```

Requiere Python 3.13 (64 bits), Git y Ollama para el análisis local con Qwen3.
En Windows, comprueba la instalación con `python --version`; el lanzador `py`
no está disponible en todos los equipos.

### 2. Crear el entorno virtual

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Instalar las dependencias

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

`requirements.txt` lista dependencias directas, pero no fija todas las versiones; una instalacion futura puede resolver versiones distintas. La comprobacion en entorno limpio de esta fase confirma la combinacion instalada hoy, no un lockfile reproducible.
```

### 4. Instalar el modelo de inteligencia artificial

Instalar Ollama desde su página oficial:

https://ollama.com/

```powershell
ollama pull qwen3:8b
```

### 5. Configurar las variables de entorno

Crear una copia de `.env.example` llamada `.env`.

```env
DISCORD_TOKEN=TU_TOKEN
OWNER_ID=TU_ID
OLLAMA_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3:8b
```

`OWNER_ID` debe ser el ID numérico positivo de la cuenta propietaria. Activa
Message Content Intent en Discord Developer Portal y concede al bot solo
permisos para ver el canal, enviar mensajes y enlazar embeds.

No compartir el token ni subir el archivo `.env` a GitHub.

### 6. Comprobar el proyecto

El diagnóstico y las pruebas de ayuda deshabilitan la carga de `.env` y
usan configuración ficticia. Las pruebas simulan los mensajes de Discord.

```powershell
$env:PYTHON_DOTENV_DISABLED='1'
python -m pip check
python check_project.py
python -m unittest discover -v -p "test_*.py"
```

El [inventario funcional V0.5](docs/inventario_funcional_v0.5.md) registra el alcance, los módulos, las pruebas locales y las validaciones reales pendientes. Las pruebas RSS usan un servidor local, las de Qwen interceptan su petición HTTP y las de comandos despachan mensajes del framework sin conectar a Discord.

### 7. Iniciar el bot

Para habilitar el análisis de IA, comprueba el servicio y el modelo local:

```powershell
ollama list
```

Si Ollama está instalado y el servicio está detenido, ejecuta `ollama serve`
en otra terminal. Arranca el bot desde la raíz del proyecto:

```powershell
.\.venv\Scripts\python.exe main.py
```

### 8. Detener el bot

Pulsar Ctrl + C en la terminal.

Para liberar la memoria utilizada por el modelo:

```powershell
ollama stop qwen3:8b
```

### Problemas frecuentes

- **Python no encontrado:** instala Python 3.13 de 64 bits, abre una terminal nueva y verifica `python --version`.
- **Falta `DISCORD_TOKEN` o `OWNER_ID`:** completa ambos valores localmente en `.env`; `OWNER_ID` debe ser un ID numérico positivo. No pegues el token en el código ni en Git.
- **Ollama no responde o falta el modelo:** arranca Ollama, comprueba `ollama list` y descarga `qwen3:8b` con `ollama pull qwen3:8b`. El informe puede continuar con el fallback si la IA no está disponible.
- **Noticias incompletas o un proveedor falla:** revisa los mensajes del servicio; RSS puede devolver resultados parciales y los datos financieros pueden abstenerse si no superan sus validaciones.
- **Comandos sin respuesta:** comprueba Message Content Intent, permisos mínimos del canal y que el autor del comando sea el propietario indicado por `OWNER_ID`.

## Integración continua con GitHub Actions

GitHub Actions ejecuta estas tres comprobaciones en servidores de GitHub. El
[workflow](.github/workflows/ci.yml) instala `requirements.txt` en un ejecutor
estándar Ubuntu 24.04 con Python 3.13. El diagnóstico usa SQLite temporal y
datos simulados. Las regresiones simulan Discord y los servicios financieros.

- **Activación.** Se ejecuta en cada push a `v0.5-dev` y `main`, y en pull requests del mismo repositorio hacia `main` cuando el workflow esté disponible en la referencia de la PR. Si una actualización activa ambos eventos, el push comprueba la rama y la PR comprueba el resultado de combinarla con `main`. GitHub cancela las ejecuciones anteriores en curso de la misma rama o PR. El botón **Run workflow** estará disponible cuando el archivo esté en `main`, la rama predeterminada. [Eventos y ejecución manual](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- **Acceso.** Mantén desactivada la opción **Run workflows from fork pull requests** en **Settings → Actions → General**. El workflow utiliza el token de lectura que proporciona GitHub y las pruebas funcionan con variables ficticias. [Configuración de GitHub Actions](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository#enabling-workflows-for-forks-of-private-repositories)
- **Resultados y fallos.** En GitHub, abre **Actions → CI**, selecciona la ejecución por rama y commit, y abre **Validación de Python**. Expande el paso en rojo y facilita a Codex el SHA, el nombre del paso y el fragmento relevante del error o traceback, previa revisión para retirar datos privados. Tras una corrección autorizada, el siguiente push validará el nuevo commit. Si el fallo fue transitorio, usa **Re-run jobs → Re-run failed jobs** una vez para el mismo commit. [Repetir una ejecución](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)
- **Consumo.** Cada ejecución usa un solo trabajo de hasta 10 minutos. En la facturación de la cuenta propietaria, consulta el consumo incluido y restante de Actions. En **Budgets and alerts**, crea o revisa el presupuesto del producto **Actions** de esa cuenta, fija **0 USD** de gasto adicional y confirma que **Stop usage when budget limit is reached** está activado. El bloqueo depende de la cuenta y de su presupuesto. [Cuota de Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [Configurar presupuestos](https://docs.github.com/en/billing/how-tos/set-up-budgets)
- **Entre casa y el instituto.** Antes de editar, comprueba el estado con `git status`, selecciona `v0.5-dev` con `git switch v0.5-dev` y sincroniza con `git pull --ff-only origin v0.5-dev`. Tras la revisión y autorización de Iker, publica el commit en esa rama y consulta **Actions** desde cualquiera de los equipos. Deja las credenciales y los datos privados en su equipo de origen.
- **Validación en casa.** Comprueba allí la conexión real a Discord, la inferencia de Ollama con Qwen3, el uso de GPU y las consultas a fuentes financieras en directo cuando corresponda. La CI verifica casos concretos con entradas controladas. La exactitud financiera y la capacidad predictiva requieren evaluaciones específicas.

## 🛡️ Seguridad y fiabilidad

- Acceso restringido al propietario del bot.
- Credenciales almacenadas mediante variables de entorno.
- Validación de datos numéricos y fechas.
- Identificación de datos desactualizados.
- Referencias consultables y numeradas.
- Gestión de errores de servicios externos.
- Caché local de la composición del ETF.
- Almacenamiento persistente del radar diario.
- División automática de informes largos de Discord.
- Comprobaciones automáticas con datos simulados.

## 📌 Historial de versiones

### V0.1

- Creación del bot de Discord.
- Primeras consultas financieras.

### V0.2

- Integración de inteligencia artificial local.
- Motor de información financiera.
- Radar diario de inversión.
- Almacenamiento mediante SQLite.

### V0.3

- Modelo estadístico y backtesting.
- Análisis fundamental.
- Valoración preliminar de empresas.
- Ampliación del motor financiero.

### V0.4 - Estable

- Rediseño de los informes financieros.
- Ampliación de fuentes oficiales y profesionales.
- Mejora del filtrado y contraste de noticias.
- Validación de evidencias utilizadas por la IA.
- Calendarios económicos y bursátiles.
- Sistema de caché para la composición del ETF.
- Optimización de consultas y rendimiento de Ollama.
- Ampliación del radar de inversión.
- Validación del almacenamiento diario.
- Control de los límites de Discord.
- Ampliación del comprobador automático.

### V0.5 — En desarrollo

- Centro de ayuda dinámico `!ayuda` con alias `!help` y respuesta en el canal de origen; los nombres de comandos, alias, grupos y subgrupos aceptan mayúsculas y minúsculas.
- Informe de `!act` con claves verificables cuando Ollama está indisponible, datos diferenciados de Fidelity e IWDA y límites de inferencia explícitos.
- Transporte RSS asíncrono con límites por feed y globales, cancelación, validación DNS/SSRF y errores de feeds malformados; verificado con integración HTTP local, no con feeds públicos.
- Evidencia de noticias atribuida en el payload de Ollama, con estados para afirmaciones no verificadas, negaciones comunicadas, contradicciones y apoyo parcial explícito. Reglas y pruebas son locales y heurísticas.
- Fidelity NAV con validacion de identidad y recuperacion de datos guardados; motor cuantitativo walk-forward con abstencion. Produccion se abstiene porque Yahoo no aporta ISIN de IWDA; con identidad completa tambien faltan dos sesiones XAMS. No hay metricas reales OOS publicables todavia.

La validación local más reciente superó 104 pruebas, 40 comprobaciones de `check_project.py` y `pip check` en un entorno temporal limpio. No equivale a validación real de Discord, feeds públicos o proveedores financieros. Consulta el [inventario funcional](docs/inventario_funcional_v0.5.md).
## 🔮 Futuras mejoras

- Análisis individual de acciones.
- Seguimiento de carteras de inversión.
- Alertas financieras personalizadas.
- Mayor cobertura de activos y mercados.
- Contraste con informes empresariales oficiales.
- Mejora y validación de los modelos predictivos.
- Integración con Telegram.
- Panel web de análisis financiero.

## Aviso

WorldMarket AI es un proyecto personal de carácter
tecnológico, educativo e informativo.

Los datos pueden presentar retrasos, errores o limitaciones.
Las previsiones no garantizan resultados futuros.

El proyecto no sustituye el asesoramiento financiero profesional.

## Autor

Iker Saiz Contreras

Estudiante de Desarrollo de Aplicaciones Multiplataforma.

Proyecto personal diseñado y dirigido por su autor,
desarrollado con asistencia de inteligencia artificial
para la programación, arquitectura, investigación y
depuración del código.

GitHub: https://github.com/Ikeerzei
