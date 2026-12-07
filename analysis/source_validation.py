
import re
import unicodedata

from datetime import datetime

from analysis.news_analysis import analizar_noticias


# GRUPOS DE FUENTES

GRUPOS_FUENTES = {
    "Reserva Federal": "FED",
    "Banco Central Europeo": "BCE",
    "Blog del BCE": "BCE",
    "CNBC World": "CNBC",
    "CNBC Economy": "CNBC",
    "CNBC Technology": "CNBC",
    "CNBC Earnings": "CNBC",
    "CNBC Asia": "CNBC",
    "CNBC Europe": "CNBC",
    "CNBC Investing": "CNBC"
}


# GRUPOS DE LAS NUEVAS FUENTES

GRUPOS_FUENTES.update({
    "Bank of England": "BOE",
    "Bank of Japan": "BOJ",
    "BLS": "BLS",
    "Financial Times": "Financial Times",
    "The Guardian Business": "The Guardian",
    "Investing Stock Markets": "Investing",
    "Investing Economic Indicators": "Investing",
    "Aswath Damodaran": "Damodaran"
})
GRUPOS_FUENTES.update({
    "Bank of Canada": "BOC",
    "Reserve Bank of Australia": "RBA",
    "BIS": "BIS",
    "A Wealth of Common Sense": "Ben Carlson"
})
# PALABRAS POCO RELEVANTES

PALABRAS_VACIAS = {
    "the", "a", "an", "and", "or", "of",
    "to", "in", "on", "for", "with", "is",
    "are", "as", "at", "by", "from",
    "el", "la", "los", "las", "de",
    "del", "en", "un", "una", "y",
    "por", "para", "con", "que"
}


# IDENTIFICAR EL GRUPO DE UNA FUENTE

def obtener_grupo(fuente):

    return GRUPOS_FUENTES.get(fuente)


# NORMALIZAR TEXTO

def obtener_palabras(texto):

    texto = unicodedata.normalize("NFKD", texto)

    texto = "".join(
        caracter
        for caracter in texto
        if not unicodedata.combining(caracter)
    )

    palabras = re.findall(
        r"\b\w+\b",
        texto.casefold()
    )

    return {
        palabra
        for palabra in palabras
        if len(palabra) > 2
        and palabra not in PALABRAS_VACIAS
    }


# COMPARAR DOS TITULARES

def calcular_similitud(titulo1, titulo2):

    palabras1 = obtener_palabras(titulo1)
    palabras2 = obtener_palabras(titulo2)

    comunes = palabras1 & palabras2
    union = palabras1 | palabras2

    if not union or len(comunes) < 4:
        return 0.0

    return len(comunes) / len(union)


# BUSCAR PUBLICACIONES RELACIONADAS

def buscar_coincidencias(noticia, noticias):

    coincidencias = []

    grupo_original = obtener_grupo(
        noticia["fuente"]
    )

    if grupo_original is None:
        return coincidencias

    fecha_original = datetime.fromisoformat(
        noticia["fecha_publicacion"]
    )

    for otra in noticias:

        if noticia["enlace"] == otra["enlace"]:
            continue

        grupo = obtener_grupo(otra["fuente"])

        # Excluir fuentes del mismo grupo

        if grupo is None or grupo == grupo_original:
            continue

        fecha = datetime.fromisoformat(
            otra["fecha_publicacion"]
        )

        diferencia_horas = abs(
            (fecha - fecha_original).total_seconds()
        ) / 3600

        if diferencia_horas > 48:
            continue

        similitud = calcular_similitud(
            noticia["titulo"],
            otra["titulo"]
        )

        if similitud >= 0.45:

            coincidencias.append({
                "fuente": otra["fuente"],
                "grupo": grupo,
                "titulo": otra["titulo"],
                "resumen": otra["resumen"],
                "enlace": otra["enlace"],
                "fecha_publicacion": otra["fecha_publicacion"],
                "similitud": round(similitud, 3)
            })

    coincidencias.sort(
        key=lambda dato: dato["similitud"],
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

    grupos = {
        coincidencia["grupo"]
        for coincidencia in coincidencias
    }

    grupo_original = obtener_grupo(
        noticia["fuente"]
    )

    if grupo_original:
        grupos.add(grupo_original)

    if grupo_original is None:

        cobertura = "Procedencia sin clasificar"

    elif len(grupos) >= 3:

        cobertura = "Amplia"

    elif len(grupos) == 2:

        cobertura = "Moderada"

    else:

        cobertura = "Limitada"

    resultado.update({
        "cobertura_informativa": cobertura,
        "grupos_detectados": sorted(grupos),
        "total_grupos": len(grupos),
        "publicaciones_relacionadas": coincidencias[:8],
        "veracidad": "Pendiente de contrastar",
        "confirmacion_independiente": False
    })

    return resultado


# CONTRASTAR LAS NOTICIAS PRIORITARIAS

def contrastar_noticias(dias=7, limite=50):

    datos = analizar_noticias(
        dias=dias,
        limite=limite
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
