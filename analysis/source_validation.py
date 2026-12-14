
import re
import unicodedata

from datetime import datetime, timezone
from urllib.parse import urlsplit

from analysis.news_analysis import analizar_noticias
from analysis.news_language import (
    clasificar_mencion_rumor,
    clasificar_estado_afirmacion,
    evidencia_apoya_parcialmente,
)


def url_publica_valida(url):
    if not isinstance(url, str) or len(url) > 350 or any(
        caracter.isspace() or ord(caracter) < 32 or ord(caracter) == 127 or caracter in "<>()\\"
        for caracter in url
    ):
        return False
    try:
        partes = urlsplit(url)
        return (
            partes.scheme in ("http", "https")
            and bool(re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z][a-z0-9-]*", partes.hostname or "", re.IGNORECASE))
            and partes.port in (None, 80, 443)
            and "@" not in partes.netloc
        )
    except ValueError:
        return False


# GRUPOS DE FUENTES

GRUPOS_FUENTES = {

    # BANCOS CENTRALES Y ORGANISMOS OFICIALES

    "Reserva Federal": "FED",
    "Banco Central Europeo": "BCE",
    "Blog del BCE": "BCE",
    "Bank of England": "BOE",
    "Bank of Japan": "BOJ",
    "Bank of Canada": "BOC",
    "Reserve Bank of Australia": "RBA",
    "BIS": "BIS",

    "BLS": "BLS",
    "BLS - Inflacion USA": "BLS",
    "BLS - Empleo USA": "BLS",

    # MEDIOS FINANCIEROS

    "CNBC World": "CNBC",
    "CNBC Economy": "CNBC",
    "CNBC Technology": "CNBC",
    "CNBC Earnings": "CNBC",
    "CNBC Asia": "CNBC",
    "CNBC Europe": "CNBC",
    "CNBC Investing": "CNBC",

    "Financial Times": "Financial Times",
    "The Guardian Business": "The Guardian",

    "Investing Stock Markets": "Investing",
    "Investing Economic Indicators": "Investing",

    # INVERSORES Y ANALISTAS

    "Aswath Damodaran": "Damodaran",
    "A Wealth of Common Sense": "Ben Carlson",
    "Icaria Capital": "Icaria Capital",
    "Attitude Small Caps": "Attitude Gestion"
}


# CLASIFICACIÓN DE FUENTES

GRUPOS_INSTITUCIONALES = {

    "FED",
    "BCE",
    "BOE",
    "BOJ",
    "BOC",
    "RBA",
    "BIS",
    "BLS"
}


GRUPOS_FINANCIEROS = {

    "CNBC",
    "Financial Times",
    "The Guardian",
    "Investing"
}


GRUPOS_ANALISTAS = {

    "Damodaran",
    "Ben Carlson",
    "Icaria Capital",
    "Attitude Gestion"
}


# PALABRAS POCO RELEVANTES

PALABRAS_VACIAS = {

    "the", "a", "an", "and", "or", "of",
    "to", "in", "on", "for", "with", "is",
    "are", "as", "at", "by", "from",
    "that", "this", "will", "has", "have",
    "was", "were", "been", "said",

    "el", "la", "los", "las", "de",
    "del", "en", "un", "una", "y",
    "por", "para", "con", "que",
    "sobre", "como", "este", "esta",
    "sus", "son", "fue", "han"
}


# IDENTIFICAR EL GRUPO DE UNA FUENTE

def obtener_grupo(fuente):

    return GRUPOS_FUENTES.get(fuente)


# CLASIFICAR LA NATURALEZA DE LA FUENTE

def clasificar_fuente(noticia):

    fuente = noticia.get("fuente", "")

    grupo = obtener_grupo(fuente)

    if fuente == "Blog del BCE":

        return "Analisis institucional"

    if grupo in GRUPOS_INSTITUCIONALES:

        return "Publicacion institucional"

    if grupo in GRUPOS_FINANCIEROS:

        return "Medio financiero"

    if grupo in GRUPOS_ANALISTAS:

        return "Opinion profesional"

    return "Fuente sin clasificar"


# DETERMINAR LA PRIORIDAD DE CONSULTA

def prioridad_fuente(noticia):

    categoria = clasificar_fuente(noticia)

    prioridades = {

        "Publicacion institucional": 4,

        "Medio financiero": 3,

        "Analisis institucional": 2,

        "Opinion profesional": 2,

        "Fuente sin clasificar": 1
    }

    return prioridades.get(categoria, 1)


# NORMALIZAR TEXTO

def normalizar_texto(texto):

    texto = str(texto or "")

    texto = unicodedata.normalize(
        "NFKD",
        texto
    )

    texto = "".join(

        caracter

        for caracter in texto

        if not unicodedata.combining(caracter)
    )

    texto = texto.casefold()

    return " ".join(
        re.findall(r"\b\w+\b", texto)
    )


