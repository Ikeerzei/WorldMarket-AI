# Inventario funcional de WorldMarketAI V0.5

**Corte documental:** 14 de diciembre de 2026. **Rama observada:** `v0.5-dev`. Este inventario refleja codigo local, pruebas ejecutadas y resultados de esta fase. Se conservaron los cambios locales; no se leyo `.env`, bases de datos reales ni credenciales.

## Cómo leer los estados

- **Implementada:** existe en el código. No implica que funcione en el proveedor real.
- **Probada localmente:** además de existir, pruebas pertinentes pasaron con datos controlados, mocks o un servidor local.
- **Validada con datos o servicios reales:** se probó con el proveedor o la instalación real y se dispone de evidencia de esta versión. Los antecedentes comunicados de versiones anteriores se identifican como tales.
- **Pendiente de integración:** falta enlazar una pieza implementada al flujo de producto.
- **Pendiente de validación:** código implementado, pero falta una demostración suficiente del comportamiento o integración objetivo.
- **No implementada:** trabajo del alcance aprobado que aún no existe.

La implementación y la validación se indican por separado cuando hace falta. Para V0.5 no se debe inferir validación de proveedor real a partir de las pruebas locales.

## Resumen

| Área | Estado local | Validación real actual | Evidencia principal |
| --- | --- | --- | --- |
| Bot y comandos | Implementados y probados localmente | Despacho case-insensitive y grupos no probados en una conexión real de Discord | `main.py`, `test_ayuda.py` |
| `!act` y `!intact` | Implementados; regresiones locales y cliente real Qwen probado | !act responde con evidencia sintetica en ~21 s; Discord y renderizado real pendientes | `services/report_service.py`, `ai/ollama_client.py`, `ui/report_embed.py` |
| Datos financieros y Fidelity | Implementados; clase exacta confirmada por el emisor | Yahoo no expone el ISIN en los metadatos de `0P0001CLDK.F`; el servicio no acepta un NAV de ese alias | `services/market_data.py`, `services/fidelity_nav.py`, `test_mercado.py` |
| Motor cuantitativo | Historico real de IWDA y cruce oficial ticker/ISIN | Produccion se abstiene por identidad parcial (Yahoo no aporta ISIN); una evaluacion adicional con identidad completa encontro dos sesiones XAMS abiertas ausentes, sin metricas OOS | `analysis/quant_forecast.py`, `test_quant_forecast.py` |
| Noticias y RSS | 19 de 25 feeds procesados (76 %); subconjunto problematico reconsultado | 4 respuestas 403 y 2 feeds mayores de 1 MB se repitieron; cobertura y fechas completas pendientes | `services/news_data.py`, `test_news_data.py` |
| Eventos y clasificación de evidencia | Implementados con reglas heurísticas y probados localmente | Exactitud editorial en noticias reales requiere evaluación adicional | `analysis/news_language.py`, `analysis/news_events.py`, `analysis/source_validation.py` |
| Ollama/Qwen | Cliente real probado con caso sintetico | Respuesta JSON valida en ~21 s tras acotar referencias y contexto; requiere validacion de usuario/Discord | `ai/ollama_client.py`, `test_ollama.py` |
| Persistencia | SQLite implementada y probada con almacenamiento controlado | No se validó la base privada/local del propietario | `database/`, `test_mercado.py` |
| Release V0.5 | En desarrollo local | CI de este estado, pruebas reales y publicación pendientes | `docs/roadmap.md`, `.github/workflows/ci.yml` |

## Inventario detallado

### 1. Bot de Discord, comandos y permisos

- **Función:** `main.py` crea un bot con prefijo `!`; registra `!act`, `!intact` y `!ayuda`, con alias `!help`. Los comandos financieros requieren el propietario y comparten un bloqueo que evita análisis simultáneos. Comandos raíz, alias, grupos y subgrupos heredan comparación case-insensitive mediante clases de bot/grupo.
- **Implementación:** Implementada.
- **Validación:** Probada localmente. `test_ayuda.py` usa despacho real de discord.py, prueba variantes de capitalización, alias de grupo/subgrupo, argumento conservado, raíz, desconocido y mensaje normal. Los grupos de prueba son dinámicos; la aplicación actualmente no registra grupos de producto.
- **Pendiente:** Repetir despacho, permisos, intents y mensajes con el bot conectado a Discord. No hay slash commands registrados en el código revisado.

### 2. Ayuda e interacción

- **Función:** `!ayuda`/`!help` generan páginas desde el registro de comandos y metadatos de ayuda; el propietario puede pedir ayuda durante un análisis. Errores de envío se registran.
- **Implementación:** Implementada.
- **Validación:** Probada localmente en `test_ayuda.py`, incluidas llamadas simuladas de envío, permisos, canal/contexto, paginación y despacho.
- **Pendiente:** Revisión visual en una instancia real, especialmente el alias y la apariencia del embed actual.

