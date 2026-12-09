
import re

from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from bs4 import BeautifulSoup


# CONFIGURACIÓN GENERAL

ZONA_HORARIA = ZoneInfo("Europe/Madrid")

URL_FED = (
    "https://www.federalreserve.gov/"
    "monetarypolicy/fomccalendars.htm"
)

URL_BCE = (
    "https://www.ecb.europa.eu/press/"
    "calendars/mgcgc/html/index.en.html"
)


# MESES DEL CALENDARIO ESTADOUNIDENSE

MESES = {

    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12
}

MESES.update({

    nombre[:3]: numero

    for nombre, numero in list(MESES.items())
})

PATRON_MESES = "|".join(

    sorted(MESES, key=len, reverse=True)
)


# DESCARGAR PÁGINA OFICIAL

def descargar_texto(url):

    respuesta = requests.get(

        url,

        timeout=(5, 15),

        headers={

            "User-Agent": "WorldMarketAI/0.4",

            "Accept-Language": "en-US,en;q=0.9"
        }
    )

    respuesta.raise_for_status()

    pagina = BeautifulSoup(

        respuesta.content,

        "html.parser"
    )

    texto = pagina.get_text(
        " ",
        strip=True
    )

    return " ".join(texto.split())


# CONSTRUIR EVENTO ECONÓMICO

def crear_evento(
    nombre,
    fecha,
    organismo,
    fuente
):

    return {

        "nombre": nombre,

        "titulo_original": nombre,

        "categoria": "Politica monetaria",

        "impacto": "Alto",

        "fecha": fecha.isoformat(),

        "hora_confirmada": False,

        "organismo": organismo,

        "fuente": fuente,

        "estado": "Fecha prevista",

        "tipo_dato": (
            "Acontecimiento economico previsto"
        ),

        "limitacion": (
            "Hora exacta no verificada. "
            "Si es hoy, el evento podria haber ocurrido."
        )
    }


# OBTENER CALENDARIO DE LA RESERVA FEDERAL

def obtener_eventos_fed(
    ahora,
    limite_fecha
):

    texto = descargar_texto(URL_FED)

    inicio = ahora.astimezone(
        ZONA_HORARIA
    ).date()

    final = limite_fecha.astimezone(
        ZONA_HORARIA
    ).date()

    cabeceras = list(

        re.finditer(

            r"\b(\d{4})\s+FOMC Meetings\b",

            texto,

            flags=re.IGNORECASE
        )
    )

    if not cabeceras:

        raise ValueError(
            "Calendario FOMC no reconocido"
        )

    patron = re.compile(

        rf"\b({PATRON_MESES})"

        rf"(?:\s*/\s*({PATRON_MESES}))?"

        r"\s+(\d{1,2})"

        r"\s*[-–—]\s*(\d{1,2})\*?",

        flags=re.IGNORECASE
    )

    eventos = []

    anos_detectados = set()

    for i, cabecera in enumerate(cabeceras):

        ano = int(cabecera.group(1))

        if not inicio.year <= ano <= final.year:

            continue

        fin_bloque = (

            cabeceras[i + 1].start()

            if i + 1 < len(cabeceras)

            else len(texto)
        )

        bloque = texto[
            cabecera.end():fin_bloque
        ]

        # EVITAR NOTAS SOBRE OTROS AÑOS

        bloque = re.split(

            r"\bNote:|Back to Top",

            bloque,

            maxsplit=1,

            flags=re.IGNORECASE
        )[0]

        reuniones = list(
            patron.finditer(bloque)
        )

        if reuniones:

            anos_detectados.add(ano)

        for j, reunion in enumerate(reuniones):

            mes_inicio = MESES[
                reunion.group(1).lower()
            ]

            mes_final = (

                MESES[reunion.group(2).lower()]

                if reunion.group(2)

                else mes_inicio
            )

            dia_final = int(
                reunion.group(4)
            )

            ano_final = ano

            if mes_final < mes_inicio:

                ano_final += 1

            try:

                fecha = datetime(

                    ano_final,

                    mes_final,

                    dia_final

                ).date()

            except ValueError:

                continue

            if not inicio <= fecha <= final:

                continue

            fin_reunion = (

                reuniones[j + 1].start()

                if j + 1 < len(reuniones)

                else len(bloque)
            )

            descripcion = bloque[
                reunion.end():fin_reunion
            ].casefold()

            if "monetary policy strategy meeting" in descripcion:

                nombre = "Reunion de estrategia de la Fed"

            else:

                nombre = "Fin de reunion de la Fed (FOMC)"

            eventos.append(

                crear_evento(

                    nombre,

                    fecha,

                    "FED",

                    URL_FED
                )
            )

    anos_necesarios = set(

        range(
            inicio.year,
            final.year + 1
        )
    )

    if not anos_necesarios.issubset(anos_detectados):

        raise ValueError(
            "Calendario FOMC incompleto"
        )

    return eventos


# OBTENER CALENDARIO DEL BCE

def obtener_eventos_bce(
    ahora,
    limite_fecha
):

    texto = descargar_texto(URL_BCE)

    inicio = ahora.astimezone(
        ZONA_HORARIA
    ).date()

    final = limite_fecha.astimezone(
        ZONA_HORARIA
    ).date()

    fechas = list(

        re.finditer(

            r"\b\d{2}/\d{2}/\d{4}\b",

            texto
        )
    )

    eventos = []

    total_reuniones = 0

    for i, coincidencia in enumerate(fechas):

        final_bloque = (

            fechas[i + 1].start()

            if i + 1 < len(fechas)

            else len(texto)
        )

        descripcion = texto[

            coincidencia.end():final_bloque

        ].casefold()

        # SOLO REUNIONES DE POLÍTICA MONETARIA

        if "non-monetary" in descripcion:

            continue

        if "monetary policy meeting" not in descripcion:

            continue

        # SELECCIONAR EL DÍA DE LA DECISIÓN

        if "day 2" not in descripcion:

            continue

        total_reuniones += 1

        try:

            fecha = datetime.strptime(

                coincidencia.group(),

                "%d/%m/%Y"

            ).date()

        except ValueError:

            continue

        if not inicio <= fecha <= final:

            continue

        eventos.append(

            crear_evento(

                "Decision de politica monetaria del BCE",

                fecha,

                "BCE",

                URL_BCE
            )
        )

    if total_reuniones == 0:

        raise ValueError(
            "Calendario del BCE no reconocido"
        )

    return eventos
