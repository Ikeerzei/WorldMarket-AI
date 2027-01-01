"""Aviso de Claude Code antes de cada mensaje: pide el encargo a `app/orquestador.py`.

Si algo falla, el mensaje sigue su curso. Solo el código 2 lo detendría, y aquí nunca se usa.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

try:
    from app.orquestador import atender

    atender()
except Exception as error:
    print(f"El orquestador no ha podido preparar el encargo: {type(error).__name__}", file=sys.stderr)
    raise SystemExit(1)
