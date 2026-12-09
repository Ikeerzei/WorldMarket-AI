
import logging
import re

from datetime import datetime, date, timezone, timedelta
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor

import requests

from bs4 import BeautifulSoup

from services.central_bank_calendar import (
    obtener_eventos_fed,
    obtener_eventos_bce,
    URL_FED,
    URL_BCE
)


# CONFIGURACION GENERAL

logger = logging.getLogger(__name__)

ZONA_HORARIA = ZoneInfo("Europe/Madrid")

ZONA_BLS = ZoneInfo("America/New_York")

DIAS_PREVISION = 30

MAX_EVENTOS = 5


# CALENDARIOS ECONOMICOS OFICIALES

FUENTES_ECONOMICAS = {

    "BLS": {
        "url": (
            "https://www.bls.gov/schedule/"
            "news_release/bls.ics"
        ),

        "fuente": "https://www.bls.gov/schedule/"
    },

    "BEA": {
        "url": (
            "https://www.bea.gov/news/schedule/"
            "ics/online-calendar-subscription.ics"
        ),

        "fuente": "https://www.bea.gov/news/schedule"
    },

    "FED": {
        "url": URL_FED,
        "fuente": URL_FED
    },

    "BCE": {
        "url": URL_BCE,
        "fuente": URL_BCE
    }
}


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


# MESES DEL CALENDARIO ESTADOUNIDENSE

MESES_INGLES = {

    nombre: i

    for i, nombre in enumerate((

        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December"

    ), start=1)
}


# CONTROL DE CALENDARIOS PARCIALES

class CalendarioBLSIncompleto(RuntimeError):

    def __init__(self, mensaje, eventos):

        super().__init__(mensaje)

        self.eventos = eventos


# CLASIFICAR ACONTECIMIENTOS

def clasificar_evento(organismo, titulo):

    titulo = titulo.strip().casefold()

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

        if not (

            organismo == "BEA"

            and titulo.startswith(
                "gross domestic product,"
            )
        ):

            return None

    for patron, configuracion in (
        EVENTOS_RELEVANTES.get(organismo, {}).items()
    ):

        if titulo.startswith(patron):

            return configuracion

    return None


# CONSTRUIR UN EVENTO NORMALIZADO

def crear_evento(
    organismo,
    titulo,
    clasificacion,
    fecha,
    fuente,
    metodo
):

    hora_confirmada = isinstance(fecha, datetime)

    if hora_confirmada:

        fecha = fecha.astimezone(
            ZONA_HORARIA
        ).isoformat()

    else:

        fecha = fecha.isoformat()

    return {

        "nombre": clasificacion["nombre"],

        "titulo_original": titulo,

        "categoria": clasificacion["categoria"],

        "impacto": clasificacion["impacto"],

        "fecha": fecha,

        "hora_confirmada": hora_confirmada,

        "organismo": organismo,

        "fuente": fuente,

        "metodo_obtencion": metodo,

        "estado": "Programado",

        "tipo_dato": (
            "Acontecimiento economico previsto"
        )
    }


# DESCARGAR CALENDARIO ICS

def descargar_ics(
    organismo,
    ahora,
    limite_fecha
):

    from icalendar import Calendar

    configuracion = FUENTES_ECONOMICAS[organismo]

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

    componentes = calendario.walk("VEVENT")

    if not componentes:

        raise ValueError(
            "Calendario sin acontecimientos"
        )

    eventos = []

    for componente in componentes:

        try:

            # EXCLUIR CANCELACIONES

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

            fecha = componente.decoded("DTSTART")

            # NO INVENTAR HORAS

            if not isinstance(fecha, datetime):
                continue

            if (
                fecha.tzinfo is None
                or fecha.utcoffset() is None
            ):

                continue

            fecha = fecha.astimezone(timezone.utc)

            if not ahora <= fecha <= limite_fecha:
                continue

            eventos.append(

                crear_evento(

                    organismo,

                    titulo,

                    clasificacion,

                    fecha,

                    configuracion["fuente"],

                    "Calendario oficial ICS"
                )
            )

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


# IDENTIFICAR LOS MESES QUE DEBEN CONSULTARSE

def meses_intervalo(ahora, limite_fecha):

    actual = ahora.astimezone(
        ZONA_BLS
    ).date().replace(day=1)

    final = limite_fecha.astimezone(
        ZONA_BLS
    ).date().replace(day=1)

    while actual <= final:

        yield actual.year, actual.month

        actual = (

            actual.replace(day=28)

            + timedelta(days=4)

        ).replace(day=1)


# INTERPRETAR FECHA DEL CALENDARIO HTML

def leer_fecha_bls(texto):

    coincidencia = re.fullmatch(

        r"(?:[A-Za-z]+,\s*)?"
        r"([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})",

        texto.strip()
    )

    if (
        not coincidencia
        or coincidencia[1] not in MESES_INGLES
    ):

        raise ValueError(
            "Fecha BLS no reconocida"
        )

    return date(

        int(coincidencia[3]),

        MESES_INGLES[coincidencia[1]],

        int(coincidencia[2])
    )


# INTERPRETAR HORA DE ESTADOS UNIDOS

def leer_hora_bls(texto, dia):

    coincidencia = re.fullmatch(

        r"(\d{1,2}):(\d{2})\s*([AP]M)",

        texto.strip(),

        re.IGNORECASE
    )

    if (
        not coincidencia
        or not 1 <= int(coincidencia[1]) <= 12
    ):

        raise ValueError(
            "Hora BLS no reconocida"
        )

    hora = int(coincidencia[1]) % 12

    if coincidencia[3].upper() == "PM":

        hora += 12

    return datetime(

        dia.year,

        dia.month,

        dia.day,

        hora,

        int(coincidencia[2]),

        tzinfo=ZONA_BLS
    )


