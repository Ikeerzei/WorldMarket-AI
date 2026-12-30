import re
import unicodedata

from datetime import datetime, timezone
from collections import Counter

from services.news_data import obtener_noticias


# TEMÁTICAS FINANCIERAS Y RELEVANCIA

TEMATICAS = {
    "Politica monetaria": {
        "peso": 5,
        "palabras": [
            "federal reserve", "fed", "ecb", "bce",
            "interest rates", "interest rate",
            "rate cut", "rate cuts",
            "rate hike", "rate hikes", "rate outlook",
            "fomc", "federal open market committee",
            "central bank", "monetary policy",
            "bank of england", "bank of japan",
            "bank of canada", "reserve bank of australia",
            "reserva federal", "banco central",
            "tipos de interes", "politica monetaria",
            "bajada de tipos", "subida de tipos"
        ]
    },
    "Inflacion": {
        "peso": 5,
        "palabras": [
            "inflation", "inflacion", "cpi", "ipc",
            "consumer prices", "pce",
            "core inflation", "inflacion subyacente",
            "precios al consumo", "disinflation"
        ]
    },
    "Economia global": {
        "peso": 5,
        "palabras": [
            "recession", "recesion",
            "gdp", "pib",
            "economic growth", "crecimiento economico",
            "unemployment", "desempleo",
            "employment", "empleo",
            "global economy", "economia global",
            "payrolls", "labor market", "labour market",
            "mercado laboral", "jobless claims",
            "economic slowdown", "desaceleracion economica",
            "consumer spending", "retail sales",
            "ventas minoristas"
        ]
    },
    "Empleo": {
        "peso": 4,
        "palabras": [
            "nonfarm payrolls", "payroll growth", "labor market",
            "labour market", "job openings", "jobless claims",
            "wage growth", "employment situation", "unemployment rate",
            "mercado laboral", "creacion de empleo", "salarios",
            "solicitudes de desempleo", "tasa de desempleo"
        ]
    },
    "Energia": {
        "peso": 3,
        "palabras": [
            "crude oil", "brent", "natural gas", "opec", "oil",
            "strait of hormuz", "hormuz", "ormuz",
            "energy supply", "electricity prices", "oil prices",
            "petroleo", "gas natural", "suministro energetico",
            "precios de la electricidad", "precios del crudo"
        ]
    },
    "Mercados financieros": {
        "peso": 5,
        "palabras": [
            "msci world", "s&p 500", "nasdaq",
            "dow jones", "stock market",
            "global stocks", "equities",
            "market selloff", "stock rally",
            "global markets", "world equities",
            "mercados financieros",
            "mercado bursatil",
            "bolsas mundiales",
            "renta variable",
            "mercados internacionales",
            "european stocks", "us stocks", "asian stocks",
            "stock markets", "wall street", "bond market",
            "bear market", "bull market", "bolsas"
        ]
    },
    "Grandes empresas": {
        "peso": 2,
        "palabras": [
            "nvidia", "apple", "microsoft",
            "amazon", "alphabet", "google",
            "meta", "broadcom", "tesla",
            "jpmorgan", "visa",
            "berkshire hathaway"
        ]
    },
    "Resultados empresariales": {
        "peso": 4,
        "palabras": [
            "earnings", "revenue", "profit",
            "financial results", "guidance",
            "quarterly results", "earnings growth",
            "beneficios", "resultados empresariales",
            "ingresos", "resultados trimestrales",
            "margenes empresariales",
            "corporate earnings"
        ]
    },
    "Tecnologia": {
        "peso": 3,
        "palabras": [
            "artificial intelligence",
            "inteligencia artificial",
            "semiconductors", "semiconductores",
            "chips", "data centers",
            "centros de datos", "technology",
            "tecnologia", "cloud computing"
        ]
    },
    "Geopolitica": {
        "peso": 4,
        "palabras": [
            "war", "conflict", "tariffs",
            "sanctions", "trade war",
            "geopolitical", "aranceles",
            "guerra comercial",
            "sanciones economicas",
            "trade restrictions",
            "trade tensions", "trade truce", "trade deal",
            "export controls", "chip curbs", "export curbs",
            "strike on", "strikes on", "ceasefire", "invasion",
            "blockade", "hormuz",
            "tensiones comerciales", "alto el fuego",
            "supply chain", "cadena de suministro"
        ]
    },
    "Divisas y materias primas": {
        "peso": 3,
        "palabras": [
            "dollar", "euro", "currency",
            "exchange rate", "oil prices",
            "energy prices", "bond yields",
            "dolar", "tipo de cambio",
            "precio del petroleo",
            "precios de la energia",
            "treasury yields", "yields",
            "eur usd", "eur/usd"
        ]
    },
    "Estabilidad financiera": {
        "peso": 5,
        "palabras": [
            "financial stability",
            "banking crisis",
            "credit risk",
            "liquidity",
            "financial conditions",
            "financial crisis",
            "credit markets",
            "estabilidad financiera",
            "crisis bancaria",
            "riesgo crediticio",
            "crisis financiera",
            "liquidez"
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
            "price to earnings",
            "valoracion",
            "perspectivas del mercado",
            "ciclo economico",
            "prima de riesgo",
            "expectativas de beneficios",
            "analisis fundamental"
        ]
    }
}


