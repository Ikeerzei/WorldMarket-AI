---
name: jornada
description: Abre o cierra una sesión de trabajo de WorldMarketAI manteniendo sincronizados los dos ordenadores mediante GitHub. Úsalo con "inicio" al empezar, o con "fin" cuando Iker pida guardar, subir o terminar la jornada.
argument-hint: "inicio | fin"
---

## inicio

1. `git fetch origin` y `git status --short --branch`. La rama debe ser `v0.5-dev`.
2. Sin cambios locales y por detrás de GitHub: `git pull --ff-only origin v0.5-dev`. Si hay cambios locales o las ramas han divergido, no toques nada y explica la situación.
3. Comprueba qué hay en este equipo: `.venv`, Ollama y `qwen3:8b`. El PC del instituto puede no tener Python.
4. Resume en pocas líneas el último commit y el siguiente paso de `docs/roadmap.md`.

## fin

1. Revisa `git status --short` y `git diff HEAD`, además de los archivos nuevos. No debe incluir `.env`, `data/`, tokens ni archivos ajenos a la tarea.
2. Si hay cambios de código sin validar, usa `/validar`.
3. Actualiza lo que haya cambiado en `docs/roadmap.md` y `docs/estado.md`, y añade una entrada breve en `CHANGELOG.md`.
4. Propón los archivos y el mensaje del commit. **Pide autorización a Iker** antes de hacer commit y push, salvo que ya la haya dado para estos cambios.
5. Añade los archivos por su nombre, haz commit en `v0.5-dev` y `git push origin v0.5-dev`. Nunca uses `--force` ni toques `main`.
6. Confirma que `git rev-parse HEAD` coincide con `git ls-remote origin refs/heads/v0.5-dev` e informa del resultado.
