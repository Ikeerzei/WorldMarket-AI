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

# The bundled XAMS calendar marks 2015-12-31 as a session, while Euronext's
# published 2015 holiday calendar lists it as New Year's Eve closure.
CIERRES_XAMS_HISTORICOS = frozenset({"2015-12-31"})
INICIO_CALENDARIO = "2009-01-01"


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


# BOLSAS CUYO ESTADO SE MUESTRA EN DISCORD
# Nueva York concentra la mayor parte del índice mundial; en Ámsterdam cotiza IWDA. Se nombran
# por su ciudad porque otras bolsas europeas tienen festivos distintos.

BOLSAS_VISIBLES = {"XNYS": "Nueva York", "XAMS": "Ámsterdam"}


# CARGAR CALENDARIO BURSÁTIL

@lru_cache(maxsize=10)
def cargar_calendario(codigo):
    import exchange_calendars

    # Sin inicio, la librería solo cubre los últimos veinte años y dejaría fuera el
    # comienzo del histórico de IWDA (septiembre de 2009).
    return exchange_calendars.get_calendar(
        codigo,
        start=INICIO_CALENDARIO
    )


def sesiones_xams(calendario, inicio, fin):
    """Return XAMS sessions corrected for verified historical full closures."""
    return [
        sesion
        for sesion in calendario.sessions_in_range(inicio, fin)
        if sesion.date().isoformat() not in CIERRES_XAMS_HISTORICOS
    ]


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


# ESTADO DE LAS BOLSAS VISIBLES

def consultar_bolsas(ahora=None):
    """Si cada bolsa está abierta según su horario oficial, y hasta cuándo seguirá así."""
    ahora = ahora or datetime.now(timezone.utc)
    bolsas = []
    for codigo, nombre in BOLSAS_VISIBLES.items():
        estado = obtener_calendario_mercado(codigo, ahora)
        cambio = estado["proximo_cierre" if estado["abierto"] else "proxima_apertura"]
        bolsas.append({
            "nombre": nombre, "abierta": estado["abierto"], "hasta": datetime.fromisoformat(cambio),
        })
    return bolsas


# CALENDARIO DEL ETF MSCI WORLD

def obtener_calendario_msci(ahora=None):
    import pandas as pd

    if ahora is None:
        ahora = datetime.now(timezone.utc)

    estado = obtener_calendario_mercado("XAMS", ahora)
    calendario = cargar_calendario("XAMS")
    corte = pd.Timestamp(ahora).tz_convert("UTC")
    dia = pd.Timestamp(corte.tz_convert(calendario.tz).date())
    sesiones = {}
    ultima_finalizada = None
    sesion_en_curso = None

    # La serie diaria pide un mes. Incluimos el mes anterior para consultar su sesión base.
    for sesion in calendario.sessions_in_range(dia - pd.DateOffset(months=2), dia):
        apertura, cierre = calendario.session_open_close(sesion)
        fecha = sesion.date().isoformat()
        sesiones[fecha] = {"apertura": apertura.isoformat(), "cierre": cierre.isoformat()}
        if cierre <= corte:
            ultima_finalizada = fecha
        elif apertura <= corte and estado["abierto"]:
            sesion_en_curso = fecha

    estado.update({
        "estado": "Abierto" if sesion_en_curso else "Cerrado",
        "abierto": sesion_en_curso is not None,
        "zona_mercado": str(calendario.tz),
        "sesion_esperada": sesion_en_curso or ultima_finalizada,
        "ultima_sesion_finalizada": ultima_finalizada,
        "sesiones_programadas": sesiones,
    })
    return estado
