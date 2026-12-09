
import logging

from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
from services.central_bank_calendar import (
    obtener_eventos_fed,
    obtener_eventos_bce,
    URL_FED,
    URL_BCE
)

import requests


# CONFIGURACIÓN GENERAL

logger = logging.getLogger(__name__)

ZONA_HORARIA = ZoneInfo("Europe/Madrid")

DIAS_PREVISION = 30

MAX_EVENTOS = 5


# CALENDARIOS ECONÓMICOS OFICIALES

FUENTES_ECONOMICAS = {

    "BLS": {

        "url": (
            "https://www.bls.gov/schedule/"
            "news_release/bls.ics"
        ),

        "fuente": (
            "https://www.bls.gov/schedule/"
        )
    },

    "BEA": {

        "url": (
            "https://www.bea.gov/news/schedule/"
            "ics/online-calendar-subscription.ics"
        ),

        "fuente": (
            "https://www.bea.gov/news/schedule"
        )
    }
}
# CALENDARIOS DE BANCOS CENTRALES

FUENTES_ECONOMICAS.update({

    "FED": {
        "url": URL_FED,
        "fuente": URL_FED
    },

    "BCE": {
        "url": URL_BCE,
        "fuente": URL_BCE
    }

})

# ACONTECIMIENTOS RELEVANTES

EVENTOS_RELEVANTES = {

    "BLS": {

        "consumer price index": {
            "nombre": "Inflacion IPC de Estados Unidos",
            "impacto": "Alto",
            "categoria": "Inflacion"
        },

        "employment situation": {
            "nombre": "Informe de empleo de Estados Unidos",
            "impacto": "Alto",
            "categoria": "Empleo"
        },

        "producer price index": {
            "nombre": "Precios de produccion de Estados Unidos",
            "impacto": "Medio",
            "categoria": "Inflacion"
        },

        "job openings and labor turnover": {
            "nombre": "Vacantes de empleo JOLTS",
            "impacto": "Medio",
            "categoria": "Empleo"
        }
    },

    "BEA": {

        "gross domestic product": {
            "nombre": "PIB de Estados Unidos",
            "impacto": "Alto",
            "categoria": "Crecimiento economico"
        },

        "personal income and outlays": {
            "nombre": "Consumo e inflacion PCE de USA",
            "impacto": "Alto",
            "categoria": "Inflacion y consumo"
        }
    }
}


# CLASIFICAR ACONTECIMIENTOS

def clasificar_evento(organismo, titulo):

    titulo = titulo.casefold()

    # EXCLUIR PUBLICACIONES REGIONALES

    if any(

        palabra in titulo

        for palabra in [

            "by state",
            "by county",
            "by metropolitan area",
            "by industry",
            "regional"
        ]
    ):

        # El PIB nacional también puede incluir
        # resultados por industria.

        if not (
            organismo == "BEA"
            and titulo.startswith(
                "gross domestic product,"
            )
        ):

            return None

    for patron, configuracion in (
        EVENTOS_RELEVANTES[organismo].items()
    ):

        if titulo.startswith(patron):

            return configuracion

    return None


# DESCARGAR CALENDARIO OFICIAL

