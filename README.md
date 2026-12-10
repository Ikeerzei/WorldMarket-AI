
# 🌍 WorldMarket AI

**V0.5 en desarrollo en `v0.5-dev`. V0.4 estable en `main`.**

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

### !ayuda / !help — Centro de ayuda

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

### !act — MSCI World

Informe compacto del MSCI World. Distingue el valor diario del fondo Fidelity
de la cotización de IWDA y muestra sus fechas, bases comparables y avisos materiales.
Incluye rentabilidades ajustadas de IWDA cuando las ventanas se pueden verificar,
perspectivas semanales, mensuales y a largo plazo, contexto de entrada, claves del
mercado e impacto empresarial parcial. Cierra con la hora de actualización y las
fuentes utilizadas.

El calendario económico alimenta el análisis. Un acontecimiento relevante puede
aparecer entre las claves, con su fecha futura indicada. Si Ollama falla, el
informe sigue mostrando los datos y las publicaciones atribuibles disponibles.

### !intact — Radar de inversión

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
- Discord.py.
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

## 📁 Estructura del proyecto

```text
WorldMarketAI/
│
├── ai/
│   └── ollama_client.py
│
├── analysis/
│   ├── backtesting.py
│   ├── company_analysis.py
│   ├── news_analysis.py
│   ├── opportunities.py
│   ├── predictions.py
│   ├── source_validation.py
│   ├── trends.py
│   └── valuation.py
│
├── database/
│   ├── daily_radar.py
│   └── storage.py
│
├── services/
│   ├── calendar_data.py
│   ├── central_bank_calendar.py
│   ├── economic_calendar.py
│   ├── fundamentals_data.py
│   ├── holdings_data.py
│   ├── market_data.py
│   ├── news_data.py
│   ├── quotes_data.py
│   └── report_service.py
│
├── ui/
│   ├── embed_utils.py
│   ├── help_embed.py
│   ├── radar_embed.py
│   └── report_embed.py
│
├── .env.example
├── .gitignore
├── check_project.py
├── main.py
├── test_ayuda.py
├── test_mercado.py
├── README.md
└── requirements.txt
```

## 🚀 Instalación en Windows

### 1. Clonar el repositorio

```powershell
git clone https://github.com/Ikeerzei/WorldMarketAI.git
cd WorldMarketAI
```

### 2. Crear el entorno virtual

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Instalar las dependencias

```powershell
python -m pip install -r requirements.txt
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

Activar Message Content Intent en Discord Developer Portal.

No compartir el token ni subir el archivo `.env` a GitHub.

### 6. Comprobar el proyecto

El diagnóstico y las pruebas de ayuda deshabilitan la carga de `.env` y
usan configuración ficticia. Las pruebas simulan los mensajes de Discord.

```powershell
python -m pip check
python check_project.py
python -m unittest discover -v -p "test_*.py"
```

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

### V0.4 — Estable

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

- Centro de ayuda dinámico `!ayuda` con alias `!help` y respuesta en el canal de origen.
- Informe compacto de `!act` con claves verificables cuando Ollama está indisponible.

## 🔮 Futuras mejoras

- Análisis individual de acciones.
- Seguimiento de carteras de inversión.
- Alertas financieras personalizadas.
- Mayor cobertura de activos y mercados.
- Contraste con informes empresariales oficiales.
- Mejora y validación de los modelos predictivos.
- Integración con Telegram.
- Panel web de análisis financiero.

## ⚠️ Aviso

WorldMarket AI es un proyecto personal de carácter
tecnológico, educativo e informativo.

Los datos pueden presentar retrasos, errores o limitaciones.
Las previsiones no garantizan resultados futuros.

El proyecto no sustituye el asesoramiento financiero profesional.

## 👨‍💻 Autor

Iker Saiz Contreras

Estudiante de Desarrollo de Aplicaciones Multiplataforma.

Proyecto personal diseñado y dirigido por su autor,
desarrollado con asistencia de inteligencia artificial
para la programación, arquitectura, investigación y
depuración del código.

GitHub: https://github.com/Ikeerzei
