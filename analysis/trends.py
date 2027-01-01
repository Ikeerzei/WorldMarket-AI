"""Rentabilidad y oscilaciones recientes de la bolsa mundial.

La rentabilidad se mide en euros, como el fondo de Iker. Las oscilaciones, en dólares, la moneda
del índice: el cambio del BCE se fija a otra hora y añadiría movimientos que no son de la bolsa.
"""

import math
import statistics

from analysis.plazos import variaciones


PLAZOS = ("semanal", "mensual", "anual")
SESIONES_RECIENTES, SESIONES_ANO = 20, 252


def volatilidad_anual(valores, sesiones):
    """Oscilación típica de los rendimientos diarios, llevada a un año.

    `valores` asocia cada día con su valor. El salto de un hueco reúne el movimiento de varios
    días: contarlo como uno la exageraría, así que se omite.
    """
    rendimientos = [
        valores[dia] / valores[anterior] - 1
        for anterior, dia in zip(sesiones, sesiones[1:]) if anterior in valores and dia in valores
    ]
    return statistics.stdev(rendimientos) * math.sqrt(SESIONES_ANO) * 100 if len(rendimientos) > 1 else None


def analizar_tendencias(historial):
    sesiones = historial["sesiones"]
    en_dolares = dict(zip(historial["fechas"], historial["precios_usd"]))
    return {
        "rentabilidades": variaciones(dict(zip(historial["fechas"], historial["precios"])), PLAZOS),
        "volatilidad_anualizada": volatilidad_anual(en_dolares, sesiones[-SESIONES_RECIENTES - 1:]),
        "volatilidad_ultimo_ano": (
            volatilidad_anual(en_dolares, sesiones[-SESIONES_ANO - 1:]) if len(sesiones) > SESIONES_ANO else None
        ),
        "ultima_sesion_esperada": historial["sesion_esperada"],
        "fuente": historial["fuente"],
        "fuente_divisa": historial["fuente_divisa"],
    }