# TEMÁTICAS DE IMPACTO GENERAL

TEMATICAS_MACRO = {
    "Politica monetaria",
    "Inflacion",
    "Economia global",
    "Mercados financieros",
    "Estabilidad financiera",
    "Empleo",
    "Geopolitica"
}

# MOVIMIENTOS DE MERCADO CONTADOS SIN UNA EXPRESIÓN FIJA («Markets shrug off…»)

MOVIMIENTO_MERCADO = re.compile(
    r"(?<!prediction )\b(?:markets|stocks|shares|futures) (?:shrug|slide|slump|sink|fall|fell|drop|tumble|plunge|"
    r"rise|rose|jump|surge|soar|rally|climb|gain|steady|wobble|brace)\w*\b"
)

# FORMATOS QUE NO INFORMAN DE UN HECHO NUEVO
# Resúmenes del año, listas, pódcast, columnas de opinión, promociones y preguntas retóricas.

FORMATO_MENOR = re.compile(
    r"\b(?:podcast|quiz|newsletter|in pictures|video|animal spirits|talk your book)\b"
    r"|\b(?:\d+|three|four|five|six|seven|eight|nine|ten) (?:\w+ ){0,2}"
    r"(?:charts?|things|predictions|takeaways|ways|reasons|lessons|stocks to)\b"
    r"|\byear in (?:review|charts|pictures|numbers)\b|\b(?:best|worst|recommendations) of 20\d\d\b"
    r"|\s[-–—]\s*plus,|\bcramer\b"
    r"|^(?:was|is|are|why|how|should|could|can|what|who|which|where)\b.*\?"
    r"|^(?:why|how)\b",
    re.IGNORECASE,
)
# Avisa de algo que aún no ha ocurrido: si existe la noticia del hecho, debe ir por delante.
PREVIA = re.compile(
    r"\b(?:looks? for clues|awaits?|braces? for|ahead of|what to expect|week ahead|to watch|eyes)\b", re.IGNORECASE
)
PENALIZACION_PREVIA = 10
COLUMNA_FIRMADA = re.compile(r"\|\s*(?!.*\b(?:News|Business|Markets?|Economy|Money|World|Report|Live)\b)[A-Z][\w'’-]+(?: [A-Z][\w'’-]+){1,2}\s*$")
TEMA_AJENO = re.compile(r"\b(?:bitcoin|crypto\w*|ethereum|criptomonedas?)\b", re.IGNORECASE)


def es_formato_menor(titulo):
    titulo = str(titulo or "")
    if FORMATO_MENOR.search(titulo) or COLUMNA_FIRMADA.search(titulo):
        return True
    ajeno = TEMA_AJENO.search(titulo)
    if not ajeno:
        return False
    # «Fed cuts rates; bitcoin and stocks surge» trata de la Fed, no de criptomonedas.
    antes = normalizar_texto(titulo[:ajeno.start()])
    return not any(patron.search(antes) for tema in TEMATICAS_MACRO for _, patron in PATRONES[tema])


def categoria_principal(noticia):
    """Tema con más peso; el titular manda sobre el resumen."""
    categorias = noticia.get("categorias_titular") or noticia.get("categorias") or []
    return max(categorias, key=lambda nombre: TEMATICAS.get(nombre, {}).get("peso", 0), default=None)


# NORMALIZAR TEXTOS

def normalizar_texto(texto):
    texto = str(texto or "")

    texto = unicodedata.normalize("NFKD", texto)

    texto = "".join(
        caracter
        for caracter in texto
        if not unicodedata.combining(caracter)
    )

    texto = texto.casefold()

    texto = re.sub(
        r"[^\w\s]",
        " ",
        texto
    )

    return " ".join(texto.split())


