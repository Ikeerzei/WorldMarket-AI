
import statistics


# HORIZONTES TEMPORALES

PERIODOS = {
    "proxima_sesion": 1,
    "proxima_semana": 5,
    "proximo_mes": 20,
    "un_ano": 252,
    "tres_anos": 756
}

MINIMO_MUESTRAS = 30


# IDENTIFICAR EL ESTADO DEL MERCADO

def estado_mercado(precios, indice):

    variacion = (
        precios[indice] / precios[indice - 20] - 1
    ) * 100

    if variacion > 1:
        return "Alcista"

    if variacion < -1:
        return "Bajista"

    return "Lateral"


# ANALIZAR RESULTADOS HISTÓRICOS

def resumir_muestras(muestras):

    cantidad = len(muestras)

    resultado = {
        "muestras": cantidad,
        "mediana_pct": None,
        "frecuencia_subidas_pct": None,
        "muestra_minima_alcanzada": (
            cantidad >= MINIMO_MUESTRAS
        )
    }

    if cantidad:

        resultado["mediana_pct"] = round(
            statistics.median(muestras),
            4
        )

        resultado["frecuencia_subidas_pct"] = round(
            100 * sum(
                valor > 0
                for valor in muestras
            ) / cantidad,
            2
        )

    return resultado


# GENERAR ESTADÍSTICAS PREDICTIVAS

def generar_estadisticas(datos):

    precios = datos["precios"]
    fechas = datos["fechas"]

    if len(precios) < 21 or len(precios) != len(fechas):

        raise ValueError(
            "Historial insuficiente o incoherente"
        )

    ultimo = len(precios) - 1

    estado_actual = estado_mercado(
        precios,
        ultimo
    )

    resultados = {}

    for nombre, sesiones in PERIODOS.items():

        todas = []
        similares = []

        # ANALIZAR PERIODOS HISTÓRICOS NO SOLAPADOS

        for i in range(
            ultimo - sesiones,
            19,
            -sesiones
        ):

            rendimiento = (
                precios[i + sesiones] / precios[i] - 1
            ) * 100

            todas.append(rendimiento)

            if estado_mercado(precios, i) == estado_actual:

                similares.append(rendimiento)

        resultados[nombre] = {

            "sesiones": sesiones,

            "historico_general": (
                resumir_muestras(todas)
            ),

            "situaciones_similares": (
                resumir_muestras(similares)
            )
        }

    return {
        "estado_actual_20_sesiones": estado_actual,

        "fecha_referencia": fechas[-1],

        "fecha_inicio": fechas[0],

        "resultados": resultados,

        "fuente": datos["fuente"],

        "limitacion": (
            "Frecuencias historicas del ETF, "
            "no probabilidades predictivas validadas. "
            "Similitud basada solo en la variacion "
            "de 20 sesiones."
        )
    }
