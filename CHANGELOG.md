# Historial de cambios

## V0.5 · En desarrollo

- Rediseño de `!act`. Cabecera compacta con Fidelity e IWDA separados, rentabilidades ajustadas de IWDA con sesiones XAMS contiguas, aporte parcial de empresas y fuentes agrupadas. El calendario queda como evidencia interna. Las claves del mercado mantienen publicaciones y observaciones atribuibles cuando falla la IA.
- Diagnóstico de Ollama diferenciado por tipo de fallo, referencias cuantitativas contrastadas y contexto favorable del fondo sujeto a evidencia. Se incorpora `!help` como alias del centro de ayuda con metadatos dinámicos.
- Corrección de `!ayuda` tras la primera prueba en Discord. Responde en el canal de origen del propietario y registra localmente los fallos de envío. La descripción de `!act` atribuye a Yahoo Finance el valor diario del fondo.
- Fase 6.1 de `!act` (DAT-01 y DAT-02). Un corte común y el calendario XAMS gobiernan la selección del ETF. Se conserva una referencia diaria cuando falta intradía, se comprueba la identidad de cada serie y se muestran procedencia, estado y base de comparación. Iker comunicó la validación en CI.
- Configuración de integración continua con GitHub Actions en Ubuntu 24.04 y Python 3.13. Incluye la comprobación de dependencias, el diagnóstico y las regresiones con datos simulados. El propietario comunicó una primera ejecución satisfactoria.
- Fijación del reloj en la prueba del radar diario para evitar fallos del diagnóstico al cruzar la medianoche en Madrid.
- Incorporación del centro de ayuda `!ayuda`. Lista los comandos anunciados en el registro de Discord y responde al propietario incluso durante un análisis.
- Preparación del entorno de desarrollo multiagente. Se definieron seis perfiles de proyecto y se verificó en Codex la ejecución nativa y simultánea de `software_architect` y `qa_software_auditor`. La prueba consistió en inspecciones independientes de arquitectura y cobertura.
- Consolidación de las instrucciones, la memoria técnica y la [hoja de ruta](docs/roadmap.md) para retomar el desarrollo en otro equipo o conversación. Se fijó `!ayuda` como la primera prioridad de la V0.5.
- Base verificada en Git local al preparar esta documentación. `v0.5-dev` y `main` apuntaban a `66eee7a` y la configuración multiagente estaba sin versionar.

## V0.4 · Estable

El 9 de diciembre de 2026, la PR `#1` integró `v0.4-dev` en `main` mediante `66eee7a`, con los commits `75b49e7` y `d591184`. La referencia para el detalle de cambios es el diff desde `9e991a7` hasta `66eee7a`.

- Rediseño de los informes `!act` e `!intact` y adaptación a los límites de Discord mediante paginación y adjuntos.
- Ampliación de fuentes, filtrado y contraste de noticias. Incorporación de calendarios bursátiles y económicos, con alternativa HTML oficial para BLS.
- Mejora de la obtención, caché y validación de la composición del ETF de referencia. Incorporación de XML oficial y controles en la identificación y consulta de cotizaciones de empresas.
- Preparación de evidencias para Ollama, validación estructurada de sus respuestas y medición de la inferencia.
- Ampliación del radar y validación del almacenamiento diario en SQLite para conservar el primer informe válido.
- Ampliación de `check_project.py` a 13 comprobaciones, incluidas fuentes, calendarios, persistencia y presentación.

El propietario comunicó que las 13 comprobaciones se superaron en la V0.4 y que ambos comandos se probaron en Discord. Esos resultados se registran como antecedentes comunicados. El historial disponible documenta el merge. La eliminación de la rama de origen fue comunicada por el propietario y la consulta de referencias locales solo confirma que actualmente no aparece en ellas.
