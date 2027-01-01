"""Ejecuta !act o !intact con proveedores y Qwen reales, sin Discord ni datos propios.

De .env solo toma la clave de EODHD, y no la muestra. Con «nav» comprueba únicamente el valor del fondo.

Uso: python tools/validar_real.py act|intact|nav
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

FILTRO_REGISTRO = (
    "OLLAMA |", "IA descartada", "Error", "No se pudo", "no almacenado",
)


def redirigir(modulo, **rutas):
    """Falla si el proyecto cambia un nombre, en lugar de escribir en los datos de Iker."""
    for nombre, ruta in rutas.items():
        if not hasattr(modulo, nombre):
            raise RuntimeError(f"{modulo.__name__} ya no define {nombre}; actualiza tools/validar_real.py")
        setattr(modulo, nombre, ruta)


def preparar_entorno(carpeta):
    """Aísla la ejecución antes de importar el proyecto."""
    if not os.environ.get("EODHD_API_KEY") and not os.environ.get("PYTHON_DOTENV_DISABLED"):
        os.environ["EODHD_API_KEY"] = dotenv_values(RAIZ / ".env").get("EODHD_API_KEY") or ""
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
        from ui.report_embed import crear_informe_mercado

        informe = generar_informe()
        return informe, crear_informe_mercado(informe)

    from database.daily_radar import obtener_radar_diario
    from ui.radar_embed import crear_informe_radar

    informe = obtener_radar_diario()
    return informe, crear_informe_radar(informe)


def comprobar_nav():
    from services.market_data import obtener_fidelity

    try:
        nav = obtener_fidelity()
    except ValueError as error:
        print(f"NAV no disponible: {error}")
        return 1
    print(f"{nav['instrumento']} ({nav['isin_esperado']})")
    print(f"{nav['ultimo_valor']} {nav['divisa']} del {nav['fecha']}, según {nav['proveedor']}")
    print("Últimos valores:", ", ".join(
        f"{dato['fecha_referencia']}: {dato['ultimo_valor']}" for dato in nav["historial_nav"][-6:]
    ))
    print(f"Histórico recibido: {len(nav['historial_nav'])} valores desde {nav['historial_nav'][0]['fecha_referencia']}")
    return 0


def main():
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("comando", choices=("act", "intact", "nav"))
    comando = analizador.parse_args().comando

    carpeta = Path(tempfile.mkdtemp(prefix=f"worldmarket_{comando}_"))
    registro = preparar_entorno(carpeta)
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
    (carpeta / "tarjetas.json").write_text(
        json.dumps([tarjeta.to_dict() for tarjeta in tarjetas], ensure_ascii=False), encoding="utf-8"
    )
    print(f"\nTarjetas para Discord: {carpeta / 'tarjetas.json'}")
    return 1 if informe.get("errores") else 0


if __name__ == "__main__":
    raise SystemExit(main())
