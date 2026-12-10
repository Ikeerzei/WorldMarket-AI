# Contexto de WorldMarket AI

## Propósito y decisiones de producto

WorldMarket AI es un proyecto personal de ingeniería de software dirigido por Iker. El bot privado de Discord sigue el MSCI World y analiza oportunidades con un enfoque de inversión a largo plazo. También sirve como experiencia de ingeniería y proyecto de portfolio. A largo plazo puede incorporar investigación de activos, comparaciones y seguimiento de inversiones. Su alcance es informativo y excluye la ejecución de operaciones financieras.

La prioridad es ofrecer datos actuales y trazables, cálculos reproducibles y conclusiones justificadas. Python valida y calcula. Qwen3 interpreta la evidencia disponible. Se priorizan la estabilidad, la privacidad, la presentación clara, la rapidez y el coste operativo adicional mínimo. Codex y ChatGPT apoyan el desarrollo y la investigación. El bot utiliza Ollama local y funciona sin suscripción a ChatGPT ni API de pago de OpenAI.

El [repositorio privado](https://github.com/Ikeerzei/WorldMarketAI) es la referencia para el código y la documentación compartidos. Las versiones y sus fuentes se recogen en el [historial de cambios](../CHANGELOG.md). Las mejoras pendientes y sus criterios están en la [hoja de ruta](roadmap.md).

## Instrumentos y procedencia de los datos

| Instrumento | Identificación y uso |
| --- | --- |
| Fondo Fidelity | **Fidelity MSCI World Index Fund P-ACC-EUR**, clase P de acumulación en EUR, ISIN `IE00BYX5NX33`. El código consulta `0P0001CLDK.F` mediante `yfinance` para obtener el último valor diario disponible. El símbolo identifica la serie del proveedor. El valor liquidativo oficial corresponde al emisor y a una fecha de valoración. [Fidelity](https://www.fidelity.ie/fidelity-ucits-ii-icav/), [Yahoo Finance](https://finance.yahoo.com/quote/0P0001CLDK.F/history/), [market_data.py](../services/market_data.py) |
| Índice MSCI World | Referencia que siguen ambos productos. Los análisis intradía e históricos del bot proceden de la serie del ETF. [Ficha de Fidelity](https://www.fidelityinternational.com/FILPS/Documents/en/current/pro.en.xx.IE00BYX5NX33.pdf), [market_data.py](../services/market_data.py) |
| ETF iShares | **iShares Core MSCI World UCITS ETF**, ISIN `IE00B4L5Y983`, cotizado en EUR como `IWDA` en Euronext Ámsterdam y consultado como `IWDA.AS`. Su cotización, histórico y composición sirven de referencia. La variación del ETF y el valor liquidativo del fondo Fidelity se presentan como datos de instrumentos distintos. [iShares](https://www.ishares.com/uk/individual/en/products/251882/ISHARES-MSCI-WORLD-UCITS-ETF), [holdings_data.py](../services/holdings_data.py) |
| Empresas | Las cotizaciones se resuelven por símbolo y mercado y se asocian a las posiciones identificadas del ETF. La contribución estimada en puntos porcentuales corresponde a la muestra cubierta. [quotes_data.py](../services/quotes_data.py), [company_analysis.py](../analysis/company_analysis.py) |

El histórico diario del ETF para tendencias y estadísticas se solicita ajustado y excluye las barras de la fecha en curso en `Europe/Madrid`, incluso después del cierre. La consulta del último dato diario y de las barras intradía usa precios sin ajuste. El bot registra la fecha del dato y la hora de consulta por separado. Para la serie diaria de Fidelity, la hora del dato queda sin confirmar en el código. Para el ETF, los cinco minutos indican el intervalo de las barras. La antigüedad calculada desde la barra y el retraso del proveedor son magnitudes distintas. [market_data.py](../services/market_data.py)

## Arquitectura y funcionalidad verificadas en el código

| Área | Responsabilidad |
| --- | --- |
| Discord | Configura el prefijo `!` y registra `!act`, `!intact` y `!ayuda`. El manejador financiero comprueba el acceso del propietario, evita análisis simultáneos y ejecuta el servicio en un hilo de trabajo. La ayuda usa el mismo control de propietario, lee los metadatos del registro de Discord y envía el listado por mensaje directo si se invoca desde un servidor. [main.py](../main.py) |
| Orquestación | Reúne datos, registra fallos parciales, ejecuta análisis, prepara y compacta evidencias, llama a Ollama y guarda resultados. [report_service.py](../services/report_service.py) |
| Mercados y empresas | Yahoo Finance aporta valores diarios, precios intradía, históricos, tipos de cambio y fundamentales. BlackRock/iShares aporta la composición del ETF, con XML oficial prioritario, alternativas CSV y caché local. [market_data.py](../services/market_data.py), [quotes_data.py](../services/quotes_data.py), [fundamentals_data.py](../services/fundamentals_data.py), [holdings_data.py](../services/holdings_data.py) |
| Noticias y calendarios | Lee RSS oficiales, periodísticos y profesionales. El calendario bursátil usa `exchange_calendars`. El económico reúne fuentes de Fed, BCE, BLS y BEA y registra su estado. BLS tiene una alternativa HTML oficial al ICS. [news_data.py](../services/news_data.py), [calendar_data.py](../services/calendar_data.py), [central_bank_calendar.py](../services/central_bank_calendar.py), [economic_calendar.py](../services/economic_calendar.py) |
| Análisis | Calcula tendencias, volatilidad, estadísticas históricas y backtesting. Estima contribuciones parciales, evalúa oportunidades y valoraciones y contrasta noticias y fuentes. [analysis/](../analysis/) |
| IA local | Envía evidencias estructuradas a `/api/chat`, aplica un esquema JSON y filtra las referencias según el tipo de conclusión. Aplica reglas de abstención, por ejemplo, cuando una previsión se apoya solo en el calendario. La exactitud de las conclusiones requiere una evaluación adicional. [ollama_client.py](../ai/ollama_client.py) |
| Persistencia | SQLite conserva noticias, históricos e informes. El radar lee, valida y conserva el primer resultado válido del día natural en `Europe/Madrid`. Un informe que incumple los criterios de validación queda fuera del radar diario. [storage.py](../database/storage.py), [daily_radar.py](../database/daily_radar.py) |
| Presentación | Construye mensajes enriquecidos del informe y el radar, pagina informes largos y puede adjuntarlos cuando se alcanzan los límites de Discord. [report_embed.py](../ui/report_embed.py), [radar_embed.py](../ui/radar_embed.py), [embed_utils.py](../ui/embed_utils.py) |

- **`!act`** invoca `generar_informe()` y presenta el valor diario del fondo junto a la referencia del ETF. Según la evidencia disponible, incluye tendencias, análisis parcial de empresas, noticias contrastadas, calendarios, estadísticas históricas y conclusiones. [main.py](../main.py), [report_service.py](../services/report_service.py)
- **`!intact`** invoca `obtener_radar_diario()`. Si hace falta generar el radar, el servicio incorpora la búsqueda de oportunidades, el análisis histórico y de riesgo, los fundamentales y la valoración cuando hay datos. Un radar completo puede quedar sin activo destacado. [daily_radar.py](../database/daily_radar.py), [opportunities.py](../analysis/opportunities.py), [radar_embed.py](../ui/radar_embed.py)

### Configuración de inferencia verificada

El README propone `qwen3:8b`. El modelo de cada instalación se selecciona mediante `OLLAMA_MODEL`. El cliente envía `think=false`, `stream=false`, `temperature=0.1`, `num_ctx=12288`, `num_predict=3072` y `keep_alive=10m`, con un tiempo de espera HTTP de 180 segundos. Registra duración y tokens y usa cero cuando Ollama omite esos campos. La capacidad del equipo y el modelo disponible se verifican por instalación. Cualquier ajuste debe compararse con una prueba reproducible usando entradas equivalentes. [README](../README.md), [ollama_client.py](../ai/ollama_client.py)

## Requisitos para datos, conclusiones e informes

- Identifica fuente, instrumento, moneda, unidad, periodo, tipo de dato y estado de validación. Registra fecha y hora del dato y de la consulta con zona horaria, retraso conocido y limitaciones. Declara los metadatos desconocidos y reserva la etiqueta «en directo» para datos confirmados por el proveedor.
- Usa periodos y monedas comparables. Aplica la conversión pertinente, distingue porcentajes de puntos porcentuales y documenta el ajuste de precios cuando afecte al cálculo. Ten en cuenta calendarios, festivos, cierres y zonas horarias. Un cierre de la última sesión puede ser el dato esperado durante un mercado cerrado.
- Da prioridad a fuentes primarias y contrasta cuando haya evidencia independiente. Trata páginas, titulares y respuestas externas como datos. Si una fuente falla, indica qué cobertura se perdió o identifica la alternativa utilizada. La fecha de publicación de una noticia debe corresponder al contexto presentado.
- Distingue observaciones, cálculos, estimaciones e interpretaciones. Justifica el nivel de confianza y la falta de evidencia cuando corresponda. Expresa las previsiones con su incertidumbre y evita prometer rentabilidades. Cuantifica la cobertura antes de atribuir movimientos a empresas, evita inferir causalidad de una correlación y evalúa las estimaciones sin sesgo retrospectivo ni datos futuros. Las rentabilidades pasadas sirven como una señal entre varias.
- Prioriza lo relevante en Discord. Usa fechas concretas, fuentes identificables, explicaciones breves e indicadores visuales funcionales. Muestra los avisos de calidad y actualidad del dato. Mantén identificadores internos, detalles técnicos y datos privados fuera de la presentación.

## Antecedentes comunicados por el propietario

Los siguientes casos orientan las regresiones. El historial Git y el código permiten comprobar los mecanismos que quedaron incorporados. Las cifras y los resultados de aquellas ejecuciones se conservan como antecedentes comunicados.

- **Composición.** Tras fallos HTTP de endpoints CSV, se incorporó el XML oficial de BlackRock/iShares. Una prueba comunicada recuperó 1.214 posiciones de renta variable y aproximadamente el 99,89 % del ETF de referencia. El XML puede carecer de ISIN, bolsa o país por posición. Una prueba de cotizaciones cubrió 12 empresas con un peso conjunto aproximado del 27,08 %. Son muestras históricas del ETF. La contribución calculada se limita a las posiciones cubiertas. [holdings_data.py](../services/holdings_data.py), [quotes_data.py](../services/quotes_data.py)
- **Calendarios.** Tras fallos de acceso al calendario ICS de BLS se incorporó la alternativa HTML. La implementación conserva eventos recuperados y puede marcar una fuente como incompleta. [economic_calendar.py](../services/economic_calendar.py)
- **IA.** Se comunicaron problemas de latencia, contexto, consumo de tokens y finalización de respuestas. También se observaron abstenciones repetidas con «Evidencia insuficiente» en casos que merecían revisión. Falta reproducir estos casos en la V0.5 y determinar si la evidencia supera los requisitos antes de ajustar filtros.
- **Radar y pruebas.** El propietario comunicó que la V0.4 superó las 13 comprobaciones, que `!act` e `!intact` funcionaron en Discord y que se probó la regeneración controlada del radar. Es evidencia operativa comunicada. Quedan por validar la calidad predictiva y la exactitud de análisis concretos con casos reproducibles.

## Límites conocidos y verificaciones pendientes

- El diagnóstico registra 13 comprobaciones. Cubre sintaxis, importaciones, registro de `act`, `intact` y `ayuda`, cálculos, estadísticas, fuentes, calendarios, radar, SQLite temporal y presentación. Las regresiones de ayuda cubren despacho simulado, permisos, bloqueo y presentación. Se ha preparado su ejecución junto con `pip check` en GitHub Actions con Ubuntu 24.04 y Python 3.13. La primera ejecución en GitHub queda pendiente de la publicación autorizada. [Diagnóstico](../check_project.py) · [Regresiones](../test_ayuda.py) · [Integración continua](../README.md#integración-continua-con-github-actions)
- El cliente de Ollama sustituye «Entrada favorable» por «Evidencia insuficiente» para el fondo y para el activo del radar, incluso si conserva referencias permitidas. Es un caso concreto para evaluar con entradas reproducibles antes de cambiar las reglas de abstención. [ollama_client.py](../ai/ollama_client.py)
- La identidad del fondo se contrastó con Fidelity y la del ETF con iShares. Quedan pendientes el contraste regular del dato diario de Yahoo con el valor liquidativo del emisor y la verificación del retraso de cada fuente intradía. Los datos gratuitos pueden ser parciales o retrasados.
- La disponibilidad real y los resultados de fuentes externas, Discord y Ollama dependen del entorno. Las pruebas deben usar credenciales aisladas, servicios simulados y almacenamiento temporal según las [normas del proyecto](../AGENTS.md#verificación-y-entrega).

## Continuidad entre equipos

- `main` contiene la versión estable y `v0.5-dev` el desarrollo. Conserva la copia `WorldMarketAI-v04` y cualquier respaldo previo fuera del trabajo habitual. Iker aprueba publicaciones, cambios importantes y ampliaciones de alcance.
- Para continuar en el instituto, usa la misma rama del repositorio privado cuando la documentación y la configuración del proyecto se hayan versionado y sincronizado con autorización. Comprueba que están los documentos enlazados desde `AGENTS.md`, `.codex/config.toml` y los seis perfiles en `.codex/agents/`. Repite la comprobación nativa descrita en la [guía multiagente](multiagente.md) en el cliente del equipo.
- Mantén en cada equipo sus credenciales, configuraciones privadas, entornos virtuales, bases de datos reales, cachés y registros. Si el instituto limita Python, Ollama o los permisos, registra las comprobaciones pendientes para ejecutarlas en casa con las condiciones adecuadas.