# EXTRAER TABLA DEL CALENDARIO OFICIAL

def extraer_filas_bls(contenido):

    sopa = BeautifulSoup(
        contenido,
        "html.parser"
    )

    for tabla in sopa.find_all("table"):

        filas = []

        cabecera = False

        for fila in tabla.find_all("tr"):

            valores = [

                " ".join(celda.stripped_strings)

                for celda in fila.find_all(

                    ["td", "th"],

                    recursive=False
                )
            ]

            valores = [

                " ".join(valor.split())

                for valor in valores
            ]

            if [

                valor.casefold()

                for valor in valores

            ] == ["date", "time", "release"]:

                cabecera = True

                continue

            if cabecera and len(valores) == 3:

                filas.append(valores)

        if cabecera and filas:

            return filas

    raise ValueError(
        "Tabla de calendario BLS no encontrada"
    )


# DESCARGAR UN MES DEL CALENDARIO BLS

def descargar_mes_bls(
    anio,
    mes,
    ahora,
    limite_fecha
):

    url = (

        f"https://www.bls.gov/schedule/"
        f"{anio}/{mes:02d}_sched_list.htm"
    )

    respuesta = requests.get(

        url,

        timeout=(5, 15),

        headers={

            "User-Agent": "WorldMarketAI/0.4",

            "Accept": "text/html",

            "Accept-Language": "en-US,en;q=0.9"
        }
    )

    respuesta.raise_for_status()

    filas = extraer_filas_bls(
        respuesta.content
    )

    eventos = []

    for fecha_texto, hora_texto, titulo in filas:

        clasificacion = clasificar_evento(
            "BLS",
            titulo
        )

        if not clasificacion:

            continue

        dia = leer_fecha_bls(fecha_texto)

        if dia.year != anio or dia.month != mes:

            raise ValueError(
                "El calendario no corresponde al mes solicitado"
            )

        if hora_texto:

            fecha = leer_hora_bls(
                hora_texto,
                dia
            )

            fecha_utc = fecha.astimezone(
                timezone.utc
            )

            if not ahora <= fecha_utc <= limite_fecha:

                continue

        else:

            # CONSERVAR FECHA SIN INVENTAR HORARIO

            fecha = dia

            inicio = ahora.astimezone(
                ZONA_BLS
            ).date()

            final = limite_fecha.astimezone(
                ZONA_BLS
            ).date()

            if not inicio <= dia <= final:

                continue

        eventos.append(

            crear_evento(

                "BLS",

                titulo,

                clasificacion,

                fecha,

                url,

                "Calendario mensual oficial HTML"
            )
        )

    logger.info(

        "BLS HTML | %s/%02d | %s eventos relevantes",

        anio,

        mes,

        len(eventos)
    )

    return eventos


# CONSULTAR CALENDARIO HTML DEL BLS

def obtener_eventos_bls_html(
    ahora,
    limite_fecha
):

    eventos = []

    errores = []

    for anio, mes in meses_intervalo(
        ahora,
        limite_fecha
    ):

        try:

            resultado = descargar_mes_bls(

                anio,

                mes,

                ahora,

                limite_fecha
            )

            eventos.extend(resultado)

        except (
            requests.RequestException,
            ValueError,
            TypeError
        ) as error:

            mensaje = (
                f"{anio}/{mes:02d}: {error}"
            )

            errores.append(mensaje)

            logger.warning(
                "Error BLS HTML: %s",
                mensaje
            )

    if errores:

        raise CalendarioBLSIncompleto(

            "Calendario BLS incompleto: "
            + " | ".join(errores),

            eventos
        )

    return eventos


# DESCARGAR CALENDARIO OFICIAL

def descargar_calendario(
    organismo,
    ahora,
    limite_fecha
):

    # CALENDARIOS DE POLITICA MONETARIA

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

    # BLS: ICS CON ALTERNATIVA HTML

    if organismo == "BLS":

        try:

            eventos = descargar_ics(

                organismo,

                ahora,

                limite_fecha
            )

            if eventos:

                logger.info(

                    "BLS ICS | %s eventos relevantes",

                    len(eventos)
                )

                return eventos

            logger.info(
                "BLS ICS sin eventos relevantes; "
                "comprobando calendario HTML"
            )

        except (
            requests.RequestException,
            ValueError,
            TypeError
        ) as error:

            logger.warning(

                "BLS ICS no disponible: %s. "
                "Consultando calendario oficial HTML.",

                error
            )

        return obtener_eventos_bls_html(

            ahora,

            limite_fecha
        )

    # CONSERVAR CALENDARIO BEA

    return descargar_ics(

        organismo,

        ahora,

        limite_fecha
    )


# CONSULTAR TODAS LAS FUENTES

def obtener_calendario_economico():

    ahora = datetime.now(timezone.utc)

    limite_fecha = ahora + timedelta(
        days=DIAS_PREVISION
    )

    eventos = []

    estado_fuentes = []

    # CONSULTAS SIMULTANEAS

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

            except CalendarioBLSIncompleto as error:

                # CONSERVAR LOS EVENTOS VALIDOS

                eventos.extend(error.eventos)

                logger.warning(
                    "Calendario BLS incompleto: %s",
                    error
                )

                estado_fuentes.append({

                    "fuente": organismo,

                    "estado": "Error",

                    "eventos": len(error.eventos),

                    "error": type(error).__name__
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

    # PRIORIZAR ACONTECIMIENTOS IMPORTANTES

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

    # MOSTRAR EN ORDEN CRONOLOGICO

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
