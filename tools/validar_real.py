"""Ejecuta !act o !intact con proveedores y Qwen reales, sin Discord, .env ni datos propios.

Uso: python tools/validar_real.py act|intact
"""

import argparse
import logging
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

FILTRO_REGISTRO = (
    "CONTEXTO IA", "EVIDENCIAS |", "OLLAMA |", "CLAVES |", "Error", "rechazad", "descartada", "No se pudo", "no almacenado",
)


def redirigir(modulo, **rutas):
    """Falla si el proyecto cambia un nombre, en lugar de escribir en los datos de Iker."""
    for nombre, ruta in rutas.items():
        if not hasattr(modulo, nombre):
            raise RuntimeError(f"{modulo.__name__} ya no define {nombre}; actualiza tools/validar_real.py")
        setattr(modulo, nombre, ruta)


def preparar_entorno(carpeta):
    """Aísla la ejecución antes de importar el proyecto."""
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ.setdefault("OLLAMA_MODEL", "qwen3:8b")
    sys.path.insert(0, str(RAIZ))
    sys.stdout.reconfigure(encoding="utf-8")

    registro = carpeta / "registro.log"
    logging.basicConfig(
        level=logging.INFO, filename=registro, encoding="utf-8", format="%(levelname)s | %(message)s"
    )

    from database import storage
    from services import holdings_data

    redirigir(storage, CARPETA_DATOS=carpeta, RUTA_DB=carpeta / "validacion.db")
    redirigir(holdings_data, DIRECTORIO_DATOS=carpeta, ARCHIVO_CACHE=carpeta / "holdings_cache.json")
    return registro


def generar(comando):
    if comando == "act":
        from services.report_service import generar_informe
        from ui.report_embed import crear_embed

        informe = generar_informe()
        return informe, crear_embed(informe)

    from database.daily_radar import obtener_radar_diario
    from ui.radar_embed import crear_radar_embed

    informe = obtener_radar_diario()
    return informe, crear_radar_embed(informe)


def main():
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("comando", choices=("act", "intact"))
    comando = analizador.parse_args().comando

    carpeta = Path(tempfile.mkdtemp(prefix=f"worldmarket_{comando}_"))
    registro = preparar_entorno(carpeta)
    try:
        informe, embed = generar(comando)
    finally:
        logging.shutdown()
        print("== REGISTRO")
        for linea in registro.read_text(encoding="utf-8").splitlines():
            if any(texto in linea for texto in FILTRO_REGISTRO):
                print(linea[:300])
        print(f"Registro completo: {registro}")

    print("== ERRORES", informe.get("errores") or "ninguno")
    fallidas = [f"{f['fuente']} ({f['error']})" for f in informe.get("estado_fuentes") or [] if f["estado"] != "Correcto"]
    if fallidas:
        print("== FUENTES SIN RESPUESTA", "; ".join(fallidas))

    print("== INFORME", embed.title)
    print(embed.description or "")
    for campo in embed.fields:
        print(f"\n[{campo.name}]\n{campo.value}")
    return 1 if informe.get("errores") else 0


if __name__ == "__main__":
    raise SystemExit(main())
