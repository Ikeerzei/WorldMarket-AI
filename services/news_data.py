
import calendar
import re
import html

from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor

import feedparser
import requests


# FUENTES DE INFORMACIÓN

FUENTES = {
    "Reserva Federal": {
        "url": "https://www.federalreserve.gov/feeds/press_all.xml",
        "tipo": "Institucional"
    },
    "Banco Central Europeo": {
        "url": "https://www.ecb.europa.eu/rss/press.html",
        "tipo": "Institucional"
    },
    "Blog del BCE": {
        "url": "https://www.ecb.europa.eu/rss/blog.html",
        "tipo": "Analisis institucional"
    },
    "CNBC World": {
        "url": "https://www.cnbc.com/id/100727362/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Economy": {
        "url": "https://www.cnbc.com/id/20910258/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Technology": {
        "url": "https://www.cnbc.com/id/19854910/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Earnings": {
        "url": "https://www.cnbc.com/id/15839135/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Asia": {
        "url": "https://www.cnbc.com/id/19832390/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Europe": {
        "url": "https://www.cnbc.com/id/19794221/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Investing": {
        "url": "https://www.cnbc.com/id/15839069/device/rss/rss.html",
        "tipo": "Medio financiero"
    }
}

# FUENTES MACROECONÓMICAS ADICIONALES

FUENTES.update({

    "BLS - Inflacion USA": {
        "url": "https://www.bls.gov/feed/cpi.rss",
        "tipo": "Institucional"
    },

    "BLS - Empleo USA": {
        "url": "https://www.bls.gov/feed/empsit.rss",
        "tipo": "Institucional"
    }

})

# FUENTES INTERNACIONALES ADICIONALES

FUENTES.update({

    "Bank of England": {
        "url": "https://www.bankofengland.co.uk/rss/news",
        "tipo": "Institucional"
    },

    "Bank of Japan": {
        "url": "https://www.boj.or.jp/en/rss/whatsnew.xml",
        "tipo": "Institucional"
    },

    "BLS": {
        "url": "https://www.bls.gov/feed/bls_latest.rss",
        "tipo": "Institucional"
    },

    "Financial Times": {
        "url": "https://www.ft.com/markets?format=rss",
        "tipo": "Medio financiero"
    },

    "The Guardian Business": {
        "url": "https://www.theguardian.com/business/rss",
        "tipo": "Medio financiero"
    },

    "Investing Stock Markets": {
        "url": "https://www.investing.com/rss/news_25.rss",
        "tipo": "Medio financiero"
    },

    "Investing Economic Indicators": {
        "url": "https://www.investing.com/rss/news_95.rss",
        "tipo": "Medio financiero"
    },

    "Aswath Damodaran": {
        "url": "https://aswathdamodaran.blogspot.com/feeds/posts/default",
        "tipo": "Analisis independiente"
    }

})


# NUEVAS FUENTES DE INVESTIGACIÓN GLOBAL

FUENTES.update({

    "Bank of Canada": {
        "url": "https://www.bankofcanada.ca/content_type/press-releases/feed/",
        "tipo": "Institucional"
    },

    "Reserve Bank of Australia": {
        "url": "https://www.rba.gov.au/rss/rss-cb-media-releases.xml",
        "tipo": "Institucional"
    },

    "BIS": {
        "url": "https://www.bis.org/doclist/all_pressrels.rss",
        "tipo": "Institucional"
    },

    "A Wealth of Common Sense": {
        "url": "https://awealthofcommonsense.com/feed/",
        "tipo": "Analisis independiente"
    }

})
# FUENTES ESPAÑOLAS DE ANÁLISIS PROFESIONAL

FUENTES.update({

    "Icaria Capital": {
        "url": "https://icariacap.substack.com/feed",
        "tipo": "Analisis independiente"
    },

    "Attitude Small Caps": {
        "url": "https://attitudesmallcaps.substack.com/feed",
        "tipo": "Analisis independiente"
    }

})
# LIMPIAR TEXTOS

def limpiar_texto(texto):

    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = html.unescape(texto)

    return " ".join(texto.split())


# CONSULTAR UNA FUENTE

def consultar_fuente(nombre, configuracion):

    noticias = []

    try:

        respuesta = requests.get(
            configuracion["url"],
            timeout=15,
            headers={
                "User-Agent": "WorldMarketAI/0.1"
            }
        )

        respuesta.raise_for_status()

        canal = feedparser.parse(respuesta.content)

        if not canal.entries and canal.get("bozo"):
            raise ValueError("Canal RSS incorrecto")

        for entrada in canal.entries:

            fecha = entrada.get("published_parsed")

            if fecha:

                fecha_publicacion = datetime.fromtimestamp(
                    calendar.timegm(fecha),
                    tz=timezone.utc
                )

                fecha_publicacion = (
                    fecha_publicacion.isoformat()
                )

            else:

                fecha_publicacion = None

            titulo = limpiar_texto(
                entrada.get("title", "")
            )

            enlace = entrada.get("link", "")

            if not titulo or not enlace.startswith(
                ("https://", "http://")
            ):
                continue

            noticias.append({
                "titulo": titulo,
                "resumen": limpiar_texto(
                    entrada.get("summary", "")
                ),
                "fuente": nombre,
                "tipo_fuente": configuracion["tipo"],
                "enlace": enlace,
                "fecha_publicacion": fecha_publicacion
            })

        return {
            "fuente": nombre,
            "estado": "Correcto",
            "noticias": noticias
        }

    except Exception as error:

        return {
            "fuente": nombre,
            "estado": "Error",
            "error": str(error),
            "noticias": []
        }


# RECOPILAR NOTICIAS DE TODAS LAS FUENTES

def obtener_noticias(dias=7):

    noticias = []
    estado_fuentes = []
    enlaces_vistos = set()
    titulos_vistos = set()

    with ThreadPoolExecutor(max_workers=5) as executor:

        tareas = [
            executor.submit(
                consultar_fuente,
                nombre,
                configuracion
            )
            for nombre, configuracion in FUENTES.items()
        ]

        resultados = [
            tarea.result()
            for tarea in tareas
        ]

    ahora = datetime.now(timezone.utc)
    fecha_limite = ahora - timedelta(days=dias)

    for resultado in resultados:

        estado_fuentes.append({
            "fuente": resultado["fuente"],
            "estado": resultado["estado"],
            "noticias_obtenidas": len(
                resultado["noticias"]
            ),
            "error": resultado.get("error")
        })

        for noticia in resultado["noticias"]:

            fecha = noticia["fecha_publicacion"]

            # Excluir fechas desconocidas o incorrectas

            if not fecha:
                continue

            fecha = datetime.fromisoformat(fecha)

            # DIFERENCIAR NOTICIAS Y ANÁLISIS PROFESIONALES

            tipo = noticia.get("tipo_fuente", "")

            dias_permitidos = dias

            if tipo in {
                "Analisis independiente",
                "Analisis institucional"
            }:

                dias_permitidos = max(dias, 30)

            limite_publicacion = ahora - timedelta(
                days=dias_permitidos
            )

            if fecha < limite_publicacion or fecha > ahora:
                continue

            enlace = noticia["enlace"]
            titulo = (
                noticia["fuente"],
                noticia["titulo"].casefold()
            )

            # Evitar noticias duplicadas

            if (
                enlace in enlaces_vistos
                or titulo in titulos_vistos
            ):
                continue

            enlaces_vistos.add(enlace)
            titulos_vistos.add(titulo)

            noticias.append(noticia)

    noticias.sort(
        key=lambda noticia: noticia["fecha_publicacion"],
        reverse=True
    )

    return {
        "noticias": noticias,
        "total_noticias": len(noticias),
        "estado_fuentes": estado_fuentes,
        "ultima_consulta": ahora.isoformat()
    }
