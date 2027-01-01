"""Cambio oficial entre el euro y el dólar que publica el Banco Central Europeo.

Sus estadísticas se pueden reutilizar gratis citando la fuente. El cambio se fija cada día
laborable hacia las 14:15, así que no es el de la hora de cierre de las bolsas.
"""

import csv
import io
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from database.respuestas import con_respaldo
from services.descarga_segura import DescargaRechazada, descargar_pagina


URL = (
    "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A"
    "?format=csvdata&detail=dataonly&startPeriod=2009-09-01"
)
PAGINA = (
    "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/eurofxref-graph-usd.en.html"
)
ZONA_BCE = ZoneInfo("Europe/Berlin")
HORA_PUBLICACION = 17  # Se publica hacia las 16:00.
MINIMO_DIAS = 4000
# El mayor puente sin cambio oficial va del Jueves Santo al martes siguiente.
MAX_DIAS_SIN_CAMBIO = 5


def _interpretar(contenido):
    cambios = {}
    for fila in csv.DictReader(io.StringIO(contenido.decode("utf-8", errors="replace"))):
        if fila.get("CURRENCY") != "USD" or fila.get("CURRENCY_DENOM") != "EUR":
            raise ValueError("El BCE ha devuelto otra divisa")
        try:
            dia, cambio = date.fromisoformat(fila["TIME_PERIOD"]).isoformat(), float(fila["OBS_VALUE"])
        except (KeyError, TypeError, ValueError):
            continue  # Los festivos pueden venir sin valor.
        if not 0.5 < cambio < 2.5:
            raise ValueError("El BCE ha devuelto un cambio imposible")
        cambios[dia] = cambio
    if len(cambios) < MINIMO_DIAS:
        raise ValueError("El BCE no ha devuelto el histórico completo")
    return dict(sorted(cambios.items()))


def _ultimo_laborable(ahora):
    """El día más reciente cuyo cambio ya debería estar publicado."""
    local = ahora.astimezone(ZONA_BCE)
    dia = local.date() if local.hour >= HORA_PUBLICACION else local.date() - timedelta(days=1)
    while dia.weekday() > 4:
        dia -= timedelta(days=1)
    return dia.isoformat()


def obtener_cambios(ahora=None):
    """Dólares por euro de cada día laborable desde septiembre de 2009: {fecha: cambio}."""
    ahora = ahora or datetime.now(timezone.utc)

    def descargar():
        try:
            return _interpretar(descargar_pagina(URL))
        except DescargaRechazada as error:
            raise ValueError(f"El BCE no responde: {error}") from None

    return con_respaldo("bce:USD", descargar, fecha=max, esperada=_ultimo_laborable(ahora), ahora=ahora)[0]


def cambios_para(fechas, cambios):
    """Cambio de cada fecha. En los festivos del BCE vale el último publicado, si no es antiguo.

    Sin ningún cambio posterior no se distingue un festivo de un retraso: esa fecha queda sin cambio.
    """
    publicados, resultado, posicion = sorted(cambios), {}, 0
    for fecha in sorted(fecha for fecha in fechas if fecha <= publicados[-1]):
        while posicion < len(publicados) and publicados[posicion] <= fecha:
            posicion += 1
        if posicion:
            ultimo = publicados[posicion - 1]
            if (date.fromisoformat(fecha) - date.fromisoformat(ultimo)).days <= MAX_DIAS_SIN_CAMBIO:
                resultado[fecha] = cambios[ultimo]
    return resultado
