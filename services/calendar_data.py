
import logging

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from functools import lru_cache


# CONFIGURACIÓN GENERAL

logger = logging.getLogger(__name__)

ZONA_HORARIA = ZoneInfo("Europe/Madrid")

FUENTE_CALENDARIO = (
    "https://github.com/gerrymanoim/exchange_calendars"
)


# MERCADOS DISPONIBLES

MERCADOS = {

    "XAMS": {
        "nombre": "Euronext Amsterdam",
        "fuente": (
            "https://www.euronext.com/en/trading/"
            "trading-hours-holidays"
        )
    },

    "XNYS": {
        "nombre": "Bolsa de Nueva York",
        "fuente": (
            "https://www.nyse.com/markets/hours-calendars"
        )
    },

    "XNAS": {
        "nombre": "Nasdaq",
        "fuente": (
            "https://www.nasdaq.com/market-activity/"
            "stock-market-holiday-schedule"
        )
    },

    "XMAD": {
        "nombre": "Bolsa de Madrid",
        "fuente": "https://www.bolsasymercados.es/"
    },

    "XPAR": {
        "nombre": "Euronext Paris",
        "fuente": (
            "https://www.euronext.com/en/trading/"
            "trading-hours-holidays"
        )
    }
}


# CARGAR CALENDARIO BURSÁTIL

@lru_cache(maxsize=10)
def cargar_calendario(codigo):

    import exchange_calendars

    return exchange_calendars.get_calendar(
        codigo
    )


# CONVERTIR HORARIOS A ESPAÑA

def convertir_hora(fecha):

    if fecha is None:

        return None

    return fecha.tz_convert(
        ZONA_HORARIA
    ).isoformat()


# CONSULTAR CALENDARIO DEL MERCADO

def obtener_calendario_mercado(
    codigo="XAMS",
    ahora=None
):

    import pandas as pd

    if codigo not in MERCADOS:

        raise ValueError(
            f"Mercado no configurado: {codigo}"
        )

    if ahora is None:

        ahora = datetime.now(timezone.utc)

    if ahora.tzinfo is None:

        raise ValueError(
            "La fecha debe incluir zona horaria"
        )

    calendario = cargar_calendario(
        codigo
    )

    momento = pd.Timestamp(
        ahora
    ).tz_convert("UTC").floor("min")

    # COMPROBAR ESTADO SEGÚN CALENDARIO

    abierto = calendario.is_open_on_minute(
        momento
    )

    # OBTENER PRÓXIMA APERTURA

    proxima_apertura = calendario.next_open(
        momento
    )

    proximo_cierre = calendario.next_close(
        momento
    )

    # ESTADO PREVISTO DEL MERCADO

    estado = (
        "Abierto"
        if abierto
        else "Cerrado"
    )

    return {

        "codigo": codigo,

        "mercado": MERCADOS[codigo]["nombre"],

        "estado": estado,

        "abierto": bool(abierto),

        "proxima_apertura": convertir_hora(
            proxima_apertura
        ),

        "proximo_cierre": convertir_hora(
            proximo_cierre
        ),

        "ultima_consulta": ahora.astimezone(
            ZONA_HORARIA
        ).isoformat(),

        "zona_horaria": "Europe/Madrid",

        "fuente": MERCADOS[codigo]["fuente"],

        "fuente_calculo": FUENTE_CALENDARIO,

        "tipo_dato": (
            "Horario previsto segun calendario bursatil"
        ),

        "limitacion": (
            "No confirma suspensiones extraordinarias, "
            "subastas ni disponibilidad de cotizaciones "
            "en tiempo real."
        )
    }


# CALENDARIO DEL ETF MSCI WORLD

def obtener_calendario_msci():

    return obtener_calendario_mercado(
        "XAMS"
    )
