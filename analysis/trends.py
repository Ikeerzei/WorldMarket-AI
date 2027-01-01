import logging
import math
import statistics
from datetime import datetime, timedelta

from services.calendar_data import cargar_calendario, sesiones_xams
from services.market_data import MSCI_WORLD_ETF, ZONA_HORARIA_ETF, obtener_historial_msci


# CONFIGURACIÓN DEL ANÁLISIS

UMBRAL_LATERAL = 0.10
PERIODOS_RENTABILIDAD = {"semanal": 5, "mensual": 20, "anual": 252}
MAX_SESIONES_ANTES = 1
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

def calcular_volatilidad(precios, consecutivos=None):
    """`consecutivos[i]` indica si no falta ninguna sesión entre el precio i y el anterior.

    El salto de un hueco reúne el movimiento de varios días: contarlo como uno exagera la volatilidad.
    """
    rendimientos = [
        precios[i] / precios[i - 1] - 1
        for i in range(1, len(precios))
        if consecutivos is None or consecutivos[i]
    ]
    return statistics.stdev(rendimientos) * math.sqrt(252) * 100


def sesiones_consecutivas(fechas, calendario):
    """Para cada fecha, si la anterior de la lista es la sesión XAMS inmediatamente previa."""
    orden = {
        sesion.date().isoformat(): numero
        for numero, sesion in enumerate(sesiones_xams(calendario, fechas[0], fechas[-1]))
    }
    return [False] + [
        fecha in orden and anterior in orden and orden[fecha] - orden[anterior] == 1
        for anterior, fecha in zip(fechas, fechas[1:])
    ]


def calcular_rentabilidades_iwda(datos, *, calendario=None):
    """Compara dos cierres ajustados de la misma serie, contando el plazo en sesiones XAMS.

    Que falte una sesión intermedia no altera la rentabilidad entre los extremos. Si la que
    falta es la inicial, se usa la sesión anterior y la fecha base lo refleja.
    """
    fechas = datos.get("fechas") or []
    precios = datos["precios"]
    if (
        datos.get("ticker") != MSCI_WORLD_ETF
        or datos.get("divisa") != "EUR"
        or datos.get("ajustado") is not True
        or not fechas
        or len(fechas) != len(precios)
    ):
        return {}

    if calendario is None:
        calendario = cargar_calendario("XAMS")
    sesiones = [sesion.date().isoformat() for sesion in sesiones_xams(calendario, fechas[0], fechas[-1])]
    if sesiones[-1:] != fechas[-1:]:
        return {}

    cierres = dict(zip(fechas, precios))
    rentabilidades = {}
    for periodo, plazo in PERIODOS_RENTABILIDAD.items():
        candidatas = sesiones[-(plazo + 1 + MAX_SESIONES_ANTES):-plazo]
        base = next((fecha for fecha in reversed(candidatas) if fecha in cierres), None)
        if len(sesiones) <= plazo or base is None:
            continue

        variacion = calcular_variacion(cierres[base], precios[-1])
        if math.isfinite(variacion):
            rentabilidades[periodo] = {
                "variacion": variacion,
                "fecha_base": base,
                "fecha_final": fechas[-1],
                "sesiones": len(sesiones) - 1 - sesiones.index(base),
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

    calendario = consecutivos = None
    if datos.get("ticker") == MSCI_WORLD_ETF:
        try:
            calendario = cargar_calendario("XAMS")
            consecutivos = sesiones_consecutivas(datos["fechas"], calendario)
        except (ImportError, OSError, RuntimeError, ValueError):
            calendario = None
            logger.warning("Calendario XAMS no disponible para contrastar el histórico de IWDA")

    def volatilidad(observaciones):
        return calcular_volatilidad(precios[-observaciones:], consecutivos and consecutivos[-observaciones:])

    resultados["volatilidad_anualizada"] = volatilidad(21)
    resultados["volatilidad_ultimo_ano"] = volatilidad(253) if len(precios) >= 253 else None
    resultados["volatilidad_historica"] = volatilidad(len(precios))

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
        if calendario is not None:
            resultados["rentabilidades"] = calcular_rentabilidades_iwda(datos, calendario=calendario)
            if resultados["corte"]:
                corte = datetime.fromisoformat(resultados["corte"])
                if corte.tzinfo is not None:
                    anterior = corte.astimezone(ZONA_HORARIA_ETF).date() - timedelta(days=1)
                    sesion = calendario.date_to_session(anterior.isoformat(), direction="previous")
                    resultados["ultima_sesion_esperada"] = sesion.date().isoformat()

    return resultados
