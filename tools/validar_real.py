"""Ejecuta !act o !intact con proveedores y Qwen reales, sin Discord ni datos propios.

De .env solo toma la clave de EODHD, y no la muestra. Con «nav» comprueba únicamente el valor del
fondo. Los datos se guardan en una carpeta temporal fija: repetir la prueba el mismo día no gasta
más consultas de EODHD, que son 20 diarias. Con «--desde-cero» se empieza de nuevo.

Uso: python tools/validar_real.py act|intact|nav [--desde-cero]
"""

import argparse
import json
import logging
import os
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = Path(tempfile.gettempdir()) / "worldmarket_validacion"
BASE = CARPETA / "validacion.db"

FILTRO_REGISTRO = (
    "OLLAMA |", "IA descartada", "Error", "No se pudo", "no almacenado", "WARNING",
)


def redirigir(modulo, **rutas):
    """Falla si el proyecto cambia un nombre, en lugar de escribir en los datos de Iker."""
    for nombre, ruta in rutas.items():
        if not hasattr(modulo, nombre):
            raise RuntimeError(f"{modulo.__name__} ya no define {nombre}; actualiza tools/validar_real.py")
        setattr(modulo, nombre, ruta)


def preparar_entorno(desde_cero):
    """Aísla la ejecución antes de importar el proyecto."""
    if not os.environ.get("EODHD_API_KEY") and not os.environ.get("PYTHON_DOTENV_DISABLED"):
        os.environ["EODHD_API_KEY"] = dotenv_values(RAIZ / ".env").get("EODHD_API_KEY") or ""
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ.setdefault("OLLAMA_MODEL", "qwen3:8b")
    sys.path.insert(0, str(RAIZ))
    sys.stdout.reconfigure(encoding="utf-8")

    CARPETA.mkdir(exist_ok=True)
    if desde_cero:
        BASE.unlink(missing_ok=True)
    registro = CARPETA / "registro.log"
    logging.basicConfig(
        level=logging.INFO, filename=registro, filemode="w", encoding="utf-8", format="%(levelname)s | %(message)s"
    )

    from database import storage

    redirigir(storage, CARPETA_DATOS=CARPETA, RUTA_DB=BASE)
    return registro


def generar(comando):
    if comando == "act":
        from services.report_service import generar_informe_mercado
        from ui.report_embed import crear_informe_mercado

        informe = generar_informe_mercado()
        return informe, crear_informe_mercado(informe)

    from database.daily_radar import TABLA, obtener_radar_diario
    from database.storage import conectar
    from ui.radar_embed import crear_informe_radar

    with conectar() as conexion:  # Para analizar de nuevo, no repetir el radar de la prueba anterior.
        conexion.execute(TABLA)
        conexion.execute("DELETE FROM radar_diario")
    informe = obtener_radar_diario()
    return informe, crear_informe_radar(informe)


def comprobar_nav():
    from services.fidelity_nav import obtener_fidelity

    try:
        nav = obtener_fidelity()
    except ValueError as error:
        print(f"NAV no disponible: {error}")
        return 1
    print(f"{nav['instrumento']} ({nav['isin']})")
    print(f"{nav['ultimo_valor']} {nav['divisa']} del {nav['fecha_referencia']}, según {nav['proveedor']}: dato {nav['estado_dato']}")
    for plazo, cambio in nav.get("variaciones", {}).items():
        print(f"Variación {plazo}: {cambio['variacion']:+.2f} % desde el {cambio['fecha_base']}")
    return 0


def main():
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("comando", choices=("act", "intact", "nav"))
    analizador.add_argument("--desde-cero", action="store_true", help="olvida los datos de las pruebas anteriores")
    opciones = analizador.parse_args()
    comando = opciones.comando

    registro = preparar_entorno(opciones.desde_cero)
    if comando == "nav":
        return comprobar_nav()
    try:
        informe, tarjetas = generar(comando)
        from services.calendar_data import consultar_bolsas
        from ui.mercado_en_vivo import describir_bolsas, poner_bolsas

        poner_bolsas(tarjetas[0], describir_bolsas(consultar_bolsas()))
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

    for tarjeta in tarjetas:
        print(f"\n== {tarjeta.title}\n{tarjeta.description or ''}")
        for campo in tarjeta.fields:
            print(f"\n[{campo.name}]\n{campo.value}")
        if tarjeta.footer.text:
            print(f"\n({tarjeta.footer.text})")
    (CARPETA / "tarjetas.json").write_text(
        json.dumps([tarjeta.to_dict() for tarjeta in tarjetas], ensure_ascii=False), encoding="utf-8"
    )
    print(f"\nTarjetas para Discord: {CARPETA / 'tarjetas.json'}")
    return 1 if informe.get("errores") else 0


if __name__ == "__main__":
    raise SystemExit(main())