def descargar_calendario(
    organismo,
    ahora,
    limite_fecha
):
    # CALENDARIOS DE POLÍTICA MONETARIA

    if organismo == "FED":

        return obtener_eventos_fed(
            ahora,
            limite_fecha
        )

    if organismo == "BCE":

        return obtener_eventos_bce(
            ahora,
            limite_fecha
        )
    from icalendar import Calendar

    configuracion = FUENTES_ECONOMICAS[
        organismo
    ]

    respuesta = requests.get(

        configuracion["url"],

        timeout=(5, 15),

        headers={
            "User-Agent": "WorldMarketAI/0.4",
            "Accept": "text/calendar,*/*"
        }
    )

    respuesta.raise_for_status()

    calendario = Calendar.from_ical(
        respuesta.content
    )

    componentes = calendario.walk(
        "VEVENT"
    )

    if not componentes:

        raise ValueError(
            "Calendario sin acontecimientos"
        )

    eventos = []

    for componente in componentes:

        try:

            # EXCLUIR EVENTOS CANCELADOS

            estado = str(
                componente.get("STATUS", "")
            ).upper()

            if estado == "CANCELLED":

                continue

            # NO INTERPRETAR RECURRENCIAS SIN VALIDAR

            if (
                componente.get("RRULE")
                or componente.get("RDATE")
            ):

                continue

            titulo = str(
                componente.get("SUMMARY", "")
            ).strip()

            clasificacion = clasificar_evento(
                organismo,
                titulo
            )

            if not clasificacion:

                continue

            fecha = componente.decoded(
                "DTSTART"
            )

            # NO INVENTAR HORAS

            if not isinstance(fecha, datetime):

                continue

            if (
                fecha.tzinfo is None
                or fecha.utcoffset() is None
            ):

                continue

            fecha = fecha.astimezone(
                timezone.utc
            )

            if not ahora <= fecha <= limite_fecha:

                continue

            eventos.append({

                "nombre": clasificacion["nombre"],

                "titulo_original": titulo,

                "categoria": clasificacion[
                    "categoria"
                ],

                "impacto": clasificacion["impacto"],

                "fecha": fecha.astimezone(
                    ZONA_HORARIA
                ).isoformat(),

                "organismo": organismo,

                "fuente": configuracion["fuente"],

                "estado": "Programado",

                "tipo_dato": (
                    "Acontecimiento economico previsto"
                )
            })

        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError
        ):

            logger.warning(
                "Evento no valido en %s",
                organismo
            )

    return eventos


# CONSULTAR TODAS LAS FUENTES

def obtener_calendario_economico():

    ahora = datetime.now(timezone.utc)

    limite_fecha = ahora + timedelta(
        days=DIAS_PREVISION
    )

    eventos = []

    estado_fuentes = []

    # CONSULTAS SIMULTÁNEAS

    with ThreadPoolExecutor(
        max_workers=4
    ) as executor:

        consultas = {

            organismo: executor.submit(

                descargar_calendario,

                organismo,

                ahora,

                limite_fecha
            )

            for organismo in FUENTES_ECONOMICAS
        }

        for organismo, consulta in consultas.items():

            try:

                resultado = consulta.result()

                eventos.extend(resultado)

                estado_fuentes.append({

                    "fuente": organismo,

                    "estado": "OK",

                    "eventos": len(resultado)
                })

            except Exception as error:

                logger.warning(
                    "Error calendario %s: %s",
                    organismo,
                    error
                )

                estado_fuentes.append({

                    "fuente": organismo,

                    "estado": "Error",

                    "error": type(error).__name__
                })

    # ELIMINAR DUPLICADOS

    unicos = {}

    for evento in eventos:

        clave = (

            evento["nombre"],

            evento["fecha"],

            evento["organismo"]
        )

        unicos[clave] = evento

    eventos = list(
        unicos.values()
    )

    # PRIORIZAR LOS ACONTECIMIENTOS IMPORTANTES

    def clave_fecha(evento):

        fecha = evento["fecha"]

        return (
            fecha[:10],
            not evento.get("hora_confirmada", True),
            fecha
        )

    eventos.sort(
        key=lambda evento: (
            evento["impacto"] != "Alto",
            clave_fecha(evento)
        )
    )

    seleccionados = eventos[:MAX_EVENTOS]

    # MOSTRAR EN ORDEN CRONOLÓGICO

    seleccionados.sort(
        key=clave_fecha
    )

    return {

        "eventos": seleccionados,

        "total_eventos": len(eventos),

        "estado_fuentes": estado_fuentes,

        "ultima_consulta": ahora.astimezone(
            ZONA_HORARIA
        ).isoformat(),

        "dias_prevision": DIAS_PREVISION,

        "limitacion": (

            "Fechas previstas sujetas a cambios. "
            "La relevancia no predice la direccion "
            "del mercado."
        )
    }
