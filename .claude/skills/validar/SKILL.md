---
name: validar
description: Comprueba WorldMarketAI tras un cambio de código. Ejecuta la suite y, si el cambio afecta al informe, los comandos reales con proveedores y Qwen en una base de datos temporal. Úsalo antes de dar por terminada una tarea de código o cuando Iker pida validar.
---

1. Ejecuta la suite completa desde la raíz:

   ```bash
   .venv/Scripts/python.exe -m unittest discover -b -s tests -t .
   ```

   Si algo falla, detente, busca la causa y corrígela antes de seguir.

2. Si el cambio toca `services/`, `analysis/`, `ai/`, `database/` o `ui/`, comprueba el comando afectado con datos reales. Requiere Ollama con `qwen3:8b` y tarda alrededor de un minuto por comando. Ejecuta cada uno en una llamada distinta y nunca a la vez, porque comparten la GPU:

   ```bash
   .venv/Scripts/python.exe tools/validar_real.py act
   .venv/Scripts/python.exe tools/validar_real.py intact
   ```

   No usa Discord ni la base de datos de Iker. El valor del fondo necesita `EODHD_API_KEY`, que Claude no puede leer: sale como no disponible y el comando termina con error. Para comprobarlo, pide a Iker que ejecute `tools\validar_real.py nav` en su terminal.

   Si el cambio afecta a `ai/` o a la selección de noticias, mide también la calidad con los casos fijos (alrededor de un minuto). Todos deben salir correctos, y hay que leer los textos: las reglas no detectan todos los errores:

   ```bash
   .venv/Scripts/python.exe tools/evaluar_ia.py act
   .venv/Scripts/python.exe tools/evaluar_ia.py intact
   ```

3. Lee el informe como lo haría Iker: ¿se contradice, inventa, repite o queda vacío? Que termine sin errores no significa que esté bien.

4. Informa por separado de pruebas automáticas, validación real y lo que no se ha comprobado. Si el resultado cambia la situación de un área, actualiza `docs/estado.md`. En un equipo sin Python u Ollama, di qué falta y no lo des por validado.
