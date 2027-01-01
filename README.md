# 🌍 WorldMarket AI

![Versión](https://img.shields.io/badge/versi%C3%B3n-0.5-23A55A) ![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white) ![Discord](https://img.shields.io/badge/Discord-bot%20privado-5865F2?logo=discord&logoColor=white) ![IA local](https://img.shields.io/badge/IA-local%20con%20Ollama-4E5058)

**Un bot privado de Discord que cuenta, en un minuto y en lenguaje sencillo, cómo va un fondo del MSCI World, qué mueve las bolsas y qué gran empresa destaca hoy.**

Reúne datos oficiales, estadística y noticias, y los explica una inteligencia artificial que se ejecuta en el propio ordenador. Informa y analiza: no compra, no vende y no promete saber si la bolsa subirá.

## ✨ Qué ofrece

- **Tu fondo, lo primero.** Último valor publicado, con su fecha, y cómo ha ido en el día, la semana y el mes.
- **La bolsa mundial en contexto.** Semana, mes y año en euros, las empresas que más la han movido y cuánto suele oscilar en una semana.
- **Tres noticias, no quince.** Solo las importantes, con su enlace y por qué pueden afectar a una inversión a largo plazo.
- **Un radar diario.** Compara 11 de las mayores empresas del mundo por su comportamiento en bolsa y por las cuentas que presentan al regulador.
- **Datos que dicen de dónde salen.** Cada informe indica su calidad y qué falta si alguna fuente no responde.
- **IA en casa y comprobada.** Ninguna frase se muestra sin contrastarla antes con su fuente.

## 🤖 Comandos

| Comando | Qué hace |
| --- | --- |
| `!act` | Informe del día: fondo, bolsas, lectura de la IA, noticias y próximas citas económicas |
| `!intact` | Radar: la empresa que más destaca hoy, qué tiene a favor y en contra, y sus cuentas explicadas. Se genera una vez al día |
| `!ayuda` o `!help` | Lista de comandos. Funciona incluso durante un análisis |

Solo responden a la cuenta propietaria del bot, y da igual escribirlos en mayúsculas o minúsculas.

Así empieza un `!act` (cifras inventadas):

```text
Fidelity MSCI World Index Fund P EUR Acc
10,0000 €
Último valor liquidativo publicado, del 15/06/2026

🕒 Bolsas
🟢 OPEN · Nueva York · hasta mar 16 jun, 22:00
🔴 CLOSED · Ámsterdam · hasta mié 17 jun, 09:00

📈 Evolución del fondo
🟢 Último día · +0,20 % (desde 12/06)
🔴 Última semana · −0,50 % (desde 08/06)
🟢 Último mes · +1,50 % (desde 15/05)
```

Mientras el bot está encendido, el estado de las bolsas (**OPEN** o **CLOSED**) se actualiza solo en el último mensaje de cada comando y en el perfil del bot.

## 🧠 Cómo funciona

```mermaid
flowchart LR
    A[Fuentes oficiales<br>y noticias] --> B[Python comprueba<br>y calcula]
    B --> C[Qwen3 8B<br>redacta en local]
    C --> D{¿Lo respalda<br>su fuente?}
    D -- Sí --> E[Informe en Discord]
    D -- No --> F[Se descarta o se usa<br>un texto propio]
    F --> E
    B --> E
```

1. **Python manda en los números.** Comprueba identidad, fecha, moneda y coherencia de cada dato, y hace todos los cálculos.
2. **La IA solo redacta.** No recibe las cifras de la bolsa ni del fondo: lee «sube de forma clara» y lo explica.
3. **Todo se verifica.** Lo que no está respaldado por su fuente no se publica.
4. **Si algo falla, se dice.** El informe continúa con lo demás y avisa de lo que falta.

El bot no predice si la bolsa subirá o bajará: se midió y ningún cálculo acertaba más que decir siempre «sube». Sí estima entre qué valores suele moverse en una semana, y solo mientras esa estimación supere a una referencia sencilla.

## 📊 Fuentes

| Dato | Fuente |
| --- | --- |
| Valor del fondo y cierres de las empresas | [EODHD](https://eodhd.com/), con clave gratuita |
| Bolsa mundial y peso de cada empresa | [iShares](https://www.ishares.com/uk/individual/en/products/251882/), documento oficial del ETF IWDA |
| Cambio entre euro y dólar | [Banco Central Europeo](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html) |
| Cuentas de las empresas | [SEC](https://www.sec.gov/edgar), el regulador de la bolsa de Estados Unidos |
| Agenda económica | Reserva Federal, BCE, BLS y BEA |
| Noticias | Reserva Federal, BCE, bancos centrales de Inglaterra, Japón y Canadá, BIS, BEA, CNBC y The Guardian |
| Opinión y análisis | Aswath Damodaran, A Wealth of Common Sense e Icaria Capital |

El fondo que se sigue es el Fidelity MSCI World Index Fund P EUR Acc (`IE00BYX5NX33`). El ETF IWDA sigue el mismo índice y solo sirve de referencia: nunca se presenta como el precio del fondo.

Las condiciones de uso de cada fuente están resumidas en [docs/decisiones.md](docs/decisiones.md#condiciones-de-uso-de-las-fuentes). Los datos son para uso personal: usa el bot en un canal privado.

## ⚙️ Instalación en Windows

Necesitas [Python 3.13](https://www.python.org/downloads/) de 64 bits, [Git](https://git-scm.com/) y [Ollama](https://ollama.com/). Para que la IA responda en segundos, una tarjeta gráfica con 8 GB.

**1. Descarga el proyecto y sus dependencias**

```powershell
git clone https://github.com/Ikeerzei/WorldMarket-AI.git
cd WorldMarket-AI
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3:8b
Copy-Item .env.example .env
```

**2. Crea el bot en Discord**

En el [portal de desarrolladores](https://discord.com/developers/applications), crea una aplicación, activa **Message Content Intent** e invita al bot a tu servidor con permisos para ver el canal, enviar mensajes e insertar enlaces.

**3. Completa `.env`** en tu equipo y no lo compartas:

```env
DISCORD_TOKEN=token_del_bot
OWNER_ID=tu_id_numerico_de_discord
EODHD_API_KEY=clave_gratuita_de_eodhd
OLLAMA_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3:8b
```

La clave de EODHD se consigue gratis en [su registro](https://eodhd.com/register). El plan gratuito da 20 consultas al día y el bot está ajustado para no pasar de 16 en condiciones normales.

## ▶️ Uso

Haz doble clic en `WorldMarketAI.cmd`. La aplicación tiene tres pestañas, a la izquierda:

- **Inicio:** último valor del fondo que guardó el bot (se renueva con `!act`), si las bolsas están abiertas, y el botón para encender y apagar el bot. Puedes cerrar la ventana sin que el bot se apague.
- **Claude Actions:** cómo el orquestador reparte cada mensaje y qué hace Claude Code con él, dibujado en directo. La vista solo lee archivos de este ordenador y no gasta tokens; el encargo del orquestador añade unos 150 por mensaje.
- **Registro:** historial de encendidos y apagados, y los mensajes del último encendido desde la aplicación.

La ventana se mueve arrastrando la parte de arriba y cambia de tamaño por los bordes. Un doble clic arriba la maximiza, y `F11` la pone a pantalla completa (`Esc` para salir).

El bot responde mientras el ordenador esté encendido. La aplicación necesita WebView2, que Windows 11 ya incluye.

Desde la terminal también funciona, y se detiene con `Ctrl + C`:

```powershell
.\.venv\Scripts\python.exe main.py
```

<details>
<summary><b>🔧 Si algo no funciona</b></summary>

| Problema | Qué revisar |
| --- | --- |
| La ventana dice que el bot no funciona | El motivo aparece en Inicio; la pestaña Registro muestra el detalle |
| Falta `DISCORD_TOKEN` u `OWNER_ID` | Completa ambos en `.env`. `OWNER_ID` es un número |
| El bot no responde | Message Content Intent, permisos del canal y que escribas desde la cuenta propietaria |
| El valor del fondo es antiguo o no está disponible | `.\.venv\Scripts\python.exe tools\validar_real.py nav` indica si falta la clave, no es válida o se han agotado las consultas del día |
| «Radar incompleto» o faltan empresas | Suele ser el límite diario de EODHD o una caída del proveedor. Vuelve a intentarlo más tarde |
| «IA no disponible» | `ollama list` debe mostrar `qwen3:8b`. Si Ollama está cerrado, ábrelo |
| La IA tarda mucho | Otros programas ocupan la memoria gráfica: cierra juegos, fondos animados o navegadores pesados |

Para liberar la memoria del modelo: `ollama stop qwen3:8b`.

</details>

## 🧪 Comprobaciones

```powershell
$env:PYTHON_DOTENV_DISABLED='1'
.\.venv\Scripts\python.exe -m unittest discover -b -s tests -t .
```

Las pruebas usan proveedores simulados y no necesitan credenciales. GitHub Actions las repite en cada subida a `v0.6-dev` y `main`.

| Herramienta | Para qué sirve |
| --- | --- |
| `tools\validar_real.py act` (o `intact`, `nav`) | Ejecuta un comando con datos y Qwen reales, sin Discord ni tus datos |
| `tools\evaluar_ia.py act` (o `intact`) | Mide la calidad de los textos de la IA con casos fijos |
| `tools\evaluar_prevision.py` | Mide con datos reales qué se puede prever de la bolsa |

## 📁 Estructura

```text
main.py       Bot y comandos
app/          Aplicación de escritorio: inicio, Claude Actions y registro
services/     Proveedores, calendarios y generación de los informes
analysis/     Noticias, tendencias, radar y movimiento normal de la bolsa
ai/           Peticiones a Qwen y comprobación de sus textos
database/     SQLite: última respuesta de cada proveedor, informes y radar diario
ui/           Presentación en Discord
tests/        Pruebas automáticas
tools/        Validación con servicios reales
docs/         Estado, decisiones y hoja de ruta
data/         Datos locales, fuera de Git
```

| Documento | Contenido |
| --- | --- |
| [docs/estado.md](docs/estado.md) | Qué funciona y con qué garantías |
| [docs/decisiones.md](docs/decisiones.md) | Por qué se hizo así y qué se descartó |
| [docs/roadmap.md](docs/roadmap.md) | Próximos pasos |
| [CHANGELOG.md](CHANGELOG.md) | Cambios de cada versión |
| [AGENTS.md](AGENTS.md) | Normas de desarrollo |

## 🕰️ Versiones

| Versión | Fecha | Qué aportó |
| --- | --- | --- |
| [**0.5**](https://github.com/Ikeerzei/WorldMarket-AI/releases/tag/v0.5) | 01/01/2027 | Fuentes oficiales, informes rediseñados, IA comprobada frase a frase, bolsas en vivo y aplicación de encendido |
| [0.4](https://github.com/Ikeerzei/WorldMarket-AI/releases/tag/v0.4) | 09/12/2026 | Rediseño de los informes, más noticias y calendarios, y validación de la IA |
| [0.3](https://github.com/Ikeerzei/WorldMarket-AI/releases/tag/v0.3) | 07/12/2026 | Modelo estadístico y análisis de las cuentas de las empresas |
| [0.2](https://github.com/Ikeerzei/WorldMarket-AI/releases/tag/v0.2) | 07/12/2026 | Inteligencia artificial local, datos financieros y radar diario |
| [0.1](https://github.com/Ikeerzei/WorldMarket-AI/releases/tag/v0.1) | 07/12/2026 | Primer bot de Discord con consultas financieras |

El detalle de cada una está en el [historial de cambios](CHANGELOG.md).

## ⚠️ Aviso

Proyecto personal de carácter tecnológico, educativo e informativo. Los datos pueden tener retrasos, errores o limitaciones, y los resultados pasados no garantizan los futuros. No es asesoramiento financiero.

## 👤 Autor

**Iker Saiz Contreras** · estudiante de Desarrollo de Aplicaciones Multiplataforma · [GitHub](https://github.com/Ikeerzei)

Proyecto diseñado y dirigido por su autor, desarrollado con asistencia de inteligencia artificial para la programación, arquitectura, investigación y depuración del código.
