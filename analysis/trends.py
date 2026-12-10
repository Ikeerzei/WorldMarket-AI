
import logging
import math
import statistics
from datetime import datetime, timedelta

from services.calendar_data import cargar_calendario
from services.market_data import MSCI_WORLD_ETF, ZONA_HORARIA_ETF, obtener_historial_msci


# CONFIGURACIÓN DEL ANÁLISIS

UMBRAL_LATERAL = 0.10
PERIODOS_RENTABILIDAD = {"semanal": 5, "mensual": 20, "anual": 252}
logger = logging.getLogger(__name__)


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


def calcular_rentabilidades_iwda(datos, *, calendario=None):
    """Compara cierres ajustados contiguos de la misma serie XAMS en EUR."""
    fechas = datos.get("fechas") or []
    precios = datos["precios"]
    if (
        datos.get("ticker") != MSCI_WORLD_ETF
        or datos.get("divisa") != "EUR"
        or datos.get("ajustado") is not True
        or len(fechas) != len(precios)
        or len(fechas) <= min(PERIODOS_RENTABILIDAD.values())
    ):
        return {}

    if calendario is None:
        calendario = cargar_calendario("XAMS")
    rentabilidades = {}
    for periodo, sesiones in PERIODOS_RENTABILIDAD.items():
        if len(fechas) <= sesiones:
            continue
        try:
            ventana = calendario.sessions_window(fechas[-1], -(sesiones + 1))
        except ValueError:
            continue
        esperadas = [sesion.date().isoformat() for sesion in ventana]
        if fechas[-(sesiones + 1):] != esperadas:
            continue

        variacion = calcular_variacion(precios[-(sesiones + 1)], precios[-1])
        if math.isfinite(variacion):
            rentabilidades[periodo] = {
                "variacion": variacion,
                "fecha_base": esperadas[0],
                "fecha_final": esperadas[-1],
                "sesiones": sesiones,
            }
    return rentabilidades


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
    if datos.get("ticker") == MSCI_WORLD_ETF:
        resultados.update(
            ticker=datos["ticker"],
            estado_identidad=datos.get("estado_identidad"),
            identificador_contrastado=datos.get("identificador_contrastado"),
            corte=datos.get("corte"),
            rentabilidades={},
        )
        try:
            calendario = cargar_calendario("XAMS")
            resultados["rentabilidades"] = calcular_rentabilidades_iwda(datos, calendario=calendario)
            if resultados["corte"]:
                corte = datetime.fromisoformat(resultados["corte"])
                if corte.tzinfo is not None:
                    anterior = corte.astimezone(ZONA_HORARIA_ETF).date() - timedelta(days=1)
                    sesion = calendario.date_to_session(anterior.isoformat(), direction="previous")
                    resultados["ultima_sesion_esperada"] = sesion.date().isoformat()
        except (ImportError, OSError, RuntimeError, ValueError):
            logger.warning("Calendario XAMS no disponible para contrastar el histórico de IWDA")

    return resultados