### 3. Informe `!act`

- **Función:** `services/report_service.py` coordina calendario, Fidelity, IWDA, históricos, composición/empresas, noticias, análisis, Qwen y presentación. Python valida cifras y referencias; se conserva una alternativa determinista cuando la IA falla. `ui/report_embed.py` construye la vista vertical con observaciones, rentabilidades históricas comparables, perspectivas, conclusión, noticias, fuentes y actualización.
- **Implementación:** Implementada.
- **Validación:** Probada localmente en `test_analisis_mercado.py`, `test_mercado.py`, `test_ollama.py`, diagnóstico y suite completa. Los servicios externos se simulan; no constituye prueba en Discord ni consulta de mercado real.
- **Pendiente:** Validar el flujo y la presentación en Discord real y repetir con datos/proveedores reales; verificar latencias y recuperación parcial bajo servicios activos.

### 4. Datos financieros, instrumentos y Fidelity

- **Función:** `services/market_data.py` consulta mediante `yfinance` series del Fidelity MSCI World Fund (`0P0001CLDK.F`), IWDA (`IWDA.AS`) y datos intradía/históricos, comprobando metadatos, moneda, fechas y corte. `services/holdings_data.py` recupera composición de iShares/BlackRock y utiliza alternativas/caché. `services/quotes_data.py` resuelve posiciones y cotizaciones; `services/fundamentals_data.py` recopila fundamentales. `services/fidelity_nav.py` valida ISIN, EUR, antigüedad y anomalías y usa SQLite como fallback del último NAV validado.
- **Implementación:** Implementada.
- **Identidad:** La ficha oficial de Fidelity del 30/11/2026 confirma Fidelity MSCI World Index Fund P-ACC-Euro, ISIN `IE00BYX5NX33`, clase EUR acumulativa y ticker primario `FIWPAE`. [Ficha oficial](https://www.fidelityinternational.com/FILPS/Documents/en/current/ret.en.gb.IE00BYX5NX33.pdf). En Yahoo, la consulta real de `0P0001CLDK.F` no devolvio el metadato ISIN; por seguridad, el servicio rechazo el NAV y su fecha. Una pagina publica de UNIQA alimentada por FactSet mostro 14,05 EUR con fecha 10/12/2026 para el ISIN, pero no se verificaron API ni permiso de redistribucion, por lo que no se integra. [Pagina FactSet/UNIQA](https://uniqa-flv.factsetdigitalsolutions.com/index.php?_t=1788307200026&id=161&isin=IE00BYX5NX33&pdfid=&r=display%2FoverviewTab).
- **Pendiente:** Yahoo no certifica aquí NAV diario oficial, fecha de valoración, hora ni demora. Falta proveedor recurrente alternativo autorizado. No se validó redistribución/licencia de todas las fuentes.

### 5. Motor de previsiones cuantitativas

- **Función:** `analysis/quant_forecast.py` evalúa IWDA ajustado en EUR como proxy, horizontes de 5 y 20 sesiones XAMS, walk-forward temporal, errores, comparaciones y bootstrap. Exige identidad/datos/calendario y se abstiene si no cumple los umbrales configurados. Python calcula; Qwen puede explicar la evidencia y la UI aplica abstención.
- **Implementación:** Implementada.
- **Validacion:** Pruebas deterministas en `test_quant_forecast.py`. Yahoo devolvio 4.406 sesiones del 25/09/2009 al 11/12/2026, EUR y ajustado, pero no aporta ISIN en los metadatos y la identidad de produccion queda parcial; el motor se abstiene por identidad. Una evaluacion adicional, tras completar la identidad, detecto sesiones XAMS abiertas ausentes el 2010-12-31 y el 2026-03-06; el 2015-12-31 fue un cierre oficial mal marcado por `exchange_calendars`. No se calcularon metricas fuera de muestra. Retraso del proveedor desconocido.
- **Pendiente:** Completar/corregir la serie ajustada del proveedor y su identificacion verificable antes de evaluar metricas OOS. Se conservan los criterios actuales; no publica probabilidades calibradas.

### 6. Noticias y transporte RSS

- **Función:** `services/news_data.py` usa `aiohttp` y `feedparser`; mantiene feeds configurados, timeout por feed, deadline global, concurrencia acotada, cancelación y resultados parciales. Valida HTTPS y host, resuelve con un resolver que rechaza cualquier dirección no global, limita redirecciones al mismo host, el tamaño (1 MB), entradas (100), y procesa errores/fuentes malformadas.
- **Implementación:** Implementada.
- **Validacion:** Pruebas RSS locales con servidor controlado, DNS y cancelacion. Consulta inicial: 19/25 (76 %) correctos y 169 noticias finales. En la consulta focalizada, cuatro feeds repitieron 403; dos superaron 1 MB; Bank of Japan devolvio XML valido sin entradas. The Guardian fue procesable tras redireccion y entrego 40 articulos con fecha. Cuatro feeds siguieron sin fecha. No hubo timeout individual ni deadline global agotados; los 403 se observaron dos veces, no demuestran indisponibilidad permanente.
- **Pendiente:** Disponibilidad sostenida, contenido, frecuencia, licencia, alcance geografico y retraso real. Algunas publicaciones carecian de fecha.

### 7. Acontecimientos, fuentes y estados de afirmación

- **Función:** `analysis/news_analysis.py` clasifica publicaciones y relevancia; `analysis/source_validation.py` compara publicaciones y atribuye procedencia; `analysis/news_language.py` etiqueta menciones de rumor, negación comunicada, contradicción y posible apoyo parcial; `analysis/news_events.py` agrupa publicaciones del lote y puede medir movimiento temporal de IWDA sin atribuir causalidad. `analysis/market_insights.py` prepara claves de mercado.
- **Implementación:** Implementada mediante heurísticas y evidencia atribuida.
- **Validación:** Pruebas locales en `test_news_events.py`, `test_news_event_insights.py`, `test_analisis_mercado.py` y `test_ollama.py`. El caso de corroboración parcial requiere frases explícitas de apoyo; coincidencia temática, repetición y republicación no demuestran hechos o independencia.
- **Limitación:** Clasificación léxica; puede abstenerse ante paráfrasis o no reconocer matices lingüísticos. Requiere evaluación editorial con casos reales etiquetados antes de afirmar exactitud general.

### 8. Integración de Ollama/Qwen

- **Función:** `ai/ollama_client.py` envía el prompt y evidencias JSON a `/api/chat`, aplica el esquema de respuesta, valida referencias y limita afirmaciones a la evidencia. `ai/evidence_validation.py` verifica cifras, rentabilidades, fuentes y textos respaldados.
- **Implementación:** Implementada.
- **Validación:** Probada localmente en `test_ollama.py`. Un spy en `requests.Session.post` inspecciona el payload justo antes del envío y cubre rumor no verificado, negación atribuida, contradicción título/cuerpo, publicaciones relacionadas, incertidumbre, atribuciones y apoyo parcial/no apoyo. El cliente también tiene mocks de estados HTTP, timeout y error de modelo.
- **Validacion adicional:** `analizar_con_ia` ejecuto Qwen3 8B con dos noticias sinteticas claramente identificadas como ficticias, una no verificada y otra con una negacion comunicada. El cliente devolvio JSON valido en unos 21 s; el modelo indico que las simulaciones no tenian valor informativo y no genero claves de mercado. La salida fue evaluable y mantuvo la incertidumbre. No se genero el informe completo ni se validaron datos privados, Discord o proveedores financieros en vivo.
- **Pendiente:** Validacion visual y prueba autenticada en un servidor de Discord de pruebas; revisar mas casos reales etiquetados. Con `num_ctx=12288`, la llamada excedio 180 s. Se comprobo que el decodificador repetia identificadores hasta agotar `num_predict`; referencias limitadas a tres y `num_ctx=8192` en `!act` produjeron salida valida. `!intact` conserva `num_ctx=12288`. El fallback determinista sigue cubierto por pruebas.

### 9. Persistencia y almacenamiento

- **Función:** `database/storage.py` crea SQLite local para noticias, históricos, informes y NAV Fidelity. `database/daily_radar.py` valida y persiste el primer radar diario completo en `Europe/Madrid`, y recupera datos guardados cuando son válidos.
- **Implementación:** Implementada.
- **Validación:** Pruebas de almacenamiento, cache, recuperación y errores en `test_mercado.py` y `check_project.py`, con ubicaciones temporales/ficticias. No se abrió ni comprobó una base real.
- **Pendiente:** La ruta real de datos es local y está ignorada por Git; su respaldo, migración y operación en la instalación no se validaron en esta revisión.

### 10. Configuración y seguridad

- **Función:** Variables en `.env.example`; `python-dotenv` carga configuración en `main.py` y cliente Ollama. `main.py` limita comandos financieros al propietario. `.gitignore` excluye `.env`, bases, logs, entornos virtuales y datos. Feeds externos pasan validación de URL/DNS y las instrucciones externas se tratan como datos.
- **Implementación:** Implementada.
- **Validación:** `check_project.py` se ejecutó con `PYTHON_DOTENV_DISABLED=1`; los tests no requieren tokens. Pruebas locales cubren permisos y SSRF de RSS.
- **Pendiente:** No se auditó configuración real ni credenciales; no se probó la configuración privada/portal de Discord ni endpoints externos autenticados.

#### Guia de validacion manual de Discord

- Variables locales: `DISCORD_TOKEN` y `OWNER_ID` (ID numerico del propietario), documentadas en `.env.example`. No compartir el token ni guardarlo en Git.
- En Discord Developer Portal, habilitar el privileged **Message Content Intent**. El codigo activa `intents.message_content`; los demas intents son los predeterminados.
- Invitar el bot a un servidor privado de pruebas con permisos minimos de ver canal, enviar mensajes y enlaces/embed. No conceder Administrator.
- Arrancar desde la raiz con `.venv\Scripts\python.exe main.py`. Comprobar `!act`, `!ACT`, `!InTaCt`, `!AYUDA` y `!Help`, el canal de respuesta y el embed; solo el `OWNER_ID` configurado debe recibir respuesta.
- Esta guia no acredita autenticacion; no se ejecuto login ni se enviaron mensajes en este entorno.

### 11. Logging y errores

- **Función:** Logging estándar y captura de fallos por servicio; `services/report_service.py` puede continuar con datos parciales y el cliente Ollama clasifica configuración, conexión, timeout, respuesta incompleta y esquema inválido.
- **Implementación:** Implementada.
- **Validación:** Casos simulados en `test_ollama.py`, `test_mercado.py`, `test_ayuda.py` y diagnósticos.
- **Pendiente:** No hay una prueba de operación continua ni medición end-to-end con feeds, proveedor, Discord y Ollama activos. `debug.log`/logs locales no forman parte de validación revisada.

### 12. Pruebas y estado de validación

- **Implementación:** `unittest` y `check_project.py` cubren análisis, finanzas, comandos, Qwen, RSS, cuantitativo, eventos, almacenamiento y UI.
- **Validacion local:** En entorno temporal limpio: suite completa, 104 pruebas pasaron; `check_project.py`, 40 comprobaciones pasaron; `pip check`, sin dependencias rotas. `git -c core.whitespace=cr-at-eol diff --check` se comprobo tras los cambios. La CI remota no se ejecuto.
- **Limitacion:** El workflow CI existe, pero este estado local sin commit no tiene resultado CI asociado. La variante de `git diff --check` con CRLF se registra arriba.

### 13. Documentación, alcance y lanzamiento

- **Función:** README de usuario, contexto de proyecto, hoja de ruta, CHANGELOG, `AGENTS.md` e inventario funcional.
- **Estado:** Implementacion local lista para pasar a preparacion de lanzamiento y validacion guiada; no hay release ni validacion completa de Discord. La rama contiene cambios sin commit.
- **Pendientes dentro de la preparacion de V0.5:** autenticacion y prueba visual en Discord, respuesta Qwen en el equipo de despliegue, confirmar proveedor de NAV y cobertura de fuentes, y ejecutar CI sobre un commit autorizado. La abstencion cuantitativa por dos sesiones reales ausentes se acepta como comportamiento seguro.
- **Funciones futuras/no incluidas en el alcance actual:** `!analizar` y `!comparar` figuran en la hoja de ruta como futuras; `!cartera` está pendiente de aprobación. No están implementadas y no se incorporan a este inventario como requisitos de V0.5.

## Flujo y dependencias

`!act` → `services/report_service.py` → servicios de mercado/calendario/noticias → análisis determinista y contraste de fuentes → preparación/compactación de evidencia → `ai/ollama_client.py` → validación de respuesta → `ui/report_embed.py` → Discord. `!intact` consulta/valida `database/daily_radar.py` y, si hace falta, genera el informe. Los feeds usan `aiohttp` y `feedparser`; el cliente Ollama usa `requests`; datos financieros usan `yfinance` y `pandas`; SQLite es de biblioteca estandar. `aiohttp`, `pandas` y `urllib3` estan declaradas como dependencias directas.

## Decisión de cierre

La base funcional y las regresiones locales estan verificadas. Se puede pasar a preparar el lanzamiento de V0.5 mediante validacion guiada, pero no declarar lanzamiento listo hasta probar Discord y confirmar las condiciones de datos financieros. Fidelity carece de NAV diario automatizable con autorizacion verificada; el motor de produccion se abstiene por identidad parcial de IWDA; con identidad completa, dos huecos XAMS tambien impiden evaluar el pronostico. RSS es parcial. Suite en entorno temporal limpio: 104 pruebas; `check_project.py`: 40 comprobaciones; `pip check` y `git diff --check` pasan. CI y publicacion no se ejecutaron.