def obtener_palabras(texto):

    palabras = normalizar_texto(texto).split()

    return {

        palabra

        for palabra in palabras

        if len(palabra) > 2

        and palabra not in PALABRAS_VACIAS
    }


# VALIDAR FECHAS DE PUBLICACIÓN

def obtener_fecha(valor):

    if not valor:
        return None

    try:

        fecha = datetime.fromisoformat(
            valor.replace("Z", "+00:00")
        )

        if fecha.tzinfo is None:

            return None

        return fecha.astimezone(
            timezone.utc
        )

    except (
        ValueError,
        TypeError,
        AttributeError
    ):

        return None


# COMPARAR DOS TITULARES

def calcular_similitud(titulo1, titulo2):

    palabras1 = obtener_palabras(titulo1)

    palabras2 = obtener_palabras(titulo2)

    comunes = palabras1 & palabras2

    union = palabras1 | palabras2

    if not union or len(comunes) < 4:

        return 0.0

    return len(comunes) / len(union)


# DETECTAR POSIBLES NOTICIAS REPLICADAS

def detectar_posible_copia(noticia, otra):

    titulo1 = normalizar_texto(
        noticia.get("titulo")
    )

    titulo2 = normalizar_texto(
        otra.get("titulo")
    )

    if titulo1 and titulo1 == titulo2:

        return True

    resumen1 = normalizar_texto(
        noticia.get("resumen")
    )

    resumen2 = normalizar_texto(
        otra.get("resumen")
    )

    if (
        len(resumen1) >= 100

        and resumen1 == resumen2
    ):

        return True

    return False


# BUSCAR PUBLICACIONES RELACIONADAS

def buscar_coincidencias(noticia, noticias):

    coincidencias = []

    grupo_original = obtener_grupo(
        noticia.get("fuente")
    )

    if grupo_original is None:

        return coincidencias

    fecha_original = obtener_fecha(
        noticia.get("fecha_publicacion")
    )

    if fecha_original is None:

        return coincidencias

    enlaces_vistos = set()

    for otra in noticias:

        enlace = otra.get("enlace")

        if not enlace:

            continue

        if noticia.get("enlace") == enlace:

            continue

        if enlace in enlaces_vistos:

            continue

        grupo = obtener_grupo(
            otra.get("fuente")
        )

        # EXCLUIR FUENTES DEL MISMO GRUPO

        if grupo is None or grupo == grupo_original:

            continue

        fecha = obtener_fecha(
            otra.get("fecha_publicacion")
        )

        if fecha is None:

            continue

        diferencia_horas = abs(

            (fecha - fecha_original).total_seconds()

        ) / 3600

        if diferencia_horas > 48:

            continue

        similitud = calcular_similitud(

            noticia.get("titulo"),

            otra.get("titulo")
        )

        if similitud >= 0.45:

            posible_copia = detectar_posible_copia(
                noticia,
                otra
            )

            coincidencias.append({

                "fuente": otra.get("fuente"),

                "grupo": grupo,

                "categoria_fuente": clasificar_fuente(
                    otra
                ),

                "prioridad_fuente": prioridad_fuente(
                    otra
                ),

                "titulo": otra.get("titulo"),

                "resumen": otra.get("resumen"),

                "enlace": enlace,

                "fecha_publicacion": otra.get(
                    "fecha_publicacion"
                ),

                "similitud": round(similitud, 3),

                "posible_copia": posible_copia,

                "confirmacion_independiente": False
            })

            enlaces_vistos.add(enlace)

    # PRIORIZAR PUBLICACIONES NO REPLICADAS

    coincidencias.sort(

        key=lambda dato: (

            not dato["posible_copia"],

            dato["prioridad_fuente"],

            dato["similitud"]
        ),

        reverse=True
    )

    return coincidencias


# EVALUAR EVIDENCIA DISPONIBLE

