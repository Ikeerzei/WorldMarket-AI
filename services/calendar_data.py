"""Sesiones y horarios oficiales de las bolsas, según la librería `exchange_calendars`.

No detecta suspensiones extraordinarias: dice cuándo debería abrir cada bolsa.
"""

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo


ZONA_HORARIA = ZoneInfo("Europe/Madrid")
ZONA_LONDRES = ZoneInfo("Europe/London")

NUEVA_YORK, AMSTERDAM, LONDRES = "XNYS", "XAMS", "XLON"

# Nueva York concentra la mayor parte del índice mundial; en Ámsterdam cotiza IWDA. Se nombran
# por su ciudad porque otras bolsas europeas tienen festivos distintos.
BOLSAS_VISIBLES = {NUEVA_YORK: "Nueva York", AMSTERDAM: "Ámsterdam"}

# Sin inicio, la librería solo cubre los últimos veinte años y dejaría fuera el comienzo del
# histórico de IWDA (septiembre de 2009).
INICIO_CALENDARIO = "2009-01-01"


@lru_cache(maxsize=None)
def cargar_calendario(codigo):
    import exchange_calendars

    return exchange_calendars.get_calendar(codigo, start=INICIO_CALENDARIO)


def _instante(momento):
    import pandas as pd

    if momento.tzinfo is None:
        raise ValueError("La fecha debe incluir zona horaria")
    return pd.Timestamp(momento).tz_convert("UTC")


def sesiones(codigo, inicio, fin):
    """Días de bolsa entre dos fechas, ambas incluidas, de más antiguo a más reciente."""
    return [sesion.date().isoformat() for sesion in cargar_calendario(codigo).sessions_in_range(str(inicio), str(fin))]


def ultima_sesion_cerrada(codigo, ahora, margen=timedelta(0)):
    """Último día de bolsa cuyo cierre ocurrió hace al menos `margen`."""
    calendario, limite = cargar_calendario(codigo), _instante(ahora) - margen
    recientes = sesiones(codigo, limite.date() - timedelta(days=12), limite.date() + timedelta(days=1))
    return next(sesion for sesion in reversed(recientes) if calendario.session_close(sesion) <= limite)


def consultar_bolsas(ahora=None):
    """Si cada bolsa está abierta según su horario oficial, y hasta cuándo seguirá así."""
    momento = _instante(ahora or datetime.now(timezone.utc)).floor("min")
    bolsas = []
    for codigo, nombre in BOLSAS_VISIBLES.items():
        calendario = cargar_calendario(codigo)
        abierta = bool(calendario.is_open_on_minute(momento))
        cambio = calendario.next_close(momento) if abierta else calendario.next_open(momento)
        bolsas.append({"nombre": nombre, "abierta": abierta, "hasta": cambio.tz_convert(ZONA_HORARIA).to_pydatetime()})
    return bolsas
