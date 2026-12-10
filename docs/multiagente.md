# Desarrollo multiagente con Codex

El hilo principal coordina el trabajo. [AGENTS.md](../AGENTS.md) contiene las instrucciones compartidas. Las definiciones nativas de los especialistas están en `.codex/agents/` y `.codex/config.toml` permite hasta tres subagentes abiertos simultáneamente, además del hilo principal.

## Especialistas

| Perfil | Cuándo usarlo |
| --- | --- |
| `software_architect` | Mapear dependencias, comparar diseños y revisar cambios que afecten a varios módulos. |
| `senior_python_developer` | Implementar o corregir comportamiento de Discord.py, servicios, asincronía o SQLite en archivos asignados. |
| `financial_quant_analyst` | Verificar fuentes, vigencia de cotizaciones, rendimientos, indicadores y backtesting. |
| `qa_software_auditor` | Revisar cambios de forma independiente, detectar regresiones y cubrir casos límite. |
| `security_reliability_engineer` | Auditar permisos, privacidad, entradas externas, integridad de datos y recuperación. |
| `ai_performance_engineer` | Medir tiempos de respuesta, revisar el razonamiento de Qwen3 y optimizar Ollama, consultas y cachés. |

## Encargos y revisiones

Da al orquestador un objetivo verificable, el alcance de edición, los casos que debe cubrir y el resultado esperado. Puedes nombrar los perfiles y pedir tareas independientes en paralelo.

> Revisa la validez de las fechas que muestra `!act`. Delega en paralelo en `financial_quant_analyst` la trazabilidad de fuentes y en `qa_software_auditor` la cobertura de sesiones anteriores. Ambos deben trabajar en solo lectura. Espera sus resultados y cita los archivos y las comprobaciones ejecutadas.

El orquestador asigna cada archivo a un único responsable de escritura. El auditor revisa los cambios relevantes, ordena los hallazgos por gravedad y aporta evidencia y correcciones propuestas. El orquestador contrasta los hallazgos, integra las correcciones y repite las comprobaciones afectadas.

Los perfiles heredan el modelo y el nivel de razonamiento del hilo principal por defecto. Elige GPT-6.2 Sol si aparece en tu selector. Al delegar, pide razonamiento alto para una auditoría o investigación compleja y un nivel menor para una consulta acotada, según las opciones del cliente.

## Activación y prueba de delegación

1. Abre la raíz de `WorldMarketAI-v05` en VS Code y confirma que la rama es `v0.5-dev`. La carga de la configuración de proyecto requiere que Codex reconozca el repositorio como de confianza. Respeta las restricciones de permisos del cliente.
2. Abre la barra lateral de Codex desde su icono o desde la paleta con **Codex: Open Codex Sidebar**. Crea un chat nuevo y usa el modo local. Si el cliente sigue usando la configuración anterior, ejecuta **Developer: Reload Window** desde la paleta y vuelve a crear un chat local.
3. Envía la prueba siguiente. Comprueba en la actividad de Codex que se iniciaron dos subagentes y que la herramienta de delegación seleccionó los perfiles solicitados. El nombre visible del hilo acredita únicamente su etiqueta. Abre los hilos para revisar el resultado y el rol efectivo cuando el cliente los muestre.

> Inicia en paralelo dos subagentes nativos, con contexto nuevo, y selecciona sus perfiles personalizados `software_architect` y `qa_software_auditor` en la herramienta de delegación. Pide al primero que identifique en `main.py` el punto de entrada de `!act` y al segundo que cite en `check_project.py` las comprobaciones de registro de comandos. Limita la prueba a esos archivos, en solo lectura. No ejecutes el bot ni importes módulos. Espera a ambos y confirma qué perfiles se seleccionaron. Si tu herramienta solo admite etiquetas para los hilos, informa de la limitación y detén la prueba.

Si la extensión no expone los perfiles y tienes una CLI compatible, inicia una sesión nueva con `codex -C . --sandbox read-only` desde la raíz y repite la prueba. En la CLI, `/subagents` permite consultar los hilos. Si el cliente sigue sin ofrecer un selector de perfiles, el orquestador puede resolver la tarea directamente y dejar constancia de la limitación.

## Validación y continuidad

- Para cambios en la configuración, analiza los TOML con `tomllib` de Python 3.11 o posterior y comprueba los campos frente a la documentación oficial. Usa la prueba de delegación para verificar la carga real. La sintaxis válida por sí sola no demuestra que el cliente haya cargado los perfiles.
- Define los criterios de aceptación e implementa el cambio. El orquestador contrasta la auditoría con el código, ejecuta las comprobaciones locales disponibles con el aislamiento previsto y revisa el diff. [Instrucciones de verificación](../AGENTS.md#verificación-y-entrega)
- Tras la autorización de Iker, haz commit y push a `v0.5-dev`. Revisa en GitHub Actions las comprobaciones del commit. Si fallan, corrige con Codex, repite las comprobaciones afectadas y valida el nuevo commit en CI. [Comprobaciones y registros](../README.md#integración-continua-con-github-actions)
- Registra qué se implementó, qué superó la revisión estática, qué pruebas automatizadas se superaron, qué integraciones reales se probaron y qué aprobó Iker para publicar. Completa en casa las verificaciones de Discord, Ollama, Qwen3, GPU o fuentes en directo que correspondan. Iker aprueba la fusión a `main` después de revisar los resultados.
- Cuando Iker autorice versionar y sincronizar la configuración, usa la rama `v0.5-dev` del repositorio privado en el otro ordenador. Abre esa copia en el cliente local, verifica que contiene `AGENTS.md`, `.codex/config.toml`, `.codex/agents/` y esta guía, y repite la prueba. Git transporta la configuración del proyecto. Mantén en cada equipo sus credenciales, configuraciones privadas y datos locales.

Referencia de OpenAI sobre [subagentes](https://learn.chatgpt.com/docs/agent-configuration/subagents), [configuración por proyecto](https://learn.chatgpt.com/docs/config-file/config-basic) y [extensión de Codex](https://learn.chatgpt.com/docs/codex/ide).
