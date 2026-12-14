## Estado funcional V0.5 y guía de desarrollo (13/12/2026)

- Se documentaron en `AGENTS.md` la arquitectura comprobada, los flujos principales, las reglas de protección y las verificaciones locales. El nuevo `docs/inventario_funcional_v0.5.md` distingue implementación, pruebas locales y validación real pendiente por cada área.
- Se reflejó el estado local de RSS asíncrono, la evidencia atribuida enviada a Ollama/Qwen, la clasificación prudente de noticias y el despacho de comandos case-insensitive. Estos resultados no afirman disponibilidad real de Discord, Ollama, feeds públicos ni proveedores financieros.
- Validacion final de esta fase: 103 pruebas automatizadas, 40 comprobaciones de `check_project.py`, `pip check` y `git diff --check` pasaron. No se ejecuto CI porque no se creo commit.
- La auditoría global corrigió un timeout individual RSS que empezaba antes de adquirir el semáforo; ahora se calcula al iniciar la consulta y una prueba cubre feeds rápidos que esperaron en cola.
- Validación externa de solo lectura: 19/25 feeds RSS procesados, fallo de identidad exacta de Fidelity en Yahoo y abstención cuantitativa de IWDA por identidad parcial. Ollama/Qwen3 respondió una consulta directa local; no se validaron el cliente completo ni Discord.
- Cierre de validacion externa: consulta RSS focalizada repitio 403 y limites de tamano en algunos feeds; los feeds sin fechas siguieron sin fecha y la redireccion de The Guardian produjo articulos procesables. No se ampliaron limites ni se retiraron fuentes.
- Yahoo no aporta el ISIN de IWDA y la identidad de produccion queda parcial; el motor se abstiene por identidad antes de la evaluacion de sesiones. Como comprobacion adicional, con identidad completa se detectaron huecos en sesiones XAMS abiertas de 2010-12-31 y 2026-03-06; 2015-12-31 fue cierre oficial.
- Se reprodujo el timeout de `analizar_con_ia`: el modelo repetia identificadores de fuente hasta agotar `num_predict`; con `num_ctx=12288` quedaba mayoritariamente en CPU. Se limitaron las referencias a tres y se redujo el contexto solo para `!act` a 8192; Qwen3 8B devolvio JSON valido en ~21 s con noticia sintetica de rumor/negacion. `!intact` conserva el contexto de 12288 y el fallback sigue disponible.
- Decision: pasar a preparacion guiada, no declarar release listo. Faltan autenticacion y revision visual de Discord, respuesta Qwen en el equipo de despliegue, fuente NAV autorizada para Fidelity y cobertura/continuidad suficiente de proveedores. La abstencion actual se debe a identidad parcial de IWDA; la comprobacion con identidad completa tambien exige resolver dos sesiones ausentes.
# Historial de cambios

## Preparacion tecnica para validacion manual (14/12/2026)

- Se declaran `aiohttp`, `pandas` y `urllib3` como dependencias directas usadas por el codigo.
- `OWNER_ID` invalido ahora produce un error de configuracion legible, y su validacion queda cubierta por pruebas.
- README actualizado para Python 3.13, pasos de instalacion en Windows, permisos minimos de Discord y nota sobre versiones de dependencias no fijadas.
- Validacion desde entorno temporal limpio: 104 pruebas, 40 comprobaciones del diagnostico y `pip check` correctos. No se ejecuto CI remota ni autenticacion de Discord.

## Fiabilidad del NAV de Fidelity (V0.5)

- Se exige el ISIN exacto de Fidelity y EUR; se rechazan observaciones del proveedor con mas de siete dias naturales.
- Se guardan observaciones validadas en una tabla SQLite propia. Si falla el proveedor, se muestra el ultimo dato guardado con su antiguedad y sin variacion reciente.
- Los cambios diarios del 20 % o mayores se marcan para revision y no se guardan en la cache. Si no existe cache previa, el importe queda oculto hasta revisarlo. El umbral es una alerta heuristica, no una prueba de precio incorrecto.
- No se aprobo un proveedor alternativo. La confirmacion del emisor, una fuente recurrente con licencia y el retraso de Yahoo siguen pendientes.

## V0.5 Â· En desarrollo

- Sistema de acontecimientos para noticias de `!act`: agrupa titulares por categorÃ­a, similitud mÃ­nima y ventana de 48 horas, etiqueta la repeticiÃ³n Ãºnicamente dentro del lote y no atribuye independencia a los medios. Se diferencian publicaciÃ³n oficial, rumor mencionado y evidencia secundaria sin confirmar. Se aÃ±aden mecanismos econÃ³micos generales para empleo y energÃ­a. El histÃ³rico de IWDA puede mostrar el movimiento entre cierres XAMS anterior y posterior a la publicaciÃ³n cuando identidad, ISIN, EUR, ajuste y calendario estÃ¡n completos; se presenta como asociaciÃ³n temporal, sin causalidad.
- Fortalecimiento de RSS: solo HTTPS pÃºblico, redirecciones limitadas al mismo host, mÃ¡ximo de 1 MB/100 entradas por feed, texto acotado y filtrado de script/style; publicaciÃ³n y actualizaciÃ³n quedan separadas y se rechazan fechas ingenuas, futuras o fuera del corte. Se retirÃ³ el feed de Financial Times por sus condiciones de licencia. Los cambios incluyen pruebas simuladas; no se consultaron feeds reales.

