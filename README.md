# 🌍 WorldMarket AI

**V0.5 · versión estable, publicada el 01/01/2027**

Bot privado de Discord, hecho en Python, que sigue un fondo del MSCI World, analiza la actualidad económica y busca oportunidades de inversión a largo plazo. Combina datos financieros, estadística, noticias e inteligencia artificial local.

Proyecto personal en evolución: las novedades se preparan en la rama `v0.5-dev` y pasan a `main` cuando están probadas. El detalle de lo que funciona está en [docs/estado.md](docs/estado.md).

## 🤖 Comandos

Solo responden a la cuenta propietaria del bot. Da igual escribirlos en mayúsculas o minúsculas.

| Comando | Qué hace |
| --- | --- |
| `!act` | Informe del fondo Fidelity MSCI World P EUR Acc: último valor, evolución, estado de las bolsas, situación de la bolsa mundial y cuánto suele moverse, lectura de la IA, noticias importantes y próximas citas |
| `!intact` | Radar diario: selecciona un activo por su comportamiento y sus cuentas, explica por qué destaca, qué tiene a favor y en contra, y resume la empresa en cifras. Conserva el primer resultado completo del día |
| `!ayuda` / `!help` | Lista de comandos. Funciona incluso durante un análisis |

Los informes y el perfil del bot muestran si las bolsas de Nueva York y Ámsterdam están abiertas (**OPEN**) o cerradas (**CLOSED**), y hasta cuándo. Mientras el bot está encendido, el último mensaje de cada comando se actualiza solo.

El fondo Fidelity (`IE00BYX5NX33`) es el activo que se sigue. El ETF `IWDA` se usa solo como referencia de mercado y nunca se presenta como el precio del fondo.

## 🧠 Cómo funciona

1. Python consulta los proveedores y valida identidad, fechas, moneda y cifras.
2. Selecciona las noticias importantes y calcula rentabilidades y estadísticas.
3. Qwen3 8B, ejecutado en local con Ollama, explica las noticias y resume la situación.
4. Cada frase se comprueba contra su fuente; lo que no está respaldado no se muestra.

El bot no predice si la bolsa subirá o bajará. Solo estima entre qué valores suele moverse en una semana, y únicamente mientras esa estimación supere a una referencia sencilla.

Si un proveedor o la IA fallan, el informe continúa e indica qué falta.

## 📊 Fuentes

- **Fondo:** EODHD.
- **Mercado y empresas:** Yahoo Finance e iShares / BlackRock.
- **Organismos:** Reserva Federal, BCE, BLS, BEA, BIS y bancos centrales de Inglaterra, Japón, Canadá y Australia.
- **Medios:** CNBC, The Guardian e Investing.com.
- **Análisis:** Aswath Damodaran, A Wealth of Common Sense, Icaria Capital y Attitude Small Caps.

La disponibilidad depende de cada servicio. Que varias publicaciones coincidan no garantiza que sean ciertas.

## ⚙️ Instalación en Windows

