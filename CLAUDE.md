@AGENTS.md

## Claude Code

- Habla con Iker en español, de forma directa y sin tecnicismos innecesarios. Iker ve los cambios en VS Code y decide sobre el producto.
- `/validar` comprueba un cambio; `/jornada inicio` y `/jornada fin` sincronizan y guardan el trabajo.
- Trabaja en la conversación principal. Usa el agente `auditor` una sola vez, al terminar un cambio importante. No crees agentes nuevos sin una tarea repetida que lo justifique.
- Usa `Explore` solo para búsquedas amplias de código y `engineering:code-review` para revisiones generales; los cambios importantes de datos, IA, persistencia o seguridad son del `auditor`.
- `.claude/settings.json` desactiva la carga de `.env` y bloquea la lectura de `.env` y `data/`. No lo rodees con otros comandos.

## Al compactar

- Conserva: objetivo y criterios, archivos cambiados y por qué, decisiones y restricciones, comandos de validación con su resultado real, fallos abiertos y hasta tres próximos pasos.
- Descarta: conversación repetida, exploración resuelta, registros en bruto, código duplicado y planes obsoletos.
- Nunca des por superada una prueba no ejecutada ni por cierto un hallazgo dudoso.
