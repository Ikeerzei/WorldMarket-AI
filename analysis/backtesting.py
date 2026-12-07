
import math

from analysis.predictions import (
    PERIODOS,
    MINIMO_MUESTRAS,
    estado_mercado
)


# CONFIGURACIÓN DE LAS PRUEBAS

MINIMO_PRUEBAS = 30


# EVALUAR EL MODELO PREDICTIVO

def ejecutar_backtest(datos):

    precios = datos["precios"]
    fechas = datos["fechas"]

    if (
        len(precios) != len(fechas)
        or len(precios) < 21
        or any(
            not math.isfinite(p) or p <= 0
            for p in precios
        )
        or any(
            a >= b
            for a, b in zip(fechas, fechas[1:])
        )
    ):

        raise ValueError(
            "Historial insuficiente o incorrecto"
        )

    # RESERVAR EL 30% FINAL PARA LAS PRUEBAS

    inicio = max(
        20,
        int(len(precios) * 0.70)
    )

    estados = {
        i: estado_mercado(precios, i)
        for i in range(20, len(precios))
    }

    resultados = {}

    # EVALUAR CADA HORIZONTE TEMPORAL

    for nombre, sesiones in PERIODOS.items():

        aciertos = 0
        aciertos_base = 0
        pruebas = 0
        omitidas = 0

        for i in range(
            inicio,
            len(precios) - sesiones,
            sesiones
        ):

            # UTILIZAR SOLO INFORMACIÓN
            # DISPONIBLE HASTA ESA FECHA

            similares = [

                precios[j + sesiones] > precios[j]

                for j in range(
                    i - sesiones,
                    19,
                    -sesiones
                )

                if estados[j] == estados[i]
            ]

            if len(similares) < MINIMO_MUESTRAS:

                omitidas += 1
                continue

            # GENERAR PREDICCIÓN

            frecuencia = (
                sum(similares) / len(similares)
            )

            prediccion = frecuencia >= 0.5

            # COMPROBAR RESULTADO REAL

            subio = (
                precios[i + sesiones] > precios[i]
            )

            aciertos += int(prediccion == subio)

            aciertos_base += int(subio)

            pruebas += 1

        # CALCULAR PRECISIÓN

        precision = (
            round(100 * aciertos / pruebas, 2)
            if pruebas else None
        )

        precision_base = (
            round(100 * aciertos_base / pruebas, 2)
            if pruebas else None
        )

        suficientes = pruebas >= MINIMO_PRUEBAS

        resultados[nombre] = {

            "sesiones": sesiones,

            "pruebas": pruebas,

            "omitidas": omitidas,

            "aciertos": aciertos,

            "precision_pct": precision,

            "precision_siempre_subida_pct": (
                precision_base
            ),

            "muestra_minima_alcanzada": suficientes,

            "supera_referencia": (
                aciertos > aciertos_base
                if suficientes else None
            )
        }

    # RESULTADO FINAL

    return {
        "inicio_pruebas": fechas[inicio],

        "fin_historial": fechas[-1],

        "resultados": resultados,

        "fuente": datos["fuente"],

        "limitacion": (
            "Prueba historica del modelo estadistico, "
            "no de la IA ni de las noticias. "
            "No garantiza precision futura."
        )
    }