Requiere Python 3.13 de 64 bits, Git y [Ollama](https://ollama.com/).

```powershell
git clone https://github.com/Ikeerzei/WorldMarketAI.git
cd WorldMarketAI
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3:8b
Copy-Item .env.example .env
```

Completa `.env` en tu equipo y no lo compartas:

```env
DISCORD_TOKEN=token_del_bot
OWNER_ID=tu_id_numerico_de_discord
EODHD_API_KEY=clave_gratuita_de_eodhd
OLLAMA_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3:8b
```

La clave de [EODHD](https://eodhd.com/register) sirve para consultar el valor del fondo; el plan gratuito es suficiente. Sus datos son para uso personal: usa el bot en un canal privado.

En el [portal de desarrolladores de Discord](https://discord.com/developers/applications), activa **Message Content Intent**. Al invitar al bot, dale solo permisos para ver el canal, enviar mensajes e insertar enlaces.

## ▶️ Uso

Haz doble clic en `WorldMarketAI.cmd` y pulsa **Encender**. La ventana indica si el bot está conectado y permite apagarlo; puedes cerrarla sin que el bot se apague. Con «Crear icono en el escritorio» se abre como cualquier otro programa.

**Ver a Claude en directo** abre una vista animada de lo que hace Claude Code en este proyecto: qué está haciendo, qué agentes trabajan y por qué paso va. Solo lee los registros que Claude Code guarda en este ordenador: no envía nada ni gasta tokens.

También funciona desde la terminal, y se detiene con `Ctrl + C`:

```powershell
.\.venv\Scripts\python.exe main.py
```

El bot solo responde con el ordenador encendido. Para liberar la memoria del modelo: `ollama stop qwen3:8b`.

| Problema | Qué revisar |
| --- | --- |
| La ventana dice que el bot no funciona | El motivo aparece debajo; «Ver registro» muestra el detalle |
| Falta `DISCORD_TOKEN` u `OWNER_ID` | Completa ambos en `.env`. `OWNER_ID` es un número |
| El bot no responde | Message Content Intent, permisos del canal y que escribas desde la cuenta propietaria |
| El valor del fondo es antiguo o no está disponible | Ejecuta `.\.venv\Scripts\python.exe tools\validar_real.py nav`: indica si falta la clave, no es válida o se han agotado las consultas |
| «IA no disponible» | `ollama list` debe mostrar `qwen3:8b`. Si Ollama está cerrado, ábrelo |
| La IA tarda mucho | Otros programas ocupan la memoria gráfica: cierra juegos, fondos animados o navegadores pesados |
| Faltan noticias o datos | Algún proveedor no ha respondido; el registro indica cuál |

## 🧪 Comprobaciones

```powershell
$env:PYTHON_DOTENV_DISABLED='1'
.\.venv\Scripts\python.exe -m unittest discover -b -s tests -t .
```

Las pruebas usan datos simulados y no necesitan credenciales. Para ejecutar un comando con proveedores y Qwen reales, sin Discord ni tus datos:

```powershell
.\.venv\Scripts\python.exe tools\validar_real.py act
.\.venv\Scripts\python.exe tools\validar_real.py intact
```

Para medir la calidad del análisis de la IA con casos fijos: `.\.venv\Scripts\python.exe tools\evaluar_ia.py act` (o `intact`). Para repetir la evaluación del movimiento normal de la bolsa: `.\.venv\Scripts\python.exe tools\evaluar_prevision.py`.

GitHub Actions repite las pruebas en cada push a `v0.5-dev` y `main`. El resultado aparece en la pestaña **Actions** del repositorio.

## 📁 Estructura

```text
main.py       Bot y comandos
app/          Ventana para encender y apagar el bot, y vista de Claude en directo
services/     Proveedores, calendarios y generación del informe
analysis/     Noticias, tendencias, oportunidades y movimiento normal de la bolsa
ai/           Preparación de evidencias, Qwen y validación de su respuesta
database/     SQLite y radar diario
ui/           Presentación en Discord
tests/        Pruebas automáticas
tools/        Validación con servicios reales
docs/         Estado, decisiones y hoja de ruta
data/         Datos locales, fuera de Git
```

Las normas de desarrollo están en [AGENTS.md](AGENTS.md), los motivos de cada decisión en [docs/decisiones.md](docs/decisiones.md), los próximos pasos en [docs/roadmap.md](docs/roadmap.md) y las versiones en [CHANGELOG.md](CHANGELOG.md).

## Aviso

WorldMarket AI es un proyecto personal de carácter tecnológico, educativo e informativo. Los datos pueden presentar retrasos, errores o limitaciones, y las previsiones no garantizan resultados futuros. No sustituye el asesoramiento financiero profesional.

## Autor

Iker Saiz Contreras

Estudiante de Desarrollo de Aplicaciones Multiplataforma.

Proyecto personal diseñado y dirigido por su autor, desarrollado con asistencia de inteligencia artificial para la programación, arquitectura, investigación y depuración del código.

GitHub: https://github.com/Ikeerzei
