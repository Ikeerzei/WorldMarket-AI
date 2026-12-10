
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

### !ayuda — Centro de ayuda

Muestra al propietario los comandos disponibles y cómo utilizarlos. Si se
invoca en un servidor, envía el listado por mensaje directo. La respuesta
está disponible mientras se ejecuta un análisis.

La ayuda se genera a partir del registro de Discord.py. Para incluir un
comando, define su descripción en `brief` y su título en
`extras["titulo_ayuda"]`. `usage` permite precisar la sintaxis y
`extras["ejemplo_ayuda"]` permite añadir un ejemplo cuando sea útil.
Los comandos ocultos, deshabilitados o con comprobaciones propias de acceso
quedan fuera del listado.

### !act — MSCI World

Informe financiero especializado en el fondo Fidelity
MSCI World Index P EUR Acc.

- Último valor liquidativo disponible del fondo.
- Evolución del ETF utilizado como referencia.
- Tendencias semanales, mensuales y a largo plazo.
- Valoración del momento de entrada.
- Noticias y acontecimientos económicos relevantes.
- Análisis parcial de empresas y sectores.
- Calendario económico y bursátil.
- Fechas de actualización y fuentes numeradas.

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

La IA interpreta las evidencias recopiladas por Python.
No sustituye las fuentes financieras ni los cálculos estadísticos.

Las respuestas se someten a validaciones de formato JSON,
referencias y coherencia de los datos disponibles.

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
python check_project.py
python -m unittest -v test_ayuda
```

### 7. Iniciar el bot

Con Ollama en funcionamiento:

```powershell
python main.py
```

### 8. Detener el bot

Pulsar Ctrl + C en la terminal.

Para liberar la memoria utilizada por el modelo:

```powershell
ollama stop qwen3:8b
```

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

- Centro de ayuda dinámico `!ayuda`. Validación de ejecución pendiente.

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
