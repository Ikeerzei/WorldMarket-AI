"""Qué grandes empresas han empujado más la bolsa mundial en la última sesión de Nueva York."""

import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from services import eodhd, ishares
from services.calendar_data import NUEVA_YORK, sesiones
from services.empresas import EMPRESAS


MAX_DIAS_COMPOSICION = 7
MINIMO_EMPRESAS = 8  # Con menos, las que más suman o restan podrían ser otras.
DIFERENCIA_ADMITIDA = 0.01  # Entre el cierre de EODHD y el precio de iShares del mismo día.

logger = logging.getLogger(__name__)


def buscar_posiciones(empresa, posiciones):
    """Las clases de acciones de una empresa dentro de IWDA, reconocidas por su ticker y su nombre."""
    return [
        posicion
        for ticker, nombre in empresa.posiciones
        for posicion in posiciones
        if posicion["ticker"] == ticker and str(posicion["nombre"]).upper().startswith(nombre)
    ]


def contrastar_precio(empresa, cierres, fondo):
    """Comprueba que EODHD e iShares dan el mismo precio el día de la composición.

    Son dos fuentes independientes: si no coinciden, una de las dos habla de otra acción.
    """
    posicion, fecha = next(iter(buscar_posiciones(empresa, fondo["posiciones"])), None), fondo["fecha_posiciones"]
    # Si Nueva York no abrió ese día, iShares usa el cierre anterior.
    dia = max((dia for dia in cierres if dia <= fecha), default=None) if max(cierres) >= fecha else None
    if posicion is None or posicion["precio_usd"] is None or dia is None:
        raise ValueError(f"No se puede contrastar el precio de {empresa.nombre} con iShares")
    if abs(cierres[dia][0] / posicion["precio_usd"] - 1) > DIFERENCIA_ADMITIDA:
        raise ValueError(f"El precio de {empresa.nombre} no coincide con el de iShares")


def obtener_impacto_empresas(corte=None):
    """Aportación de cada empresa a la bolsa mundial: su peso por lo que ha variado su acción.

    Las variaciones son en dólares, la moneda en la que cotizan: así «sube» significa lo mismo
    que en cualquier otro medio, sin mezclar el cambio del euro.
    """
    corte = corte or datetime.now(timezone.utc)
    fondo = ishares.obtener_fondo(corte)
    if corte.date() - date.fromisoformat(fondo["fecha_posiciones"]) > timedelta(days=MAX_DIAS_COMPOSICION):
        raise ValueError("La composición de IWDA es demasiado antigua")

    def medir(empresa):
        try:
            cierres = eodhd.obtener_cierres(empresa.simbolo, corte)
            contrastar_precio(empresa, cierres, fondo)
            anterior, ultima = list(cierres)[-2:]
            if sesiones(NUEVA_YORK, anterior, ultima) != [anterior, ultima]:
                raise ValueError(f"Falta la sesión anterior de {empresa.nombre}")
        except ValueError as error:
            logger.warning("Empresa descartada: %s", error)
            return None
        variacion = (cierres[ultima][1] / cierres[anterior][1] - 1) * 100
        peso = sum(posicion["peso"] for posicion in buscar_posiciones(empresa, fondo["posiciones"]))
        return {
            "nombre": empresa.nombre, "simbolo": empresa.simbolo, "peso": peso, "variacion_pct": variacion,
            "contribucion_pp": peso * variacion / 100, "periodo": (anterior, ultima),
        }

    with ThreadPoolExecutor(max_workers=3) as ejecutor:
        medidas = [medida for medida in ejecutor.map(medir, EMPRESAS) if medida]

    # Solo se comparan las que tienen la misma última sesión.
    periodos = Counter(medida["periodo"] for medida in medidas)
    periodo = max(periodos, key=lambda periodo: (periodos[periodo], periodo), default=None)
    comparables = sorted(
        (medida for medida in medidas if medida["periodo"] == periodo), key=lambda medida: medida["contribucion_pp"], reverse=True,
    )
    if len(comparables) < MINIMO_EMPRESAS:
        raise ValueError(f"Solo hay precios comparables de {len(comparables)} de {len(EMPRESAS)} empresas")
    return {
        "periodo_analizado": list(periodo),
        "empresas_analizadas": len(comparables),
        "empresas_totales": len(EMPRESAS),
        "peso_analizado": sum(medida["peso"] for medida in comparables),
        "mayores_subidas": [medida for medida in comparables if medida["contribucion_pp"] > 0],
        "mayores_bajadas": [medida for medida in reversed(comparables) if medida["contribucion_pp"] < 0],
        "fecha_composicion": fondo["fecha_posiciones"],
        "fuente_composicion": ishares.PAGINA,
    }