# DETECTAR PALABRAS COMPLETAS

def contiene_palabra(texto, palabra):
    texto = normalizar_texto(texto)
    palabra = normalizar_texto(palabra)

    if not palabra:
        return False

    patron = (
        r"(?<!\w)"
        + re.escape(palabra)
        + r"(?!\w)"
    )

    return bool(re.search(patron, texto))


# PRECOMPILAR PATRONES PARA MEJORAR EL RENDIMIENTO

PATRONES = {}

for categoria, configuracion in TEMATICAS.items():
    PATRONES[categoria] = [
        (
            palabra,
            re.compile(
                r"(?<!\w)"
                + re.escape(normalizar_texto(palabra))
                + r"(?!\w)"
            )
        )
        for palabra in configuracion["palabras"]
    ]


# CLASIFICAR PROCEDENCIA

def clasificar_procedencia(noticia):
    tipo = normalizar_texto(
        noticia.get("tipo_fuente")
    )

    if tipo == "institucional":
        return (
            "Fuente primaria institucional",
            4
        )

    if tipo == "analisis institucional":
        return (
            "Analisis de organismo oficial",
            2
        )

    if tipo in {
        "analisis independiente",
        "opinion profesional",
        "analisis profesional"
    }:
        return (
            "Opinion o analisis de un especialista",
            2
        )

    if tipo == "medio financiero":
        return (
            "Fuente secundaria",
            3
        )

    return (
        "Fuente sin clasificar",
        1
    )


# ANALIZAR FECHA Y ACTUALIDAD

def analizar_actualidad(fecha_publicacion, ahora):
    try:
        fecha = datetime.fromisoformat(
            fecha_publicacion.replace("Z", "+00:00")
        )

        if fecha.tzinfo is None:
            return None, 0

        fecha = fecha.astimezone(timezone.utc)

        horas = (
            ahora - fecha
        ).total_seconds() / 3600

        if horas < 0:
            return None, 0

    except (
        ValueError,
        TypeError,
        AttributeError
    ):
        return None, 0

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

    return round(horas, 2), actualidad


# AGRUPAR PUBLICACIONES DEL MISMO MEDIO

def obtener_grupo_publicacion(fuente):
    fuente = normalizar_texto(fuente)

    if fuente.startswith("cnbc"):
        return "CNBC"

    if fuente.startswith("investing"):
        return "Investing"

    if fuente.startswith("bls"):
        return "BLS"

    if fuente in {
        "banco central europeo",
        "blog del bce"
    }:
        return "BCE"

    return fuente or "Desconocido"


# ANALIZAR UNA NOTICIA

