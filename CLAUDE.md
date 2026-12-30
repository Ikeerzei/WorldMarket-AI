@AGENTS.md

## Claude Code

- Habla con Iker en español, de forma directa y sin tecnicismos innecesarios. Iker ve los cambios en VS Code y decide sobre el producto.
- `/validar` comprueba un cambio; `/jornada inicio` y `/jornada fin` sincronizan y guardan el trabajo.
- Trabaja en la conversación principal. Usa el agente `auditor` una sola vez, al terminar un cambio importante. No crees agentes nuevos sin una tarea repetida que lo justifique.
- `.claude/settings.json` desactiva la carga de `.env` y bloquea la lectura de `.env` y `data/`. No lo rodees con otros comandos.
