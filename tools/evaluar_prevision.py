"""Mide, con el histórico real de IWDA, qué se puede prever y qué no.

Compara el rango de movimiento normal con el rango histórico sin ajustar, y la dirección con
decir siempre «sube». Solo consulta Yahoo; no usa Discord, .env ni datos de Iker.

Uso: python tools/evaluar_prevision.py
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def main():
    sys.path.insert(0, str(RAIZ))
    sys.stdout.reconfigure(encoding="utf-8")
    from analysis.quant_forecast import comparar_direccion, estimar_movimiento_normal
    from services.calendar_data import cargar_calendario, sesiones_xams
    from services.market_data import obtener_historial_msci

    datos = obtener_historial_msci()
    fechas = datos["fechas"]
    sesiones = [s.date().isoformat() for s in sesiones_xams(cargar_calendario("XAMS"), fechas[0], fechas[-1])]
    resultado = estimar_movimiento_normal(datos, sesiones)
    print(f"IWDA, del {fechas[0]} al {fechas[-1]}: {len(fechas)} de {len(sesiones)} sesiones")
    if "plazos" not in resultado:
        print("Sin resultado:", resultado["motivo"])
        return 1

    direccion = comparar_direccion(datos, sesiones)
    for nombre, rango in resultado["plazos"].items():
        print(f"\n== Próxim{'a' if nombre == 'semana' else 'o'} {nombre} ({rango['sesiones']} sesiones)")
        if "mejora_pct" in rango:
            desfavorable, favorable = rango["mejora_ic95_pct"]
            print(f"Rango: reúne el {rango['cobertura_pct']:.1f} % de {rango['pruebas']} pruebas "
                  f"({rango['periodos_independientes']} periodos sin solapar); el objetivo es el 80 %")
            print(f"Mejora frente al rango histórico: {rango['mejora_pct']:.1f} % "
                  f"(entre {desfavorable:.1f} % y {favorable:.1f} % con un 95 % de confianza; "
                  f"mejora en {rango['tercios_que_mejoran']} de 3 épocas)")
        if rango["estado"] == "publicable":
            print(f"Se publica: entre {rango['inferior_pct']:+.1f} % y {rango['superior_pct']:+.1f} %")
        else:
            print("No se publica:", rango["motivo"])
        prueba = direccion[nombre]
        print(f"Dirección: acierta el {prueba['aciertos_pct']:.1f} %; decir siempre «sube», el {prueba['siempre_sube_pct']:.1f} %")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
