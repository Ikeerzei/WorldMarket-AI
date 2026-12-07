
import math
import statistics

from services.market_data import obtener_historial_msci


# CONFIGURACIÓN DEL ANÁLISIS

UMBRAL_LATERAL = 0.10


# CALCULAR VARIACIÓN PORCENTUAL

def calcular_variacion(inicial, final):

    return ((final - inicial) / inicial) * 100


# CLASIFICAR DIRECCIÓN DEL MERCADO

def clasificar_tendencia(variacion):

    if variacion > UMBRAL_LATERAL:
        return "Alcista"

    elif variacion < -UMBRAL_LATERAL:
        return "Bajista"

    else:
        return "Lateral"


# CALCULAR VOLATILIDAD HISTÓRICA

def calcular_volatilidad(precios):

    rendimientos = []

    for i in range(1, len(precios)):

        rendimiento = (
            precios[i] / precios[i - 1]
        ) - 1

        rendimientos.append(rendimiento)

    volatilidad = (
        statistics.stdev(rendimientos)
        * math.sqrt(252)
        * 100
    )

    return volatilidad


# ANALIZAR EL MSCI WORLD

def analizar_tendencias(datos=None):

    if datos is None:
        datos = obtener_historial_msci()

    precios = datos["precios"]
    ultimo_precio = precios[-1]

    # Periodos aproximados en sesiones bursátiles

    periodos = {
        "diaria": 1,
        "semanal": 5,
        "mensual": 20,
        "trimestral": 63,
        "semestral": 126,
        "anual": 252,
        "3_anos": 756,
        "5_anos": 1260,
        "10_anos": 2520
    }

    resultados = {}

    for nombre, sesiones in periodos.items():

        if len(precios) > sesiones:

            variacion = calcular_variacion(
                precios[-(sesiones + 1)],
                ultimo_precio
            )

            resultados[f"variacion_{nombre}"] = variacion

            resultados[f"tendencia_{nombre}"] = (
                clasificar_tendencia(variacion)
            )

        else:

            resultados[f"variacion_{nombre}"] = None

            resultados[f"tendencia_{nombre}"] = (
                "Historial insuficiente"
            )

    # RENTABILIDAD HISTÓRICA COMPLETA

    resultados["variacion_historica"] = calcular_variacion(
        precios[0],
        ultimo_precio
    )

    # VOLATILIDAD

    resultados["volatilidad_anualizada"] = (
        calcular_volatilidad(precios[-21:])
    )

    if len(precios) >= 253:

        resultados["volatilidad_ultimo_ano"] = (
            calcular_volatilidad(precios[-253:])
        )

    else:

        resultados["volatilidad_ultimo_ano"] = None

    resultados["volatilidad_historica"] = (
        calcular_volatilidad(precios)
    )

    # MAYOR CAÍDA DESDE UN MÁXIMO HISTÓRICO

    maximo = precios[0]
    mayor_caida = 0

    for precio in precios:

        maximo = max(maximo, precio)

        caida = ((precio / maximo) - 1) * 100

        mayor_caida = min(mayor_caida, caida)

    resultados["maxima_caida_historica"] = mayor_caida

    # INFORMACIÓN Y FUENTES

    resultados["fecha_inicio"] = datos["fecha_inicio"]
    resultados["fecha"] = datos["fecha"]
    resultados["sesiones_disponibles"] = (
        datos["sesiones_disponibles"]
    )

    resultados["fuente"] = datos["fuente"]
    resultados["tipo_analisis"] = "Historico, no predictivo"

    return resultados