def analizar_noticia(
    noticia,
    alias_activo=None,
    ahora=None
):
    if ahora is None:
        ahora = datetime.now(timezone.utc)

    titulo = normalizar_texto(
        noticia.get("titulo")
    )

    resumen = normalizar_texto(
        noticia.get("resumen")
    )

    categorias = []

    categorias_titular = []

    coincidencias = {}

    pesos = []

    # DETECTAR TEMÁTICAS RELEVANTES

    for categoria, configuracion in TEMATICAS.items():
        palabras_titulo = []

        palabras_resumen = []

        for palabra, patron in PATRONES[categoria]:
            if patron.search(titulo):
                palabras_titulo.append(palabra)

            elif patron.search(resumen):
                palabras_resumen.append(palabra)

        if categoria == "Mercados financieros" and MOVIMIENTO_MERCADO.search(titulo):
            palabras_titulo.append("movimiento de mercado")

        if not palabras_titulo and not palabras_resumen:
            continue

        categorias.append(categoria)

        coincidencias[categoria] = {
            "titular": palabras_titulo,
            "resumen": palabras_resumen
        }

        peso = configuracion["peso"]

        # EL TITULAR TIENE MAYOR IMPORTANCIA

        if palabras_titulo:
            categorias_titular.append(categoria)

            pesos.append(peso)

        else:
            pesos.append(max(1, (peso + 1) // 2))

    # UN ARTÍCULO QUE TOCA MUCHOS TEMAS NO ES MÁS IMPORTANTE: CADA TEMA EXTRA CUENTA LA MITAD

    relevancia = round(sum(
        peso / 2 ** posicion
        for posicion, peso in enumerate(sorted(pesos, reverse=True))
    ))

    # IDENTIFICAR EL ALCANCE DE LA NOTICIA

    impacto_macro = bool(
        set(categorias_titular)
        & TEMATICAS_MACRO
    )

    contiene_empresa = (
        "Grandes empresas" in categorias
    )

    # PREPARADO PARA ACCIONES INDIVIDUALES

    if isinstance(alias_activo, str):
        alias_activo = [alias_activo]

    alias = [
        normalizar_texto(nombre)
        for nombre in (alias_activo or [])
        if normalizar_texto(nombre)
    ]

    activo_en_titular = any(
        contiene_palabra(titulo, nombre)
        for nombre in alias
    )

    activo_en_resumen = any(
        contiene_palabra(resumen, nombre)
        for nombre in alias
    )

    activo_relacionado = (
        activo_en_titular
        or activo_en_resumen
    )

    if alias:
        alcance = "Contexto general"

        if activo_en_titular:
            relevancia += 8

            alcance = "Activo analizado"

        elif activo_en_resumen:
            relevancia += 4

            alcance = "Posible relacion con el activo"

    else:
        # MODO ACTUAL: MSCI WORLD

        if impacto_macro:
            alcance = "Mercado general"

            relevancia += 3

        elif contiene_empresa:
            alcance = "Empresa individual"

            # EVITAR SOBREVALORAR NOTICIAS EMPRESARIALES

            relevancia = min(relevancia, 6)

        else:
            alcance = "Sector o contexto economico"

    # ANALIZAR ACTUALIDAD

    horas, actualidad = analizar_actualidad(
        noticia.get("fecha_publicacion"),
        ahora
    )

    # ANALIZAR PROCEDENCIA

    procedencia, prioridad_fuente = (
        clasificar_procedencia(noticia)
    )

    # PUNTUACIÓN INTERNA

    puntuacion = (
        relevancia * 3
        + actualidad
        + prioridad_fuente
    )

    if PREVIA.search(str(noticia.get("titulo") or "")):
        puntuacion = max(1, puntuacion - PENALIZACION_PREVIA)

    if horas is None or relevancia == 0:
        puntuacion = 0

    if relevancia >= 8:
        nivel = "Alta"

    elif relevancia >= 4:
        nivel = "Media"

    else:
        nivel = "Baja"

    resultado = noticia.copy()

    resultado.update({
        # CAMPOS ANTERIORES
        "categorias": categorias,
        "relevancia": relevancia,
        "nivel_relevancia": nivel,
        "actualidad": actualidad,
        "antiguedad_horas": horas,
        "procedencia": procedencia,
        "puntuacion": puntuacion,
        "veracidad": "Pendiente de contrastar",
        # NUEVOS CAMPOS
        "categorias_titular": categorias_titular,
        "formato_menor": es_formato_menor(noticia.get("titulo")),
        "coincidencias": coincidencias,
        "prioridad_fuente": prioridad_fuente,
        "alcance": alcance,
        "impacto_macro": impacto_macro,
        "activo_relacionado": activo_relacionado,
        "fecha_valida": horas is not None
    })

    return resultado


# DETECTAR PUBLICACIONES REPETIDAS

def eliminar_duplicados(noticias):
    resultado = []

    titulos_vistos = set()

    enlaces_vistos = set()

    resumenes_vistos = set()

    for noticia in noticias:
        titulo = normalizar_texto(
            noticia.get("titulo")
        )

        resumen = normalizar_texto(
            noticia.get("resumen")
        )

        enlace = noticia.get("enlace")

        if not titulo or not enlace:
            continue

        if titulo in titulos_vistos:
            continue

        if enlace in enlaces_vistos:
            continue

        if (
            len(resumen) >= 150
            and resumen in resumenes_vistos
        ):
            continue

        titulos_vistos.add(titulo)

        enlaces_vistos.add(enlace)

        if len(resumen) >= 150:
            resumenes_vistos.add(resumen)

        resultado.append(noticia)

    return resultado


# SELECCIONAR NOTICIAS DIVERSIFICADAS

def seleccionar_prioritarias(noticias, limite):
    limite = max(0, int(limite))

    if limite == 0:
        return []

    seleccionadas = []

    restantes = []

    contador = Counter()

    maximo_por_grupo = max(
        2,
        (limite + 3) // 4
    )

    # PRIORIZAR LA DIVERSIDAD DE FUENTES

    for noticia in noticias:
        grupo = obtener_grupo_publicacion(
            noticia.get("fuente")
        )

        if contador[grupo] >= maximo_por_grupo:
            restantes.append(noticia)

            continue

        seleccionadas.append(noticia)

        contador[grupo] += 1

        if len(seleccionadas) >= limite:
            break

    # COMPLETAR SI EXISTEN POCAS FUENTES

    if len(seleccionadas) < limite:
        disponibles = limite - len(seleccionadas)

        seleccionadas.extend(
            restantes[:disponibles]
        )

    seleccionadas.sort(
        key=lambda noticia: noticia["puntuacion"],
        reverse=True
    )

    return seleccionadas


# ANALIZAR TODAS LAS NOTICIAS

def analizar_noticias(
    dias=7,
    limite=50,
    alias_activo=None,
    corte=None,
    historial=None,
    cierres_xams=None,
):
    ahora = corte or datetime.now(timezone.utc)
    if ahora.tzinfo is None or ahora.utcoffset() is None:
        raise ValueError("El corte de noticias debe incluir zona horaria")

    datos = obtener_noticias(dias=dias, corte=ahora)

    ahora = ahora.astimezone(timezone.utc)

    noticias_analizadas = [
        analizar_noticia(
            noticia,
            alias_activo=alias_activo,
            ahora=ahora
        )
        for noticia in datos["noticias"]
    ]

    # CONSERVAR TODAS LAS NOTICIAS ANALIZADAS
    # PARA EL CONTRASTE Y OTROS SERVICIOS

    relevantes = [
        noticia
        for noticia in noticias_analizadas
        if noticia["relevancia"] > 0
        and noticia["fecha_valida"]
    ]

    relevantes.sort(
        key=lambda noticia: (
            noticia["puntuacion"],
            noticia["actualidad"],
            noticia["prioridad_fuente"]
        ),
        reverse=True
    )

    sin_duplicados = eliminar_duplicados(
        relevantes
    )

    # EVITAR NOTICIAS DE RELEVANCIA MUY BAJA

    candidatas = [
        noticia
        for noticia in sin_duplicados
        if noticia["relevancia"] >= 4
    ]

    # Agrupar publicaciones del mismo asunto sin tratarlas como confirmacion.
    from analysis.news_events import agrupar_eventos, medir_movimiento_observado

    eventos = agrupar_eventos(candidatas)
    por_enlace = {noticia.get("enlace"): noticia for noticia in candidatas if noticia.get("enlace")}
    for evento in eventos:
        reaccion = medir_movimiento_observado(evento, historial, cierres_xams)
        evento["reaccion_mercado_observada"] = reaccion
        fecha_evento = evento.get("fecha_evento")
        evento["estado_fecha_evento"] = (
            "Fecha proporcionada por una fuente; sin contraste independiente"
            if fecha_evento else "Fecha del acontecimiento no disponible; no se infiere de la publicación"
        )
        for articulo in evento["noticias"]:
            noticia = por_enlace.get(articulo.get("enlace"))
            if noticia is None:
                continue
            noticia.update({
                "evento_id": evento["id"],
                "evento_repeticion_lote": evento["novedad_en_lote"],
                "estado_informativo": evento["estado_informativo"],
                "estado_verificacion": evento["descripcion_estado_informativo"],
                "diversidad_fuentes": len(evento["fuentes"]),
                "mecanismo_economico_posible": evento["mecanismo_economico"],
                "reaccion_mercado_observada": reaccion,
                "fecha_evento": fecha_evento,
                "fecha_evento_verificada": False,
                "estado_fecha_evento": evento["estado_fecha_evento"],
                "limitacion_evento": evento["limitacion"],
            })

    prioritarias = seleccionar_prioritarias(
        candidatas,
        limite
    )

    return {
        "total_recopiladas": datos["total_noticias"],
        "total_analizadas": len(noticias_analizadas),
        "total_relevantes": len(relevantes),
        "total_sin_duplicados": len(sin_duplicados),
        "total_candidatas": len(candidatas),
        "total_duplicados": (
            len(relevantes) - len(sin_duplicados)
        ),
        "noticias_prioritarias": prioritarias,
        "eventos": eventos,
        "noticias_analizadas": noticias_analizadas,
        "estado_fuentes": datos["estado_fuentes"],
        "ultima_consulta": datos["ultima_consulta"]
    }