def evaluar_evidencia(noticia, noticias):

    resultado = noticia.copy()

    coincidencias = buscar_coincidencias(
        noticia,
        noticias
    )

    categoria = clasificar_fuente(noticia)

    prioridad = prioridad_fuente(noticia)

    grupo_original = obtener_grupo(
        noticia.get("fuente")
    )

    # GRUPOS CON PUBLICACIONES RELACIONADAS

    grupos = {

        coincidencia["grupo"]

        for coincidencia in coincidencias
    }

    if grupo_original:

        grupos.add(grupo_original)

    # POSIBLE COBERTURA FACTUAL ADICIONAL

    grupos_adicionales = {

        coincidencia["grupo"]

        for coincidencia in coincidencias

        if not coincidencia["posible_copia"]

        and coincidencia["categoria_fuente"] in {

            "Publicacion institucional",

            "Medio financiero"
        }
    }

    # DESCRIBIR LA DIVERSIDAD DE COBERTURA SIN CONFUNDIRLA CON CORROBORACION

    if grupo_original is None:

        diversidad = "Procedencia sin clasificar"

    elif len(grupos) >= 3:

        diversidad = "Alta"

    elif len(grupos) == 2:

        diversidad = "Media"

    else:

        diversidad = "Limitada"

    cobertura = (
        f"Diversidad {diversidad}; no confirma veracidad ni independencia "
        "editorial, y puede incluir sindicación."
    )

    estado_afirmacion = clasificar_estado_afirmacion(noticia.get("titulo"), noticia.get("resumen"))
    estado_mencion_rumor = clasificar_mencion_rumor(noticia.get("titulo"), noticia.get("resumen"))
    apoyos_parciales = [
        coincidencia
        for coincidencia in coincidencias
        if not coincidencia["posible_copia"]
        and coincidencia["categoria_fuente"] in {"Publicacion institucional", "Medio financiero"}
        and evidencia_apoya_parcialmente(
            noticia.get("titulo"), coincidencia.get("titulo"), coincidencia.get("resumen")
        )
    ]
    if estado_afirmacion == "disputado_o_contradictorio":
        estado_verificacion = "Titular y resumen contienen afirmaciones contradictorias; no resueltas"
    elif estado_afirmacion == "negacion_comunicada":
        estado_verificacion = "Una fuente comunica una negación; su veracidad no se ha contrastado"
    elif estado_mencion_rumor == "mencionado":
        estado_verificacion = "Rumor o especulación mencionados; no verificados"
    elif apoyos_parciales:
        estado_verificacion = "Corroboración parcial atribuida a varias fuentes; independencia no verificada"
    elif categoria == "Publicacion institucional":
        estado_verificacion = "Fuente primaria: acredita que el organismo publicó este material, no todas sus afirmaciones"
    elif categoria in {"Opinion profesional", "Analisis institucional"}:
        estado_verificacion = "Opinión o análisis; no es confirmación independiente"
    elif len(grupos) >= 2:
        estado_verificacion = "Varios grupos de publicación relacionados; puede haber sindicación, independencia y veracidad por verificar"
    else:
        estado_verificacion = "Una fuente secundaria; sin corroboración confirmada"

    # DESCRIBIR LA NATURALEZA DE LA EVIDENCIA

    if categoria == "Publicacion institucional":

        naturaleza = (

            "Publicacion de un organismo oficial. "
            "Distinguir datos oficiales de previsiones "
            "y declaraciones."
        )

    elif categoria == "Medio financiero":

        naturaleza = (

            "Informacion periodistica. "
            "Requiere comprobar la fuente original "
            "y el contexto de la noticia."
        )

    elif categoria == "Opinion profesional":

        naturaleza = (

            "Interpretacion de un inversor o analista. "
            "No equivale a un hecho confirmado."
        )

    elif categoria == "Analisis institucional":

        naturaleza = (

            "Analisis publicado por una institucion. "
            "Puede contener opiniones y previsiones."
        )

    else:

        naturaleza = (

            "Procedencia no clasificada. "
            "Utilizar con especial precaucion."
        )

    resultado.update({

        "categoria_fuente": categoria,

        "prioridad_fuente": prioridad,

        "naturaleza_evidencia": naturaleza,

        "grupo_fuente": grupo_original,

        "cobertura_informativa": cobertura,

        "diversidad_fuentes": diversidad,

        "estado_verificacion": estado_verificacion,
        "estado_afirmacion": (
            "corroboracion_parcial_atribuida"
            if estado_afirmacion == "sin_verificar" and estado_mencion_rumor is None and apoyos_parciales
            else estado_afirmacion
        ),
        "negacion_comunicada": estado_afirmacion == "negacion_comunicada",

        "grupos_detectados": sorted(grupos),

        "total_grupos": len(grupos),

        "grupos_adicionales": sorted(
            grupos_adicionales
        ),

        "total_grupos_adicionales": len(
            grupos_adicionales
        ),

        "publicaciones_relacionadas": coincidencias[:8],

        "posibles_copias": sum(

            1

            for coincidencia in coincidencias

            if coincidencia["posible_copia"]
        ),

        "veracidad": "Pendiente de contrastar",

        "confirmacion_independiente": False,

        "limitacion_contraste": (

            "La similitud entre titulares indica "
            "posible relacion tematica, pero no "
            "confirma la veracidad ni la independencia "
            "de las publicaciones."
        )
    })

    return resultado


# CONTRASTAR LAS NOTICIAS PRIORITARIAS

def contrastar_noticias(dias=7, limite=50, *, corte=None, historial=None, cierres_xams=None):

    datos = analizar_noticias(

        dias=dias,

        limite=limite,
        corte=corte,
        historial=historial,
        cierres_xams=cierres_xams,
    )

    noticias = datos["noticias_analizadas"]

    noticias_contrastadas = [

        evaluar_evidencia(noticia, noticias)

        for noticia in datos["noticias_prioritarias"]
    ]

    datos["noticias_prioritarias"] = (
        noticias_contrastadas
    )

    datos["total_contrastadas"] = len(
        noticias_contrastadas
    )

    return datos
