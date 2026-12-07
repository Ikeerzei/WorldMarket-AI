
import re

from datetime import datetime, timezone

from services.news_data import obtener_noticias


# TEMÁTICAS FINANCIERAS Y RELEVANCIA

TEMATICAS = {
    "Politica monetaria": {
        "peso": 5,
        "palabras": [
            "federal reserve", "fed", "ecb", "bce",
            "interest rates", "rate cut", "rate hike",
            "tipos de interes", "central bank",
            "monetary policy"
        ]
    },
    "Inflacion": {
        "peso": 5,
        "palabras": [
            "inflation", "inflacion", "cpi", "ipc",
            "consumer prices", "pce"
        ]
    },
    "Economia global": {
        "peso": 4,
        "palabras": [
            "recession", "recesion", "gdp", "pib",
            "economic growth", "unemployment",
            "employment", "global economy"
        ]
    },
    "Mercados financieros": {
        "peso": 5,
        "palabras": [
            "msci world", "s&p 500", "nasdaq",
            "dow jones", "stock market",
            "global stocks", "equities",
            "market selloff", "stock rally"
        ]
    },
    "Grandes empresas": {
        "peso": 4,
        "palabras": [
            "nvidia", "apple", "microsoft",
            "amazon", "alphabet", "google",
            "meta", "broadcom", "tesla"
        ]
    },
    "Resultados empresariales": {
        "peso": 4,
        "palabras": [
            "earnings", "revenue", "profit",
            "financial results", "guidance",
            "beneficios", "resultados"
        ]
    },
    "Tecnologia": {
        "peso": 3,
        "palabras": [
            "artificial intelligence",
            "semiconductors", "chips",
            "data centers", "technology"
        ]
    },
    "Geopolitica": {
        "peso": 4,
        "palabras": [
            "war", "conflict", "tariffs",
            "sanctions", "trade war",
            "geopolitical", "aranceles"
        ]
    },
    "Divisas y materias primas": {
        "peso": 3,
        "palabras": [
            "dollar", "euro", "currency",
            "exchange rate", "oil prices",
            "energy prices", "bond yields"
        ]
    }
}


# AMPLIAR TEMÁTICAS FINANCIERAS

TEMATICAS["Grandes empresas"]["palabras"].extend([
    "jpmorgan",
    "visa",
    "berkshire hathaway"
])

TEMATICAS["Politica monetaria"]["palabras"].extend([
    "bank of canada",
    "reserve bank of australia",
    "bank of japan",
    "bank of england",
    "rate cuts",
    "rate hikes",
    "interest rate"
])

TEMATICAS.update({

    "Estabilidad financiera": {
        "peso": 4,
        "palabras": [
            "financial stability",
            "banking crisis",
            "credit risk",
            "liquidity",
            "financial conditions",
            "financial crisis",
            "credit markets"
        ]
    },

    "Valoracion e inversion": {
        "peso": 3,
        "palabras": [
            "valuation",
            "market outlook",
            "market cycle",
            "earnings expectations",
            "asset allocation",
            "equity risk premium",
            "price to earnings"
        ]
    }

})

# DETECTAR PALABRAS COMPLETAS

def contiene_palabra(texto, palabra):

    patron = r"(?<!\w)" + re.escape(palabra) + r"(?!\w)"

    return bool(re.search(patron, texto))


# ANALIZAR UNA NOTICIA

def analizar_noticia(noticia):

    texto = (
        noticia["titulo"] + " " + noticia["resumen"]
    ).casefold()

    categorias = []
    relevancia = 0

    for categoria, configuracion in TEMATICAS.items():

        coincidencias = [
            palabra
            for palabra in configuracion["palabras"]
            if contiene_palabra(texto, palabra)
        ]

        if coincidencias:

            categorias.append(categoria)
            relevancia += configuracion["peso"]

    # ANALIZAR ACTUALIDAD

    fecha = datetime.fromisoformat(
        noticia["fecha_publicacion"]
    )

    ahora = datetime.now(timezone.utc)

    horas = (ahora - fecha).total_seconds() / 3600

    if horas <= 6:
        actualidad = 5
    elif horas <= 24:
        actualidad = 4
    elif horas <= 48:
        actualidad = 3
    elif horas <= 72:
        actualidad = 2
    else:
        actualidad = 1

    # CLASIFICAR PROCEDENCIA

    tipo = noticia["tipo_fuente"]

    if tipo == "Institucional":
        procedencia = "Fuente primaria institucional"

    elif tipo == "Analisis institucional":
        procedencia = "Analisis de organismo oficial"


    elif tipo == "Analisis independiente":
        procedencia = "Opinion o analisis de un especialista"

    else:
        procedencia = "Fuente secundaria"


    # PUNTUACIÓN INTERNA DE PRIORIDAD

    puntuacion = relevancia * 2 + actualidad

    if relevancia >= 9:
        nivel = "Alta"
    elif relevancia >= 4:
        nivel = "Media"
    else:
        nivel = "Baja"

    resultado = noticia.copy()

    resultado.update({
        "categorias": categorias,
        "relevancia": relevancia,
        "nivel_relevancia": nivel,
        "actualidad": actualidad,
        "antiguedad_horas": round(horas, 2),
        "procedencia": procedencia,
        "puntuacion": puntuacion,
        "veracidad": "Pendiente de contrastar"
    })

    return resultado


# ANALIZAR TODAS LAS NOTICIAS

def analizar_noticias(dias=7, limite=50):

    datos = obtener_noticias(dias=dias)

    noticias_analizadas = [
        analizar_noticia(noticia)
        for noticia in datos["noticias"]
    ]

    relevantes = [
        noticia
        for noticia in noticias_analizadas
        if noticia["relevancia"] > 0
    ]

    relevantes.sort(
        key=lambda noticia: noticia["puntuacion"],
        reverse=True
    )

    return {
        "total_recopiladas": datos["total_noticias"],
        "total_analizadas": len(noticias_analizadas),
        "total_relevantes": len(relevantes),
        "noticias_prioritarias": relevantes[:limite],
        "noticias_analizadas": noticias_analizadas,
        "estado_fuentes": datos["estado_fuentes"],
        "ultima_consulta": datos["ultima_consulta"]
    }