- Incorporado un motor cuantitativo determinista para IWDA ajustado en EUR, con horizontes de 5 y 20 sesiones, validaciÃ³n walk-forward expansiva sin etiquetas solapadas, comparaciÃ³n con deriva cero, MAE/RMSE, exactitud direccional, Brier, fiabilidad diagnÃ³stica, cobertura de intervalos, estabilidad temporal y error en extremos. Rechaza huecos del calendario XAMS y datos fuera de corte. La previsiÃ³n numÃ©rica solo aparece si hay al menos 100 evaluaciones y la mejora supera un bootstrap por bloques con estabilidad en dos de tres segmentos; de lo contrario, `!act` muestra abstenciÃ³n. No genera probabilidades calibradas ni mezcla IWDA con el Ã­ndice o Fidelity.

- Ajuste del informe `!act` al orden vertical aprobado: fondo, mercado, rentabilidades semanales y mensuales, perspectivas cualitativas, conclusiÃ³n, hasta tres publicaciones, fuentes consultadas y actualizaciÃ³n. Se eliminan de la vista principal el momento de entrada, el bloque empresarial aislado y los horizontes predictivos no solicitados. No se muestran probabilidades ni rentabilidades esperadas porque el backtest existente aÃºn no acredita calibraciÃ³n fuera de muestra. La fuente del valor liquidativo de Fidelity sigue siendo Yahoo Finance y no se aÃ±adiÃ³ un fallback financiero sin validaciÃ³n suficiente.
- RediseÃ±o de `!act`. Cabecera compacta con Fidelity e IWDA separados, rentabilidades ajustadas de IWDA con sesiones XAMS contiguas, aporte parcial de empresas y fuentes agrupadas. El calendario queda como evidencia interna. Las claves del mercado mantienen publicaciones y observaciones atribuibles cuando falla la IA.
- DiagnÃ³stico de Ollama diferenciado por tipo de fallo, referencias cuantitativas contrastadas y contexto favorable del fondo sujeto a evidencia. Se incorpora `!help` como alias del centro de ayuda con metadatos dinÃ¡micos.
- CorrecciÃ³n de `!ayuda` tras la primera prueba en Discord. Responde en el canal de origen del propietario y registra localmente los fallos de envÃ­o. La descripciÃ³n de `!act` atribuye a Yahoo Finance el valor diario del fondo.
- Fase 6.1 de `!act` (DAT-01 y DAT-02). Un corte comÃºn y el calendario XAMS gobiernan la selecciÃ³n del ETF. Se conserva una referencia diaria cuando falta intradÃ­a, se comprueba la identidad de cada serie y se muestran procedencia, estado y base de comparaciÃ³n. Iker comunicÃ³ la validaciÃ³n en CI.
- ConfiguraciÃ³n de integraciÃ³n continua con GitHub Actions en Ubuntu 24.04 y Python 3.13. Incluye la comprobaciÃ³n de dependencias, el diagnÃ³stico y las regresiones con datos simulados. El propietario comunicÃ³ una primera ejecuciÃ³n satisfactoria.
- FijaciÃ³n del reloj en la prueba del radar diario para evitar fallos del diagnÃ³stico al cruzar la medianoche en Madrid.
- IncorporaciÃ³n del centro de ayuda `!ayuda`. Lista los comandos anunciados en el registro de Discord y responde al propietario incluso durante un anÃ¡lisis.
- PreparaciÃ³n del entorno de desarrollo multiagente. Se definieron seis perfiles de proyecto y se verificÃ³ en Codex la ejecuciÃ³n nativa y simultÃ¡nea de `software_architect` y `qa_software_auditor`. La prueba consistiÃ³ en inspecciones independientes de arquitectura y cobertura.
- ConsolidaciÃ³n de las instrucciones, la memoria tÃ©cnica y la [hoja de ruta](docs/roadmap.md) para retomar el desarrollo en otro equipo o conversaciÃ³n. Se fijÃ³ `!ayuda` como la primera prioridad de la V0.5.
- Base verificada en Git local al preparar esta documentaciÃ³n. `v0.5-dev` y `main` apuntaban a `66eee7a` y la configuraciÃ³n multiagente estaba sin versionar.

## V0.4 Â· Estable

El 9 de diciembre de 2026, la PR `#1` integrÃ³ `v0.4-dev` en `main` mediante `66eee7a`, con los commits `75b49e7` y `d591184`. La referencia para el detalle de cambios es el diff desde `9e991a7` hasta `66eee7a`.

- RediseÃ±o de los informes `!act` e `!intact` y adaptaciÃ³n a los lÃ­mites de Discord mediante paginaciÃ³n y adjuntos.
- AmpliaciÃ³n de fuentes, filtrado y contraste de noticias. IncorporaciÃ³n de calendarios bursÃ¡tiles y econÃ³micos, con alternativa HTML oficial para BLS.
- Mejora de la obtenciÃ³n, cachÃ© y validaciÃ³n de la composiciÃ³n del ETF de referencia. IncorporaciÃ³n de XML oficial y controles en la identificaciÃ³n y consulta de cotizaciones de empresas.
- PreparaciÃ³n de evidencias para Ollama, validaciÃ³n estructurada de sus respuestas y mediciÃ³n de la inferencia.
- AmpliaciÃ³n del radar y validaciÃ³n del almacenamiento diario en SQLite para conservar el primer informe vÃ¡lido.
- AmpliaciÃ³n de `check_project.py` a 13 comprobaciones, incluidas fuentes, calendarios, persistencia y presentaciÃ³n.

El propietario comunicÃ³ que las 13 comprobaciones se superaron en la V0.4 y que ambos comandos se probaron en Discord. Esos resultados se registran como antecedentes comunicados. El historial disponible documenta el merge. La eliminaciÃ³n de la rama de origen fue comunicada por el propietario y la consulta de referencias locales solo confirma que actualmente no aparece en ellas.
